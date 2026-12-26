import logging
from datetime import datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, and_
from typing import List, Optional, Union
from uuid import UUID
import json

from config import RATE_LIMIT_OTP
from schemas.importador import TIERS_EMPRESA, CupoDiarioResponse, ImportadorCatalogoPublico, ImportadorResponse, ImportadorUpdate
from schemas.usuario import (
    AsesorResponse,
    AsesorEstadoUpdate,
    AsesorEstadoResponse,
    RolesMiembroUpdate,
    AsignarAsesorRequest,
    ReasignacionResponse,
)
from schemas.campo_personalizado import (
    CampoPersonalizadoCreate, CampoPersonalizadoUpdate, CampoPersonalizadoResponse,
    FormularioImportadorResponse
)
from schemas.features import (
    EvidenciaImportadorCreate,
    EvidenciaImportadorPublicaResponse,
    EvidenciaImportadorResponse,
)
from schemas.metricas_empresa import MetricasImportadorResponse, PanelEmpresaResponse
from schemas.altas import (
    CuentaConfirmar, CuentaInscribir, CuentaRegistradaResponse, DetenerCambioCuenta,
    EquipoResponse,
    ExpedienteDocumentoCreate,
    ExpedienteImportadorResponse,
    InvitacionEquipoResponse,
    InvitarEquipoImportadorRequest,
)
from models.importador import Importador
from models.usuario import Usuario
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import Propuesta, EstadoPropuesta
from models.campo_personalizado import CampoPersonalizado
from models.orden import EstadoOrden, Orden
from services.certificacion_service import (
    adjuntar_certificaciones,
)
from services.altas_importadores import (
    construir_expediente,
    enviar_a_revision,
    filtro_verificacion_vigente,
    guardar_documento,
    notificar_reverificacion_si_corresponde,
)
from services import equipo_importadora, invitaciones_importador
from utils.dependencies import get_db, require_rol, require_rol_in, get_current_user, get_optional_current_user, requiere
from utils.limiter import limiter, RATE_LIMIT_PUBLIC_READ
from utils.query_safety import clamp_str

logger = logging.getLogger("importacionesq8")

from services.cuentas_prueba import empresas_visibles

router = APIRouter(prefix="/importadores", tags=["Importadores"])

def json_contains_column(column, value):
    """Helper para buscar en columnas JSON - compatible con MySQL y SQLite
    
    En MySQL usa json_contains. En SQLite usa LIKE porque no tiene json_contains.
    """
    # Usar LIKE para buscar el valor dentro del JSON (compatible con ambos)
    return column.like(f'%"{value}"%')

def _catalogo_publico(importador: Importador) -> ImportadorCatalogoPublico:
    perfil = importador.perfil_publico if isinstance(importador.perfil_publico, dict) else {}
    ciudad = perfil.get("ciudad")
    return ImportadorCatalogoPublico(
        id=str(importador.id),
        nombre_empresa=importador.nombre_empresa,
        ciudad=ciudad if isinstance(ciudad, str) else None,
        especialidad_producto=importador.especialidad_producto or [],
        verificado=bool(importador.verificado),
    )


@router.get("", response_model=List[Union[ImportadorResponse, ImportadorCatalogoPublico]])
@limiter.limit(RATE_LIMIT_PUBLIC_READ)
async def listar_importadores(
    request: Request,
    especialidad: Optional[str] = Query(None, description="Filtrar por especialidad de producto"),
    pais: Optional[str] = Query(None, description="Filtrar por país de origen"),
    orden: Optional[str] = Query(None, description="'reciente'; de lo contrario, nombre de empresa"),
    certificado: Optional[bool] = Query(None, description="Filtrar por empresas verificadas (true/false)"),
    limit: int = Query(50, ge=1, le=200, description="Máximo de filas (paginación anti-DoS)"),
    offset: int = Query(0, ge=0, le=10_000),
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """
    Lista importadores activos con filtros y paginación (default 50, max 200).
    
    - **especialidad**: Filtrar por especialidad de producto (ej: "Textiles")
    - **pais**: Filtrar por país de origen (ej: "China")
    - **orden**: 'reciente' (más nuevos primero); en otro caso, nombre de empresa
    - **certificado**: `true` para solo empresas verificadas, `false` para no verificadas
    """
    query = db.query(Importador).filter(Importador.estado == "activo", filtro_verificacion_vigente(),
                empresas_visibles(current_user))
    
    especialidad = clamp_str(especialidad, 80)
    pais = clamp_str(pais, 80)

    if especialidad:
        # Buscar en JSON usando LIKE (compatible con MySQL y SQLite)
        query = query.filter(json_contains_column(Importador.especialidad_producto, especialidad))
    
    if pais:
        query = query.filter(json_contains_column(Importador.paises_origen, pais))

    if certificado is not None:
        query = query.filter(Importador.verificado == certificado)

    if orden == "reciente":
        query = query.order_by(Importador.fecha_registro.desc(), Importador.id.asc())
    else:
        query = query.order_by(func.lower(Importador.nombre_empresa), Importador.id)

    filas = query.offset(offset).limit(limit).all()
    if current_user is None:
        return [_catalogo_publico(fila) for fila in filas]
    return _con_certificaciones(db, filas, current_user)


def _con_certificaciones(db: Session, importadores: List[Importador], current_user: Optional[dict] = None) -> List[ImportadorResponse]:
    """Adjunta a cada empresa sus sellos vigentes y su puntaje agregado.

    La ficha completa (correo, teléfono, dirección, asesores, puntaje) solo la
    ven el admin y la propia empresa. Cualquier otra cuenta con sesión, incluida
    una importadora de la competencia, recibe el recorte que ve el comprador.
    """
    respuestas = adjuntar_certificaciones(db, importadores)
    if current_user is None or current_user.get("rol") == "admin":
        return respuestas
    propia = str(current_user.get("importador_id") or "")
    return [
        respuesta if propia and str(respuesta.id) == propia else _recorte(respuesta)
        for respuesta in respuestas
    ]


# Lo que el comprador ve del perfil que escribe la empresa: su presentación,
# nunca los datos de contacto (esos llegan con la Conexión).
CLAVES_PERFIL_PUBLICAS = (
    "ciudad", "descripcion", "description", "about", "banner_url", "banner",
    "certs", "certificaciones", "industries", "industrias", "sectores",
    "year", "anio_fundacion", "fundacion", "tarifa_m3_ref",
)


def _recorte(respuesta: ImportadorResponse) -> ImportadorResponse:
    perfil = respuesta.perfil_publico if isinstance(respuesta.perfil_publico, dict) else {}
    publico = {clave: perfil[clave] for clave in CLAVES_PERFIL_PUBLICAS if perfil.get(clave) not in (None, "", [])}
    return respuesta.model_copy(update={
        "nit": None,
        "calificacion_promedio": None,
        "tiempo_respuesta_promedio": None,
        "puntaje_publicidad": None,
        "asesores": [],
        "perfil_publico": publico or None,
    })


def _una_con_certificaciones(db: Session, importador: Importador) -> ImportadorResponse:
    return _con_certificaciones(db, [importador])[0]

# ==================== Panel de empresa: asesores (Fase 1) ====================
# NOTA: estas rutas de un solo segmento literal ("/asesores", "/campos-personalizados")
# deben registrarse ANTES de "/{importador_id}" para que FastAPI no las capture como
# si "asesores"/"campos-personalizados" fueran un importador_id.

def _usuario_actual(db: Session, current_user: dict) -> Usuario:
    return db.query(Usuario).filter(Usuario.id == str(current_user["user_id"])).first()


def _importador_actual(db: Session, current_user: dict) -> Importador:
    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta no está asociada a una empresa importadora.",
        )
    importador = db.query(Importador).filter(Importador.id == str(importador_id)).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa importadora no encontrada.")
    return importador


