import logging
from html import escape
from datetime import datetime
from pathlib import Path
from uuid import UUID as PyUUID, uuid4
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, aliased

from database import Base
from models.usuario import Usuario, ORDEN_TIERS_COTIZANTE
from models.tier import MovimientoPuntoCotizacion, UmbralTierCotizante
from models.importador import Importador
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import Propuesta, EstadoPropuesta
from models.orden import EstadoOrden, Orden
from services.formulario_propuesta import proyectar_condiciones_adicionales
from models.certificacion import Certificacion, CertificacionImportador
from models.solicitud_recreacion import SolicitudRecreacion, EstadoSolicitudRecreacion
from models.credito import MovimientoCredito, TipoMovimientoCredito
from schemas.importador import AdminCrearImportadorRequest, AdminCrearImportadorResponse, ImportadorResponse
from schemas.altas import AceptarAltaImportadorRequest, AltaImportadorAdminItem, RechazoCuenta
from services import cuentas_prueba
from schemas.admin import (
    AlcanceCuentaPrueba,
    CuentaPruebaUpdate,
    UsuarioAdminResponse,
    UsuarioEstadoUpdate,
    UsuarioListaEsperaUpdate,
    DisputaOrdenResponse,
    MetricasResponse,
    ConversacionAdminItem,
    ConversacionesAdminResponse,
    MensajeAdminItem,
    MensajeSoporteRequest,
    CrearAgenteSoporteRequest,
    CrearDisenadorRequest,
    CrearSolicitanteAdminRequest,
    DisenadorItem,
    NivelAgenteRequest,
    AgenteSoporteItem,
    ExpedienteVerificacion,
    RetirarVerificacionRequest,
    CotizanteAdminResponse,
    TierUpdateRequest,
    CategoriaCotizanteCreate,
    CategoriaCotizanteUpdate,
    AsignarCategoriaRequest,
    RecalculoTiersResponse,
    UmbralTierResponse,
    UmbralesTierUpdateRequest,
    PuntosCotizacionUpdateRequest,
    MovimientoPuntoCotizacionResponse,
    EnvioCorreoMasivoRequest,
    EnvioCorreoMasivoResponse,
    RemitenteCorreo,
    BackupSubidoResponse,
    RestaurarBackupRequest,
    RestaurarBackupResponse,
)
from schemas.orden import ResolverDisputaRequest, OrdenResponse
from schemas.credito import SolicitudRecreacionResponse, ResolverRecreacionRequest
from schemas.certificacion import (
    CertificacionCreate,
    CertificacionUpdate,
    CertificacionResponse,
    CertificacionesDeEmpresaResponse,
    OtorgarCertificacionRequest,
)
from schemas.features import RevisarEvidenciaRequest, ResolverDisputaRoomRequest
from services.certificacion_service import (
    adjuntar_certificaciones,
    certificaciones_por_importador,
    puntaje_de,
)
from services.altas_importadores import decidir_alta, listar_altas_admin
from services.permisos_empresa import cuenta_duena
from services.session_service import invalidar_sesiones_usuario
from utils.dependencies import get_db, require_rol, require_rol_in

# Lo que el equipo de atención al cliente comparte con la administración: la
# supervisión de conversaciones y la resolución de incidentes. Todo lo demás de
# este router sigue siendo exclusivo de `admin`.
require_equipo = require_rol_in("admin", "soporte")
from utils.security import hash_password
from utils.email import BUZONES, construir_html_zarpi, enviar_correo, remitente_de

logger = logging.getLogger("importacionesq8")

router = APIRouter(prefix="/admin", tags=["Administración"])

ROLES_CORREO_ADMIN = {"solicitante", "importador", "asesor", "soporte", "designer", "admin"}