@router.get("/expediente", response_model=ExpedienteImportadorResponse)
async def obtener_expediente_importador(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    importador = _importador_actual(db, current_user)
    notificar_reverificacion_si_corresponde(db, importador)
    return construir_expediente(db, importador)


@router.post("/expediente/documentos", response_model=ExpedienteImportadorResponse)
async def guardar_documento_expediente(
    datos: ExpedienteDocumentoCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    importador = _importador_actual(db, current_user)
    fecha_emision = datetime.combine(datos.fecha_emision, time.min) if datos.fecha_emision else None
    guardar_documento(
        db,
        importador=importador,
        usuario_id=str(current_user["user_id"]),
        tipo=datos.tipo,
        archivo_id=datos.archivo_id,
        fecha_emision=fecha_emision,
    )
    return construir_expediente(db, importador)


@router.post("/expediente/enviar", response_model=ExpedienteImportadorResponse)
async def enviar_expediente_importador(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    importador = _importador_actual(db, current_user)
    return enviar_a_revision(db, importador, str(current_user["user_id"]))


@router.get("/cuenta-registrada", response_model=Optional[CuentaRegistradaResponse])
async def obtener_cuenta_registrada(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """La cuenta que hoy ven los compradores o, si no hay, la que está por verificar."""
    from services import cuenta_registrada

    importador = _importador_actual(db, current_user)
    return cuenta_registrada.a_dict(cuenta_registrada.de_empresa(db, importador.id), completa=False)


@router.get("/cuentas")
async def cuentas_inscritas(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """Cuentas inscritas de la empresa, con su historial (solo administradores)."""
    from services import cuenta_registrada

    return cuenta_registrada.panel_empresa(db, _importador_actual(db, current_user))


@router.post("/cuentas/codigo")
@limiter.limit(RATE_LIMIT_OTP)
async def pedir_codigo_cuenta(
    request: Request,
    datos: CuentaInscribir,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """Valida los datos y envía el código. Todavía no guarda nada."""
    from services import cuenta_registrada

    return cuenta_registrada.pedir_codigo(
        db, _importador_actual(db, current_user), datos.model_dump(), _usuario_actual(db, current_user))


@router.post("/cuentas", status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_OTP)
async def inscribir_cuenta(
    request: Request,
    datos: CuentaConfirmar,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """Con el código, la cuenta queda por verificar; la anterior sigue activa."""
    from services import cuenta_registrada, historial_cuentas

    cuenta = cuenta_registrada.inscribir(
        db, _importador_actual(db, current_user), datos.model_dump(exclude={"codigo"}), datos.codigo,
        _usuario_actual(db, current_user), historial_cuentas.origen(request))
    db.commit()
    return cuenta_registrada.a_dict(cuenta, completa=False)


@router.put("/cuentas/{cuenta_id}/principal")
async def usar_cuenta_principal(
    cuenta_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    from services import cuenta_registrada, historial_cuentas

    importador = _importador_actual(db, current_user)
    cuenta_registrada.usar_como_principal(
        db, importador.id, cuenta_id, _usuario_actual(db, current_user), historial_cuentas.origen(request))
    db.commit()
    return cuenta_registrada.panel_empresa(db, importador)


@router.post("/cuentas/detener/consultar")
@limiter.limit(RATE_LIMIT_OTP)
async def consultar_cambio_de_cuenta(request: Request, datos: DetenerCambioCuenta, db: Session = Depends(get_db)):
    """Lo que muestra el enlace «No fui yo» del aviso. No cambia nada: los correos abren los enlaces solos."""
    from services import cuenta_registrada

    return cuenta_registrada.resumen_para_detener(db, datos.token)


@router.post("/cuentas/detener")
@limiter.limit(RATE_LIMIT_OTP)
async def detener_cambio_de_cuenta(request: Request, datos: DetenerCambioCuenta, db: Session = Depends(get_db)):
    """Sin sesión: quien recibe el aviso puede frenar el cambio aunque no pueda entrar."""
    from services import cuenta_registrada, historial_cuentas

    resultado = cuenta_registrada.detener(db, datos.token, historial_cuentas.origen(request))
    db.commit()
    return resultado


@router.get("/invitaciones", response_model=list[InvitacionEquipoResponse])
async def listar_invitaciones_equipo(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """Las que siguen abiertas: enviadas, vencidas o con el correo rechazado."""
    return invitaciones_importador.listar(db, str(current_user["importador_id"]))


@router.post("/invitaciones", response_model=InvitacionEquipoResponse, status_code=status.HTTP_201_CREATED)
async def invitar_miembro_equipo(
    datos: InvitarEquipoImportadorRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    importador = _importador_actual(db, current_user)
    return invitaciones_importador.crear_invitacion(
        db,
        importador_id=str(importador.id),
        actor=current_user,
        email=str(datos.email),
        nombre=datos.nombre,
        roles=datos.roles,
    )


@router.post("/invitaciones/{invitacion_id}/reenviar", response_model=InvitacionEquipoResponse)
async def reenviar_invitacion_equipo(
    invitacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("empresa")),
):
    """Manda otro enlace, con 72 horas nuevas. El anterior deja de servir."""
    return invitaciones_importador.reenviar(db, str(current_user["importador_id"]), invitacion_id, current_user)


@router.delete("/invitaciones/{invitacion_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancelar_invitacion_equipo(
    invitacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("empresa")),
):
    invitaciones_importador.cancelar(db, str(current_user["importador_id"]), invitacion_id, current_user)


@router.get("/equipo", response_model=EquipoResponse)
async def ver_equipo(
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("empresa")),
):
    """Personas (con los administradores), invitaciones abiertas y actividad del equipo."""
    importador = _importador_actual(db, current_user)
    empresa_id = str(importador.id)
    return {
        "empresa": importador.nombre_empresa,
        "personas": equipo_importadora.personas(db, empresa_id),
        "invitaciones": invitaciones_importador.listar(db, empresa_id),
        "actividad": equipo_importadora.actividad(db, empresa_id),
    }


@router.post("/asesores", response_model=AsesorResponse, status_code=status.HTTP_201_CREATED)
async def crear_asesor(
    current_user: dict = Depends(require_rol("importador"))
):
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="La creación directa de cuentas del equipo está deshabilitada. Envía una invitación para que cada persona cree su contraseña.",
    )

@router.get("/asesores", response_model=List[AsesorResponse])
async def listar_asesores(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador"))
):
    """Lista los asesores de la empresa del usuario autenticado (solo la cuenta dueña)."""
    importador_id_str = current_user.get("importador_id")
    asesores = db.query(Usuario).filter(
        Usuario.importador_id == importador_id_str,
        Usuario.rol == "asesor"
    ).order_by(Usuario.fecha_creacion.desc()).all()

    return asesores

def _uuid_miembro(valor: str) -> str:
    try:
        return str(UUID(valor))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona del equipo no válida")


@router.put("/asesores/{asesor_id}/estado", response_model=AsesorEstadoResponse)
async def actualizar_estado_asesor(
    asesor_id: str,
    datos: AsesorEstadoUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("empresa")),
):
    """Activa o desactiva a una persona del equipo (solo un administrador de la empresa).

    Al desactivarla se cierran sus sesiones de inmediato y su trabajo en curso
    (solicitudes, operaciones y chats) pasa a un administrador. No se borra nada.
    Responde 409 si la empresa se quedaría sin administradores.
    """
    persona_id = _uuid_miembro(asesor_id)
    empresa_id = str(current_user["importador_id"])
    traspaso = {}
    if datos.activo:
        persona = equipo_importadora.reactivar(db, empresa_id, persona_id, current_user)
    else:
        traspaso = equipo_importadora.desactivar(db, empresa_id, persona_id, current_user)
        persona = traspaso.pop("usuario")
    db.commit()
    db.refresh(persona)
    return AsesorEstadoResponse(**AsesorResponse.model_validate(persona).model_dump(), **traspaso)


@router.put("/asesores/{asesor_id}/roles", response_model=AsesorResponse)
async def actualizar_roles_miembro(
    asesor_id: str,
    datos: RolesMiembroUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("empresa")),
):
    """Cambia lo que puede hacer una persona del equipo (`administrador`, `cotizador`,
    `operaciones`, `lectura`; varios suman). Vale desde su siguiente acción."""
    persona = equipo_importadora.cambiar_roles(
        db, str(current_user["importador_id"]), _uuid_miembro(asesor_id), datos.roles, current_user,
    )
    db.commit()
    db.refresh(persona)
    return persona


@router.put("/cotizaciones/{cotizacion_id}/asignar", response_model=ReasignacionResponse)
async def asignar_asesor_a_cotizacion(
    cotizacion_id: str,
    datos: AsignarAsesorRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """La cuenta dueña asigna (o reasigna) el responsable de una cotización.

    Hasta ahora el único mecanismo era el reclamo por orden de llegada, sin
    manera de corregirlo: si el asesor equivocado reclamaba una cotización,
    nadie podía moverla. Con `asesor_id = null` la cotización vuelve al pool.
    """
    from models.chat import ConversacionChat

    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de cotización inválido")

    importador_id_str = current_user.get("importador_id")
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    # Solo se puede asignar sobre cotizaciones que la empresa está atendiendo.
    propia = cotizacion.importador_id == importador_id_str
    if not propia:
        propia = db.query(Propuesta.id).filter(
            Propuesta.cotizacion_id == cotizacion_id_str,
            Propuesta.importador_id == importador_id_str,
        ).first() is not None
    if not propia:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cotización no pertenece a tu empresa",
        )

    if datos.asesor_id is None:
        cotizacion.asesor_asignado_id = None
        conversacion = db.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion_id_str
        ).first()
        if conversacion:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="La cotización ya tiene una conversación abierta: asigna otro responsable en vez de devolverla al pool",
            )
        db.commit()
        return ReasignacionResponse(cotizaciones_reasignadas=1)

    try:
        nuevo_id = str(UUID(datos.asesor_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona del equipo no válida")

    destino = db.query(Usuario).filter(
        Usuario.id == nuevo_id,
        Usuario.importador_id == importador_id_str,
        Usuario.rol.in_(("asesor", "importador")),
        Usuario.activo.is_(True),
    ).first()
    if not destino:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Esa persona no existe, no pertenece al equipo de tu empresa o está desactivada",
        )

    cotizacion.asesor_asignado_id = nuevo_id

    conversaciones = 0
    conversacion = db.query(ConversacionChat).filter(
        ConversacionChat.cotizacion_id == cotizacion_id_str
    ).first()
    if conversacion and conversacion.importador_usuario_id != nuevo_id:
        anterior = conversacion.importador_usuario_id
        traspaso = equipo_importadora.traspasar_trabajo(
            db,
            desde_usuario_id=anterior,
            hacia_usuario=destino,
            motivo="reasignación del responsable por la empresa",
            solo_cotizacion_id=cotizacion_id_str,
        )
        conversaciones = traspaso["conversaciones_reasignadas"]

    db.commit()
    return ReasignacionResponse(
        cotizaciones_reasignadas=1,
        conversaciones_reasignadas=conversaciones,
    )


@router.delete("/asesores/{asesor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def eliminar_asesor(
    asesor_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """
    Eliminación física (hard delete) de un asesor de la empresa.

    Preferible usar `PUT /importadores/asesores/{id}/estado` (soft delete) si el
    asesor tiene historial de cotizaciones/chat. El hard delete solo se permite
    cuando el asesor no tiene cotizaciones asignadas ni es participante de chats.
    """
    try:
        asesor_id_str = str(UUID(asesor_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona del equipo no válida")

    importador_id_str = current_user.get("importador_id")
    asesor = db.query(Usuario).filter(
        Usuario.id == asesor_id_str,
        Usuario.importador_id == importador_id_str,
        Usuario.rol == "asesor",
    ).first()
    if not asesor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona del equipo no encontrada")

    cotizaciones_asignadas = db.query(Cotizacion).filter(
        Cotizacion.asesor_asignado_id == asesor_id_str
    ).count()
    if cotizaciones_asignadas > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esa persona tiene solicitudes asignadas. "
                "Desactívalo con PUT .../estado o reasigna las cotizaciones antes de eliminarlo."
            ),
        )

    from models.chat import ConversacionChat, MensajeChat
    from models.propuesta import Propuesta as PropuestaModel
    from sqlalchemy.exc import IntegrityError

    chats = db.query(ConversacionChat).filter(
        ConversacionChat.importador_usuario_id == asesor_id_str
    ).count()
    if chats > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esa persona participa en conversaciones de chat. "
                "Usa soft-delete (PUT .../estado) para conservar el historial."
            ),
        )

    mensajes = db.query(MensajeChat).filter(MensajeChat.remitente_id == asesor_id_str).count()
    if mensajes > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esa persona tiene mensajes de chat históricos. "
                "Usa soft-delete (PUT .../estado) para conservar la trazabilidad."
            ),
        )

    propuestas_creadas = db.query(PropuestaModel).filter(
        PropuestaModel.creado_por_usuario_id == asesor_id_str
    ).count()
    if propuestas_creadas > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esa persona redactó propuestas. "
                "Usa soft-delete (PUT .../estado); el hard delete borraría trazabilidad comercial."
            ),
        )

    try:
        db.delete(asesor)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar físicamente: hay referencias en otras tablas. "
                "Usa soft-delete con PUT .../estado."
            ),
        )
    return None


@router.get("/cupo-diario", response_model=CupoDiarioResponse)
async def cupo_diario_importador(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor")),
):
    """
    Cuántas cotizaciones lleva recibidas hoy la empresa frente a su
    `limite_cotizaciones_diarias`. El límite lo fija la cuenta dueña con
    `PUT /importadores/{id}`.
    """
    from services.cupo_cotizaciones import estado_cupo

    importador_id_str = current_user.get("importador_id")
    importador = db.query(Importador).filter(Importador.id == importador_id_str).first() if importador_id_str else None
    if not importador:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta no está asociada a ninguna empresa importadora",
        )
    return estado_cupo(db, importador)


@router.get("/panel", response_model=PanelEmpresaResponse)
async def panel_de_la_empresa(
    dias: int = Query(90, ge=0, le=3650, description="Periodo en días hacia atrás; 0 = todo"),
    current_user: dict = Depends(require_rol_in("importador", "asesor")),
    db: Session = Depends(get_db),
):
    """Panel comercial de la empresa en pesos colombianos (dashboard de la empresa).

    - Solicitudes recibidas, propuestas enviadas, aceptadas y descartadas.
    - Propuesta a pedido (aceptadas ÷ enviadas) y "cierras 1 de cada X".
    - Tasa de respuesta (propuestas enviadas ÷ solicitudes recibidas).
    - Valor promedio de lo cerrado y valor de lo que espera respuesta del comprador.
    - Pedidos en proceso por etapa y motivos por los que se perdieron propuestas.
    - Pendientes de responder con su tiempo de espera.

    Sale de la bitácora de eventos (`services/panel_empresa.py`).
    """
    from services.panel_empresa import panel_empresa

    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La cuenta no está asociada a ninguna empresa importadora")
    datos = panel_empresa(db, str(importador_id), dias=dias)
    db.commit()  # por si la TRM se acaba de consultar
    return datos