@router.get("/altas", response_model=List[AltaImportadorAdminItem])
async def listar_altas_importadores(
    estado: Optional[str] = Query(None, pattern="^(por_completar|en_revision|devuelto|rechazada|reverificacion)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    if estado == "reverificacion":
        from datetime import datetime
        from services import cuenta_registrada
        from services.altas_importadores import construir_expediente

        empresas = db.query(Importador).filter(
            Importador.estado_expediente == "verificada",
            Importador.proxima_verificacion_en.is_not(None),
            Importador.proxima_verificacion_en <= datetime.utcnow(),
        ).order_by(Importador.proxima_verificacion_en.asc()).limit(300).all()
        resultado = []
        for empresa in empresas:
            expediente = construir_expediente(db, empresa)
            resultado.append({
                "importador_id": str(empresa.id),
                "nombre_empresa": empresa.nombre_empresa,
                "nit": empresa.nit,
                "email_representante": getattr(cuenta_duena(db, empresa.id), "email", None),
                "estado": "reverificacion",
                "enviado_a_revision_en": empresa.enviado_a_revision_en,
                "plazo_revision_hasta": expediente["plazo_revision_hasta"],
                "faltantes": expediente["faltantes"],
                "documentos": expediente["documentos"],
                "cuenta_registrada": cuenta_registrada.a_dict(cuenta_registrada.de_empresa(db, empresa.id), completa=True),
            })
        return resultado
    return listar_altas_admin(db, estado)


@router.put("/importadores/{importador_id}/cuenta-registrada/verificar")
async def verificar_cuenta_registrada(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """El equipo comparó la cuenta por verificar de la empresa con su certificación bancaria."""
    from services import cuenta_registrada

    cuenta = cuenta_registrada.por_verificar(db, importador_id)
    if cuenta is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La empresa no tiene cuentas por verificar.")
    cuenta_registrada.aprobar(db, cuenta.id, current_user["user_id"])
    db.commit()
    return cuenta_registrada.a_dict(cuenta, completa=True)


@router.get("/cuentas-bancarias", dependencies=[Depends(require_rol("admin"))])
async def listar_cuentas_bancarias(
    estado: str = Query("por_verificar", pattern="^(por_verificar|verificada|rechazada|reemplazada|detenida)$"),
    db: Session = Depends(get_db),
):
    from services import cuenta_registrada

    return cuenta_registrada.para_revisar(db, estado)


@router.get("/importadores/{importador_id}/historial-cuentas", dependencies=[Depends(require_rol("admin"))])
async def historial_cuentas_importador(importador_id: str, db: Session = Depends(get_db)):
    from services import historial_cuentas

    return historial_cuentas.listar(db, importador_id)


@router.post("/cuentas-bancarias/{cuenta_id}/aprobar")
async def aprobar_cuenta_bancaria(
    cuenta_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    from services import cuenta_registrada, historial_cuentas

    cuenta = cuenta_registrada.aprobar(db, cuenta_id, current_user["user_id"], historial_cuentas.origen(request))
    db.commit()
    return cuenta_registrada.a_dict(cuenta, completa=False)


@router.post("/cuentas-bancarias/{cuenta_id}/rechazar")
async def rechazar_cuenta_bancaria(
    cuenta_id: str,
    datos: RechazoCuenta,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    from services import cuenta_registrada, historial_cuentas

    cuenta = cuenta_registrada.rechazar(
        db, cuenta_id, current_user["user_id"], datos.motivo, historial_cuentas.origen(request))
    db.commit()
    return cuenta_registrada.a_dict(cuenta, completa=False)


@router.put("/altas/{importador_id}", response_model=dict)
async def resolver_alta_importador(
    importador_id: str,
    datos: AceptarAltaImportadorRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    return decidir_alta(
        db,
        importador_id=importador_id,
        admin_id=str(current_user["user_id"]),
        decision=datos.decision,
        motivo=datos.motivo,
    )


def _validar_tier_admin(tier: str) -> str:
    if tier not in ORDEN_TIERS_COTIZANTE:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Tier inválido")
    return tier


def _cotizante_response(usuario: Usuario, categorias: Optional[dict] = None, db: Optional[Session] = None) -> CotizanteAdminResponse:
    if categorias is None and db is not None and usuario.categoria_id:
        from services import categorias_cotizante

        categorias = categorias_cotizante.nombres(db)
    return CotizanteAdminResponse(
        id=str(usuario.id),
        email=usuario.email,
        nombre=usuario.nombre or usuario.razon_social,
        tier=usuario.tier,
        tier_manual=bool(usuario.tier_manual),
        categoria_id=usuario.categoria_id,
        categoria=(categorias or {}).get(usuario.categoria_id) if usuario.categoria_id else None,
        puntos_cotizacion=int(usuario.puntos_cotizacion or 0),
        fecha_creacion=usuario.fecha_creacion,
    )


@router.get("/cotizantes", response_model=List[CotizanteAdminResponse])
async def listar_cotizantes_admin(
    buscar: Optional[str] = Query(None, max_length=120),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    query = db.query(Usuario).filter(Usuario.rol == "solicitante")
    if buscar and buscar.strip():
        patron = f"%{buscar.strip()}%"
        query = query.filter(or_(Usuario.nombre.ilike(patron), Usuario.razon_social.ilike(patron), Usuario.email.ilike(patron)))
    from services import categorias_cotizante

    categorias = categorias_cotizante.nombres(db)
    return [_cotizante_response(usuario, categorias)
            for usuario in query.order_by(Usuario.fecha_creacion.desc()).limit(500).all()]


@router.put("/cotizantes/{usuario_id}/tier", response_model=CotizanteAdminResponse)
async def actualizar_tier_cotizante(
    usuario_id: str,
    datos: TierUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    tier = _validar_tier_admin(datos.tier)
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id, Usuario.rol == "solicitante").first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotizante no encontrado")
    usuario.tier = tier
    usuario.tier_manual = True
    db.commit()
    db.refresh(usuario)
    return _cotizante_response(usuario, db=db)


@router.delete("/cotizantes/{usuario_id}/tier", response_model=CotizanteAdminResponse)
async def liberar_tier_manual_cotizante(
    usuario_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Quita el tier fijado a mano: el cotizante vuelve a subir/bajar por umbrales."""
    from services.tier_service import recalcular_tier_cotizante

    usuario = db.query(Usuario).filter(Usuario.id == usuario_id, Usuario.rol == "solicitante").first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotizante no encontrado")
    usuario.tier_manual = False
    recalcular_tier_cotizante(db, usuario_id)
    db.commit()
    db.refresh(usuario)
    return _cotizante_response(usuario, db=db)


# ==================== Categorías de cotizante (lista privada) ====================

@router.get("/categorias-cotizante")
async def listar_categorias_cotizante(db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin"))):
    from services import categorias_cotizante

    return categorias_cotizante.listar(db)


@router.post("/categorias-cotizante", status_code=status.HTTP_201_CREATED)
async def crear_categoria_cotizante(datos: CategoriaCotizanteCreate, db: Session = Depends(get_db),
                                    current_user: dict = Depends(require_rol("admin"))):
    from services import categorias_cotizante

    categoria = categorias_cotizante.crear(db, datos.model_dump(), current_user["user_id"])
    db.commit()
    return categorias_cotizante.a_dict(categoria)


@router.put("/categorias-cotizante/{categoria_id}")
async def actualizar_categoria_cotizante(categoria_id: str, datos: CategoriaCotizanteUpdate,
                                         db: Session = Depends(get_db),
                                         current_user: dict = Depends(require_rol("admin"))):
    """Cambia lo que trae la categoría. A quienes ya la tienen no se les cambia
    nada: aplica a los que se les asigne desde ahora."""
    from services import categorias_cotizante

    categorias_cotizante.actualizar(db, categoria_id, datos.model_dump(exclude_unset=True))
    db.commit()
    return next(c for c in categorias_cotizante.listar(db) if c["id"] == categoria_id)


@router.put("/cotizantes/{usuario_id}/categoria", response_model=CotizanteAdminResponse)
async def asignar_categoria_cotizante(usuario_id: str, datos: AsignarCategoriaRequest,
                                      db: Session = Depends(get_db),
                                      current_user: dict = Depends(require_rol("admin"))):
    """Le pone la categoría a un cotizante que ya existe y le da lo que trae
    (tier fijo y días de Tendencias, que se suman a los que tenga)."""
    from services import categorias_cotizante

    usuario = db.query(Usuario).filter(Usuario.id == usuario_id, Usuario.rol == "solicitante").first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotizante no encontrado")
    categoria = categorias_cotizante.obtener(db, datos.categoria_id, activa=True)
    categorias_cotizante.aplicar(db, usuario, categoria, current_user["user_id"])
    db.commit()
    db.refresh(usuario)
    return _cotizante_response(usuario, db=db)


@router.post("/cotizantes/recalcular-tiers", response_model=RecalculoTiersResponse)
async def recalcular_tiers_cotizantes(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Ejecuta ya el recálculo que la tarea periódica hace cada cierto tiempo."""
    from services.tier_service import recalcular_tiers_todos

    return recalcular_tiers_todos(db)


@router.get("/cotizantes/tier-umbrales", response_model=List[UmbralTierResponse])
async def listar_umbrales_tier(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    filas = db.query(UmbralTierCotizante).order_by(UmbralTierCotizante.tier).all()
    return [UmbralTierResponse.model_validate(fila) for fila in filas]


@router.put("/cotizantes/tier-umbrales", response_model=List[UmbralTierResponse])
async def actualizar_umbrales_tier(
    datos: UmbralesTierUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    tiers_recibidos = {item.tier for item in datos.umbrales}
    if tiers_recibidos != set(ORDEN_TIERS_COTIZANTE):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Debes enviar los cuatro tiers")
    for item in datos.umbrales:
        _validar_tier_admin(item.tier)
        umbral = db.query(UmbralTierCotizante).filter(UmbralTierCotizante.tier == item.tier).first()
        if not umbral:
            umbral = UmbralTierCotizante(tier=item.tier)
            db.add(umbral)
        umbral.minimo_cotizaciones = item.minimo_cotizaciones
        umbral.minimo_ordenes = item.minimo_ordenes
        umbral.minimo_valor_operaciones_usd = item.minimo_valor_operaciones_usd
        umbral.actualizado_por_admin_id = current_user["user_id"]
    db.commit()

    # Umbrales nuevos cambian a quién le corresponde cada nivel: aplicarlos ya
    # en vez de esperar a la siguiente pasada periódica.
    from services.tier_service import recalcular_tiers_todos

    recalcular_tiers_todos(db)
    filas = db.query(UmbralTierCotizante).order_by(UmbralTierCotizante.tier).all()
    return [UmbralTierResponse.model_validate(fila) for fila in filas]


@router.post("/cotizantes/{usuario_id}/puntos", response_model=CotizanteAdminResponse)
async def ajustar_puntos_cotizante(
    usuario_id: str,
    datos: PuntosCotizacionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id, Usuario.rol == "solicitante").first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotizante no encontrado")
    resultado = db.query(Usuario).filter(
        Usuario.id == usuario_id,
        Usuario.puntos_cotizacion + datos.delta >= 0,
    ).update({Usuario.puntos_cotizacion: Usuario.puntos_cotizacion + datos.delta}, synchronize_session=False)
    if resultado != 1:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El ajuste no puede dejar saldo negativo")
    db.refresh(usuario)
    db.add(MovimientoPuntoCotizacion(
        usuario_id=usuario_id,
        admin_id=current_user["user_id"],
        tipo=datos.tipo,
        delta=datos.delta,
        saldo_resultante=int(usuario.puntos_cotizacion),
        descripcion=datos.descripcion,
    ))
    db.commit()
    db.refresh(usuario)
    return _cotizante_response(usuario, db=db)


@router.get("/cotizantes/{usuario_id}/puntos/movimientos", response_model=List[MovimientoPuntoCotizacionResponse])
async def listar_movimientos_puntos_cotizante(
    usuario_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    existe = db.query(Usuario.id).filter(Usuario.id == usuario_id, Usuario.rol == "solicitante").first()
    if not existe:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotizante no encontrado")
    return db.query(MovimientoPuntoCotizacion).filter(
        MovimientoPuntoCotizacion.usuario_id == usuario_id,
    ).order_by(MovimientoPuntoCotizacion.fecha.desc()).limit(500).all()


# ==================== Onboarding de empresas importadoras ====================

@router.post("/importadores", response_model=AdminCrearImportadorResponse, status_code=status.HTTP_201_CREATED)
async def crear_importador_con_dueño(
    datos: AdminCrearImportadorRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """
    **Única vía oficial de alta de importadoras.** Crea la empresa y su cuenta
    dueña / representante legal (`rol="importador"`) en un solo paso. El
    auto-registro público de `importador` está cerrado; siempre hay un dueño que
    actúa como jefe de los asesores (operadores) de esa empresa.
    """
    usuario_existente = db.query(Usuario).filter(Usuario.email == datos.email_dueño).first()
    if usuario_existente:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El email ya está registrado")

    nit = (datos.nit or "").strip() or None
    if nit and db.query(Importador.id).filter(Importador.nit == nit).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ese NIT ya está registrado en otra empresa")

    nuevo_importador = Importador(
        id=str(uuid4()),
        nombre_empresa=datos.nombre_empresa,
        nit=nit,
        logo_url=datos.logo_url,
        especialidad_producto=datos.especialidad_producto,
        paises_origen=datos.paises_origen,
        calificacion_promedio=datos.calificacion_promedio,
        tiempo_respuesta_promedio=datos.tiempo_respuesta_promedio,
        capacidad_volumen=datos.capacidad_volumen,
        solo_cotizaciones_directas=datos.solo_cotizaciones_directas,
        shipping_mark_prefijo=datos.shipping_mark_prefijo,
        perfil_publico=datos.perfil_publico,
        tier_minimo_requerido=datos.tier_minimo_requerido,
        estado="activo"
    )
    db.add(nuevo_importador)
    db.flush()  # Necesitamos el id del importador antes de crear la cuenta dueña

    nuevo_dueño = Usuario(
        id=str(uuid4()),
        email=datos.email_dueño,
        password_hash=hash_password(datos.password_dueño),
        rol="importador",
        importador_id=nuevo_importador.id,
        nombre=datos.nombre_dueño,
        apellido=datos.apellido_dueño,
        # La empresa es persona jurídica; la cuenta es de su representante.
        tipo_persona="juridica" if (datos.nit or datos.razon_social) else None,
        nit=datos.nit,
        razon_social=datos.razon_social or datos.nombre_empresa,
        tipo_documento=datos.tipo_documento_dueño,
        numero_documento=datos.numero_documento_dueño,
        indicativo_pais_telefono=datos.indicativo_dueño,
        telefono=datos.telefono_dueño,
        activo=True,
        email_verificado=True,
        perfil_completo=bool(datos.nombre_dueño)
    )
    db.add(nuevo_dueño)

    # Transacción atómica: si algo falla, ni la empresa ni la cuenta dueña quedan a medias.
    db.commit()
    db.refresh(nuevo_importador)
    db.refresh(nuevo_dueño)

    return AdminCrearImportadorResponse(
        importador=adjuntar_certificaciones(db, [nuevo_importador])[0],
        usuario_dueño_id=str(nuevo_dueño.id),
        email_dueño=nuevo_dueño.email
    )


# ==================== Cotizantes ====================

@router.post("/solicitantes", response_model=UsuarioAdminResponse, status_code=status.HTTP_201_CREATED)
async def crear_solicitante(
    datos: CrearSolicitanteAdminRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Crea un cotizante (persona natural o jurídica) con los mismos datos del
    registro público. Queda verificado (no hay OTP) y funciona aunque el
    registro público esté cerrado en Módulos. Puede arrancar con tokens y con
    un tier elegido a mano (queda fijo hasta liberarlo en Cotizantes)."""
    from services.auth_service import crear_cuenta_solicitante

    if db.query(Usuario).filter(Usuario.email == datos.email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El email ya está registrado")
    for campo in ("nombre", "apellido", "tipo_documento", "numero_documento", "nit", "razon_social", "telefono"):
        valor = getattr(datos, campo)
        if isinstance(valor, str):
            setattr(datos, campo, valor.strip() or None)
    categoria = None
    if datos.categoria_id:
        from services import categorias_cotizante

        categoria = categorias_cotizante.obtener(db, datos.categoria_id, activa=True)
    usuario = crear_cuenta_solicitante(db, datos, email_verificado=True, acepto_politica=False)
    if categoria is not None:
        categorias_cotizante.aplicar(db, usuario, categoria, current_user["user_id"], tier=datos.tier)
        db.commit()
        db.refresh(usuario)
    elif datos.tier:
        usuario.tier = _validar_tier_admin(datos.tier)
        usuario.tier_manual = True
        db.commit()
        db.refresh(usuario)
    if datos.tokens_iniciales:
        usuario.puntos_cotizacion = datos.tokens_iniciales
        db.add(MovimientoPuntoCotizacion(
            usuario_id=usuario.id, admin_id=current_user["user_id"], tipo="recarga",
            delta=datos.tokens_iniciales, saldo_resultante=datos.tokens_iniciales,
            descripcion="Tokens iniciales al crear la cuenta",
        ))
        db.commit()
        db.refresh(usuario)
    return UsuarioAdminResponse(
        id=str(usuario.id), email=usuario.email, rol=usuario.rol, importador_id=usuario.importador_id,
        nombre=usuario.nombre, activo=usuario.activo, perfil_completo=usuario.perfil_completo,
        fecha_creacion=usuario.fecha_creacion,
    )


# ==================== Equipo de atención al cliente ====================

@router.post("/equipo-soporte", response_model=UsuarioAdminResponse, status_code=status.HTTP_201_CREATED)
async def crear_agente_soporte(
    datos: CrearAgenteSoporteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Da de alta una cuenta del equipo de atención al cliente.

    Estas cuentas atienden los tickets y resuelven incidentes de órdenes, pero
    **no administran la plataforma**: no dan de alta empresas ni usuarios, no
    tocan certificaciones ni copias de seguridad. Por eso son un rol propio y no
    administradores con una nota al margen.

    Solo un administrador puede crearlas: si un agente pudiera crear agentes, el
    control de quién tiene acceso interno dejaría de estar en un único sitio.
    """
    if db.query(Usuario).filter(Usuario.email == datos.email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El email ya está registrado")

    agente = Usuario(
        id=str(uuid4()),
        email=datos.email,
        password_hash=hash_password(datos.password),
        rol="soporte",
        nombre=datos.nombre,
        telefono=datos.telefono,
        nivel_soporte=datos.nivel,
        activo=True,
        email_verificado=True,
        perfil_completo=True,
    )
    db.add(agente)
    db.commit()
    db.refresh(agente)

    return UsuarioAdminResponse(
        id=str(agente.id),
        email=agente.email,
        rol=agente.rol,
        importador_id=agente.importador_id,
        nombre=agente.nombre,
        activo=agente.activo,
        perfil_completo=agente.perfil_completo,
        fecha_creacion=agente.fecha_creacion,
    )


@router.get("/equipo-soporte", response_model=List[AgenteSoporteItem])
async def listar_equipo_soporte(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_equipo),
):
    """La mesa de soporte con su nivel y su desempeño.

    El promedio sale de las calificaciones que dejan los usuarios al cerrarse
    sus tickets, que es la única medida de calidad que no se puede autoasignar.
    """
    from models.chat import ConversacionChat, TipoConversacion

    agentes = (
        db.query(Usuario)
        .filter(Usuario.rol == "soporte")
        .order_by(Usuario.nivel_soporte.desc(), Usuario.nombre)
        .all()
    )

    filas = []
    for agente in agentes:
        base = db.query(ConversacionChat).filter(
            ConversacionChat.tipo == TipoConversacion.soporte.value,
            ConversacionChat.agente_asignado_id == agente.id,
        )
        asignados = base.count()
        cerrados = base.filter(ConversacionChat.cerrada.is_(True)).count()

        notas = [
            fila[0]
            for fila in base.filter(ConversacionChat.calificacion.isnot(None))
            .with_entities(ConversacionChat.calificacion)
            .all()
        ]

        filas.append(AgenteSoporteItem(
            id=str(agente.id),
            email=agente.email,
            nombre=agente.nombre,
            activo=bool(agente.activo),
            nivel=agente.nivel_soporte,
            tickets_asignados=asignados,
            tickets_cerrados=cerrados,
            calificaciones_recibidas=len(notas),
            calificacion_promedio=round(sum(notas) / len(notas), 2) if notas else None,
        ))

    return filas


@router.put("/equipo-soporte/{usuario_id}/nivel", response_model=AgenteSoporteItem)
async def cambiar_nivel_agente(
    usuario_id: str,
    datos: NivelAgenteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Sube o baja a un agente de nivel según vaya cogiendo experiencia."""
    agente = db.query(Usuario).filter(
        Usuario.id == usuario_id, Usuario.rol == "soporte"
    ).first()
    if not agente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agente no encontrado")

    agente.nivel_soporte = datos.nivel
    db.commit()
    db.refresh(agente)

    return AgenteSoporteItem(
        id=str(agente.id),
        email=agente.email,
        nombre=agente.nombre,
        activo=bool(agente.activo),
        nivel=agente.nivel_soporte,
    )


# ==================== Módulos ====================

class CambioModulos(BaseModel):
    academico: Optional[bool] = None
    registro: Optional[bool] = None
    solo_con_plan: Optional[bool] = None
    cotizaciones_abiertas: Optional[bool] = None
    publicar_sin_revision: Optional[bool] = None
    cobro_cotizaciones: Optional[bool] = None
    pago_manual_cursos: Optional[bool] = None
    gratuidad_cotizaciones: Optional[bool] = None
    gratuidad_cursos: Optional[bool] = None
    gratuidad_planes: Optional[bool] = None
    gratuidad_tendencias: Optional[bool] = None
    gratuidad_comisiones: Optional[bool] = None
    liquidaciones: Optional[bool] = None
    maquilas: Optional[bool] = None
    pagos_importaciones: Optional[bool] = None
    pagos_maquilas: Optional[bool] = None
    pagos_liquidaciones: Optional[bool] = None
    vista_maquilas: Optional[bool] = None
    vista_marketplace: Optional[bool] = None
    venta_planes: Optional[bool] = None
    sellos_tier: Optional[bool] = None


@router.get("/modulos")
async def ver_modulos(db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin"))):
    """Los módulos que se pueden encender o apagar sin redesplegar."""
    from services import modulos

    return modulos.todos(db)


@router.get("/parametros-importacion")
async def ver_parametros_importacion(db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin"))):
    """Plazos, cupos y opciones del flujo de Importación, con su descripción y los últimos cambios."""
    from services import parametros_importacion as parametros

    return {"valores": parametros.todos(db), **parametros.descripcion(), "cambios": parametros.historial(db)}


@router.put("/parametros-importacion")
async def cambiar_parametros_importacion(
    datos: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Solo los campos enviados; se validan todos antes de guardar. Aplica a lo que ocurra después."""
    from services import parametros_importacion as parametros

    try:
        parametros.guardar(db, datos, current_user["user_id"])
    except parametros.ParametroInvalido as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    db.commit()
    return {"valores": parametros.todos(db), **parametros.descripcion(), "cambios": parametros.historial(db)}


@router.put("/modulos")
async def cambiar_modulos(
    datos: CambioModulos,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    from services import modulos

    for nombre, valor in datos.model_dump(exclude_none=True).items():
        modulos.fijar(db, nombre, valor, current_user["user_id"])
    db.commit()
    return modulos.todos(db)


# ==================== Equipo de diseño ====================

@router.post("/disenadores", response_model=DisenadorItem, status_code=status.HTTP_201_CREATED)
async def crear_disenador(
    datos: CrearDisenadorRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Da de alta un designer: pone portada e imágenes con la identidad de
    Zarpi a los productos de Tendencias ya aprobados y los publica. Entra al
    canal del equipo, pero no ve soporte ni administra la plataforma."""
    if db.query(Usuario).filter(Usuario.email == datos.email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El email ya está registrado")
    disenador = Usuario(
        id=str(uuid4()), email=datos.email, password_hash=hash_password(datos.password), rol="designer",
        nombre=datos.nombre, telefono=datos.telefono, activo=True, email_verificado=True, perfil_completo=True,
    )
    db.add(disenador)
    db.commit()
    db.refresh(disenador)
    return DisenadorItem(id=str(disenador.id), email=disenador.email, nombre=disenador.nombre,
                         activo=bool(disenador.activo), publicados=0, fecha_creacion=disenador.fecha_creacion)


@router.get("/disenadores", response_model=List[DisenadorItem])
async def listar_disenadores(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """El equipo de diseño con cuántos productos publicó cada uno."""
    from models.tendencias_virales import TendenciaItem

    conteo = dict(
        db.query(TendenciaItem.disenado_por, func.count(TendenciaItem.id))
        .filter(TendenciaItem.disenado_por.isnot(None))
        .group_by(TendenciaItem.disenado_por).all()
    )
    filas = db.query(Usuario).filter(Usuario.rol == "designer").order_by(Usuario.activo.desc(), Usuario.nombre).all()
    return [
        DisenadorItem(id=str(u.id), email=u.email, nombre=u.nombre, activo=bool(u.activo),
                      publicados=int(conteo.get(u.id, 0)), fecha_creacion=u.fecha_creacion)
        for u in filas
    ]


@router.get("/importadores/{importador_id}/expediente", response_model=ExpedienteVerificacion)
async def expediente_verificacion(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Qué cumple y qué le falta a una empresa para llevar el sello.

    El botón de verificar existía, pero quien lo pulsaba no tenía delante nada
    sobre lo que decidir. Esto reúne lo comprobable desde la propia plataforma
    —cuenta dueña, especialidad, prefijo de embarque, incidentes abiertos,
    material aprobado, actividad real— para que la decisión sea informada.

    No sustituye a la comprobación externa (registro mercantil, referencias):
    esas siguen siendo del criterio de quien administra.
    """
    from services.verificacion_empresa import expediente_de

    expediente = expediente_de(db, importador_id)
    if expediente is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")
    return ExpedienteVerificacion(**expediente)


@router.post("/importadores/{importador_id}/verificar", response_model=ImportadorResponse)
async def verificar_importador(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Marca una empresa importadora como verificada (badge de "socio verificado",
    visible en el catálogo del dashboard del solicitante) y la activa.

    Se rechaza si le faltan requisitos obligatorios: el sello lo ve el cliente al
    elegir con quién contratar, y ponerlo sobre una ficha a medias es
    precisamente lo que lo vacía de significado. Consulta antes
    `GET /admin/importadores/{id}/expediente` para ver qué falta.
    """
    from services.verificacion_empresa import construir_expediente

    try:
        importador_id_str = str(PyUUID(importador_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de importador inválido")

    importador = db.query(Importador).filter(Importador.id == importador_id_str).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")

    expediente = construir_expediente(db, importador)
    if not expediente["listo_para_verificar"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Faltan requisitos obligatorios para verificar esta empresa: "
                + "; ".join(expediente["pendientes"])
            ),
        )

    importador.estado = "activo"
    importador.verificado = True
    # Un solo estado (revisión 9 dic, 27): verificar desde aquí también deja el expediente verificado.
    if importador.estado_expediente != "verificada" or importador.fecha_verificacion is None:
        from datetime import timedelta
        from services.altas_importadores import DIAS_REVERIFICACION, _ahora_utc

        importador.estado_expediente = "verificada"
        importador.fecha_verificacion = _ahora_utc()
        importador.proxima_verificacion_en = importador.fecha_verificacion + timedelta(days=DIAS_REVERIFICACION)

    # Correo directo a la empresa: sale de admin@.
    from services.notificacion_service import notificar

    dueño = cuenta_duena(db, importador.id)
    if dueño:
        notificar(
            db,
            usuario_id=str(dueño.id),
            tipo="empresa",
            titulo="Tu empresa quedó verificada",
            mensaje=f"{importador.nombre_empresa} ya tiene el sello de socio verificado en Zarpi.",
            data={"importador_id": str(importador.id)},
            enlace_relativo="/empresa/perfil",
            whatsapp=False,
        )
    db.commit()
    db.refresh(importador)

    return adjuntar_certificaciones(db, [importador])[0]


@router.post("/importadores/{importador_id}/retirar-verificacion", response_model=ImportadorResponse)
async def retirar_verificacion_importador(
    importador_id: str,
    datos: RetirarVerificacionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Retira el sello de socio verificado.

    Verificar era irreversible desde el panel, lo que dejaba sin salida el caso
    de una empresa que deja de cumplir. Retirar el sello **no la desactiva**:
    sigue operando, simplemente deja de estar avalada por la plataforma.
    """
    try:
        importador_id_str = str(PyUUID(importador_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de importador inválido")

    importador = db.query(Importador).filter(Importador.id == importador_id_str).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")

    if not importador.verificado:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Esta empresa no está verificada",
        )

    importador.verificado = False
    logger.info(
        "Verificación retirada a %s por %s. Motivo: %s",
        importador.nombre_empresa,
        current_user["user_id"],
        datos.motivo.strip(),
    )

    # Al dueño se le dice, y se le dice por qué: enterarse por el catálogo sería
    # peor que no enterarse.
    from services.notificacion_service import notificar

    dueño = cuenta_duena(db, importador.id)
    if dueño:
        notificar(
            db,
            usuario_id=str(dueño.id),
            tipo="empresa",
            titulo="Se retiró el sello de socio verificado",
            mensaje=datos.motivo.strip()[:160],
            data={"importador_id": str(importador.id)},
            enlace_relativo="/empresa/perfil",
        )

    db.commit()
    db.refresh(importador)

    return adjuntar_certificaciones(db, [importador])[0]


@router.put("/importadores/{importador_id}/estado", response_model=ImportadorResponse)
async def actualizar_estado_importador(
    importador_id: str,
    estado: str = Query(..., description="'activo' o 'inactivo'"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Activa o desactiva una empresa importadora (ej. tras detectar un problema)."""
    if estado not in ("activo", "inactivo"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Estado inválido")

    try:
        importador_id_str = str(PyUUID(importador_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de importador inválido")

    importador = db.query(Importador).filter(Importador.id == importador_id_str).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Importador no encontrado")

    importador.estado = estado
    db.commit()
    db.refresh(importador)

    return adjuntar_certificaciones(db, [importador])[0]


# ==================== Monitoreo de usuarios ====================

@router.get("/usuarios/buscar")
async def buscar_usuarios(
    q: str = Query(..., min_length=1, max_length=120, description="Parte del correo, nombre o apellido"),
    rol: Optional[str] = Query(None, description="Restringir a un rol"),
    solo_activos: bool = Query(True),
    limite: int = Query(8, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Autocompletado de usuarios para los campos del panel que piden el correo
    de una cuenta existente (regalar acceso, asignar curador, campañas).
    Cada palabra escrita debe aparecer en el correo, el nombre o el apellido."""
    from utils.busqueda_usuarios import LONGITUD_MINIMA, filtro_sql, prioridad

    if len(q.strip()) < LONGITUD_MINIMA:
        return []
    consulta = db.query(Usuario).filter(*filtro_sql(q))
    if rol:
        consulta = consulta.filter(Usuario.rol == rol)
    if solo_activos:
        consulta = consulta.filter(Usuario.activo.is_(True))
    # Se traen más de los que se muestran para ordenar primero a quien empieza
    # por lo escrito; el orden alfabético de SQL no basta.
    usuarios = consulta.order_by(Usuario.email).limit(limite * 5).all()
    nombre = lambda u: " ".join(x for x in (u.nombre, u.apellido) if x)
    usuarios.sort(key=lambda u: prioridad(q, u.email, nombre(u)))
    usuarios = usuarios[:limite]
    empresas = dict(
        db.query(Importador.id, Importador.nombre_empresa)
        .filter(Importador.id.in_({u.importador_id for u in usuarios if u.importador_id})).all()
    ) if any(u.importador_id for u in usuarios) else {}
    return [
        {
            "id": u.id,
            "email": u.email,
            "nombre": nombre(u) or None,
            "rol": u.rol,
            "activo": u.activo,
            "empresa": empresas.get(u.importador_id),
            "tier": u.tier,
            "es_curador": bool(u.es_curador),
        }
        for u in usuarios
    ]


@router.get("/usuarios", response_model=List[UsuarioAdminResponse])
async def listar_usuarios(
    rol: Optional[str] = Query(None, description="Filtrar por rol"),
    activo: Optional[bool] = Query(None, description="Filtrar por estado activo/inactivo"),
    en_lista_espera: Optional[bool] = Query(None, description="Cuentas en la lista de espera de apertura"),
    prueba: Optional[bool] = Query(None, description="Solo cuentas de prueba (true) o solo reales (false)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Monitoreo de cuentas de la plataforma, filtrable por rol, estado y lista de espera."""
    query = db.query(Usuario)
    if rol:
        query = query.filter(Usuario.rol == rol)
    if activo is not None:
        query = query.filter(Usuario.activo == activo)
    if en_lista_espera is not None:
        query = query.filter(Usuario.en_lista_espera.is_(en_lista_espera))
    if prueba is not None:
        reales = cuentas_prueba.usuarios_reales()
        query = query.filter(~reales if prueba else reales)

    return query.order_by(Usuario.fecha_creacion.desc()).limit(200).all()


def _usuario_o_404(db: Session, usuario_id: str) -> Usuario:
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")
    return usuario


def _empresa_o_404(db: Session, importador_id: str) -> Importador:
    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    if empresa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa no encontrada")
    return empresa


def _mongo_o_nada():
    """La base de Liquidaciones, si responde. El aviso de la marca funciona igual sin ella."""
    from liquidaciones.db import get_mongo

    try:
        return get_mongo()
    except Exception:
        return None


@router.get("/usuarios/{usuario_id}/prueba", response_model=AlcanceCuentaPrueba)
def alcance_prueba_usuario(usuario_id: str, db: Session = Depends(get_db),
                           current_user: dict = Depends(require_rol("admin"))):
    """Cuánto deja de contar si se marca la cuenta: lo dice la ventana de confirmación."""
    return cuentas_prueba.alcance(db, usuario=_usuario_o_404(db, usuario_id), mongo=_mongo_o_nada())


@router.put("/usuarios/{usuario_id}/prueba", response_model=UsuarioAdminResponse)
def marcar_prueba_usuario(usuario_id: str, datos: CuentaPruebaUpdate, db: Session = Depends(get_db),
                          current_user: dict = Depends(require_rol("admin"))):
    """Marca o quita «Cuenta de prueba». No borra ni desactiva nada."""
    usuario = _usuario_o_404(db, usuario_id)
    try:
        cuentas_prueba.marcar_usuario(db, usuario, datos.es_prueba, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    db.commit()
    db.refresh(usuario)
    return usuario


@router.get("/importadores/{importador_id}/prueba", response_model=AlcanceCuentaPrueba)
def alcance_prueba_empresa(importador_id: str, db: Session = Depends(get_db),
                           current_user: dict = Depends(require_rol("admin"))):
    return cuentas_prueba.alcance(db, empresa=_empresa_o_404(db, importador_id), mongo=_mongo_o_nada())


@router.put("/importadores/{importador_id}/prueba", response_model=ImportadorResponse)
def marcar_prueba_empresa(importador_id: str, datos: CuentaPruebaUpdate, db: Session = Depends(get_db),
                          current_user: dict = Depends(require_rol("admin"))):
    empresa = _empresa_o_404(db, importador_id)
    cuentas_prueba.marcar_empresa(db, empresa, datos.es_prueba, current_user)
    db.commit()
    db.refresh(empresa)
    return adjuntar_certificaciones(db, [empresa])[0]


@router.put("/usuarios/{usuario_id}/lista-espera", response_model=UsuarioAdminResponse)
async def actualizar_lista_espera_usuario(
    usuario_id: str,
    datos: UsuarioListaEsperaUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Deja entrar a una cuenta de la lista de espera antes de abrir el registro."""
    from services import lista_espera

    try:
        usuario_id_str = str(PyUUID(usuario_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de usuario inválido")

    usuario = db.query(Usuario).filter(Usuario.id == usuario_id_str).first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if datos.en_lista_espera:
        usuario.en_lista_espera = True
    else:
        lista_espera.dejar_entrar(db, usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


@router.put("/usuarios/{usuario_id}/estado", response_model=UsuarioAdminResponse)
async def actualizar_estado_usuario(
    usuario_id: str,
    datos: UsuarioEstadoUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Activa o desactiva cualquier cuenta de la plataforma (control crítico de seguridad)."""
    try:
        usuario_id_str = str(PyUUID(usuario_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de usuario inválido")

    usuario = db.query(Usuario).filter(Usuario.id == usuario_id_str).first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if usuario.activo and not datos.activo:
        # Corta también las sesiones, el chat y los avisos que tenga abiertos.
        invalidar_sesiones_usuario(db, usuario)
        usuario.desactivado_en = datetime.utcnow()
        usuario.desactivado_por = str(current_user["user_id"])
    elif datos.activo:
        usuario.desactivado_en = None
        usuario.desactivado_por = None
    usuario.activo = datos.activo
    db.commit()
    db.refresh(usuario)

    return usuario


@router.get("/correos/remitentes", response_model=List[RemitenteCorreo])
async def listar_remitentes_correo(current_user: dict = Depends(require_rol("admin"))):
    """Los buzones desde los que se puede enviar y para qué se usa cada uno."""
    return [
        RemitenteCorreo(buzon=buzon, direccion=remitente_de(buzon)[0], uso=uso)
        for buzon, uso in BUZONES.items()
    ]


@router.post("/correos/masivo", response_model=EnvioCorreoMasivoResponse)
async def enviar_correo_masivo_admin(
    datos: EnvioCorreoMasivoRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Envía un correo a segmentos o destinatarios concretos de la plataforma.

    Los destinatarios de usuarios siempre salen de la base de datos para evitar
    que una cuenta desactivada o un correo inventado entre por un filtro de rol.
    Los correos escritos manualmente se permiten para contactos específicos.
    """
    roles = {str(rol).strip().lower() for rol in datos.roles if str(rol).strip()}
    roles_invalidos = roles - ROLES_CORREO_ADMIN
    if roles_invalidos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Segmento(s) no válido(s): {', '.join(sorted(roles_invalidos))}",
        )

    usuarios_ids = {str(usuario_id).strip() for usuario_id in datos.usuarios_ids if str(usuario_id).strip()}
    correos = {str(correo).strip().lower() for correo in datos.correos if str(correo).strip()}
    if not roles and not usuarios_ids and not correos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Selecciona al menos un segmento, usuario o correo específico.",
        )

    destinatarios = set(correos)
    if roles or usuarios_ids:
        query = db.query(Usuario.email).filter(Usuario.activo.is_(True))
        filtros = []
        if roles:
            # Las cuentas de prueba no reciben campañas por segmento; elegidas a mano, sí.
            filtros.append(and_(Usuario.rol.in_(roles), cuentas_prueba.usuarios_reales()))
        if usuarios_ids:
            filtros.append(Usuario.id.in_(usuarios_ids))
        query = query.filter(or_(*filtros))
        destinatarios.update(
            str(fila[0]).strip().lower()
            for fila in query.all()
            if fila[0]
        )

    if not destinatarios:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontraron destinatarios activos para la selección.",
        )
    if len(destinatarios) > 500:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Una campaña no puede superar 500 destinatarios.",
        )

    asunto = datos.asunto.strip()
    cuerpo = datos.cuerpo.strip()
    cuerpo_html = construir_html_zarpi(
        asunto,
        f'<div style="white-space:pre-wrap;font-family:Arial,sans-serif">{escape(cuerpo)}</div>',
    )
    fallos = []
    enviados = 0
    for destinatario in sorted(destinatarios):
        if enviar_correo(destinatario, asunto, cuerpo, cuerpo_html, buzon=datos.buzon):
            enviados += 1
        else:
            fallos.append(destinatario)

    logger.info(
        "Campaña de correo enviada por admin %s: %s destinatarios, %s enviados, %s fallidos",
        current_user["user_id"], len(destinatarios), enviados, len(fallos),
    )
    return EnvioCorreoMasivoResponse(
        destinatarios=len(destinatarios),
        enviados=enviados,
        fallidos=len(fallos),
        fallos=fallos[:50],
        buzon=datos.buzon,
        remitente=remitente_de(datos.buzon)[0],
    )


# ==================== Cotizaciones abiertas y disputas ====================

# Publicadas y todavía recibiendo propuestas.
ESTADOS_RECIBIENDO_PROPUESTAS = [EstadoCotizacion.abierta.value, EstadoCotizacion.propuestas_recibidas.value]

@router.get("/cotizaciones-abiertas", response_model=List[dict])
async def listar_cotizaciones_abiertas(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Las abiertas que están recibiendo propuestas: lo mismo que cuenta el Resumen
    («Recibiendo propuestas»), sin cuentas de prueba."""
    cotizaciones = db.query(Cotizacion).filter(
        Cotizacion.modalidad == "abierta",
        Cotizacion.estado.in_(ESTADOS_RECIBIENDO_PROPUESTAS),
        cuentas_prueba.cotizaciones_de(False),
    ).order_by(Cotizacion.fecha_creacion.desc()).limit(200).all()
    de_prueba = cuentas_prueba.marcas(db, cotizaciones)

    return [
        {
            "id": str(c.id),
            "solicitante_id": c.solicitante_id,
            "nombre_producto": c.nombre_producto,
            "pais_importacion": c.pais_importacion,
            "linea_producto": c.linea_producto,
            "estado": c.estado.value if isinstance(c.estado, EstadoCotizacion) else c.estado,
            "fecha_creacion": c.fecha_creacion.isoformat() if hasattr(c.fecha_creacion, "isoformat") else str(c.fecha_creacion),
            "es_prueba": str(c.id) in de_prueba,
        }
        for c in cotizaciones
    ]


@router.get("/disputas", response_model=List[DisputaOrdenResponse])
async def listar_disputas(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_equipo)
):
    """Lista las órdenes con una disputa abierta reportada por el solicitante."""
    ordenes = db.query(Orden).filter(Orden.en_disputa == True).order_by(Orden.fecha_actualizacion.desc()).all()

    return [
        DisputaOrdenResponse(
            id=str(o.id),
            cotizacion_id=o.cotizacion_id,
            importador_id=o.importador_id,
            solicitante_id=o.solicitante_id,
            estado=o.estado.value if hasattr(o.estado, "value") else o.estado,
            motivo_disputa=o.motivo_disputa,
            fecha_actualizacion=o.fecha_actualizacion
        )
        for o in ordenes
    ]


@router.put("/disputas/{orden_id}/resolver", response_model=OrdenResponse)
async def resolver_disputa(
    orden_id: str,
    datos: ResolverDisputaRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_equipo)
):
    """Resuelve disputa por orden_id (compat). También actualiza el modelo Disputa si existe."""
    from models.disputa import Disputa, EstadoDisputa, MensajeDisputa, TipoMensajeDisputa
    from datetime import datetime

    try:
        orden_id_str = str(PyUUID(orden_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de operación inválido")

    orden = db.query(Orden).filter(Orden.id == orden_id_str).first()
    if not orden:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operación no encontrada")

    orden.en_disputa = False
    orden.motivo_disputa = f"[RESUELTO] {orden.motivo_disputa or ''} — Resolución: {datos.resolucion}"

    disputa = db.query(Disputa).filter(Disputa.orden_id == orden_id_str).first()
    if disputa:
        disputa.estado = EstadoDisputa.resuelta.value
        disputa.resolucion_admin = datos.resolucion
        disputa.resuelta_por_admin_id = current_user["user_id"]
        disputa.fecha_resolucion = datetime.utcnow()
        db.add(MensajeDisputa(
            id=str(uuid4()),
            disputa_id=disputa.id,
            autor_id=current_user["user_id"],
            contenido=f"Resolución admin: {datos.resolucion}",
            tipo=TipoMensajeDisputa.admin.value,
        ))

    db.commit()
    db.refresh(orden)
    from services import pagos_orden

    return OrdenResponse(
        id=str(orden.id),
        cotizacion_id=orden.cotizacion_id,
        importador_id=orden.importador_id,
        solicitante_id=orden.solicitante_id,
        asesor_asignado_id=orden.asesor_asignado_id,
        estado=orden.estado.value if hasattr(orden.estado, "value") else orden.estado,
        precio_acordado_usd=orden.precio_acordado_usd,
        tiempo_estimado_entrega=orden.tiempo_estimado_entrega,
        condiciones_adicionales=proyectar_condiciones_adicionales(
            orden.condiciones_adicionales, current_user.get("rol")
        ),
        shipping_mark=orden.shipping_mark,
        codigo=pagos_orden.codigo(orden),
        etapa=pagos_orden.etiqueta_etapa(orden),
        en_disputa=orden.en_disputa,
        motivo_disputa=orden.motivo_disputa,
        historial_estados=[],
        documentos_adjuntos=[]
    )


@router.put("/disputas-room/{disputa_id}/resolver", response_model=dict)
async def resolver_disputa_por_id(
    disputa_id: str,
    datos: ResolverDisputaRoomRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_equipo),
):
    from models.disputa import Disputa, EstadoDisputa, MensajeDisputa, TipoMensajeDisputa

    disputa = db.query(Disputa).filter(Disputa.id == disputa_id).first()
    if not disputa:
        raise HTTPException(status_code=404, detail="Disputa no encontrada")
    orden = db.query(Orden).filter(Orden.id == disputa.orden_id).first()
    if orden:
        orden.en_disputa = False
        orden.motivo_disputa = f"[RESUELTO] {orden.motivo_disputa or ''} — {datos.resolucion}"

    disputa.estado = datos.estado
    disputa.resolucion_admin = datos.resolucion
    disputa.resuelta_por_admin_id = current_user["user_id"]
    disputa.fecha_resolucion = datetime.utcnow()
    db.add(MensajeDisputa(
        id=str(uuid4()),
        disputa_id=disputa.id,
        autor_id=current_user["user_id"],
        contenido=f"Resolución admin: {datos.resolucion}",
        tipo=TipoMensajeDisputa.admin.value,
    ))
    db.commit()
    return {"success": True, "disputa_id": disputa.id, "estado": disputa.estado}


# ==================== Presentación de empresas (moderación) ====================

@router.get("/evidencias")
async def listar_evidencias_importadores(
    estado: Optional[str] = Query(None, pattern="^(pendiente|aprobada|rechazada)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Material que suben las empresas desde «Mi empresa» (video, fotos,
    certificados). Nada sale en la ficha pública sin pasar por aquí."""
    from services import presentacion_empresa

    return {
        "items": presentacion_empresa.listar(db, estado),
        "contadores": presentacion_empresa.contadores(db),
    }


@router.put("/evidencias/{evidencia_id}/revisar", response_model=dict)
async def revisar_evidencia_importador(
    evidencia_id: str,
    datos: RevisarEvidenciaRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Aprueba (se publica en la ficha) o rechaza con motivo. Se le avisa a la empresa."""
    from services import presentacion_empresa

    ev = presentacion_empresa.revisar(db, evidencia_id, datos.estado, datos.nota_revision, current_user["user_id"])
    db.commit()
    return {"success": True, "id": ev.id, "estado": ev.estado}


# ==================== Recreación de cotizaciones por error (créditos) ====================

@router.get("/recreaciones", response_model=List[SolicitudRecreacionResponse])
async def listar_recreaciones(
    estado: Optional[str] = Query(None, description="Filtrar por estado: 'pendiente', 'aprobada', 'rechazada'"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """Lista las solicitudes de recreación de cotización pendientes de mediación por el admin."""
    query = db.query(SolicitudRecreacion)
    if estado:
        query = query.filter(SolicitudRecreacion.estado == estado)
    return query.order_by(SolicitudRecreacion.fecha_creacion.desc()).all()


@router.put("/recreaciones/{solicitud_id}/resolver", response_model=SolicitudRecreacionResponse)
async def resolver_recreacion(
    solicitud_id: str,
    datos: ResolverRecreacionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """
    El admin decide qué parte fue realmente responsable del error en la
    negociación. Si aprueba y atribuye la responsabilidad a la empresa
    importadora, se reembolsa al solicitante el costo en créditos equivalente a
    una nueva cotización (queda exento de pagar por la recreación). La
    cotización original queda marcada como `cancelada` para trazabilidad; el
    solicitante debe crear una nueva cotización (posiblemente gratuita, gracias
    al reembolso) para continuar el proceso.
    """
    try:
        solicitud_id_str = str(PyUUID(solicitud_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de solicitud inválido")

    solicitud = db.query(SolicitudRecreacion).filter(SolicitudRecreacion.id == solicitud_id_str).first()
    if not solicitud:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitud de recreación no encontrada")

    if solicitud.estado != EstadoSolicitudRecreacion.pendiente.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Esta solicitud ya fue resuelta")

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == solicitud.cotizacion_origen_id).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización original no encontrada")

    if not datos.aprobado:
        solicitud.estado = EstadoSolicitudRecreacion.rechazada.value
        solicitud.parte_atribuida_final = datos.parte_atribuida_final
        solicitud.resuelto_por_admin_id = current_user["user_id"]
        solicitud.fecha_resolucion = datetime.utcnow()
        db.commit()
        db.refresh(solicitud)
        return solicitud

    solicitud.estado = EstadoSolicitudRecreacion.aprobada.value
    solicitud.parte_atribuida_final = datos.parte_atribuida_final
    solicitud.resuelto_por_admin_id = current_user["user_id"]
    solicitud.fecha_resolucion = datetime.utcnow()

    estado_previo = cotizacion.estado.value if hasattr(cotizacion.estado, "value") else cotizacion.estado
    cotizacion.estado = EstadoCotizacion.cancelada.value
    cotizacion.cancelada_por_error = datos.parte_atribuida_final
    cotizacion.motivo_cancelacion = solicitud.motivo

    # La orden de esa solicitud tampoco sigue: se cancela, y su comisión sin
    # pagar se anula para no cobrarle a la importadora una operación que no existe.
    orden = db.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
    if orden is not None and orden.estado != EstadoOrden.cancelada.value:
        from models.orden import HistorialEstadosOrden
        from services import comisiones as comisiones_svc
        from services.eventos import evento_pedido

        orden_previo = orden.estado.value if hasattr(orden.estado, "value") else orden.estado
        orden.estado = EstadoOrden.cancelada.value
        orden.fecha_actualizacion = datetime.utcnow()
        db.add(HistorialEstadosOrden(
            orden_id=orden.id, estado_anterior=orden_previo, estado_nuevo=EstadoOrden.cancelada.value,
            fecha_cambio=datetime.utcnow(), usuario_id=str(current_user["user_id"]),
        ))
        evento_pedido(db, orden, estado_anterior=orden_previo, estado_nuevo=EstadoOrden.cancelada.value,
                      usuario=current_user)
        comisiones_svc.anular_por_cancelacion(db, orden, str(current_user["user_id"]),
                                              motivo="recreacion_aprobada")

    from services.eventos import TiposEvento, evento_solicitud

    evento_solicitud(
        db, TiposEvento.SOLICITUD_CANCELADA, cotizacion, usuario=current_user,
        estado_anterior=estado_previo, estado_nuevo=EstadoCotizacion.cancelada.value,
        motivo_detalle=solicitud.motivo,
        datos={"parte_atribuida": datos.parte_atribuida_final},
    )

    # Si la responsable fue la empresa importadora, se exime al solicitante:
    # se le reembolsa el costo equivalente a la cotización cancelada.
    if datos.parte_atribuida_final == "importador" and cotizacion.costo_creditos:
        solicitante = db.query(Usuario).filter(Usuario.id == cotizacion.solicitante_id).first()
        if solicitante:
            from services.credito_wallet import obtener_wallet, acreditar
            wallet = obtener_wallet(db, solicitante)
            acreditar(
                db,
                wallet,
                cotizacion.costo_creditos,
                tipo=TipoMovimientoCredito.reembolso.value,
                cotizacion_id=cotizacion.id,
                descripcion=(
                    f"Reembolso por recreación de cotización {cotizacion.id} "
                    f"(error atribuido a la empresa importadora)"
                ),
            )

    db.commit()
    db.refresh(solicitud)

    return solicitud


# ==================== Métricas de éxito (sección del PDF) ====================

# ==================== Copia de seguridad ====================

@router.get("/backup")
async def descargar_backup(
    db: Session = Depends(get_db),
    incluir_archivos: bool = Query(True, description="Incluir uploads/ y generated_docs/ en el ZIP"),
    current_user: dict = Depends(require_rol("admin")),
):
    """Descarga un ZIP con toda la plataforma: base de datos + archivos subidos.

    Pensado para tomar una foto antes de actualizar y poder volver atrás sin
    depender de integración continua. Se restaura con
    `python scripts/restaurar_backup.py <archivo.zip>`.

    Ojo: el ZIP contiene datos personales y hashes de contraseña de toda la
    plataforma. Trátalo como un secreto.
    """
    import tempfile

    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    from services.backup_service import construir_backup, nombre_de_archivo

    # Se escribe a disco en vez de armarlo en memoria: con los uploads dentro,
    # el ZIP puede pesar cientos de MB.
    temporal = Path(tempfile.gettempdir()) / f"q8-backup-{uuid4().hex}.zip"

    try:
        manifiesto = construir_backup(db, temporal, incluir_archivos=incluir_archivos)
    except Exception:
        temporal.unlink(missing_ok=True)
        logger.exception("Fallo generando la copia de seguridad")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo generar la copia de seguridad",
        )

    logger.info(
        "Backup generado por admin %s: %s tablas, %s archivos",
        current_user["user_id"],
        len(manifiesto.get("tablas", {})),
        manifiesto.get("archivos_copiados", 0),
    )

    return FileResponse(
        path=str(temporal),
        media_type="application/zip",
        filename=nombre_de_archivo(),
        # El temporal se borra en cuanto termina de enviarse.
        background=BackgroundTask(lambda: temporal.unlink(missing_ok=True)),
    )


@router.get("/backup/resumen")
async def resumen_backup(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Qué contendría el backup, sin generarlo: filas por tabla y peso de los archivos."""
    from services.backup_service import BACKEND_DIR, DIRECTORIOS_DE_ARCHIVOS, _revision_alembic, _tablas_existentes

    presentes = set(_tablas_existentes())
    tablas = {}
    total_filas = 0
    for tabla in Base.metadata.sorted_tables:
        if tabla.name not in presentes:
            continue
        try:
            total = db.query(func.count()).select_from(tabla).scalar() or 0
        except Exception:
            total = 0
        tablas[tabla.name] = int(total)
        total_filas += int(total)

    archivos = 0
    bytes_archivos = 0
    for nombre_dir in DIRECTORIOS_DE_ARCHIVOS:
        carpeta = BACKEND_DIR / nombre_dir
        if not carpeta.is_dir():
            continue
        for archivo in carpeta.rglob("*"):
            if archivo.is_file():
                archivos += 1
                bytes_archivos += archivo.stat().st_size

    return {
        "revision_alembic": _revision_alembic(db),
        "tablas": tablas,
        "total_filas": total_filas,
        "archivos": archivos,
        "bytes_archivos": bytes_archivos,
    }


# ---- Restaurar una copia desde el panel ----
#
# Dos pasos: el admin sube el ZIP y recibe una vista previa (qué tablas cambian
# y cuánto, de qué fecha y versión es, avisos); luego confirma escribiendo
# RESTAURAR. Así un ZIP de cientos de MB se sube una sola vez y nadie reemplaza
# los datos de la plataforma sin ver antes qué va a pasar.

def _carpeta_subidas() -> Path:
    from services.backup_service import BACKUPS_DIR

    carpeta = BACKUPS_DIR / "subidas"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def _ruta_subida(subida_id: str) -> Path:
    # El id viaja en la URL: solo se acepta el formato que genera el servidor,
    # así no se puede apuntar a otro archivo del disco.
    if len(subida_id) != 32 or any(c not in "0123456789abcdef" for c in subida_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copia subida no encontrada")
    ruta = _carpeta_subidas() / f"{subida_id}.zip"
    if not ruta.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Copia subida no encontrada (caducó o ya se usó). Vuelve a subir el ZIP.",
        )
    return ruta


def _limpiar_subidas_viejas(horas: int = 24) -> None:
    import time as _time

    limite = _time.time() - horas * 3600
    for viejo in _carpeta_subidas().glob("*.zip*"):
        try:
            if viejo.stat().st_mtime < limite:
                viejo.unlink(missing_ok=True)
        except OSError:
            pass


@router.post("/backup/restaurar/validar", response_model=BackupSubidoResponse)
def validar_backup_subido(
    archivo: UploadFile = File(..., description="ZIP descargado con GET /admin/backup"),
    current_user: dict = Depends(require_rol("admin")),
):
    """Sube un ZIP de copia de seguridad y devuelve qué pasaría al restaurarlo.

    No modifica nada. El ZIP queda guardado 24 h en el servidor a la espera de
    `POST /admin/backup/restaurar/{subida_id}`.
    """
    from services.backup_service import verificar_backup
    from utils.security_middleware import MAX_BACKUP_UPLOAD_BYTES

    _limpiar_subidas_viejas()
    subida_id = uuid4().hex
    destino = _carpeta_subidas() / f"{subida_id}.zip"

    # Copia por bloques con tope: el middleware solo puede comprobar el tamaño
    # si el cliente manda Content-Length.
    escritos = 0
    try:
        with destino.open("wb") as salida:
            for bloque in iter(lambda: archivo.file.read(1024 * 1024), b""):
                escritos += len(bloque)
                if escritos > MAX_BACKUP_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"El ZIP supera el máximo de {MAX_BACKUP_UPLOAD_BYTES // (1024 * 1024)} MB.",
                    )
                salida.write(bloque)
        manifiesto = verificar_backup(destino)
    except HTTPException:
        destino.unlink(missing_ok=True)
        raise
    except ValueError as e:
        destino.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"El archivo no es una copia válida: {e}")
    except OSError as e:
        destino.unlink(missing_ok=True)
        if e.errno == 28:  # ENOSPC
            raise HTTPException(status_code=status.HTTP_507_INSUFFICIENT_STORAGE, detail="No hay espacio en el servidor para el ZIP.")
        raise

    return _vista_previa(destino, subida_id, archivo.filename or "backup.zip", escritos, manifiesto, current_user)


def _vista_previa(destino: Path, subida_id: str, nombre_original: str, tamano: int, manifiesto: dict, current_user: dict) -> dict:
    """Qué pasaría al restaurar `destino`: tablas comparadas con hoy y avisos."""
    import json as _json
    import zipfile

    from database import SessionLocal
    from services.backup_service import _revision_alembic, _tablas_existentes

    db = SessionLocal()
    try:
        presentes = set(_tablas_existentes())
        conocidas = {t.name: t for t in Base.metadata.sorted_tables}
        tablas = []
        total_actual = 0
        for nombre, en_backup in sorted((manifiesto.get("tablas") or {}).items()):
            actual = None
            if nombre in conocidas and nombre in presentes:
                actual = int(db.query(func.count()).select_from(conocidas[nombre]).scalar() or 0)
                total_actual += actual
            tablas.append({"tabla": nombre, "en_backup": int(en_backup), "actual": actual})
        revision_actual = _revision_alembic(db)
    finally:
        db.close()

    advertencias = []
    if manifiesto.get("revision_alembic") and manifiesto.get("revision_alembic") != revision_actual:
        advertencias.append(
            f"La copia es de otra versión del esquema ({manifiesto.get('revision_alembic')}; la actual es "
            f"{revision_actual}). Se adapta al esquema actual: las columnas que ya no existan se descartan "
            "y las nuevas toman su valor por defecto."
        )
    desconocidas = [t["tabla"] for t in tablas if t["actual"] is None and t["tabla"] not in conocidas]
    if desconocidas:
        advertencias.append(f"Tablas de la copia que esta versión ya no tiene (no se restauran): {', '.join(desconocidas)}.")
    if not manifiesto.get("incluye_archivos"):
        advertencias.append("La copia no incluye archivos subidos: solo se restaura la base de datos.")
    with zipfile.ZipFile(destino) as zf:
        try:
            ids_usuarios = {
                _json.loads(linea).get("id")
                for linea in zf.read("datos/usuarios.ndjson").decode("utf-8").splitlines()
                if linea.strip()
            }
        except KeyError:
            ids_usuarios = set()
    if current_user["user_id"] not in ids_usuarios:
        advertencias.append(
            "Tu cuenta no existe en la copia: al terminar tendrás que iniciar sesión con un admin que sí esté en ella."
        )

    return {
        "subida_id": subida_id,
        "nombre_original": nombre_original,
        "tamano_bytes": tamano,
        "generado_en": manifiesto.get("generado_en"),
        "revision_alembic": manifiesto.get("revision_alembic"),
        "revision_actual": revision_actual,
        "incluye_archivos": bool(manifiesto.get("incluye_archivos")),
        "archivos": int(manifiesto.get("archivos_copiados") or 0),
        "total_filas_backup": sum(t["en_backup"] for t in tablas),
        "total_filas_actual": total_actual,
        "tablas": tablas,
        "advertencias": advertencias,
    }


@router.post("/backup/restaurar/{subida_id}", response_model=RestaurarBackupResponse)
def aplicar_backup_subido(
    subida_id: str,
    datos: RestaurarBackupRequest,
    current_user: dict = Depends(require_rol("admin")),
):
    """Reemplaza los datos de la plataforma por los de un ZIP ya validado.

    1. Pone la plataforma en mantenimiento (la API responde 503 al resto).
    2. Guarda una copia del estado actual en `backups/antes-de-restaurar/`.
    3. Restaura base de datos (y archivos, si se pide) y verifica los conteos.
    4. Reconstruye en Redis el reparto de las cotizaciones abiertas vigentes.
    5. Sale de mantenimiento, también si algo falla.
    """
    import time as _time

    from database import SessionLocal
    from services import mantenimiento
    from services.backup_service import BACKUPS_DIR, construir_backup, nombre_de_archivo, restaurar_desde_zip, sha256_de
    from services.matching_service import reconstruir_matching_abiertas

    ruta = _ruta_subida(subida_id)
    if datos.confirmacion.strip() != "RESTAURAR":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Escribe RESTAURAR para confirmar.')

    if not mantenimiento.activar("restaurando una copia de seguridad"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ya hay una restauración en curso.")

    backup_previo = None
    db = SessionLocal()
    try:
        # Que los demás workers vean el mantenimiento antes de tocar la base.
        _time.sleep(mantenimiento.PAUSA_ANTES_DE_RESTAURAR)

        previo = BACKUPS_DIR / "antes-de-restaurar" / nombre_de_archivo()
        construir_backup(db, previo, incluir_archivos=datos.incluir_archivos)
        previo.with_name(previo.name + ".sha256").write_text(f"{sha256_de(previo)}  {previo.name}\n", encoding="utf-8")
        backup_previo = previo.name
        db.rollback()  # cierra la transacción de lectura del volcado

        resultado = restaurar_desde_zip(db, ruta, incluir_archivos=datos.incluir_archivos)
        try:
            reindexadas = reconstruir_matching_abiertas(db)
        except Exception:
            logger.exception("No se pudo reconstruir el matching de cotizaciones abiertas tras restaurar")
            reindexadas = 0

        sesion_vigente = db.query(Usuario.id).filter(
            Usuario.id == current_user["user_id"], Usuario.rol == "admin", Usuario.activo.is_(True),
        ).first() is not None
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"El archivo no es una copia válida: {e}")
    except RuntimeError as e:
        # La verificación de conteos corre DESPUÉS del commit: los datos ya se
        # cargaron, no se revirtieron. Se dice tal cual y cómo volver atrás.
        logger.exception("Restauración %s con discrepancias", subida_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                f"La copia se cargó pero la verificación encontró diferencias: {e}. "
                f"Revisa los datos o vuelve al estado anterior con la copia previa {backup_previo}."
            ),
        )
    except Exception as e:
        logger.exception("Falló la restauración de la copia %s", subida_id)
        detalle = "La restauración falló y la base de datos no se modificó."
        if backup_previo is None:
            detalle = "No se pudo guardar la copia del estado actual, así que no se restauró nada."
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"{detalle} Motivo: {e}")
    finally:
        db.close()
        mantenimiento.desactivar()

    ruta.unlink(missing_ok=True)
    logger.warning(
        "Copia de seguridad restaurada por admin %s: %s tablas, %s filas, %s archivos (previo: %s)",
        current_user["user_id"], resultado["tablas_restauradas"], resultado["filas_restauradas"],
        resultado["archivos_restaurados"], backup_previo,
    )
    return {
        "tablas_restauradas": resultado["tablas_restauradas"],
        "filas_restauradas": resultado["filas_restauradas"],
        "archivos_restaurados": resultado["archivos_restaurados"],
        "tablas_desconocidas": resultado["tablas_desconocidas"],
        "cotizaciones_abiertas_reindexadas": reindexadas,
        "backup_previo": backup_previo,
        "sesion_vigente": sesion_vigente,
    }


def _carpeta_previos() -> Path:
    from services.backup_service import BACKUPS_DIR

    return BACKUPS_DIR / "antes-de-restaurar"


def _ruta_previo(nombre: str) -> Path:
    import re

    if not re.fullmatch(r"importacionesq8-backup-\d{8}-\d{6}\.zip", nombre or ""):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copia previa no encontrada")
    ruta = _carpeta_previos() / nombre
    if not ruta.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copia previa no encontrada")
    return ruta


@router.get("/backup/previos")
def listar_backups_previos(current_user: dict = Depends(require_rol("admin"))):
    """Copias automáticas del estado anterior a cada restauración (la más reciente primero)."""
    carpeta = _carpeta_previos()
    if not carpeta.is_dir():
        return []
    return [
        {"nombre": zip_.name, "tamano_bytes": zip_.stat().st_size}
        for zip_ in sorted(carpeta.glob("importacionesq8-backup-*.zip"), reverse=True)
    ]


@router.get("/backup/previos/{nombre}")
def descargar_backup_previo(nombre: str, current_user: dict = Depends(require_rol("admin"))):
    from fastapi.responses import FileResponse

    return FileResponse(path=str(_ruta_previo(nombre)), media_type="application/zip", filename=nombre)


@router.post("/backup/previos/{nombre}/preparar", response_model=BackupSubidoResponse)
def preparar_backup_previo(nombre: str, current_user: dict = Depends(require_rol("admin"))):
    """Deja una copia previa lista para restaurar (deshacer), sin tener que subirla."""
    import shutil

    from services.backup_service import verificar_backup

    origen = _ruta_previo(nombre)
    subida_id = uuid4().hex
    destino = _carpeta_subidas() / f"{subida_id}.zip"
    shutil.copyfile(origen, destino)
    try:
        manifiesto = verificar_backup(destino)
    except ValueError as e:
        destino.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"La copia previa está dañada: {e}")
    return _vista_previa(destino, subida_id, nombre, destino.stat().st_size, manifiesto, current_user)


@router.delete("/backup/restaurar/{subida_id}", status_code=status.HTTP_204_NO_CONTENT)
def descartar_backup_subido(subida_id: str, current_user: dict = Depends(require_rol("admin"))):
    """Borra del servidor un ZIP subido que al final no se va a restaurar."""
    _ruta_subida(subida_id).unlink(missing_ok=True)
    return None


# ==================== Certificaciones de plataforma ====================
#
# Sellos que respalda la propia plataforma. Cada uno lleva un `peso_publicidad`
# que suma al puntaje con el que se ordena el catálogo del solicitante, así que
# solo un admin puede crearlos y otorgarlos.

@router.post("/certificaciones", response_model=CertificacionResponse, status_code=status.HTTP_201_CREATED)
async def crear_certificacion(
    datos: CertificacionCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Crea un sello desde cero: nombre, descripción, logo y peso publicitario."""
    nombre = datos.nombre.strip()
    if db.query(Certificacion.id).filter(func.lower(Certificacion.nombre) == nombre.lower()).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una certificación llamada '{nombre}'",
        )

    certificacion = Certificacion(
        id=str(uuid4()),
        nombre=nombre,
        descripcion=(datos.descripcion or "").strip(),
        logo_url=datos.logo_url,
        peso_publicidad=float(datos.peso_publicidad or 0.0),
        activa=datos.activa,
        creada_por_admin_id=current_user["user_id"],
    )
    db.add(certificacion)
    db.commit()
    db.refresh(certificacion)

    return _certificacion_response(db, certificacion)


@router.get("/certificaciones", response_model=List[CertificacionResponse])
async def listar_certificaciones_admin(
    db: Session = Depends(get_db),
    incluir_inactivas: bool = Query(True, description="Incluir sellos retirados del catálogo"),
    current_user: dict = Depends(require_rol("admin")),
):
    """Catálogo completo de sellos, con cuántas empresas tiene cada uno."""
    query = db.query(Certificacion)
    if not incluir_inactivas:
        query = query.filter(Certificacion.activa.is_(True))

    filas = query.order_by(Certificacion.peso_publicidad.desc(), Certificacion.nombre.asc()).all()
    conteos = _conteo_por_certificacion(db)

    return [_certificacion_response(db, fila, conteos) for fila in filas]


@router.put("/certificaciones/{certificacion_id}", response_model=CertificacionResponse)
async def actualizar_certificacion(
    certificacion_id: str,
    datos: CertificacionUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Edita el sello. Cambiar `peso_publicidad` reordena el catálogo al instante."""
    certificacion = db.query(Certificacion).filter(Certificacion.id == certificacion_id).first()
    if not certificacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificación no encontrada")

    cambios = datos.model_dump(exclude_unset=True)

    nuevo_nombre = cambios.get("nombre")
    if nuevo_nombre:
        nuevo_nombre = nuevo_nombre.strip()
        duplicada = db.query(Certificacion.id).filter(
            func.lower(Certificacion.nombre) == nuevo_nombre.lower(),
            Certificacion.id != certificacion_id,
        ).first()
        if duplicada:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe una certificación llamada '{nuevo_nombre}'",
            )
        cambios["nombre"] = nuevo_nombre

    for campo, valor in cambios.items():
        setattr(certificacion, campo, valor)

    db.commit()
    db.refresh(certificacion)

    return _certificacion_response(db, certificacion)


@router.delete("/certificaciones/{certificacion_id}", response_model=CertificacionResponse)
async def retirar_certificacion(
    certificacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Retira el sello del catálogo sin borrarlo.

    No se elimina de verdad: eso perdería el registro de a qué empresas se les
    había otorgado y por qué aparecían destacadas en su momento.
    """
    certificacion = db.query(Certificacion).filter(Certificacion.id == certificacion_id).first()
    if not certificacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificación no encontrada")

    certificacion.activa = False
    db.commit()
    db.refresh(certificacion)

    return _certificacion_response(db, certificacion)


@router.post(
    "/importadores/{importador_id}/certificaciones",
    response_model=CertificacionesDeEmpresaResponse,
    status_code=status.HTTP_201_CREATED,
)
async def otorgar_certificacion(
    importador_id: str,
    datos: OtorgarCertificacionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Respalda a una empresa con un sello de la plataforma."""
    importador = db.query(Importador).filter(Importador.id == importador_id).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa importadora no encontrada")

    certificacion = db.query(Certificacion).filter(
        Certificacion.id == datos.certificacion_id,
        Certificacion.activa.is_(True),
    ).first()
    if not certificacion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Certificación no encontrada o retirada del catálogo",
        )

    existente = db.query(CertificacionImportador).filter(
        CertificacionImportador.certificacion_id == certificacion.id,
        CertificacionImportador.importador_id == importador.id,
    ).first()

    if existente and existente.revocada_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La empresa ya tiene esta certificación vigente",
        )

    if existente:
        # Reactivar el otorgamiento anterior conserva la fila histórica.
        existente.revocada_at = None
        existente.fecha_otorgada = datetime.utcnow()
        existente.otorgada_por_admin_id = current_user["user_id"]
        existente.notas = datos.notas
    else:
        db.add(CertificacionImportador(
            id=str(uuid4()),
            certificacion_id=certificacion.id,
            importador_id=importador.id,
            otorgada_por_admin_id=current_user["user_id"],
            notas=datos.notas,
            fecha_otorgada=datetime.utcnow(),
        ))

    db.commit()
    return _certificaciones_de_empresa(db, importador_id)


@router.delete(
    "/importadores/{importador_id}/certificaciones/{certificacion_id}",
    response_model=CertificacionesDeEmpresaResponse,
)
async def revocar_certificacion(
    importador_id: str,
    certificacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Retira el respaldo a una empresa. La empresa baja en el catálogo al instante."""
    otorgada = db.query(CertificacionImportador).filter(
        CertificacionImportador.importador_id == importador_id,
        CertificacionImportador.certificacion_id == certificacion_id,
        CertificacionImportador.revocada_at.is_(None),
    ).first()
    if not otorgada:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La empresa no tiene esa certificación vigente",
        )

    otorgada.revocada_at = datetime.utcnow()
    db.commit()

    return _certificaciones_de_empresa(db, importador_id)


@router.get("/importadores/{importador_id}/certificaciones", response_model=CertificacionesDeEmpresaResponse)
async def listar_certificaciones_de_empresa(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    return _certificaciones_de_empresa(db, importador_id)


def _conteo_por_certificacion(db: Session) -> dict:
    """Cuántas empresas tienen vigente cada sello (una sola query)."""
    filas = (
        db.query(CertificacionImportador.certificacion_id, func.count(CertificacionImportador.id))
        .filter(CertificacionImportador.revocada_at.is_(None))
        .group_by(CertificacionImportador.certificacion_id)
        .all()
    )
    return {str(cert_id): int(total) for cert_id, total in filas}


def _certificacion_response(db: Session, certificacion: Certificacion, conteos: Optional[dict] = None) -> CertificacionResponse:
    if conteos is None:
        conteos = _conteo_por_certificacion(db)
    respuesta = CertificacionResponse.model_validate(certificacion)
    respuesta.empresas_certificadas = conteos.get(str(certificacion.id), 0)
    return respuesta


def _certificaciones_de_empresa(db: Session, importador_id: str) -> CertificacionesDeEmpresaResponse:
    certificaciones = certificaciones_por_importador(db, [importador_id]).get(str(importador_id), [])
    return CertificacionesDeEmpresaResponse(
        importador_id=str(importador_id),
        puntaje_publicidad=puntaje_de(certificaciones),
        certificaciones=certificaciones,
    )


# ==================== Supervisión de chats ====================

@router.get("/conversaciones", response_model=ConversacionesAdminResponse)
async def listar_conversaciones_admin(
    db: Session = Depends(get_db),
    buscar: Optional[str] = Query(None, max_length=120, description="Filtra por nombre o email de solicitante/empresa"),
    importador_id: Optional[str] = Query(None, description="Solo conversaciones de esta empresa"),
    modulo: Optional[str] = Query(None, description="Producto de la suite (importaciones, liquidaciones...)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_equipo),
):
    """Todas las conversaciones de la plataforma, para supervisión del equipo.

    Reemplaza el uso de `GET /chat/conversaciones`, que para un admin devolvía
    las 50 más recientes sin filtros ni paginación ni datos de los participantes.
    """
    from models.chat import ConversacionChat, MensajeChat

    solicitante = aliased(Usuario)
    contraparte = aliased(Usuario)

    query = (
        db.query(ConversacionChat, solicitante, contraparte, Importador)
        .outerjoin(solicitante, solicitante.id == ConversacionChat.solicitante_id)
        .outerjoin(contraparte, contraparte.id == ConversacionChat.importador_usuario_id)
        .outerjoin(Importador, Importador.id == contraparte.importador_id)
        .filter(ConversacionChat.tipo != "reserva")
    )

    if importador_id:
        query = query.filter(contraparte.importador_id == importador_id)

    if modulo:
        from services.modulos import MODULO_POR_DEFECTO
        es_ticket = ConversacionChat.tipo == "soporte"
        if modulo == MODULO_POR_DEFECTO:
            # Negociación e internas son de Importaciones, y también los tickets
            # anteriores a la suite (sin módulo).
            query = query.filter(or_(
                ~es_ticket,
                ConversacionChat.modulo.is_(None),
                ConversacionChat.modulo == MODULO_POR_DEFECTO,
            ))
        else:
            query = query.filter(es_ticket, ConversacionChat.modulo == modulo)

    if buscar:
        patron = f"%{buscar.strip()}%"
        query = query.filter(
            or_(
                solicitante.nombre.ilike(patron),
                solicitante.email.ilike(patron),
                contraparte.nombre.ilike(patron),
                contraparte.email.ilike(patron),
                Importador.nombre_empresa.ilike(patron),
            )
        )

    total = query.count()
    filas = (
        query.order_by(ConversacionChat.fecha_creacion.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    items = []
    for conversacion, usuario_solicitante, usuario_empresa, empresa in filas:
        total_mensajes = db.query(func.count(MensajeChat.id)).filter(
            MensajeChat.conversacion_id == conversacion.id
        ).scalar() or 0
        ultimo = (
            db.query(MensajeChat)
            .filter(MensajeChat.conversacion_id == conversacion.id)
            .order_by(MensajeChat.fecha_envio.desc())
            .first()
        )
        items.append(ConversacionAdminItem(
            id=str(conversacion.id),
            tipo=str(conversacion.tipo or "negociacion"),
            cotizacion_id=str(conversacion.cotizacion_id) if conversacion.cotizacion_id else None,
            orden_id=str(conversacion.orden_id) if conversacion.orden_id else None,
            fecha_creacion=conversacion.fecha_creacion,
            solicitante_id=str(conversacion.solicitante_id) if conversacion.solicitante_id else None,
            solicitante_nombre=usuario_solicitante.nombre if usuario_solicitante else None,
            solicitante_email=usuario_solicitante.email if usuario_solicitante else None,
            importador_usuario_id=str(conversacion.importador_usuario_id or ""),
            importador_usuario_nombre=usuario_empresa.nombre if usuario_empresa else None,
            importador_usuario_email=usuario_empresa.email if usuario_empresa else None,
            importador_id=str(empresa.id) if empresa else None,
            empresa_nombre=empresa.nombre_empresa if empresa else None,
            total_mensajes=int(total_mensajes),
            ultimo_mensaje_texto=(ultimo.contenido[:280] if ultimo else None),
            ultimo_mensaje_fecha=(ultimo.fecha_envio if ultimo else None),
            modulo=(conversacion.modulo or "importaciones") if conversacion.tipo == "soporte" else "importaciones",
            asunto=conversacion.asunto,
            referencia=conversacion.referencia,
        ))

    return ConversacionesAdminResponse(items=items, total=int(total), limit=limit, offset=offset)


@router.get("/conversaciones/{conversacion_id}/mensajes", response_model=List[MensajeAdminItem])
async def leer_conversacion_admin(
    conversacion_id: str,
    db: Session = Depends(get_db),
    limit: int = Query(200, ge=1, le=500),
    current_user: dict = Depends(require_equipo),
):
    """Historial completo de una conversación, para atender el caso desde soporte."""
    from models.chat import ConversacionChat, MensajeChat

    conversacion = db.query(ConversacionChat).filter(ConversacionChat.id == conversacion_id).first()
    if not conversacion or conversacion.tipo == "reserva":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversación no encontrada")

    filas = (
        db.query(MensajeChat, Usuario)
        .outerjoin(Usuario, Usuario.id == MensajeChat.remitente_id)
        .filter(MensajeChat.conversacion_id == conversacion_id)
        .order_by(MensajeChat.fecha_envio.asc())
        .limit(limit)
        .all()
    )

    return [
        MensajeAdminItem(
            id=str(mensaje.id),
            conversacion_id=str(mensaje.conversacion_id),
            remitente_id=str(mensaje.remitente_id),
            remitente_nombre=remitente.nombre if remitente else None,
            remitente_email=remitente.email if remitente else None,
            remitente_rol=remitente.rol if remitente else None,
            contenido=mensaje.contenido,
            tipo=str(mensaje.tipo),
            fecha_envio=mensaje.fecha_envio,
        )
        for mensaje, remitente in filas
    ]


@router.post(
    "/conversaciones/{conversacion_id}/mensajes",
    response_model=MensajeAdminItem,
    status_code=status.HTTP_201_CREATED,
)
async def responder_conversacion_admin(
    conversacion_id: str,
    datos: MensajeSoporteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_equipo),
):
    """Interviene en una conversación desde soporte.

    Es lo que se necesita para resolver una duda de un solicitante o mediar en un
    incidente con una empresa sin sacar a las partes del hilo donde ya está todo
    el contexto. El mensaje se marca como `sistema` para que se distinga de la
    negociación entre las partes, y **avisa a los dos** participantes: si solo se
    notificara a uno, la mitad implicada se enteraría por casualidad.
    """
    from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat
    from services.notificacion_service import notificar

    conversacion = db.query(ConversacionChat).filter(ConversacionChat.id == conversacion_id).first()
    if not conversacion or conversacion.tipo == "reserva":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversación no encontrada")

    texto = datos.contenido.strip()
    mensaje = MensajeChat(
        id=str(uuid4()),
        conversacion_id=conversacion.id,
        remitente_id=current_user["user_id"],
        contenido=f"[Soporte Zarpi] {texto}",
        tipo=TipoMensajeChat.sistema.value,
    )
    db.add(mensaje)

    destinatarios = {
        str(conversacion.solicitante_id or ""),
        str(conversacion.importador_usuario_id or ""),
    } - {"", str(current_user["user_id"])}

    for destinatario_id in destinatarios:
        notificar(
            db,
            usuario_id=destinatario_id,
            tipo="soporte",
            titulo="Mensaje del equipo de Zarpi",
            mensaje=texto[:160],
            data={"conversacion_id": str(conversacion.id)},
            enlace_relativo="/chats",
        )

    db.commit()
    db.refresh(mensaje)

    remitente = db.query(Usuario).filter(Usuario.id == current_user["user_id"]).first()
    return MensajeAdminItem(
        id=str(mensaje.id),
        conversacion_id=str(mensaje.conversacion_id),
        remitente_id=str(mensaje.remitente_id),
        remitente_nombre=remitente.nombre if remitente else None,
        remitente_email=remitente.email if remitente else None,
        remitente_rol=remitente.rol if remitente else None,
        contenido=mensaje.contenido,
        tipo=str(mensaje.tipo),
        fecha_envio=mensaje.fecha_envio,
    )


@router.get("/metricas", response_model=MetricasResponse)
async def obtener_metricas(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin"))
):
    """
    Métricas de éxito de la plataforma, según la sección "Métricas de éxito" del
    PDF de referencia: volumen de cotizaciones, tasa de respuesta de la red abierta,
    tiempo a primera propuesta, tasa de conversión a orden pagada, y salud de la red
    de importadores.
    """
    # Nada de las cuentas de prueba suma aquí (services/cuentas_prueba.py).
    cotizaciones = db.query(Cotizacion).filter(cuentas_prueba.cotizaciones_de(False))
    ordenes = db.query(Orden).filter(cuentas_prueba.ordenes_reales())
    importadores = db.query(Importador).filter(Importador.es_prueba.is_(False))
    total_cotizaciones = cotizaciones.count()
    dirigidas = cotizaciones.filter(Cotizacion.modalidad == "dirigida").count()
    abiertas = cotizaciones.filter(Cotizacion.modalidad == "abierta").count()
    recibiendo = cotizaciones.filter(
        Cotizacion.modalidad == "abierta", Cotizacion.estado.in_(ESTADOS_RECIBIENDO_PROPUESTAS),
    ).count()
    en_revision = cotizaciones.filter(
        Cotizacion.estado.in_([EstadoCotizacion.creada.value, EstadoCotizacion.en_revision.value]),
    ).count()

    abiertas_con_propuesta = cotizaciones.filter(
        Cotizacion.modalidad == "abierta",
        Cotizacion.estado.in_([EstadoCotizacion.propuestas_recibidas.value, EstadoCotizacion.cotizacion_aceptada.value, EstadoCotizacion.orden_activa.value])
    ).count()
    tasa_respuesta = (abiertas_con_propuesta / abiertas * 100) if abiertas > 0 else 0.0

    # Tiempo promedio hasta la primera propuesta (en horas), calculado en Python
    # sobre un muestreo razonable, para mantener el query portable entre SQLite/MySQL.
    cotizaciones_con_propuestas = cotizaciones.join(Propuesta).limit(500).all()
    tiempos_horas = []
    for c in cotizaciones_con_propuestas:
        primera_propuesta = min(c.propuestas, key=lambda p: p.fecha_envio) if c.propuestas else None
        if primera_propuesta and c.fecha_creacion:
            delta = primera_propuesta.fecha_envio - c.fecha_creacion
            tiempos_horas.append(delta.total_seconds() / 3600)
    tiempo_promedio = (sum(tiempos_horas) / len(tiempos_horas)) if tiempos_horas else None

    propuestas_aceptadas = db.query(Propuesta).join(Cotizacion, Cotizacion.id == Propuesta.cotizacion_id).filter(
        Propuesta.estado == EstadoPropuesta.aceptada.value, cuentas_prueba.cotizaciones_de(False)).count()
    ordenes_creadas = ordenes.count()
    tasa_conversion = (ordenes_creadas / propuestas_aceptadas * 100) if propuestas_aceptadas > 0 else 0.0

    importadores_activos = importadores.filter(Importador.estado == "activo").count()
    importadores_verificados = importadores.filter(Importador.verificado == True).count()
    ordenes_en_disputa = ordenes.filter(Orden.en_disputa == True).count()

    return MetricasResponse(
        total_cotizaciones=total_cotizaciones,
        cotizaciones_dirigidas=dirigidas,
        cotizaciones_abiertas=abiertas,
        abiertas_recibiendo_propuestas=recibiendo,
        cotizaciones_en_revision=en_revision,
        tasa_respuesta_abiertas=round(tasa_respuesta, 2),
        tiempo_promedio_primera_propuesta_horas=round(tiempo_promedio, 2) if tiempo_promedio is not None else None,
        tasa_conversion_a_orden=round(tasa_conversion, 2),
        importadores_activos=importadores_activos,
        importadores_verificados=importadores_verificados,
        ordenes_en_disputa=ordenes_en_disputa
    )