@router.get("/metricas", response_model=MetricasImportadorResponse)
async def metricas_importador(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor")),
):
    """
    Resumen comercial de la empresa: cotizaciones respondidas, tasa de aceptación,
    volumen cotizado y rendimiento (panel importadora).

    Consultas agregadas (COUNT/SUM) — evita cargar todas las filas en memoria
    (crítico con 100+ ops concurrentes).
    """
    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sin empresa asociada")

    propuestas_enviadas = db.query(func.count(Propuesta.id)).filter(
        Propuesta.importador_id == importador_id,
        Propuesta.estado != EstadoPropuesta.borrador.value,
    ).scalar() or 0
    propuestas_aceptadas = db.query(func.count(Propuesta.id)).filter(
        Propuesta.importador_id == importador_id,
        Propuesta.estado == EstadoPropuesta.aceptada.value,
    ).scalar() or 0
    volumen = db.query(func.coalesce(func.sum(Propuesta.precio_ofrecido_usd), 0.0)).filter(
        Propuesta.importador_id == importador_id,
        Propuesta.estado != EstadoPropuesta.borrador.value,
    ).scalar() or 0.0

    cotizaciones_dirigidas = db.query(func.count(Cotizacion.id)).filter(
        Cotizacion.importador_id == importador_id
    ).scalar() or 0
    total_recibidas = cotizaciones_dirigidas
    cuentas_empresa = [
        row[0] for row in db.query(Usuario.id).filter(
            Usuario.importador_id == importador_id,
            Usuario.rol.in_(["asesor", "importador"]),
        ).all()
    ]
    if cuentas_empresa:
        reclamadas = db.query(func.count(Cotizacion.id)).filter(
            Cotizacion.asesor_asignado_id.in_(cuentas_empresa)
        ).scalar() or 0
        total_recibidas = max(total_recibidas, reclamadas)

    tasa = (propuestas_aceptadas / propuestas_enviadas * 100) if propuestas_enviadas else 0.0

    ordenes_totales = db.query(func.count(Orden.id)).filter(
        Orden.importador_id == importador_id
    ).scalar() or 0
    # `EstadoOrden.cerrada` es el único estado final del modelo: «Entregado» sigue
    # activa hasta que la empresa envía la factura.
    ordenes_activas = db.query(func.count(Orden.id)).filter(
        Orden.importador_id == importador_id,
        Orden.estado.notin_((EstadoOrden.cerrada.value, EstadoOrden.cancelada.value)),
    ).scalar() or 0

    asesores_activos = db.query(func.count(Usuario.id)).filter(
        Usuario.importador_id == importador_id,
        Usuario.rol == "asesor",
        Usuario.activo.is_(True),
    ).scalar() or 0

    # Muestra acotada (300) con JOIN — sin N+1 por propuesta
    muestra = (
        db.query(Propuesta.fecha_envio, Cotizacion.fecha_creacion)
        .join(Cotizacion, Cotizacion.id == Propuesta.cotizacion_id)
        .filter(
            Propuesta.importador_id == importador_id,
            Propuesta.estado != EstadoPropuesta.borrador.value,
            Propuesta.fecha_envio.isnot(None),
            Cotizacion.fecha_creacion.isnot(None),
        )
        .limit(300)
        .all()
    )
    tiempos = []
    for fecha_envio, fecha_creacion in muestra:
        if fecha_envio and fecha_creacion:
            tiempos.append((fecha_envio - fecha_creacion).total_seconds() / 3600)
    tiempo_prom = round(sum(tiempos) / len(tiempos), 2) if tiempos else None

    return MetricasImportadorResponse(
        importador_id=importador_id,
        total_cotizaciones_recibidas=int(total_recibidas),
        total_propuestas_enviadas=int(propuestas_enviadas),
        total_propuestas_aceptadas=int(propuestas_aceptadas),
        tasa_aceptacion_pct=round(float(tasa), 2),
        volumen_cotizado_usd=round(float(volumen), 2),
        ordenes_activas=int(ordenes_activas),
        ordenes_totales=int(ordenes_totales),
        asesores_activos=int(asesores_activos),
        tiempo_promedio_respuesta_horas=tiempo_prom,
    )


# ==================== Formulario de cotización personalizable (Fase 3) ====================

@router.post("/campos-personalizados", response_model=CampoPersonalizadoResponse, status_code=status.HTTP_201_CREATED)
async def crear_campo_personalizado(
    datos: CampoPersonalizadoCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador"))
):
    """
    Crea un campo personalizado para el formulario de cotización de la empresa.
    Solo disponible para empresas marcadas como solo_cotizaciones_directas=True:
    a cambio de definir su propio formulario, quedan fuera del matching de la red abierta.
    """
    importador_id_str = current_user.get("importador_id")
    importador = db.query(Importador).filter(Importador.id == importador_id_str).first()

    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")

    if not importador.solo_cotizaciones_directas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo las empresas de 'solo cotizaciones directas' pueden personalizar su formulario"
        )

    if datos.tipo not in ("texto", "numero", "select", "booleano"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tipo de campo inválido")

    from uuid import uuid4
    nuevo_campo = CampoPersonalizado(
        id=str(uuid4()),
        importador_id=importador_id_str,
        etiqueta=datos.etiqueta,
        tipo=datos.tipo,
        opciones=datos.opciones,
        obligatorio=datos.obligatorio,
        orden=datos.orden
    )
    db.add(nuevo_campo)
    db.commit()
    db.refresh(nuevo_campo)

    return nuevo_campo

@router.get("/campos-personalizados", response_model=List[CampoPersonalizadoResponse])
async def listar_mis_campos_personalizados(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador"))
):
    """Lista los campos personalizados de la empresa del usuario autenticado."""
    importador_id_str = current_user.get("importador_id")
    campos = db.query(CampoPersonalizado).filter(
        CampoPersonalizado.importador_id == importador_id_str
    ).order_by(CampoPersonalizado.orden.asc()).all()

    return campos

@router.put("/campos-personalizados/{campo_id}", response_model=CampoPersonalizadoResponse)
async def actualizar_campo_personalizado(
    campo_id: str,
    datos: CampoPersonalizadoUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador"))
):
    """Actualiza un campo personalizado. Solo el dueño de la empresa que lo creó."""
    importador_id_str = current_user.get("importador_id")
    campo = db.query(CampoPersonalizado).filter(
        CampoPersonalizado.id == campo_id,
        CampoPersonalizado.importador_id == importador_id_str
    ).first()

    if not campo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campo personalizado no encontrado")

    datos_actualizados = datos.model_dump(exclude_unset=True)
    for k, v in datos_actualizados.items():
        setattr(campo, k, v)

    db.commit()
    db.refresh(campo)

    return campo

@router.delete("/campos-personalizados/{campo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def eliminar_campo_personalizado(
    campo_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador"))
):
    """Elimina un campo personalizado. Solo el dueño de la empresa que lo creó."""
    importador_id_str = current_user.get("importador_id")
    campo = db.query(CampoPersonalizado).filter(
        CampoPersonalizado.id == campo_id,
        CampoPersonalizado.importador_id == importador_id_str
    ).first()

    if not campo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campo personalizado no encontrado")

    db.delete(campo)
    db.commit()

    return None

# ==================== Catálogo enriquecido del dashboard del solicitante (Fase 6) ====================
# NOTA: rutas de un solo segmento literal, deben registrarse ANTES de "/{importador_id}".

@router.get("/destacados", response_model=List[Union[ImportadorResponse, ImportadorCatalogoPublico]])
async def listar_importadores_destacados(
    limite: int = Query(10, ge=1, le=50, description="Cantidad máxima de empresas a devolver"),
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """
    Empresas destacadas del dashboard del solicitante.

    Conserva el mismo orden neutral del directorio; los sellos no alteran la
    posición de una empresa mientras no haya reglas de visibilidad aprobadas.
    """
    filas = (
        db.query(Importador)
        .filter(Importador.estado == "activo", filtro_verificacion_vigente(),
                empresas_visibles(current_user))
        .order_by(func.lower(Importador.nombre_empresa), Importador.id)
        .limit(limite)
        .all()
    )
    if current_user is None:
        return [_catalogo_publico(fila) for fila in filas]
    return _con_certificaciones(db, filas, current_user)

@router.get("/por-categoria", response_model=dict)
async def listar_importadores_por_categoria(
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """
    Empresas importadoras activas agrupadas por categoría/especialidad de
    producto, para la sección "Por categoría" del dashboard del solicitante.
    Una empresa con varias especialidades aparece en cada una de sus categorías.
    """
    importadores = (
        db.query(Importador)
        .filter(Importador.estado == "activo", filtro_verificacion_vigente(),
                empresas_visibles(current_user))
        .order_by(func.lower(Importador.nombre_empresa), Importador.id)
        .all()
    )
    respuestas = {
        r.id: r for r in (
            _con_certificaciones(db, importadores, current_user) if current_user
            else [_catalogo_publico(imp) for imp in importadores]
        )
    }

    agrupado: dict[str, list] = {}
    for imp in importadores:
        categorias = imp.especialidad_producto or []
        for categoria in categorias:
            agrupado.setdefault(categoria, []).append(respuestas[str(imp.id)].model_dump(mode="json"))

    return agrupado

@router.get("/certificados", response_model=List[Union[ImportadorResponse, ImportadorCatalogoPublico]])
async def listar_importadores_certificados(
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """
    Empresas importadoras activas y verificadas ("socio verificado" por el
    equipo de la plataforma), para la sección "Empresas certificadas" del
    dashboard del solicitante.
    """
    filas = (
        db.query(Importador)
        .filter(
            Importador.estado == "activo",
            filtro_verificacion_vigente(),
            empresas_visibles(current_user),
            Importador.verificado == True,  # noqa: E712 - comparación explícita requerida por SQLAlchemy
        )
        .order_by(func.lower(Importador.nombre_empresa), Importador.id)
        .all()
    )
    if current_user is None:
        return [_catalogo_publico(fila) for fila in filas]
    return _con_certificaciones(db, filas, current_user)


# ==================== Evidencias de perfil ====================

@router.post("/evidencias", response_model=EvidenciaImportadorResponse, status_code=status.HTTP_201_CREATED)
async def crear_evidencia(
    datos: EvidenciaImportadorCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    from uuid import uuid4
    from models.evidencia import MAXIMO_SEGUNDOS_VIDEO, EvidenciaImportador, EstadoEvidenciaImportador

    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=400, detail="Cuenta sin empresa asociada")
    if datos.tipo == "video_presentacion":
        if datos.duracion_segundos is None:
            raise HTTPException(
                status_code=422,
                detail="No pudimos leer cuánto dura el video. Prueba con un archivo MP4.",
            )
        if datos.duracion_segundos > MAXIMO_SEGUNDOS_VIDEO + 0.5:
            raise HTTPException(
                status_code=422,
                detail=f"El video dura {round(datos.duracion_segundos)} s. El máximo es {MAXIMO_SEGUNDOS_VIDEO} s.",
            )

    ev = EvidenciaImportador(
        id=str(uuid4()),
        importador_id=importador_id,
        tipo=datos.tipo,
        titulo=datos.titulo,
        descripcion=datos.descripcion,
        url=datos.url,
        duracion_segundos=datos.duracion_segundos if datos.tipo == "video_presentacion" else None,
        estado=EstadoEvidenciaImportador.pendiente.value,
    )
    db.add(ev)
    db.flush()
    # Sin este aviso el material quedaba «en revisión» sin que nadie del equipo
    # se enterara de que había algo que revisar.
    from services.presentacion_empresa import avisar_nueva

    avisar_nueva(db, ev)
    db.commit()
    db.refresh(ev)
    return ev


@router.get("/evidencias", response_model=List[EvidenciaImportadorResponse])
async def listar_mis_evidencias(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    from models.evidencia import EvidenciaImportador

    importador_id = current_user.get("importador_id")
    return db.query(EvidenciaImportador).filter(
        EvidenciaImportador.importador_id == importador_id
    ).order_by(EvidenciaImportador.fecha_creacion.desc()).all()


@router.delete("/evidencias/{evidencia_id}", status_code=status.HTTP_204_NO_CONTENT)
async def eliminar_evidencia(
    evidencia_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    from models.evidencia import EvidenciaImportador

    try:
        eid = str(UUID(evidencia_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="Evidencia no encontrada")
    ev = db.query(EvidenciaImportador).filter(
        EvidenciaImportador.id == eid,
        EvidenciaImportador.importador_id == current_user.get("importador_id"),
    ).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidencia no encontrada")
    db.delete(ev)
    db.commit()
    return None


@router.get("/{importador_id}/evidencias", response_model=List[EvidenciaImportadorPublicaResponse])
async def listar_evidencias_aprobadas_publicas(
    importador_id: str,
    db: Session = Depends(get_db),
):
    """Catálogo público: solo evidencias aprobadas por admin."""
    from models.evidencia import EvidenciaImportador, EstadoEvidenciaImportador

    try:
        iid = str(UUID(importador_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="Importador no encontrado")
    return db.query(EvidenciaImportador).filter(
        EvidenciaImportador.importador_id == iid,
        EvidenciaImportador.estado == EstadoEvidenciaImportador.aprobada.value,
    ).order_by(EvidenciaImportador.fecha_creacion.desc()).all()


@router.get("/{importador_id}", response_model=Union[ImportadorResponse, ImportadorCatalogoPublico])
async def obtener_importador(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """
    Obtiene los detalles de un importador específico.
    
    - **importador_id**: ID del importador (UUID)
    """
    try:
        # Validar que el ID sea un UUID válido
        uuid_obj = UUID(importador_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de importador inválido"
        )
    
    # Su propia empresa la ve siempre, también mientras está en revisión.
    es_suya = bool(current_user) and current_user.get("importador_id") == str(uuid_obj)
    visibilidad = [] if es_suya else [
        Importador.estado == "activo", filtro_verificacion_vigente(), empresas_visibles(current_user)]
    importador = db.query(Importador).filter(Importador.id == str(uuid_obj), *visibilidad).first()
    
    if not importador:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Importador no encontrado"
        )

    if current_user is None:
        return _catalogo_publico(importador)
    return _con_certificaciones(db, [importador], current_user)[0]

# El alta de importadoras vive solo en `POST /admin/importadores`: crea la empresa
# junto con su cuenta dueño (representante legal) en un paso. Aquí no se expone un
# POST propio porque crear la ficha suelta dejaba empresas sin representante.

# ==================== Endpoints de la bandeja de solicitudes del importador (Tarea 2.5) ====================

@router.get("/{importador_id}/solicitudes-dirigidas", response_model=List[dict])
async def listar_solicitudes_dirigidas(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor"))
):
    """
    Listar cotizaciones dirigidas al importador con estado "dirigida" o "propuestas_recibidas".
    
    - **importador_id**: ID del importador (UUID)
    """
    try:
        importador_id_str = str(UUID(importador_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de importador inválido"
        )
    
    # Verificar que el usuario pertenece a la empresa indicada (evita IDOR entre empresas)
    if importador_id_str != current_user.get("importador_id"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Solo puede ver sus propias solicitudes"
        )
    
    # Listar cotizaciones dirigidas al importador con estado "dirigida" o "propuestas_recibidas"
    cotizaciones = db.query(Cotizacion).filter(
        Cotizacion.importador_id == importador_id_str,
        Cotizacion.estado.in_([EstadoCotizacion.dirigida.value, EstadoCotizacion.propuestas_recibidas.value])
    ).order_by(Cotizacion.fecha_creacion.desc()).all()
    
    from routers.cotizaciones import _vista_para_empresa
    return [
        {
            "id": str(c.id),
            "solicitante_id": vista.solicitante_id,
            "modalidad": c.modalidad,
            "nombre_producto": vista.nombre_producto,
            "descripcion_cliente": vista.descripcion_cliente,
            "cantidad_minima": c.cantidad_minima,
            "precio_objetivo_usd": c.precio_objetivo_usd,
            "incoterm": c.incoterm,
            "estado": c.estado.value if isinstance(c.estado, EstadoCotizacion) else c.estado,
            "fecha_creacion": c.fecha_creacion.isoformat() if hasattr(c.fecha_creacion, 'isoformat') else str(c.fecha_creacion),
            # Información de la propuesta si existe
            "propuesta_enviada": any(
                p.importador_id == importador_id_str and p.estado == EstadoPropuesta.pendiente.value
                for p in c.propuestas
            ) if hasattr(c, 'propuestas') else False
        }
        for c in cotizaciones
        for vista in [_vista_para_empresa(c, importador_id_str)]
    ]

@router.get("/{importador_id}/solicitudes-abiertas", response_model=List[dict])
async def listar_solicitudes_abiertas(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor"))
):
    """
    Listar las cotizaciones abiertas asignadas a la empresa.
    
    - **importador_id**: ID del importador (UUID)
    """
    try:
        importador_id_str = str(UUID(importador_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de importador inválido"
        )
    
    # Verificar que el usuario pertenece a la empresa indicada (evita IDOR entre empresas)
    if importador_id_str != current_user.get("importador_id"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Solo puede ver sus propias solicitudes"
        )
    
    # Listar cotizaciones abiertas que aplican al importador (estado "abierta" o "propuestas_recibidas")
    cotizaciones = db.query(Cotizacion).filter(
        Cotizacion.modalidad == "abierta",
        Cotizacion.estado.in_([EstadoCotizacion.abierta.value, EstadoCotizacion.propuestas_recibidas.value])
    ).order_by(Cotizacion.fecha_creacion.desc()).all()
    
    # Solo las que tiene asignadas (services/asignacion.py).
    from services.asignacion import cotizaciones_asignadas
    asignadas = cotizaciones_asignadas(db, importador_id_str)

    resultados = []
    from routers.cotizaciones import _vista_para_empresa
    for c in cotizaciones:
        if str(c.id) not in asignadas:
            continue
        
        # Verificar si el importador ya envió una propuesta a esta cotización
        propuesta_enviada = any(
            p.importador_id == importador_id_str and p.estado == EstadoPropuesta.pendiente.value
            for p in c.propuestas
        ) if hasattr(c, 'propuestas') else False
        
        vista = _vista_para_empresa(c, importador_id_str)
        resultados.append({
            "id": str(c.id),
            "solicitante_id": vista.solicitante_id,
            "modalidad": c.modalidad,
            "nombre_producto": vista.nombre_producto,
            "descripcion_cliente": vista.descripcion_cliente,
            "cantidad_minima": c.cantidad_minima,
            "unidad_cantidad": c.unidad_cantidad or "unidades",
            "precio_objetivo_usd": c.precio_objetivo_usd,
            "incoterm": c.incoterm,
            "estado": EstadoCotizacion.abierta.value if not propuesta_enviada else (
                c.estado.value if isinstance(c.estado, EstadoCotizacion) else c.estado
            ),
            "fecha_creacion": c.fecha_creacion.isoformat() if hasattr(c.fecha_creacion, 'isoformat') else str(c.fecha_creacion),
            "propuesta_enviada": propuesta_enviada
        })
    
    return resultados

@router.get("/{importador_id}/ordenes-activas", response_model=List[dict])
async def listar_ordenes_activas_importador(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor"))
):
    """
    Listar órdenes asignadas al importador con estado diferente a "entregado".
    
    - **importador_id**: ID del importador (UUID)
    """
    try:
        importador_id_str = str(UUID(importador_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de importador inválido"
        )
    
    # Verificar que el usuario pertenece a la empresa indicada (evita IDOR entre empresas)
    if importador_id_str != current_user.get("importador_id"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Solo puede ver sus propias operaciones"
        )
    
    
    # Activas: todo menos «cerrada». «Entregado» sigue activa: falta la factura.
    estados_activos = [e.value for e in EstadoOrden if e not in (EstadoOrden.cerrada, EstadoOrden.cancelada)]
    ordenes = db.query(Orden).filter(
        Orden.importador_id == importador_id_str,
        Orden.estado.in_(estados_activos)
    ).order_by(Orden.fecha_creacion.desc()).all()
    
    return [
        {
            "id": str(o.id),
            "cotizacion_id": o.cotizacion_id,
            "solicitante_id": o.solicitante_id,
            "estado": o.estado.value if isinstance(o.estado, EstadoOrden) else o.estado,
            "precio_acordado_usd": o.precio_acordado_usd,
            "tiempo_estimado_entrega": o.tiempo_estimado_entrega,
            "fecha_creacion": o.fecha_creacion.isoformat() if hasattr(o.fecha_creacion, 'isoformat') else str(o.fecha_creacion),
            # Información de la cotización asociada
            "nombre_producto": o.cotizacion.nombre_producto if o.cotizacion else None,
            "cantidad_minima": o.cotizacion.cantidad_minima if o.cotizacion else None
        }
        for o in ordenes
    ]

# ==================== Personalización del perfil de empresa (Fase 2) ====================

def _validar_cambio_de_nit(db: Session, importador: Importador, nit: Optional[str]) -> None:
    """Un NIT por empresa, y el de una empresa ya verificada no lo cambia ella."""
    if nit == importador.nit:
        return
    if importador.nit and importador.verificado:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tu empresa ya está verificada: para cambiar el NIT, escríbele a soporte.",
        )
    # «900.123.456-1» y «900123456-1» son el mismo.
    guardado = func.replace(func.replace(func.replace(Importador.nit, ".", ""), "-", ""), " ", "")
    if nit and db.query(Importador.id).filter(
        guardado == "".join(c for c in nit if c.isdigit()), Importador.id != importador.id,
    ).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ese NIT ya está registrado en otra empresa. Revísalo o escríbele a soporte.",
        )


@router.put("/{importador_id}", response_model=ImportadorResponse)
async def actualizar_perfil_importador(
    importador_id: str,
    datos: ImportadorUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador"))
):
    """
    Autoservicio de personalización del perfil de la empresa. Solo la cuenta dueña
    (rol="importador") de esa empresa puede modificarlo.
    """
    try:
        importador_id_str = str(UUID(importador_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de importador inválido")

    if importador_id_str != current_user.get("importador_id"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Solo puede editar el perfil de su propia empresa"
        )

    importador = db.query(Importador).filter(Importador.id == importador_id_str).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")

    datos_actualizados = datos.model_dump(exclude_unset=True)
    if "nit" in datos_actualizados:
        _validar_cambio_de_nit(db, importador, datos_actualizados["nit"])

    # El frontend guarda el tier dentro de `perfil_publico`; la columna es la
    # fuente de verdad. El campo de primer nivel manda si llegan los dos.
    tier = datos_actualizados.pop("tier_minimo_requerido", None)
    perfil = datos_actualizados.get("perfil_publico")
    if tier is None and isinstance(perfil, dict) and "tier_minimo_requerido" in perfil:
        tier = perfil["tier_minimo_requerido"]
        if tier not in TIERS_EMPRESA:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Tier inválido. Usa Bronze, Silver, Gold o Élite",
            )

    for campo, valor in datos_actualizados.items():
        setattr(importador, campo, valor)

    if tier is not None:
        importador.tier_minimo_requerido = tier
        if isinstance(importador.perfil_publico, dict):
            # Copia nueva: mutar el dict en sitio no marca la columna JSON como sucia.
            importador.perfil_publico = {**importador.perfil_publico, "tier_minimo_requerido": tier}

    db.commit()
    db.refresh(importador)

    return _una_con_certificaciones(db, importador)

@router.get("/{importador_id}/formulario", response_model=FormularioImportadorResponse)
async def obtener_formulario_importador(
    importador_id: str,
    db: Session = Depends(get_db)
):
    """
    Endpoint público que indica al frontend si debe renderizar el formulario
    estándar del PDF o el formulario personalizado de esta empresa antes de
    enviar POST /cotizaciones.
    """
    try:
        importador_id_str = str(UUID(importador_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de importador inválido")

    importador = db.query(Importador).filter(Importador.id == importador_id_str).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")

    campos = []
    if importador.solo_cotizaciones_directas:
        campos = db.query(CampoPersonalizado).filter(
            CampoPersonalizado.importador_id == importador_id_str
        ).order_by(CampoPersonalizado.orden.asc()).all()

    return FormularioImportadorResponse(
        importador_id=importador_id_str,
        solo_cotizaciones_directas=importador.solo_cotizaciones_directas,
        campos_personalizados=campos
    )
