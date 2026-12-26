import json
import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, object_session
from sqlalchemy import func, or_, and_
from sqlalchemy.exc import IntegrityError
from typing import List, Optional
from uuid import UUID

import config
from schemas.cotizacion import (
    MENSAJE_SIN_REFERENCIA, MENSAJE_REFERENCIAS_PRESUPUESTO, validar_cantidad, validar_referencias, CotizacionCreate, CotizacionResponse, PropuestaCreate, PropuestaResponse,
    PropuestaAceptadaRequest, PreaceptarPropuestaRequest, ImportadorPendienteResponse, MatchingStatusResponse,
    RechazoCotizacionRequest,
    NoConfirmarPropuestaRequest,
    TextoPreguntaPropuesta, PreguntaPropuestaResponse, TextoAclaracionCotizacion,
    AclaracionCotizacionResponse, RevisionCotizacionRequest, ReenvioCotizacionRequest,
    PendienteVencimientoResponse, PropuestaVersionResponse, CierreSinEleccionRequest, PedirActualizacionRequest,
)
from schemas.credito import SolicitarRecreacionRequest, SolicitudRecreacionResponse
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.usuario import Usuario
from models.usuario import ROLES_PLATAFORMA
from models.propuesta import Propuesta, EstadoPropuesta, PreguntaPropuesta
from models.aclaracion_cotizacion import AclaracionCotizacion
from models.importador import Importador
from utils.dependencies import get_db, get_current_user, require_rol, require_rol_in, requiere
from utils.categorias import categoria_en
from services.formulario_propuesta import incoterm_para, proyectar_condiciones_adicionales
from services.altas_importadores import filtro_verificacion_vigente
from services.cuentas_prueba import empresas_visibles, marcas as marcas_de_prueba
from services import permisos_empresa

logger = logging.getLogger("importacionesq8")

# Importar motor de matching (después de los routers para evitar circular imports)
matching_cotizacion_abierta = None

def json_contains_column(column, value):
    """Helper para buscar en columnas JSON - compatible con MySQL y SQLite"""
    return column.like(f'%"{value}"%')

router = APIRouter(prefix="/cotizaciones", tags=["Cotizaciones"])

# Router independiente para /propuestas (no anidado bajo /cotizaciones) - ver Tarea 2.1
propuestas_router = APIRouter(prefix="/propuestas", tags=["Propuestas"])


def _propuesta_para_preguntas(db: Session, propuesta_id: str, user: dict) -> Propuesta:
    propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id).first()
    if not propuesta or propuesta.estado == EstadoPropuesta.borrador.value:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == propuesta.cotizacion_id).first()
    comprador = user["rol"] == "solicitante" and cotizacion and cotizacion.solicitante_id == user["user_id"]
    empresa = user["rol"] in ("importador", "asesor") and user.get("importador_id") == propuesta.importador_id
    if not comprador and not empresa:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    return propuesta


@propuestas_router.get("/{propuesta_id}/preguntas", response_model=List[PreguntaPropuestaResponse])
def listar_preguntas_propuesta(propuesta_id: str, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    _propuesta_para_preguntas(db, propuesta_id, current_user)
    return db.query(PreguntaPropuesta).filter(PreguntaPropuesta.propuesta_id == propuesta_id).order_by(
        PreguntaPropuesta.fecha_pregunta, PreguntaPropuesta.id
    ).all()


@propuestas_router.post("/{propuesta_id}/preguntas", response_model=PreguntaPropuestaResponse, status_code=201)
def crear_pregunta_propuesta(propuesta_id: str, datos: TextoPreguntaPropuesta, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    propuesta = _propuesta_para_preguntas(db, propuesta_id, current_user)
    if current_user["rol"] != "solicitante":
        raise HTTPException(status_code=403, detail="Solo el comprador puede hacer preguntas.")
    if propuesta.estado != EstadoPropuesta.pendiente.value:
        raise HTTPException(status_code=409, detail="Solo se puede preguntar sobre propuestas pendientes.")
    from utils.dias_habiles import fin_dias_habiles

    from services import parametros_importacion as parametros

    pregunta = PreguntaPropuesta(propuesta_id=propuesta.id, pregunta=datos.texto, fecha_pregunta=datetime.utcnow())
    plazo = fin_dias_habiles(pregunta.fecha_pregunta, parametros.numero(db, "dias_responder_pregunta"))
    db.add(pregunta)
    from services.notificacion_service import crear_notificacion
    for cuenta in _cuentas_de_empresa(db, propuesta.importador_id):
        crear_notificacion(
            db, usuario_id=str(cuenta.id), tipo="propuesta", titulo="Nueva pregunta sobre tu propuesta",
            mensaje=f"El comprador hizo una pregunta. Responde hasta el {(plazo - timedelta(hours=5)):%d/%m/%Y} al final del día en Colombia.",
            data={"cotizacion_id": str(propuesta.cotizacion_id), "propuesta_id": str(propuesta.id), "responder_hasta": plazo.isoformat()},
        )
    db.commit()
    db.refresh(pregunta)
    return pregunta


@propuestas_router.post("/{propuesta_id}/preguntas/{pregunta_id}/responder", response_model=PreguntaPropuestaResponse)
def responder_pregunta_propuesta(propuesta_id: str, pregunta_id: str, datos: TextoPreguntaPropuesta, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    propuesta = _propuesta_para_preguntas(db, propuesta_id, current_user)
    if current_user["rol"] not in ("importador", "asesor"):
        raise HTTPException(status_code=403, detail="Solo la importadora puede responder.")
    permisos_empresa.exigir(current_user, "propuestas")
    if propuesta.estado != EstadoPropuesta.pendiente.value:
        raise HTTPException(status_code=409, detail="Solo se puede responder sobre propuestas pendientes.")
    pregunta = db.query(PreguntaPropuesta).filter(
        PreguntaPropuesta.id == pregunta_id, PreguntaPropuesta.propuesta_id == propuesta_id
    ).first()
    if not pregunta:
        raise HTTPException(status_code=404, detail="Pregunta no encontrada")
    actualizadas = db.query(PreguntaPropuesta).filter(
        PreguntaPropuesta.id == pregunta_id, PreguntaPropuesta.respuesta.is_(None)
    ).update({"respuesta": datos.texto, "fecha_respuesta": datetime.utcnow(),
               "respondida_por": str(current_user["user_id"])}, synchronize_session=False)
    if not actualizadas:
        raise HTTPException(status_code=409, detail="La pregunta ya fue respondida.")
    from services.notificacion_service import crear_notificacion
    crear_notificacion(
        db, usuario_id=str(propuesta.cotizacion.solicitante_id), tipo="propuesta",
        titulo="Respondieron tu pregunta", mensaje="La importadora respondió tu pregunta sobre la propuesta.",
        data={"cotizacion_id": str(propuesta.cotizacion_id), "propuesta_id": str(propuesta.id)},
    )
    db.commit()
    db.refresh(pregunta)
    return pregunta


def _cotizacion_para_aclaracion(db: Session, cotizacion_id: str, user: dict) -> Cotizacion:
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id).first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")

    if user.get("rol") == "solicitante":
        if str(cotizacion.solicitante_id) != str(user.get("user_id")):
            raise HTTPException(status_code=404, detail="Solicitud no encontrada")
        return cotizacion

    importador_id = user.get("importador_id")
    if user.get("rol") not in ("importador", "asesor") or not importador_id:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    _validar_publicada_empresa(cotizacion)
    if cotizacion.modalidad == "dirigida":
        if str(cotizacion.importador_id) != str(importador_id):
            raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    elif cotizacion.modalidad == "abierta":
        _validar_asignada(cotizacion, str(importador_id), db)
    else:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    return cotizacion


@router.get("/{cotizacion_id}/aclaraciones", response_model=List[AclaracionCotizacionResponse])
def listar_aclaraciones_cotizacion(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    cotizacion = _cotizacion_para_aclaracion(db, cotizacion_id, current_user)
    consulta = db.query(AclaracionCotizacion).filter(
        AclaracionCotizacion.cotizacion_id == cotizacion.id
    )
    if current_user.get("rol") in ("importador", "asesor"):
        consulta = consulta.filter(AclaracionCotizacion.importador_id == str(current_user["importador_id"]))
    return consulta.order_by(AclaracionCotizacion.fecha_pregunta, AclaracionCotizacion.id).all()


@router.post(
    "/{cotizacion_id}/aclaraciones",
    response_model=AclaracionCotizacionResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_aclaracion_cotizacion(
    cotizacion_id: str,
    datos: TextoAclaracionCotizacion,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if not config.ACLARACIONES_PREVIAS_HABILITADAS:
        raise HTTPException(status_code=409, detail="Las aclaraciones previas todavía no están habilitadas.")
    if current_user.get("rol") not in ("importador", "asesor") or not current_user.get("importador_id"):
        raise HTTPException(status_code=403, detail="Solo una importadora asignada puede solicitar una aclaración.")
    permisos_empresa.exigir(current_user, "propuestas")

    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id
    ).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    _cotizacion_para_aclaracion(db, cotizacion_id, current_user)
    if cotizacion.estado not in (
        EstadoCotizacion.dirigida.value,
        EstadoCotizacion.abierta.value,
        EstadoCotizacion.propuestas_recibidas.value,
    ):
        raise HTTPException(status_code=409, detail="La solicitud ya no recibe aclaraciones previas.")

    from services.plazo_solicitud import vencio_recepcion

    ahora = datetime.utcnow()
    if vencio_recepcion(cotizacion, ahora):
        raise HTTPException(status_code=409, detail="El plazo para responder la solicitud ya terminó.")
    segundos_restantes = None
    if cotizacion.modalidad == "dirigida" and cotizacion.plazo_suspendido_en is None and cotizacion.fecha_limite_propuestas:
        segundos_restantes = (cotizacion.fecha_limite_propuestas - ahora).total_seconds()
        if segundos_restantes <= 0:
            raise HTTPException(status_code=409, detail="El plazo para responder la solicitud ya terminó.")
    importador_id = str(current_user["importador_id"])
    propuesta_enviada = db.query(Propuesta.id).filter(
        Propuesta.cotizacion_id == cotizacion.id,
        Propuesta.importador_id == importador_id,
        Propuesta.estado != EstadoPropuesta.borrador.value,
    ).first()
    if propuesta_enviada:
        raise HTTPException(status_code=409, detail="Tu empresa ya envió una propuesta para esta solicitud.")

    aclaracion = AclaracionCotizacion(
        cotizacion_id=str(cotizacion.id),
        importador_id=importador_id,
        pregunta=datos.texto,
        fecha_pregunta=ahora,
    )
    db.add(aclaracion)
    if segundos_restantes is not None:
        cotizacion.plazo_suspendido_en = ahora
        cotizacion.plazo_restante_segundos = segundos_restantes

    from services.eventos import TiposEvento, registrar_evento
    from services.notificacion_service import crear_notificacion

    db.flush()
    registrar_evento(
        db, TiposEvento.ACLARACION_SOLICITADA, cotizacion_id=cotizacion.id,
        importador_id=importador_id, usuario=current_user,
        datos={"aclaracion_id": str(aclaracion.id)},
    )
    crear_notificacion(
        db, usuario_id=str(cotizacion.solicitante_id), tipo="cotizacion",
        titulo="Nueva aclaración sobre tu solicitud",
        mensaje="Una importadora hizo una pregunta sobre tu solicitud.",
        data={"cotizacion_id": str(cotizacion.id), "aclaracion_id": str(aclaracion.id)},
    )
    db.commit()
    db.refresh(aclaracion)
    return aclaracion


@router.post(
    "/{cotizacion_id}/aclaraciones/{aclaracion_id}/responder",
    response_model=AclaracionCotizacionResponse,
)
def responder_aclaracion_cotizacion(
    cotizacion_id: str,
    aclaracion_id: str,
    datos: TextoAclaracionCotizacion,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id
    ).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    _cotizacion_para_aclaracion(db, cotizacion_id, current_user)
    if current_user.get("rol") != "solicitante":
        raise HTTPException(status_code=403, detail="Solo el comprador puede responder.")
    aclaracion = db.query(AclaracionCotizacion).filter(
        AclaracionCotizacion.id == aclaracion_id,
        AclaracionCotizacion.cotizacion_id == cotizacion.id,
    ).with_for_update().first()
    if not aclaracion:
        raise HTTPException(status_code=404, detail="Aclaración no encontrada")
    if aclaracion.respuesta is not None:
        raise HTTPException(status_code=409, detail="La aclaración ya fue respondida.")

    ahora = datetime.utcnow()
    aclaracion.respuesta = datos.texto
    aclaracion.fecha_respuesta = ahora
    aclaracion.respondida_por_usuario_id = str(current_user["user_id"])
    db.flush()
    quedan_pendientes = db.query(AclaracionCotizacion.id).filter(
        AclaracionCotizacion.cotizacion_id == cotizacion.id,
        AclaracionCotizacion.respuesta.is_(None),
    ).first()
    if not quedan_pendientes and cotizacion.plazo_suspendido_en is not None:
        if cotizacion.plazo_restante_segundos is None:
            raise HTTPException(status_code=409, detail="No se pudo reanudar el plazo de la solicitud.")
        cotizacion.fecha_limite_propuestas = ahora + timedelta(seconds=max(0, cotizacion.plazo_restante_segundos))
        cotizacion.plazo_suspendido_en = None
        cotizacion.plazo_restante_segundos = None

    from services.eventos import TiposEvento, registrar_evento
    from services.notificacion_service import crear_notificacion

    registrar_evento(
        db, TiposEvento.ACLARACION_RESPONDIDA, cotizacion_id=cotizacion.id,
        importador_id=aclaracion.importador_id, usuario=current_user,
        datos={"aclaracion_id": str(aclaracion.id)},
    )
    for cuenta in _cuentas_de_empresa(db, aclaracion.importador_id):
        crear_notificacion(
            db, usuario_id=str(cuenta.id), tipo="cotizacion",
            titulo="Respondieron tu aclaración",
            mensaje="El comprador respondió una pregunta sobre la solicitud.",
            data={"cotizacion_id": str(cotizacion.id), "aclaracion_id": str(aclaracion.id)},
        )
    db.commit()
    db.refresh(aclaracion)
    return aclaracion


MENSAJE_SIN_PUNTOS = "Nivel insuficiente y sin créditos"
MENSAJE_CUPO_AGOTADO = (
    "{empresa} alcanzó hoy su límite de cotizaciones recibidas. Elige otra empresa, "
    "publica la cotización en modalidad abierta o inténtalo de nuevo mañana."
)
MENSAJE_NO_ASIGNADA = "Esta solicitud abierta no está asignada a tu empresa."
MENSAJE_CUPO_PROPUESTAS_LLENO = "Ya llegaron las propuestas que pidió el comprador: esta solicitud no recibe más."
MENSAJE_YA_ELIGIO = "El comprador ya eligió una propuesta: esta solicitud no recibe más."
MENSAJE_OMITIDA_POR_CUPO = (
    "Esta cotización abierta no se le entregó a tu empresa porque ese día ya había "
    "alcanzado su límite de cotizaciones diarias."
)


def _empresa_puede_responder_abierta(empresa: Optional[Importador], cotizacion: Cotizacion) -> bool:
    """¿Tiene sentido ofrecerle a esta empresa una cotización abierta ajena?

    Es el mismo criterio que aplica `POST /propuestas` al validar la propuesta,
    para que la bandeja de la empresa no muestre nada que después vaya a ser
    rechazado. Una empresa de "solo cotizaciones directas" queda fuera del
    circuito abierto por definición.
    """
    if empresa is None:
        return False
    if empresa.solo_cotizaciones_directas:
        return False
    return categoria_en(cotizacion.linea_producto, empresa.especialidad_producto)


def _validar_adjunto_proveedor(db: Session, archivo_id: Optional[str], usuario_id: str) -> None:
    if not archivo_id:
        return
    from models.documental import Archivo

    archivo = db.query(Archivo).filter(
        Archivo.id == archivo_id, Archivo.owner_user_id == usuario_id, Archivo.deleted_at.is_(None)
    ).first()
    if not archivo:
        raise HTTPException(status_code=422, detail="La cotización del proveedor no existe o no pertenece al comprador.")


def _resumen_comprador(db: Optional[Session], solicitante_id: Optional[str], ciudad_entrega: Optional[str] = None):
    """Tipo de negocio, ciudad y si ya importó: lo único que la importadora sabe del comprador.

    Si el perfil no tiene ciudad, se usa la de entrega de la solicitud (revisión 9 dic:
    la lista decía «Ciudad sin indicar» aunque la solicitud sí la traía).
    """
    from schemas.cotizacion import ResumenCompradorResponse

    if db is None or not solicitante_id:
        return None
    solicitante = db.query(Usuario).filter(Usuario.id == str(solicitante_id)).first()
    if solicitante is None:
        return None
    from models.orden import ESTADOS_ENTREGADOS, Orden
    from utils.contacto_prohibido import filtrar_texto

    ha_importado = bool(solicitante.importaciones_fuera_plataforma) or db.query(Orden.id).filter(
        Orden.solicitante_id == str(solicitante_id), Orden.estado.in_(ESTADOS_ENTREGADOS),
    ).first() is not None
    # Son textos libres del perfil: se les tapa cualquier dato de contacto.
    return ResumenCompradorResponse(
        tipo_negocio=filtrar_texto(solicitante.tipo_negocio) if solicitante.tipo_negocio else None,
        ciudad=filtrar_texto(solicitante.ciudad or ciudad_entrega) if (solicitante.ciudad or ciudad_entrega) else None,
        ha_importado=ha_importado,
    )


def _vista_para_empresa(cotizacion: Cotizacion, importador_id: Optional[str]) -> CotizacionResponse:
    """La cotización tal como la puede ver una empresa: propuestas selladas.

    En una abierta varias empresas compiten, y la cotización arrastra datos de
    la que se movió primero (el asesor que la reclamó, su contacto, el chat).
    A las demás no se les enseñan: ni quién es la competencia ni que ya hay
    otra negociando.
    """
    vista = _sin_datos_del_comprador(CotizacionResponse.model_validate(cotizacion))
    vista.resumen_comprador = _resumen_comprador(object_session(cotizacion), cotizacion.solicitante_id, cotizacion.ciudad_entrega)
    if not (
        cotizacion.orden and cotizacion.orden.importador_id == importador_id
    ):
        from utils.contacto_prohibido import contiene_contacto, filtrar_texto

        vista.solicitante_id = None
        # Se tapa solo el dato de contacto: la importadora lee el resto de la solicitud.
        for campo in ("nombre_producto", "descripcion_cliente", "notas_adicionales", "medidas", "color",
                      "no_puede_cambiar"):
            texto = getattr(vista, campo)
            if texto:
                setattr(vista, campo, filtrar_texto(texto))
        from utils.enlace_referencia import se_puede_mostrar

        if not se_puede_mostrar(vista.link_referencia):
            vista.link_referencia = None
        if isinstance(vista.campos_personalizados_valores, dict):
            import json

            def _sin_contacto(valor):
                if isinstance(valor, str):
                    return filtrar_texto(valor)
                # Listas u objetos: si traen contacto en algún lado, no se muestran.
                return None if contiene_contacto(json.dumps(valor, ensure_ascii=False)) else valor

            vista.campos_personalizados_valores = {
                clave: _sin_contacto(valor) for clave, valor in vista.campos_personalizados_valores.items()
            }
    if cotizacion.modalidad != "abierta" or not importador_id:
        return vista

    from models.usuario import Usuario as UsuarioModel

    def es_de_mi_empresa(usuario_id: Optional[str]) -> bool:
        if not usuario_id:
            return False
        session = object_session(cotizacion)
        usuario = session.query(UsuarioModel).filter(UsuarioModel.id == str(usuario_id)).first() if session else None
        return bool(usuario and usuario.importador_id == importador_id)

    if not es_de_mi_empresa(vista.asesor_asignado_id):
        vista.asesor_asignado_id = None
        vista.conversacion_id = None
    if vista.contacto_asignado and not es_de_mi_empresa(vista.contacto_asignado.usuario_id):
        vista.contacto_asignado = None
    if cotizacion.importador_id and cotizacion.importador_id != importador_id:
        vista.importador_id = None
        vista.shipping_mark = None
    # Que ya haya propuestas de otras empresas también es información de la competencia.
    if vista.estado == EstadoCotizacion.propuestas_recibidas.value and not any(
        p.importador_id == importador_id and p.estado != EstadoPropuesta.borrador.value
        for p in cotizacion.propuestas
    ):
        vista.estado = EstadoCotizacion.abierta.value
    vista.motivo_eleccion = None
    vista.motivo_eleccion_detalle = None
    return vista


def _sin_datos_del_comprador(vista: CotizacionResponse) -> CotizacionResponse:
    """Lo que sabe solo el comprador (y Zarpi): su estado, su plazo de cierre y su motivo."""
    vista.estado_publico = None
    vista.cierre_sin_eleccion_en = None
    vista.importadoras_cotizando = None
    vista.motivo_cierre = None
    vista.motivo_cierre_detalle = None
    return vista


@router.get("", response_model=List[CotizacionResponse])
async def listar_cotizaciones(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Lista las cotizaciones del usuario autenticado.
    
    - Solicitante: solo sus propias cotizaciones
    - Importador: cotizaciones dirigidas a su empresa + cotizaciones abiertas que le aplican
    """
    user_id_str = str(UUID(current_user["user_id"]))  # Convertir a string para SQLite
    rol = current_user["rol"]
    
    if rol == "solicitante":
        from services.plazo_solicitud import vencer_solicitudes

        vencer_solicitudes(db, datetime.utcnow(), solicitante_id=user_id_str)
        # Solicitante ve solo sus propias cotizaciones
        cotizaciones = db.query(Cotizacion).filter(
            Cotizacion.solicitante_id == user_id_str
        ).order_by(Cotizacion.fecha_creacion.desc()).all()
    elif rol in ("importador", "asesor"):
        # El importador_id de la empresa viene del claim del JWT (no del user_id de
        # la cuenta), para soportar varias cuentas (dueño + asesores) por empresa.
        importador_id_str = current_user.get("importador_id")

        # Importador ve cotizaciones dirigidas a él + abiertas disponibles para propuestas
        cotizaciones = db.query(Cotizacion).filter(
            or_(
                and_(Cotizacion.importador_id == importador_id_str, ~Cotizacion.estado.in_(["en_revision", "devuelta", "rechazada_revision"])),
                and_(
                    Cotizacion.modalidad == "abierta",
                    Cotizacion.estado.in_([
                        EstadoCotizacion.abierta.value,
                        EstadoCotizacion.propuestas_recibidas.value
                    ])
                )
            )
        ).order_by(Cotizacion.fecha_creacion.desc()).all()

        # Las abiertas se recortan a lo que la empresa puede responder de verdad.
        # Antes se devolvían todas: la bandeja se llenaba de cotizaciones de otras
        # categorías y el botón "Responder" terminaba en un 400 de congruencia que
        # el usuario leía como un fallo de permisos.
        # Y solo las que se le asignaron: cada abierta llega a un máximo de
        # empresas elegidas por encaje (services/asignacion.py), no a toda la red.
        from services.asignacion import cotizaciones_asignadas

        empresa = db.query(Importador).filter(Importador.id == importador_id_str).first()
        asignadas = cotizaciones_asignadas(db, importador_id_str)
        cotizaciones = [
            c for c in cotizaciones
            if c.importador_id == importador_id_str
            or (str(c.id) in asignadas and _empresa_puede_responder_abierta(empresa, c))
        ]
        return [_vista_para_empresa(c, importador_id_str) for c in cotizaciones]
    elif rol in ROLES_PLATAFORMA:
        # El equipo de la plataforma (admin y soporte) ve todas las cotizaciones.
        cotizaciones = db.query(Cotizacion).order_by(
            Cotizacion.fecha_creacion.desc()
        ).limit(50).all()
    else:
        # Cualquier otro rol (diseño, maquiladora...) no tiene cotizaciones: antes
        # caía en la rama del admin y veía las últimas 50 de todos los clientes.
        cotizaciones = []
    
    return cotizaciones

@router.get("/revision/pendientes", response_model=List[CotizacionResponse])
def solicitudes_por_revisar(db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin"))):
    solicitudes = db.query(Cotizacion).filter(
        Cotizacion.estado == EstadoCotizacion.en_revision.value
    ).order_by(Cotizacion.fecha_creacion).all()
    ids = {c.solicitante_id for c in solicitudes}
    nombres = {u.id: (u.nombre or u.email) for u in db.query(Usuario).filter(Usuario.id.in_(ids)).all()} if ids else {}
    destinos_ids = {c.importador_id for c in solicitudes if c.importador_id}
    destinos = {
        i.id: i.nombre_empresa for i in db.query(Importador).filter(Importador.id.in_(destinos_ids)).all()
    } if destinos_ids else {}
    de_prueba = marcas_de_prueba(db, solicitudes)
    vistas = []
    for cotizacion in solicitudes:
        vista = CotizacionResponse.model_validate(cotizacion)
        vista.solicitante_nombre = nombres.get(cotizacion.solicitante_id)
        vista.importador_destino_nombre = destinos.get(cotizacion.importador_id)
        vista.es_prueba = str(cotizacion.id) in de_prueba
        vistas.append(vista)
    return vistas


CAMPOS_CON_CONTACTO = {
    "nombre_producto": "Producto", "descripcion_cliente": "Descripción", "notas_adicionales": "Notas",
    "medidas": "Medidas", "color": "Color", "no_puede_cambiar": "Lo que no puede cambiar",
}


@router.get("/revision/{cotizacion_id}/contexto")
def contexto_revision(cotizacion_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_rol("admin"))):
    """Z1: quién pide, hace cuánto llegó, qué datos de contacto se le van a
    ocultar al publicar y qué acciones tuvo la solicitud (quién, fecha y hora)."""
    from models.evento import Evento
    from utils.contacto_prohibido import filtrar

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitud no encontrada")
    comprador = db.query(Usuario).filter(Usuario.id == cotizacion.solicitante_id).first()
    contactos = []
    textos = [(etiqueta, getattr(cotizacion, campo, None)) for campo, etiqueta in CAMPOS_CON_CONTACTO.items()]
    for clave, valor in (cotizacion.campos_personalizados_valores or {}).items():
        if isinstance(valor, str):
            textos.append((str(clave), valor))
    for etiqueta, texto in textos:
        for hallazgo in filtrar(texto).hallazgos:
            contactos.append({"campo": etiqueta, "tipo": hallazgo.get("tipo"), "valor": hallazgo.get("valor")})
    from utils.enlace_referencia import se_puede_mostrar

    if cotizacion.link_referencia and not se_puede_mostrar(cotizacion.link_referencia):
        contactos.append({"campo": "Enlace de referencia", "tipo": "enlace", "valor": cotizacion.link_referencia})
    eventos = db.query(Evento).filter(Evento.cotizacion_id == cotizacion.id).order_by(Evento.fecha).all()
    ids = {e.usuario_id for e in eventos if e.usuario_id}
    nombres = {u.id: (u.nombre or u.email) for u in db.query(Usuario).filter(Usuario.id.in_(ids)).all()} if ids else {}
    return {
        "comprador": {
            "nombre": comprador.nombre if comprador else None,
            "email": comprador.email if comprador else None,
            "tipo_negocio": comprador.tipo_negocio if comprador else None,
            "ciudad": comprador.ciudad if comprador else None,
        },
        "llego_en": cotizacion.fecha_creacion,
        "contactos_detectados": contactos,
        "historial": [{
            "tipo": e.tipo,
            "fecha": e.fecha,
            "quien": nombres.get(e.usuario_id) if e.usuario_id else "Zarpi (automático)",
            "rol": e.rol_usuario,
            "estado_nuevo": e.estado_nuevo,
            "motivo": e.motivo,
            "detalle": e.motivo_detalle,
        } for e in eventos],
    }


@router.get("/revision/por-vencer", response_model=List[PendienteVencimientoResponse])
def pendientes_por_vencer(db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin"))):
    from utils.dias_habiles import fin_dias_habiles
    from services.plazo_solicitud import vencer_solicitudes

    ahora = datetime.utcnow()
    vencer_solicitudes(db, ahora)
    limite = fin_dias_habiles(ahora, 1)
    resultado = []
    solicitudes = db.query(Cotizacion).filter(
        Cotizacion.estado.in_(("abierta", "dirigida", "propuestas_recibidas")),
        Cotizacion.fecha_limite_propuestas.isnot(None),
        Cotizacion.fecha_limite_propuestas > ahora,
        Cotizacion.fecha_limite_propuestas <= limite,
        Cotizacion.plazo_suspendido_en.is_(None),
    ).all()
    for cotizacion in solicitudes:
        resultado.append(PendienteVencimientoResponse(
            tipo="recepcion", id=cotizacion.id, cotizacion_id=cotizacion.id,
            producto=cotizacion.nombre_producto, fecha_limite=cotizacion.fecha_limite_propuestas,
        ))
    elecciones = db.query(Propuesta, Cotizacion).join(Cotizacion, Cotizacion.id == Propuesta.cotizacion_id).filter(
        Propuesta.estado == EstadoPropuesta.pendiente.value,
        Propuesta.preaceptada_por_solicitante.is_(True),
        Propuesta.preaceptada_por_empresa.is_(False),
        Propuesta.confirmar_hasta.isnot(None),
        Propuesta.confirmar_hasta <= limite,
    ).all()
    for propuesta, cotizacion in elecciones:
        resultado.append(PendienteVencimientoResponse(
            tipo="eleccion", id=propuesta.id, cotizacion_id=cotizacion.id,
            producto=cotizacion.nombre_producto, fecha_limite=propuesta.confirmar_hasta,
        ))
    preguntas = db.query(PreguntaPropuesta, Cotizacion).join(
        Propuesta, Propuesta.id == PreguntaPropuesta.propuesta_id
    ).join(Cotizacion, Cotizacion.id == Propuesta.cotizacion_id).filter(
        PreguntaPropuesta.respuesta.is_(None), Propuesta.estado == EstadoPropuesta.pendiente.value,
        PreguntaPropuesta.fecha_pregunta <= limite,
    ).all()
    from services import parametros_importacion as parametros

    dias_pregunta = parametros.numero(db, "dias_responder_pregunta")
    for pregunta, cotizacion in preguntas:
        fecha_limite = fin_dias_habiles(pregunta.fecha_pregunta, dias_pregunta)
        if fecha_limite <= limite:
            resultado.append(PendienteVencimientoResponse(
                tipo="pregunta", id=pregunta.id, cotizacion_id=cotizacion.id,
                producto=cotizacion.nombre_producto, fecha_limite=fecha_limite,
            ))
    return sorted(resultado, key=lambda item: item.fecha_limite)


# ==================== Pool de cotizaciones de la empresa y reclamo (Fase 1) ====================
# NOTA: "/pool-empresa" es un segmento literal y debe registrarse ANTES de
# "/{cotizacion_id}" para que FastAPI no lo capture como un cotizacion_id.

@router.get("/pool-empresa", response_model=List[CotizacionResponse])
async def listar_pool_empresa(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor"))
):
    """
    Pool de cotizaciones de la empresa (dirigidas a ella, o abiertas que tiene
    asignadas) que todavía nadie ha reclamado. Lo ve todo el equipo; la reclama
    (`POST /reclamar`) quien puede enviar propuestas. Reclamar solo indica quién
    la lleva: no le quita el acceso a los demás.
    """
    importador_id_str = current_user.get("importador_id")
    if not importador_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta no está asociada a ninguna empresa importadora"
        )

    query = db.query(Cotizacion).filter(
        Cotizacion.asesor_asignado_id.is_(None),
        Cotizacion.estado != EstadoCotizacion.rechazada.value,
        ~Cotizacion.estado.in_(["en_revision", "devuelta", "rechazada_revision"]),
        or_(
            Cotizacion.importador_id == importador_id_str,
            and_(
                Cotizacion.modalidad == "abierta",
                Cotizacion.estado.in_([
                    EstadoCotizacion.abierta.value,
                    EstadoCotizacion.propuestas_recibidas.value
                ])
            )
        )
    )

    cotizaciones_candidatas = query.order_by(Cotizacion.fecha_creacion.desc()).all()

    from services.asignacion import cotizaciones_asignadas

    asignadas = cotizaciones_asignadas(db, importador_id_str)
    return [
        _vista_para_empresa(c, importador_id_str) for c in cotizaciones_candidatas
        if c.importador_id == importador_id_str or str(c.id) in asignadas
    ]

@router.post("/{cotizacion_id}/reclamar", response_model=CotizacionResponse)
async def reclamar_cotizacion(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("propuestas"))
):
    """
    Reclamo atómico de una cotización del pool de la empresa: "el primero que hace
    clic se la queda". Reclama quien puede enviar propuestas. La atomicidad real la da el UPDATE condicional
    (no un check-then-set en Python).
    """
    importador_id_str = current_user.get("importador_id")
    if not importador_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta no está asociada a ninguna empresa importadora"
        )

    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de cotización inválido")

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    _validar_publicada_empresa(cotizacion)
    # La cotización debe pertenecer a la empresa (dirigida) o ser abierta;
    # en ambos casos debe seguir sin reclamar.
    if cotizacion.importador_id and cotizacion.importador_id != importador_id_str:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado - Cotización de otra empresa")
    _validar_asignada(cotizacion, importador_id_str, db)

    user_id_str = str(UUID(current_user["user_id"]))

    # UPDATE condicional: solo tiene efecto si asesor_asignado_id sigue NULL.
    # rowcount == 0 significa que otro miembro la reclamó primero (o ya no existe).
    resultado = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id_str,
        Cotizacion.asesor_asignado_id.is_(None)
    ).update({"asesor_asignado_id": user_id_str}, synchronize_session=False)

    if resultado == 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta cotización ya fue reclamada por otro miembro de la empresa"
        )

    from services.notificacion_service import notificar as _notificar_usuario

    _notificar_usuario(
        db,
        usuario_id=cotizacion.solicitante_id,
        tipo="negociacion",
        titulo="Una importadora está revisando tu solicitud",
        mensaje=f"Una importadora está revisando «{cotizacion.nombre_producto}».",
        data={
            "cotizacion_id": cotizacion_id_str,
            "importador_id": importador_id_str,
        },
        enlace_relativo="/cotizaciones",
    )

    # Quien reclama ya la vio, aunque haya sido desde la lista.
    from services.eventos import registrar_vista

    registrar_vista(db, cotizacion, importador_id=importador_id_str, usuario=current_user)

    db.commit()
    db.refresh(cotizacion)

    return _vista_para_empresa(cotizacion, importador_id_str)

@router.post("/{cotizacion_id}/vista", status_code=status.HTTP_204_NO_CONTENT)
async def marcar_cotizacion_vista(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor")),
):
    """La empresa abrió la solicitud. Solo cuenta la primera vez (evento
    `solicitud_vista`); de ahí sale cuánto tarda en mirarla."""
    from services.asignacion import esta_asignada
    from services.eventos import registrar_vista

    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de cotización inválido")
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
    importador_id = current_user.get("importador_id")
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")
    _validar_publicada_empresa(cotizacion)
    if cotizacion.importador_id != importador_id and not (
        cotizacion.modalidad == "abierta" and esta_asignada(db, importador_id, cotizacion.id)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes acceso a esta cotización")
    if registrar_vista(db, cotizacion, importador_id=importador_id, usuario=current_user):
        db.commit()


@router.get("/{cotizacion_id}", response_model=CotizacionResponse)
async def obtener_cotizacion(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtiene los detalles de una cotización específica. Solo si el usuario tiene acceso.
    
    - **cotizacion_id**: ID de la cotización (UUID)
    """
    try:
        # Validar que el ID sea un UUID válido
        cotizacion_id_str = str(UUID(cotizacion_id))  # Convertir a string para SQLite
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de cotización inválido"
        )
    
    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id_str  # Usar string para SQLite
    ).first()
    
    if not cotizacion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cotización no encontrada"
        )
    
    # Verificar que el usuario tiene acceso a esta cotización
    user_id_str = str(UUID(current_user["user_id"]))  # Convertir a string para SQLite
    rol = current_user["rol"]
    
    if rol == "solicitante" and cotizacion.solicitante_id != user_id_str:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta cotización"
        )
    
    # Importador/asesor solo puede ver si es dirigida a su empresa o es una
    # abierta que tiene asignada.
    if rol in ("importador", "asesor"):
        _validar_publicada_empresa(cotizacion)
    if rol in ("importador", "asesor") and cotizacion.importador_id != current_user.get("importador_id"):
        from services.asignacion import esta_asignada

        if cotizacion.modalidad != "abierta" or not esta_asignada(db, current_user.get("importador_id"), cotizacion.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes acceso a esta cotización"
            )

    # Primera vez que la empresa abre la solicitud: es el "vista" de la
    # bitácora, y de ahí sale el tiempo que tarda en mirarla.
    if rol in ("importador", "asesor"):
        from services.eventos import registrar_vista

        if registrar_vista(db, cotizacion, importador_id=current_user.get("importador_id"), usuario=current_user):
            db.commit()
            db.refresh(cotizacion)
        return _vista_para_empresa(cotizacion, current_user.get("importador_id"))

    return cotizacion

@router.post("", response_model=CotizacionResponse, status_code=status.HTTP_201_CREATED)
async def crear_cotizacion(
    cotizacion_data: CotizacionCreate,
    current_user: dict = Depends(require_rol("solicitante")),
    db: Session = Depends(get_db)
):
    """
    Crea una nueva cotización. Solo los solicitantes pueden crear cotizaciones.
    
    - **modalidad**: "dirigida" o "abierta"
    - **importador_id**: Solo para modalidad dirigida (opcional para abierta)
    - **pais_importacion**: País desde donde se importa
    - **nombre_producto**: Nombre del producto a importar
    - **descripcion_cliente**: Descripción detallada del producto
    - **linea_producto**: Categoría/línea del producto
    - **tipo_calidad**: Tipo de calidad ("economica", "estandar", "premium")
    - **cantidad_minima**: Cantidad mínima a importar
    - **incoterm**: Incoterm acordado (FOB, CIF, etc.)
    """
    from uuid import uuid4
    from models.usuario import Usuario

    user_id_str = str(UUID(current_user["user_id"]))  # Convertir a string para SQLite
    try:
        referencias_extra = cotizacion_data.referencias_limpias()
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    solicitante_query = db.query(Usuario).filter(Usuario.id == user_id_str)
    if cotizacion_data.modalidad == "abierta":
        solicitante_query = solicitante_query.with_for_update()
    solicitante = solicitante_query.first()
    if not solicitante:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    # El tier exigido sale de la empresa destino, nunca del payload: si lo
    # decidiera el cliente bastaría con mandar "Bronze" para saltarse el bloqueo.
    tier_requerido = "Bronze"
    requiere_desbloqueo = False

    # Cada cotización consume 1 token (primero las gratis del reto). El token
    # también desbloquea la empresa de nivel superior: no se cobra dos veces.
    from services import modulos as modulos_svc
    from services import tokens_cotizacion
    gratuidad_cotizaciones = modulos_svc.activo(db, "gratuidad_cotizaciones")

    # Registro público apagado: la cuenta entra pero espera la apertura para publicar.
    from services import datos_negocio, lista_espera
    lista_espera.exigir_fuera_de_espera(solicitante)
    datos_negocio.exigir(solicitante)

    # Acceso por lista cerrada: sin un plan vigente no se publica (Módulos › Solo publican con plan).
    if (solicitante.rol == "solicitante" and modulos_svc.activo(db, "solo_con_plan")
            and not tokens_cotizacion.plan_vigente(solicitante)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tokens_cotizacion.MENSAJE_SIN_PLAN)

    # Módulos › Cotizaciones abiertas: apagadas, solo se crean dirigidas.
    if cotizacion_data.modalidad == "abierta" and not modulos_svc.activo(db, "cotizaciones_abiertas"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Por ahora las cotizaciones abiertas están desactivadas: elige una empresa importadora.",
        )

    if cotizacion_data.modalidad == "abierta":
        abiertas = db.query(Cotizacion).filter(
            Cotizacion.solicitante_id == user_id_str,
            Cotizacion.modalidad == "abierta",
            Cotizacion.estado.in_([
                EstadoCotizacion.creada.value,
                EstadoCotizacion.en_revision.value,
                EstadoCotizacion.devuelta.value,
                EstadoCotizacion.abierta.value,
                EstadoCotizacion.propuestas_recibidas.value,
                EstadoCotizacion.cotizacion_aceptada.value,
            ]),
        ).with_for_update().all()
        from services import cierre_sin_eleccion
        from services.plazo_solicitud import vencer_sin_propuestas

        ahora = datetime.utcnow()
        for abierta in abiertas:
            vencer_sin_propuestas(db, abierta, ahora)
            cierre_sin_eleccion.revisar(db, abierta, ahora)
        from services import parametros_importacion as parametros

        maximo_abiertas = parametros.numero(db, "abiertas_por_comprador")
        if sum(c.estado not in (EstadoCotizacion.vencida.value, EstadoCotizacion.cerrada_sin_eleccion.value)
               for c in abiertas) >= maximo_abiertas:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(f"Ya tienes {maximo_abiertas} solicitud{'es' if maximo_abiertas != 1 else ''} abierta"
                        f"{'s' if maximo_abiertas != 1 else ''} en curso. Espera a que termine una antes de crear otra."),
            )

    cobra_tokens = (not gratuidad_cotizaciones
                    and not config.COBRO_A_SOLICITANTES
                    and solicitante.rol == "solicitante" and modulos_svc.activo(db, "cobro_cotizaciones"))
    if cobra_tokens and tokens_cotizacion.saldo(solicitante) < 1:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=tokens_cotizacion.MENSAJE_SIN_TOKENS)

    # Modelo actual: no se cobra al solicitante (natural/jurídica).
    # Si COBRO_A_SOLICITANTES=true, se restaura el débito de créditos al crear.
    if config.COBRO_A_SOLICITANTES and not gratuidad_cotizaciones:
        from services.credito_wallet import obtener_wallet, debitar_atomico

        costo_creditos = (
            config.CREDITO_COSTO_COTIZACION_ABIERTA if cotizacion_data.modalidad == "abierta"
            else config.CREDITO_COSTO_COTIZACION_DIRIGIDA
        )
        wallet = obtener_wallet(db, solicitante)
        if wallet.balance < costo_creditos:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Créditos insuficientes: se necesitan {costo_creditos} créditos para crear esta "
                    f"cotización (saldo actual: {wallet.balance}). Compra créditos en "
                    f"POST /creditos/comprar"
                )
            )
    else:
        costo_creditos = 0.0
        wallet = None

    from services.origen_cotizacion import validar_origen

    campos_origen = validar_origen(db, solicitante, cotizacion_data)
    _validar_adjunto_proveedor(db, cotizacion_data.cotizacion_proveedor_archivo_id, user_id_str)

    # Validar modalidad dirigida
    if cotizacion_data.modalidad == "dirigida" and not cotizacion_data.importador_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La modalidad dirigida requiere un importador_id"
        )
    
    # Validar que el importador exista si es dirigida
    if cotizacion_data.modalidad == "dirigida" and cotizacion_data.importador_id:
        try:
            importador_id_str = str(UUID(cotizacion_data.importador_id))  # Convertir a string para SQLite
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ID de importador inválido"
            )
        
        from models.importador import Importador
        importador = db.query(Importador).filter(
            Importador.id == importador_id_str,  # Usar string para SQLite
            Importador.estado == "activo",
            filtro_verificacion_vigente(),
            empresas_visibles(solicitante),
        ).first()
        
        if not importador:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Importador no encontrado o inactivo"
            )

        # La empresa destino tiene que trabajar la línea de producto pedida. Sin
        # esta comprobación la cotización se creaba igual y era la empresa quien
        # se topaba después con el 400 de congruencia al intentar responder: un
        # callejón sin salida para las dos partes. Mejor decírselo al cliente
        # ahora, que todavía puede elegir otra empresa o la modalidad abierta.
        if not categoria_en(cotizacion_data.linea_producto, importador.especialidad_producto):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"{importador.nombre_empresa} no trabaja la línea de producto "
                    f"'{cotizacion_data.linea_producto}'. Elige otra empresa o publica la "
                    f"cotización en modalidad abierta."
                )
            )

        # Si la empresa es de "solo cotizaciones directas", validar que se hayan
        # incluido los valores de sus campos personalizados obligatorios.
        if importador.solo_cotizaciones_directas:
            from models.campo_personalizado import CampoPersonalizado
            campos_obligatorios = db.query(CampoPersonalizado).filter(
                CampoPersonalizado.importador_id == importador_id_str,
                CampoPersonalizado.obligatorio == True
            ).all()
            valores = cotizacion_data.campos_personalizados_valores or {}
            faltantes = [c.etiqueta for c in campos_obligatorios if not valores.get(str(c.id))]
            if faltantes:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Faltan campos obligatorios del formulario de la empresa: {', '.join(faltantes)}"
                )

        from services.tier_service import tier_insuficiente

        tier_requerido = importador.tier_minimo_requerido or "Bronze"
        # Con los sellos de nivel apagados (Admin › Módulos) el nivel mínimo no se ve ni se exige.
        requiere_desbloqueo = (not gratuidad_cotizaciones
                               and modulos_svc.activo(db, "sellos_tier")
                               and tier_insuficiente(solicitante.tier, tier_requerido))
        if requiere_desbloqueo and int(solicitante.puntos_cotizacion or 0) < 1 and not cobra_tokens:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_SIN_PUNTOS)

        # El cupo diario de la empresa se mira al crear, antes de guardar nada: la
        # dirigida ocupa el cupo del día en que se crea, aunque espere revisión
        # (services/cupo_cotizaciones.recibidas_hoy). Así «Publicar» no se traba
        # días después porque la empresa llenó el cupo de ese otro día.
        from services.cupo_cotizaciones import cupo_agotado, recibidas_hoy

        if cupo_agotado(importador.limite_cotizaciones_diarias,
                        recibidas_hoy(db, [importador.id]).get(str(importador.id), 0)):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail=MENSAJE_CUPO_AGOTADO.format(empresa=importador.nombre_empresa))

    lugar_recepcion = _validar_lugar_recepcion(db, cotizacion_data.lugar_recepcion)

    # Crear nueva cotización - usar el importador_id como string directamente
    nuevo_cotizacion = Cotizacion(
        id=str(uuid4()),  # Convertir a string para SQLite
        solicitante_id=user_id_str,
        importador_id=cotizacion_data.importador_id if cotizacion_data.importador_id else None,
        campos_personalizados_valores=_con_ciudad_entrega(
            cotizacion_data.campos_personalizados_valores, cotizacion_data.ciudad_entrega,
        ),
        modalidad=cotizacion_data.modalidad,
        tier_minimo_requerido=tier_requerido,
        tier_solicitante_creacion=solicitante.tier,
        desbloqueada_por_puntos=requiere_desbloqueo,
        foto_producto=cotizacion_data.foto_producto,
        fotos_producto=cotizacion_data.fotos_producto or None,
        **campos_origen,
        pais_importacion=cotizacion_data.pais_importacion,
        nivel_personalizacion=cotizacion_data.nivel_personalizacion,
        nombre_producto=cotizacion_data.nombre_producto,
        descripcion_cliente=cotizacion_data.descripcion_cliente,
        link_referencia=cotizacion_data.link_referencia,
        no_puede_cambiar=cotizacion_data.no_puede_cambiar,
        linea_producto=cotizacion_data.linea_producto,
        tipo_calidad=cotizacion_data.tipo_calidad,
        modalidad_importacion=cotizacion_data.modalidad_importacion,
        cantidad_minima=cotizacion_data.cantidad_minima,
        unidad_cantidad=cotizacion_data.unidad_cantidad,
        modo_cantidad=cotizacion_data.modo_cantidad,
        presupuesto_min_cop=cotizacion_data.presupuesto_min_cop,
        presupuesto_max_cop=cotizacion_data.presupuesto_max_cop,
        referencias_extra=referencias_extra,
        precio_objetivo_usd=cotizacion_data.precio_objetivo_usd,
        moneda_precio_objetivo=(cotizacion_data.precio_objetivo_moneda or "USD").upper(),
        incoterm=(cotizacion_data.incoterm or "DDP").upper(),
        notas_adicionales=cotizacion_data.notas_adicionales,
        tiene_proveedor=cotizacion_data.tiene_proveedor,
        cotizacion_proveedor_archivo_id=cotizacion_data.cotizacion_proveedor_archivo_id,
        lugar_recepcion=lugar_recepcion,
        medidas=cotizacion_data.medidas,
        color=cotizacion_data.color,
        fecha_requerida=cotizacion_data.fecha_requerida,
        shipping_mark_sufijo=cotizacion_data.shipping_mark_sufijo,
        costo_creditos=costo_creditos,
        unidad_cobrada="gratis" if gratuidad_cotizaciones and solicitante.rol == "solicitante" else None,
        estado=EstadoCotizacion.en_revision.value,
    )
    
    db.add(nuevo_cotizacion)
    db.flush()

    from services.eventos import TiposEvento, evento_solicitud

    evento_solicitud(
        db, TiposEvento.SOLICITUD_CREADA, nuevo_cotizacion, usuario=current_user,
        estado_nuevo=nuevo_cotizacion.estado,
        datos={k: v for k, v in campos_origen.items() if v},
    )

    from services.origen_cotizacion import contar_solicitud

    contar_solicitud(db, campos_origen, solicitante)

    if config.COBRO_A_SOLICITANTES and wallet is not None and costo_creditos > 0:
        from services.credito_wallet import debitar_atomico

        debitar_atomico(
            db,
            wallet,
            costo_creditos,
            cotizacion_id=nuevo_cotizacion.id,
            descripcion=f"Creación de cotización {cotizacion_data.modalidad}",
        )

    if cobra_tokens:
        db.flush()
        try:
            # Se guarda qué unidad se gastó: si en 72 horas no llegan propuestas,
            # vuelve a ese mismo saldo.
            nuevo_cotizacion.unidad_cobrada = tokens_cotizacion.cobrar(
                db, usuario_id=user_id_str, cotizacion_id=nuevo_cotizacion.id)
        except tokens_cotizacion.SinTokens:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED,
                                detail=tokens_cotizacion.MENSAJE_SIN_TOKENS)
    elif requiere_desbloqueo:
        from services.tier_service import SinPuntosParaDesbloquear, consumir_punto_desbloqueo

        # Se gasta en la misma transacción que crea la cotización: o quedan las
        # dos cosas, o ninguna. La comprobación previa de saldo solo ahorra el
        # trabajo; la garantía real es el UPDATE condicional.
        db.flush()
        try:
            consumir_punto_desbloqueo(db, usuario_id=user_id_str, cotizacion_id=nuevo_cotizacion.id)
        except SinPuntosParaDesbloquear:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_SIN_PUNTOS)

    # Módulos › Publicar sin revisión: se publica ya, con el mismo reparto,
    # plazos y avisos que si el equipo la hubiera aprobado.
    empresas_aviso = None
    if _se_publica_sin_revision(db, nuevo_cotizacion.cotizacion_proveedor_archivo_id):
        try:
            empresas_aviso = _publicar_solicitud(db, nuevo_cotizacion, nuevo_cotizacion.linea_producto)
        except HTTPException:
            # La solicitud ya se escribió (flush) y quizá consumió un token:
            # si no se puede publicar, no queda nada de ella.
            db.rollback()
            raise
        evento_solicitud(
            db, "solicitud_publicar", nuevo_cotizacion, usuario=current_user,
            estado_anterior=EstadoCotizacion.en_revision.value, estado_nuevo=nuevo_cotizacion.estado,
            datos={"sin_revision": True},
        )
    else:
        from services.revision_solicitud import avisar_recibida

        avisar_recibida(db, nuevo_cotizacion)

    from services.tier_service import recalcular_tier_best_effort

    recalcular_tier_best_effort(db, user_id_str)

    db.commit()
    db.refresh(nuevo_cotizacion)
    db.refresh(solicitante)

    if empresas_aviso is not None:
        try:
            _notificar_cotizacion_en_pool(db, cotizacion=nuevo_cotizacion, importadores=empresas_aviso)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("No se pudo notificar la publicación de la solicitud %s", nuevo_cotizacion.id)
    
    return nuevo_cotizacion


def _validar_lugar_recepcion(db: Session, lugar: Optional[str]) -> Optional[str]:
    """«¿Dónde lo recibes?» es una de las opciones que fija el admin (parámetro `lugares_recepcion`).

    Devuelve la opción tal como la escribió el admin, para guardar siempre la misma forma.
    """
    if lugar is None:
        return None
    from services import parametros_importacion as parametros

    opciones = parametros.lista(db, "lugares_recepcion")
    canonica = {o.lower(): o for o in opciones}.get(lugar.lower())
    if canonica is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Elige dónde lo recibes entre: {', '.join(opciones)}.",
        )
    return canonica


def _se_publica_sin_revision(db: Session, adjunto_proveedor_id: Optional[str]) -> bool:
    """Módulos › Publicar sin revisión, salvo que la solicitud traiga la cotización del proveedor.

    Ese archivo puede llevar teléfonos o correos y el filtro de contacto no lee
    archivos: lo sigue mirando una persona antes de compartirlo.
    """
    from services import modulos as modulos_svc

    return not adjunto_proveedor_id and modulos_svc.activo(db, "publicar_sin_revision")


def _publicar_solicitud(db: Session, cotizacion: Cotizacion, categoria: str) -> list:
    """Publica una solicitud: fija categoría y plazo, y la entrega (dirigida) o la reparte (abierta).

    La usan la revisión del equipo («Publicar») y la creación cuando el módulo
    `publicar_sin_revision` está encendido. Las comprobaciones de calidad (foto,
    ciudad, adjunto del proveedor) son del revisor y quedan en `revisar_cotizacion`.
    Devuelve las empresas a las que hay que avisar de una abierta.
    """
    from utils.dias_habiles import fin_dias_habiles

    empresas = []
    if cotizacion.modalidad == "dirigida":
        from services.cupo_cotizaciones import registrar_recepcion

        empresa = db.query(Importador).filter(Importador.id == cotizacion.importador_id).with_for_update().first()
        if not empresa or empresa.estado != "activo":
            raise HTTPException(status_code=409, detail="La importadora elegida ya no está activa.")
        if not categoria_en(categoria, empresa.especialidad_producto):
            raise HTTPException(status_code=409, detail="La categoría no corresponde a la importadora elegida.")
        # El cupo diario se miró al crearla: la dirigida ocupa el del día en que se
        # creó, así que publicarla no lo vuelve a mirar.
    cotizacion.linea_producto = categoria
    cotizacion.fecha_publicacion = datetime.utcnow()
    from services import parametros_importacion as parametros

    cotizacion.fecha_limite_propuestas = fin_dias_habiles(
        cotizacion.fecha_publicacion, parametros.numero(db, "dias_propuestas"),
    )
    cotizacion.estado = EstadoCotizacion.dirigida.value if cotizacion.modalidad == "dirigida" else EstadoCotizacion.abierta.value
    cotizacion.motivo_rechazo = None
    db.flush()
    if cotizacion.modalidad == "dirigida":
        registrar_recepcion(db, importador_id=cotizacion.importador_id, cotizacion_id=cotizacion.id, modalidad="dirigida")
    else:
        from services.matching_service import matching_cotizacion_abierta

        empresas = matching_cotizacion_abierta(
            cotizacion.id, cotizacion.pais_importacion, cotizacion.linea_producto, db, confirmar=False
        )
    return empresas


@router.post("/{cotizacion_id}/revision", response_model=CotizacionResponse)
def revisar_cotizacion(
    cotizacion_id: str, datos: RevisionCotizacionRequest,
    db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin")),
):
    from services.eventos import evento_solicitud
    from services.notificacion_service import crear_notificacion

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    if cotizacion.estado != EstadoCotizacion.en_revision.value:
        raise HTTPException(status_code=409, detail="La solicitud ya no está en revisión.")

    empresas = []
    if datos.accion == "publicar":
        # Basta una referencia: foto o enlace (los mismos con que se puede crear).
        if not (cotizacion.foto_producto or cotizacion.link_referencia) or not cotizacion.ciudad_entrega:
            raise HTTPException(status_code=409, detail="La solicitud necesita una referencia (foto o enlace) y ciudad de entrega; devuélvela para completar.")
        if not cotizacion.lugar_recepcion:
            raise HTTPException(status_code=409, detail="La solicitud no dice dónde lo recibe; devuélvela para completar.")
        if cotizacion.tiene_proveedor is None:
            raise HTTPException(status_code=409, detail="La solicitud debe indicar si tiene proveedor; devuélvela para completar.")
        if cotizacion.tiene_proveedor:
            if not cotizacion.cotizacion_proveedor_archivo_id:
                raise HTTPException(status_code=409, detail="Falta la cotización del proveedor.")
            _validar_adjunto_proveedor(db, cotizacion.cotizacion_proveedor_archivo_id, cotizacion.solicitante_id)
            if not datos.proveedor_revisado:
                raise HTTPException(status_code=409, detail="Revisa el adjunto y confirma que no contiene datos de contacto antes de publicarlo.")
        empresas = _publicar_solicitud(db, cotizacion, datos.categoria)
        titulo, mensaje = "Solicitud publicada", "Tu solicitud fue publicada y ya puede recibir propuestas."
    else:
        cotizacion.estado = EstadoCotizacion.devuelta.value if datos.accion == "devolver" else EstadoCotizacion.rechazada_revision.value
        cotizacion.motivo_rechazo = datos.mensaje
        titulo = "Solicitud devuelta para completar" if datos.accion == "devolver" else "Solicitud rechazada"
        mensaje = datos.mensaje
        if datos.accion == "rechazar":
            # Rechazada por Zarpi no llega a publicarse: lo que costó vuelve al saldo.
            from services.tokens_cotizacion import devolver_unidad

            if devolver_unidad(db, cotizacion, "Rechazada en la revisión de Zarpi"):
                mensaje = f"{mensaje} La solicitud volvió a tu saldo."

    evento_solicitud(
        db, f"solicitud_{datos.accion}", cotizacion, usuario=current_user,
        estado_anterior=EstadoCotizacion.en_revision.value, estado_nuevo=cotizacion.estado,
        motivo_detalle=datos.mensaje, datos={"proveedor_revisado": datos.proveedor_revisado},
    )
    crear_notificacion(
        db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion", titulo=titulo, mensaje=mensaje,
        data={"cotizacion_id": str(cotizacion.id)},
    )
    db.commit()
    db.refresh(cotizacion)

    from services.notificacion_service import _despachar_canales_externos
    _despachar_canales_externos(
        db, usuario_id=cotizacion.solicitante_id, titulo=titulo, mensaje=mensaje,
        enlace_relativo="/cotizaciones", whatsapp=False,
    )
    if datos.accion == "publicar":
        try:
            _notificar_cotizacion_en_pool(db, cotizacion=cotizacion, importadores=empresas)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("No se pudo notificar la publicación de la solicitud %s", cotizacion.id)
    return cotizacion


@router.put("/{cotizacion_id}/reenviar", response_model=CotizacionResponse)
def reenviar_cotizacion(
    cotizacion_id: str, datos: ReenvioCotizacionRequest,
    db: Session = Depends(get_db), current_user: dict = Depends(require_rol("solicitante")),
):
    from services.eventos import evento_solicitud

    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id, Cotizacion.solicitante_id == current_user["user_id"]
    ).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    if cotizacion.estado != EstadoCotizacion.devuelta.value:
        raise HTTPException(status_code=409, detail="Solo puedes reenviar una solicitud devuelta.")
    try:
        cantidad, desde, hasta = validar_cantidad(
            datos.modo_cantidad, datos.cantidad_minima, cotizacion.unidad_cantidad,
            datos.presupuesto_min_cop, datos.presupuesto_max_cop)
        referencias_extra = (
            validar_referencias(datos.referencias_extra, datos.modo_cantidad, cotizacion.unidad_cantidad)
            if datos.referencias_extra is not None else cotizacion.referencias_extra)
        if referencias_extra and datos.modo_cantidad == "presupuesto":
            raise ValueError(MENSAJE_REFERENCIAS_PRESUPUESTO)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    _validar_adjunto_proveedor(db, datos.cotizacion_proveedor_archivo_id, cotizacion.solicitante_id)
    lugar_recepcion = _validar_lugar_recepcion(db, datos.lugar_recepcion)
    if lugar_recepcion:
        cotizacion.lugar_recepcion = lugar_recepcion
    if not cotizacion.lugar_recepcion:
        raise HTTPException(status_code=422, detail="Indica dónde recibes el producto.")
    # Los opcionales solo cambian si vienen: un cliente que no los manda no los borra.
    for campo in ("medidas", "color", "fecha_requerida", "link_referencia", "no_puede_cambiar"):
        if campo in datos.model_fields_set:
            setattr(cotizacion, campo, getattr(datos, campo))
    if not datos.fotos_producto and not cotizacion.link_referencia and cotizacion.origen == "directa":
        raise HTTPException(status_code=422, detail=MENSAJE_SIN_REFERENCIA)
    cotizacion.nombre_producto = datos.nombre_producto
    cotizacion.descripcion_cliente = datos.descripcion_cliente
    cotizacion.cantidad_minima = cantidad
    cotizacion.modo_cantidad = datos.modo_cantidad
    cotizacion.presupuesto_min_cop, cotizacion.presupuesto_max_cop = desde, hasta
    cotizacion.referencias_extra = referencias_extra or None
    cotizacion.fotos_producto = datos.fotos_producto or None
    cotizacion.foto_producto = datos.fotos_producto[0] if datos.fotos_producto else None
    cotizacion.campos_personalizados_valores = _con_ciudad_entrega(cotizacion.campos_personalizados_valores, datos.ciudad_entrega)
    cotizacion.tiene_proveedor = datos.tiene_proveedor
    cotizacion.cotizacion_proveedor_archivo_id = datos.cotizacion_proveedor_archivo_id
    cotizacion.estado = EstadoCotizacion.en_revision.value
    cotizacion.motivo_rechazo = None
    evento_solicitud(
        db, "solicitud_reenviada", cotizacion, usuario=current_user,
        estado_anterior=EstadoCotizacion.devuelta.value, estado_nuevo=cotizacion.estado,
    )
    from services.revision_solicitud import avisar_recibida

    cotizacion.fecha_actualizacion = datetime.utcnow()
    avisar_recibida(db, cotizacion)
    db.commit()
    db.refresh(cotizacion)
    return cotizacion


# ==================== Endpoints de Propuestas (Tarea 2.1) ====================

def _validar_publicada_empresa(cotizacion: Cotizacion):
    if cotizacion.estado in ("en_revision", "devuelta", "rechazada_revision"):
        raise HTTPException(status_code=404, detail="Cotización no encontrada")


def _validar_asignada(cotizacion: Cotizacion, importador_id_str: str, db: Session):
    """Una abierta solo la responde una empresa a la que se le asignó.

    La fuente de verdad es `recepciones_cotizacion` (ver services/asignacion.py),
    no Redis: así la regla es la misma en producción y en desarrollo, y no
    depende de que Redis siga teniendo el reparto.
    """
    _validar_publicada_empresa(cotizacion)
    from services.asignacion import esta_asignada
    from services.cupo_cotizaciones import fue_omitida

    if cotizacion.modalidad != "abierta":
        return
    if fue_omitida(db, importador_id_str, str(cotizacion.id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_OMITIDA_POR_CUPO)
    if not esta_asignada(db, importador_id_str, str(cotizacion.id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_NO_ASIGNADA)


def _validar_cupo_propuestas(db: Session, cotizacion: Cotizacion) -> None:
    """Una abierta recibe hasta `propuestas_por_abierta` propuestas enviadas.

    Un borrador no ocupa cupo: lo ocupa la propuesta al enviarse completa. Con
    `cerrar_cupo_al_elegir` encendido, elegir una propuesta cierra el cupo que quede.
    Quien llama ya bloqueó la fila de la solicitud, así dos envíos a la vez no
    pasan los dos.
    """
    if cotizacion.modalidad != "abierta":
        return
    from services import parametros_importacion as parametros

    if parametros.sino(db, "cerrar_cupo_al_elegir"):
        elegida = db.query(Propuesta.id).filter(
            Propuesta.cotizacion_id == cotizacion.id,
            or_(Propuesta.preaceptada_por_solicitante.is_(True), Propuesta.estado == EstadoPropuesta.aceptada.value),
        ).first()
        if elegida:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MENSAJE_YA_ELIGIO)
    if (cotizacion.propuestas_enviadas or 0) >= parametros.numero(db, "propuestas_por_abierta"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MENSAJE_CUPO_PROPUESTAS_LLENO)


def _avisar_cupo_lleno(db: Session, cotizacion: Cotizacion) -> None:
    """Si con este envío se llenó el cupo, avisa a las demás empresas asignadas que no enviaron."""
    if cotizacion.modalidad != "abierta":
        return
    from services import parametros_importacion as parametros
    from services.asignacion import asignaciones

    db.flush()
    tope = parametros.numero(db, "propuestas_por_abierta")
    if (cotizacion.propuestas_enviadas or 0) != tope:
        return
    enviaron = {
        importador_id for (importador_id,) in db.query(Propuesta.importador_id).filter(
            Propuesta.cotizacion_id == cotizacion.id, Propuesta.estado != EstadoPropuesta.borrador.value,
        )
    }
    for recepcion in asignaciones(db, str(cotizacion.id)):
        if recepcion.importador_id in enviaron:
            continue
        _notificar_empresa(
            db,
            importador_id=recepcion.importador_id,
            tipo="cotizacion",
            titulo="Esta solicitud ya recibió sus propuestas",
            mensaje=(
                f"La solicitud de {cotizacion.nombre_producto} ya recibió las {tope} propuestas que pidió "
                "el comprador. Ya no se pueden enviar más; si tenías un borrador, queda guardado sin enviar."
            ),
            data={"cotizacion_id": str(cotizacion.id), "modalidad": cotizacion.modalidad},
            enlace_relativo="/cotizaciones",
        )


def _validar_congruencia_categoria(cotizacion: Cotizacion, importador_id_str: str, db: Session):
    """
    Una empresa importadora solo puede responder cotizaciones de su propia
    especialidad (ej. una empresa de tecnología no puede responder una
    cotización de alimentos y viceversa). Se aplica tanto a propuestas
    dirigidas como a propuestas sobre cotizaciones abiertas.

    La comparación es tolerante a mayúsculas, tildes, plurales y variantes
    léxicas (`utils.categorias`): el formulario de cotización y el perfil de
    empresa llegaron a ofrecer listas distintas ("Químicos" / "Química"), y con
    igualdad exacta la empresa veía la cotización pero no podía responderla.
    """
    importador_empresa = db.query(Importador).filter(Importador.id == importador_id_str).first()
    especialidades = (importador_empresa.especialidad_producto or []) if importador_empresa else []
    if not categoria_en(cotizacion.linea_producto, especialidades):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"La categoría de la cotización ('{cotizacion.linea_producto}') no es congruente con la "
                f"especialidad de tu empresa. Solo puedes responder cotizaciones de tu(s) especialidad(es)."
            )
        )


# ==================== Notificaciones de negocio (in-app + WhatsApp + correo) ====================

def _cuentas_de_empresa(db: Session, importador_id: Optional[str]) -> List:
    """A quién se le avisa de solicitudes y propuestas: administradores y cotizadores."""
    return permisos_empresa.cuentas_con(db, importador_id, "propuestas")


def _nombre_empresa(db: Session, importador_id: Optional[str]) -> str:
    if not importador_id:
        return "Una empresa importadora"
    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    return empresa.nombre_empresa if empresa else "Una empresa importadora"


def _con_ciudad_entrega(valores: Optional[dict], ciudad: Optional[str]) -> Optional[dict]:
    """La ciudad de entrega va en el JSON de campos con una clave reservada
    (sin columna propia: ver `Cotizacion.ciudad_entrega`)."""
    limpios = {k: v for k, v in (valores or {}).items() if not str(k).startswith("_")}
    ciudad = (ciudad or "").strip()[:100]
    if ciudad:
        limpios[Cotizacion.CLAVE_CIUDAD_ENTREGA] = ciudad
    return limpios or None


def _campos_propuesta(
    db: Session, propuesta: PropuestaCreate, importador_id: str, *, para_enviar: bool = True,
    cotizacion: Optional[Cotizacion] = None,
) -> dict:
    """Precio, tiempo, incoterm y condiciones de la propuesta. Con el formulario
    nuevo los calcula el servidor (services/formulario_propuesta.py). Un borrador
    (`para_enviar=False`) se guarda a medias."""
    from services import formulario_propuesta as formato

    if propuesta.formulario is None and para_enviar and formato.SOLO_FORMATO_UNICO:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=formato.MENSAJE_LINEAS)
    if propuesta.formulario is not None:
        from services.formulario_propuesta import (
            CondicionesPropuestaIncompletas, armar, exigir_completa, revisar_archivos_y_contacto,
            revisar_referencias,
        )

        try:
            revisar_referencias(propuesta.formulario, cotizacion.referencias_extra if cotizacion else None,
                                para_enviar, cotizacion.nombre_producto if cotizacion else None)
            if para_enviar:
                exigir_completa(propuesta.formulario)
            revisar_archivos_y_contacto(db, propuesta.formulario, importador_id)
            return armar(db, propuesta.formulario, importador_id)
        except CondicionesPropuestaIncompletas as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return {
        "precio_ofrecido_usd": propuesta.precio_ofrecido_usd,
        "tiempo_estimado_entrega": propuesta.tiempo_estimado_entrega,
        "incoterm": propuesta.incoterm,
        "condiciones_adicionales": propuesta.condiciones_adicionales,
        "cantidad": propuesta.cantidad,
        "moq_unit": propuesta.moq_unit,
    }


def _notificar_propuesta_enviada(
    db: Session, *, cotizacion: Cotizacion, propuesta: Propuesta, titulo: str = "Nueva propuesta recibida",
) -> None:
    """Avisa al solicitante de que recibió una propuesta, con su precio puesto en bodega."""
    from services.formulario_propuesta import precio_en_bodega
    from services.notificacion_service import notificar

    importador_id = propuesta.importador_id
    precio = precio_en_bodega(propuesta.condiciones_adicionales)
    notificar(
        db,
        usuario_id=cotizacion.solicitante_id,
        tipo="propuesta",
        titulo=titulo,
        mensaje=(
            f"{_nombre_empresa(db, importador_id)} respondió tu cotización "
            f"de {cotizacion.nombre_producto}{f': {precio}' if precio else ''}."
        ),
        data={"cotizacion_id": str(cotizacion.id), "importador_id": importador_id},
        enlace_relativo="/cotizaciones",
    )


def _notificar_empresa(
    db: Session,
    *,
    importador_id: Optional[str],
    tipo: str,
    titulo: str,
    mensaje: str,
    data: Optional[dict] = None,
    enlace_relativo: str = "",
    solo_usuario_id: Optional[str] = None,
) -> None:
    """Avisa a la empresa. Si hay un responsable asignado, solo a él."""
    from services.notificacion_service import notificar

    if solo_usuario_id:
        notificar(
            db,
            usuario_id=solo_usuario_id,
            tipo=tipo,
            titulo=titulo,
            mensaje=mensaje,
            data=data,
            enlace_relativo=enlace_relativo,
        )
        return

    for cuenta in _cuentas_de_empresa(db, importador_id):
        notificar(
            db,
            usuario_id=str(cuenta.id),
            tipo=tipo,
            titulo=titulo,
            mensaje=mensaje,
            data=data,
            enlace_relativo=enlace_relativo,
        )


def _notificar_cotizacion_en_pool(db: Session, *, cotizacion: Cotizacion, importadores: List) -> None:
    """Avisa a las empresas que pueden responder una cotización recién creada."""
    destino = [str(imp.id) for imp in importadores] if importadores else []
    if cotizacion.modalidad == "dirigida" and cotizacion.importador_id:
        destino = [str(cotizacion.importador_id)]

    from utils.contacto_prohibido import contiene_contacto

    etiqueta = "dirigida a tu empresa" if cotizacion.modalidad == "dirigida" else "abierta que encaja con tu especialidad"
    producto = cotizacion.nombre_producto
    if contiene_contacto(producto):
        producto = "producto con información reservada"
    for importador_id in destino:
        _notificar_empresa(
            db,
            importador_id=importador_id,
            tipo="cotizacion",
            titulo="Tienes una nueva solicitud de cotización",
            mensaje=f"Cotización {etiqueta}: {producto}.",
            data={"cotizacion_id": str(cotizacion.id), "modalidad": cotizacion.modalidad},
            enlace_relativo="/cotizaciones",
        )


@propuestas_router.post("", response_model=PropuestaResponse, status_code=status.HTTP_201_CREATED)
async def enviar_propuesta(
    propuesta: PropuestaCreate,
    current_user: dict = Depends(requiere("propuestas")),
    db: Session = Depends(get_db)
):
    """
    Enviar una propuesta directamente (sin pasar por borrador). La envían los
    administradores y los cotizadores de la empresa.
    
    - **cotizacion_id**: ID de la cotización a la que responde
    - **precio_ofrecido_usd**: Precio ofrecido por el importador
    - **tiempo_estimado_entrega**: Tiempo estimado (ej: "45 días")
    - **incoterm**: Incoterm propuesto (FOB, CIF, EXW, DDP, etc.)
    - **condiciones_adicionales**: Condiciones adicionales (opcional)
    
    Validaciones:
    1. La cotización debe existir y estar abierta a propuestas (abierta/propuestas_recibidas) o dirigida a tu empresa
    2. Si es abierta: la solicitud debe estar asignada a tu empresa
    3. La categoría de la cotización debe ser congruente con la especialidad de tu empresa
    4. El importador no puede enviar más de una propuesta por cotización
    """
    from uuid import UUID as PyUUID, uuid4
    
    user_id_str = str(PyUUID(current_user["user_id"]))  # Convertir a string para SQLite

    # La propuesta se registra a nombre de la empresa (Importador.id), no de la
    # cuenta de usuario que la envía, para que sea visible/consistente sin importar
    # qué cuenta (siempre la dueña, según reglas de negocio) la haya enviado.
    importador_id_str = current_user.get("importador_id")
    if not importador_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta no está asociada a ninguna empresa importadora"
        )
    
    # 1. Verificar que la cotización existe y está abierta a propuestas (o es dirigida a esta empresa)
    try:
        cotizacion_id_str = str(PyUUID(propuesta.cotizacion_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de cotización inválido"
        )
    
    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id_str,
        Cotizacion.estado.in_(["abierta", "propuestas_recibidas", "dirigida"])
    ).with_for_update().first()
    
    if not cotizacion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cotización no encontrada o no está abierta a propuestas"
        )

    from services.plazo_solicitud import vencio_recepcion
    if vencio_recepcion(cotizacion, datetime.utcnow()):
        raise HTTPException(status_code=409, detail="El plazo para enviar propuestas terminó.")

    if cotizacion.modalidad == "dirigida":
        if cotizacion.importador_id != importador_id_str:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Esta cotización no está dirigida a tu empresa"
            )
    # 2. En las abiertas, la solicitud tiene que estar asignada a la empresa
    # (lo comprueba `_validar_asignada`, abajo).
    # 2.5. Congruencia de categoría: la especialidad de la empresa debe incluir la línea de producto solicitada
    _validar_asignada(cotizacion, importador_id_str, db)
    _validar_congruencia_categoria(cotizacion, importador_id_str, db)
    # 2.6. Cupo de propuestas de la abierta (la fila ya está bloqueada).
    _validar_cupo_propuestas(db, cotizacion)

    # 3. Verificar que el importador no ha enviado ya una propuesta a esta cotización
    propuesta_existente = db.query(Propuesta).filter(
        Propuesta.cotizacion_id == cotizacion_id_str,
        Propuesta.importador_id == importador_id_str
    ).first()
    
    if propuesta_existente:
        # Distinguir el borrador de un asesor de una propuesta ya enviada: decir
        # "ya has enviado una propuesta" cuando lo que hay es un borrador ajeno
        # dejaba al dueño sin entender qué hacer (el camino es revisarlo y
        # enviarlo con POST /propuestas/{id}/enviar).
        if propuesta_existente.estado == EstadoPropuesta.borrador.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Tu empresa ya tiene un borrador de propuesta para esta cotización. "
                    "Revísalo y envíalo desde el panel en lugar de crear otro."
                )
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya has enviado una propuesta a esta cotización"
        )

    # 3.5. Quien la envía queda como responsable de la cotización que acaba de responder.
    # Sin esto la cotización seguía con `asesor_asignado_id` NULL y por tanto
    # visible en `GET /cotizaciones/pool-empresa`, y los avisos del comprador
    # llegaban a alguien que no escribió la propuesta.
    if not cotizacion.asesor_asignado_id:
        cotizacion.asesor_asignado_id = user_id_str

    # 4. Crear nueva propuesta en la base de datos
    nueva_propuesta = Propuesta(
        id=str(uuid4()),  # Convertir a string para SQLite
        cotizacion_id=cotizacion_id_str,
        importador_id=importador_id_str,
        **_campos_propuesta(db, propuesta, importador_id_str, cotizacion=cotizacion),
        estado=EstadoPropuesta.pendiente,
        creado_por_usuario_id=user_id_str,
        enviada_por_usuario_id=user_id_str,
    )
    db.add(nueva_propuesta)

    from services.eventos import TiposEvento, evento_propuesta

    evento_propuesta(
        db, TiposEvento.PROPUESTA_ENVIADA, nueva_propuesta, cotizacion, usuario=current_user,
        estado_nuevo=EstadoPropuesta.pendiente.value,
    )

    # 5. Actualizar estado de la cotización a "propuestas_recibidas" al recibir la primera propuesta
    # (aplica a abierta Y dirigida; sin esto, negociar/aceptar falla en dirigidas).
    if cotizacion.estado in ("abierta", "dirigida", EstadoCotizacion.abierta.value, EstadoCotizacion.dirigida.value):
        cotizacion.estado = EstadoCotizacion.propuestas_recibidas
    
    # 6. Confirmar en una única transacción atómica (ACID). La restricción única
    # unique_propuesta_cotizacion_importador es la garantía real contra condiciones
    # de carrera cuando dos solicitudes concurrentes pasan el check del paso 3 a la vez.
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ya has enviado una propuesta a esta cotización"
        )
    db.refresh(nueva_propuesta)

    # El aviso va después del commit: en la carrera por la restricción única se
    # hace rollback, y no debe salir un correo por una propuesta que no existe.
    try:
        _notificar_propuesta_enviada(db, cotizacion=cotizacion, propuesta=nueva_propuesta)
        _avisar_cupo_lleno(db, cotizacion)
        db.commit()
    except Exception:
        db.rollback()
        logger.warning("No se pudo notificar la propuesta enviada de %s", importador_id_str)

    # 7. Actualizar estado en Redis (best-effort, después de confirmar en la base de datos).
    # Si Redis falla aquí ya no se debe revertir la propuesta, que ya quedó persistida en MySQL/SQLite.
    if config.redis_client:
        try:
            config.redis_client.hset(f"cotizacion_abierta:{cotizacion_id_str}", importador_id_str, "respondido")
            config.redis_client.incr(f"cotizacion_abierta:{cotizacion_id_str}:respuestas")
        except Exception:
            logger.warning("No se pudo actualizar el estado de matching en Redis para %s", cotizacion_id_str)
    
    return PropuestaResponse(
        id=str(nueva_propuesta.id),
        cotizacion_id=propuesta.cotizacion_id,
        importador_id=importador_id_str,
        precio_ofrecido_usd=nueva_propuesta.precio_ofrecido_usd,
        tiempo_estimado_entrega=nueva_propuesta.tiempo_estimado_entrega,
        incoterm=nueva_propuesta.incoterm,
        condiciones_adicionales=nueva_propuesta.condiciones_adicionales,
        estado=nueva_propuesta.estado.value if isinstance(nueva_propuesta.estado, EstadoPropuesta) else nueva_propuesta.estado,
        creado_por_usuario_id=nueva_propuesta.creado_por_usuario_id,
        cantidad=nueva_propuesta.cantidad,
        moq_unit=nueva_propuesta.moq_unit,
        fecha_envio=nueva_propuesta.fecha_envio,
        contacto_asesor=nueva_propuesta.contacto_asesor
    )

# ==================== Borrador y envío de propuestas ====================

@propuestas_router.post("/borrador", response_model=PropuestaResponse, status_code=status.HTTP_201_CREATED)
async def crear_borrador_propuesta(
    propuesta: PropuestaCreate,
    current_user: dict = Depends(requiere("propuestas")),
    db: Session = Depends(get_db)
):
    """
    Redacta un borrador de propuesta para una cotización de la empresa.

    Lo redacta un administrador o un cotizador, sobre cualquier solicitud de la
    empresa. No es visible para el comprador hasta que se envíe
    (`POST /propuestas/{id}/enviar`).
    """
    from uuid import UUID as PyUUID, uuid4

    user_id_str = str(PyUUID(current_user["user_id"]))
    importador_id_str = current_user.get("importador_id")
    if not importador_id_str:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La cuenta no está asociada a ninguna empresa importadora")

    try:
        cotizacion_id_str = str(PyUUID(propuesta.cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de cotización inválido")

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    if cotizacion.modalidad == "dirigida" and cotizacion.importador_id != importador_id_str:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cotización no está dirigida a tu empresa"
        )
    # Si nadie la llevaba, quien redacta queda como responsable y sale del pool.
    if not cotizacion.asesor_asignado_id:
        cotizacion.asesor_asignado_id = user_id_str

    _validar_asignada(cotizacion, importador_id_str, db)

    propuesta_existente = db.query(Propuesta).filter(
        Propuesta.cotizacion_id == cotizacion_id_str,
        Propuesta.importador_id == importador_id_str
    ).first()
    if propuesta_existente:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ya existe una propuesta (borrador o enviada) de tu empresa para esta cotización")

    nuevo_borrador = Propuesta(
        id=str(uuid4()),
        cotizacion_id=cotizacion_id_str,
        importador_id=importador_id_str,
        **_campos_propuesta(db, propuesta, importador_id_str, para_enviar=False, cotizacion=cotizacion),
        estado=EstadoPropuesta.borrador,
        creado_por_usuario_id=user_id_str
    )
    db.add(nuevo_borrador)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ya existe una propuesta de tu empresa para esta cotización")
    db.refresh(nuevo_borrador)

    return nuevo_borrador


@propuestas_router.put("/{propuesta_id}", response_model=PropuestaResponse)
async def editar_propuesta(
    propuesta_id: str,
    propuesta: PropuestaCreate,
    current_user: dict = Depends(requiere("propuestas")),
    db: Session = Depends(get_db)
):
    """
    Edita una propuesta propia (de tu empresa) mientras siga en borrador, o ya
    enviada (`pendiente`) para reflejar ajustes negociados por chat con el
    solicitante. No se puede editar una propuesta ya aceptada o rechazada.
    """
    from uuid import UUID as PyUUID

    try:
        propuesta_id_str = str(PyUUID(propuesta_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propuesta no encontrada")

    propuesta_db = db.query(Propuesta).filter(Propuesta.id == propuesta_id_str).first()
    if not propuesta_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propuesta no encontrada")

    if propuesta_db.importador_id != current_user.get("importador_id"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado sobre esta propuesta")

    db.query(Cotizacion).filter(Cotizacion.id == propuesta_db.cotizacion_id).with_for_update().first()
    db.refresh(propuesta_db, with_for_update=True)
    if propuesta_db.estado not in (EstadoPropuesta.borrador.value, EstadoPropuesta.pendiente.value):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Solo se puede editar una propuesta en borrador o pendiente")

    # Elegida y esperando confirmación, la empresa puede actualizar el precio (por
    # ejemplo, para la cantidad que pidió el comprador): la elección se retira y el
    # comprador ve la versión nueva marcada y vuelve a elegirla.
    era_elegida = bool(propuesta_db.preaceptada_por_solicitante)

    campos = _campos_propuesta(
        db, propuesta, propuesta_db.importador_id,
        para_enviar=propuesta_db.estado != EstadoPropuesta.borrador.value,
        cotizacion=propuesta_db.cotizacion,
    )
    version_anterior = None
    if propuesta_db.estado == EstadoPropuesta.pendiente.value:
        version_anterior = _version_anterior(propuesta_db)
    propuesta_db.precio_ofrecido_usd = campos["precio_ofrecido_usd"]
    propuesta_db.tiempo_estimado_entrega = campos["tiempo_estimado_entrega"]
    propuesta_db.incoterm = campos["incoterm"]
    propuesta_db.condiciones_adicionales = campos["condiciones_adicionales"]
    if campos["cantidad"] is not None:
        propuesta_db.cantidad = campos["cantidad"]
    propuesta_db.moq_unit = campos["moq_unit"]
    propuesta_db.creado_por_usuario_id = str(PyUUID(current_user["user_id"]))
    # Una edición reinicia la pre-aceptación mutua: cualquier cambio debe volver a confirmarse
    propuesta_db.preaceptada_por_solicitante = False
    propuesta_db.preaceptada_por_empresa = False
    propuesta_db.elegida_en = None
    propuesta_db.confirmar_hasta = None
    propuesta_db.version_elegida = None

    # Solo cuenta para la bitácora lo que ve el cliente: retocar un borrador no
    # cambia nada del negocio todavía.
    if propuesta_db.estado == EstadoPropuesta.pendiente.value:
        # El comprador ya la tenía delante: se lleva la cuenta para poder
        # decirle que lo que compara no es la oferta que llegó.
        propuesta_db.revisiones = (propuesta_db.revisiones or 0) + 1
        propuesta_db.fecha_modificacion = datetime.utcnow()

        from services.eventos import TiposEvento, evento_propuesta

        cotizacion = db.query(Cotizacion).filter(Cotizacion.id == propuesta_db.cotizacion_id).first()
        if cotizacion is not None:
            evento_propuesta(
                db, TiposEvento.PROPUESTA_EDITADA, propuesta_db, cotizacion, usuario=current_user,
                estado_nuevo=EstadoPropuesta.pendiente.value,
                datos={"version_anterior": version_anterior},
            )
            if propuesta_db.actualizacion_pedida_en:
                propuesta_db.actualizacion_pedida_en = None
                propuesta_db.cantidad_pedida = None
                _notificar_propuesta_enviada(
                    db, cotizacion=cotizacion, propuesta=propuesta_db, titulo="Actualizaron la propuesta que pediste",
                )
            elif era_elegida:
                cotizacion.motivo_eleccion = None
                cotizacion.motivo_eleccion_detalle = None
                _notificar_propuesta_enviada(
                    db, cotizacion=cotizacion, propuesta=propuesta_db,
                    titulo="Actualizaron el precio de la propuesta que elegiste",
                )

    db.commit()
    db.refresh(propuesta_db)

    return propuesta_db


def _version_anterior(propuesta: Propuesta) -> dict:
    """La versión que se reemplaza, como la guarda el evento `propuesta_editada`."""
    return {
        "version": (propuesta.revisiones or 0) + 1,
        "precio_ofrecido_usd": propuesta.precio_ofrecido_usd,
        "tiempo_estimado_entrega": propuesta.tiempo_estimado_entrega,
        "incoterm": propuesta.incoterm,
        "condiciones_adicionales": propuesta.condiciones_adicionales,
        "cantidad": propuesta.cantidad,
        "moq_unit": propuesta.moq_unit,
        "creado_por_usuario_id": propuesta.creado_por_usuario_id,
        "fecha_envio": propuesta.fecha_envio.isoformat() if propuesta.fecha_envio else None,
        "fecha_modificacion": propuesta.fecha_modificacion.isoformat() if propuesta.fecha_modificacion else None,
    }


def _cantidades(cantidad: float) -> str:
    return f"{cantidad:,.0f}".replace(",", ".") if float(cantidad).is_integer() else f"{cantidad:g}"


def _cambiar_cantidad(db: Session, propuesta: Propuesta, cotizacion: Cotizacion, cantidad: Optional[float],
                      usuario: dict, cantidades: Optional[dict] = None) -> None:
    """El comprador elige otra cantidad: la propuesta pasa a una versión nueva con el
    precio del escalón que le toca. Lo de la operación (anticipo, comisión, etapas,
    empaque) sale de esa versión."""
    from services import formulario_propuesta as fp
    from services.eventos import TiposEvento, evento_propuesta

    datos = fp.leer(propuesta.condiciones_adicionales)
    if not datos or not (datos.get("formulario") or {}).get("lineas"):
        raise HTTPException(status_code=409, detail="Esta propuesta no permite cambiar la cantidad.")
    formulario = datos["formulario"]
    cantidad = formulario.get("cantidad") if cantidad is None else cantidad
    referencias = {r["ref_id"]: r for r in formulario.get("referencias") or [] if not r.get("no_la_trabajo")}
    cambios = {k: v for k, v in (cantidades or {}).items() if v != (referencias.get(k) or {}).get("cantidad")}
    if any(not float(c).is_integer() for c in [cantidad, *cambios.values()]):
        raise HTTPException(status_code=422, detail="La cantidad en unidades debe ser un número entero.")
    if cantidad == formulario.get("cantidad") and not cambios:
        return
    desde, hasta = fp.rango_de_cantidad(formulario)
    if not desde <= cantidad <= hasta:
        raise HTTPException(
            status_code=409,
            detail=f"Esta propuesta va de {_cantidades(desde)} a {_cantidades(hasta)} unidades. Pide el precio para {_cantidades(cantidad)}.",
        )
    for ref_id, nueva in cambios.items():
        if ref_id not in referencias:
            raise HTTPException(status_code=422, detail=fp.MENSAJE_REF_FALTA)
        r_desde, r_hasta = fp.rango_de_referencia(referencias[ref_id])
        if not r_desde <= nueva <= r_hasta:
            raise HTTPException(status_code=409, detail=fp.MENSAJE_REF_RANGO.format(
                desde=_cantidades(r_desde), hasta=_cantidades(r_hasta)))
    anterior = _version_anterior(propuesta)
    nuevos = fp.con_cantidad(datos, cantidad, cambios)
    nuevos["cantidad_del_comprador"] = cantidad
    if cambios or datos.get("cantidades_del_comprador"):
        nuevos["cantidades_del_comprador"] = {**(datos.get("cantidades_del_comprador") or {}), **cambios}
    propuesta.condiciones_adicionales = json.dumps(nuevos, ensure_ascii=False)
    propuesta.cantidad = cantidad
    if nuevos["totales"].get("total_usd"):
        propuesta.precio_ofrecido_usd = nuevos["totales"]["total_usd"]
    propuesta.revisiones = (propuesta.revisiones or 0) + 1
    propuesta.fecha_modificacion = datetime.utcnow()
    propuesta.cantidad_pedida = None
    evento_propuesta(
        db, TiposEvento.PROPUESTA_EDITADA, propuesta, cotizacion, usuario=usuario,
        estado_nuevo=EstadoPropuesta.pendiente.value,
        datos={"version_anterior": anterior, "por": "comprador",
               "cantidad": {"antes": anterior["cantidad"], "ahora": cantidad}},
    )


@propuestas_router.post("/{propuesta_id}/pedir-actualizacion", response_model=dict)
def pedir_actualizacion_propuesta(
    propuesta_id: str,
    datos: Optional[PedirActualizacionRequest] = Body(None),
    current_user: dict = Depends(require_rol("solicitante")),
    db: Session = Depends(get_db),
):
    """El comprador pide un precio nuevo de una propuesta vencida, o el precio para una
    cantidad fuera de sus escalones. Repetirlo no avisa dos veces."""
    from services.formulario_propuesta import leer, rango_de_cantidad, vencio_el

    propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id).with_for_update().first()
    cotizacion = propuesta.cotizacion if propuesta else None
    if (cotizacion is None or cotizacion.solicitante_id != current_user["user_id"]
            or propuesta.estado == EstadoPropuesta.borrador.value):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    if (propuesta.estado != EstadoPropuesta.pendiente.value or propuesta.preaceptada_por_solicitante
            or cotizacion.estado != EstadoCotizacion.propuestas_recibidas.value):
        raise HTTPException(status_code=409, detail="Esta propuesta ya no se puede actualizar.")
    cantidad = datos.cantidad if datos else None
    if cantidad is not None:
        formulario = (leer(propuesta.condiciones_adicionales) or {}).get("formulario") or {}
        if not formulario.get("lineas"):
            raise HTTPException(status_code=409, detail="Esta propuesta no permite cambiar la cantidad.")
        if not float(cantidad).is_integer():
            raise HTTPException(status_code=422, detail="La cantidad en unidades debe ser un número entero.")
        desde, hasta = rango_de_cantidad(formulario)
        if desde <= cantidad <= hasta and vencio_el(propuesta.condiciones_adicionales) is None:
            raise HTTPException(status_code=409, detail="Esa cantidad ya tiene precio en la propuesta: puedes elegirla.")
        if propuesta.cantidad_pedida != cantidad:
            propuesta.cantidad_pedida = cantidad
            propuesta.actualizacion_pedida_en = datetime.utcnow()
            _notificar_empresa(
                db, importador_id=propuesta.importador_id, tipo="propuesta",
                titulo=f"Te piden precio para {_cantidades(cantidad)} unidades",
                mensaje=(f"El comprador de {cotizacion.nombre_producto} quiere {_cantidades(cantidad)} unidades, "
                         "fuera de los escalones de tu propuesta. Actualiza la misma propuesta con ese precio."),
                data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id), "cantidad": cantidad},
                enlace_relativo="/cotizaciones",
            )
        db.commit()
        return {"success": True, "actualizacion_pedida_en": propuesta.actualizacion_pedida_en,
                "cantidad_pedida": propuesta.cantidad_pedida}
    if vencio_el(propuesta.condiciones_adicionales) is None:
        raise HTTPException(status_code=409, detail="Esta propuesta sigue vigente: puedes elegirla.")
    if propuesta.actualizacion_pedida_en is None:
        propuesta.actualizacion_pedida_en = datetime.utcnow()
        _notificar_empresa(
            db, importador_id=propuesta.importador_id, tipo="propuesta",
            titulo="Te piden actualizar una propuesta",
            mensaje=(f"Tu propuesta de {cotizacion.nombre_producto} venció y el comprador quiere el precio nuevo. "
                     "Edítala y envíasela."),
            data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
            enlace_relativo="/cotizaciones",
        )
    db.commit()
    return {"success": True, "actualizacion_pedida_en": propuesta.actualizacion_pedida_en,
            "cantidad_pedida": propuesta.cantidad_pedida}


@propuestas_router.get("/{propuesta_id}/versiones", response_model=List[PropuestaVersionResponse])
def versiones_propuesta(
    propuesta_id: str,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """La propuesta actual y las versiones anteriores a cada edición, de la más nueva a la más vieja.

    Las anteriores salen de los eventos `propuesta_editada` (`datos.version_anterior`).
    Lo ve el comprador dueño (si no es borrador), la empresa que la envió y el admin.
    Las condiciones pasan por la misma proyección por rol que la propuesta: el
    comprador nunca recibe el desglose privado de la empresa.
    """
    from models.evento import Evento
    from services.eventos import TiposEvento

    propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id).first()
    if not propuesta:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    rol = current_user["rol"]
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == propuesta.cotizacion_id).first()
    comprador = (
        rol == "solicitante" and cotizacion is not None and cotizacion.solicitante_id == current_user["user_id"]
        and propuesta.estado != EstadoPropuesta.borrador.value
    )
    empresa = rol in ("importador", "asesor") and current_user.get("importador_id") == propuesta.importador_id
    if not (comprador or empresa or rol == "admin"):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")

    ediciones = db.query(Evento).filter(
        Evento.propuesta_id == propuesta.id, Evento.tipo == TiposEvento.PROPUESTA_EDITADA,
    ).order_by(Evento.fecha.asc()).all()

    versiones: List[PropuestaVersionResponse] = []
    vigente_desde = propuesta.fecha_envio
    for indice, evento in enumerate(ediciones, start=1):
        anterior = (evento.datos or {}).get("version_anterior") or {}
        if not anterior:
            continue
        numero = int(anterior.get("version") or indice)
        versiones.append(PropuestaVersionResponse(
            version=numero,
            actual=False,
            elegida=False,
            precio_ofrecido_usd=anterior.get("precio_ofrecido_usd"),
            tiempo_estimado_entrega=anterior.get("tiempo_estimado_entrega"),
            condiciones_adicionales=proyectar_condiciones_adicionales(anterior.get("condiciones_adicionales"), rol),
            cantidad=anterior.get("cantidad"),
            moq_unit=anterior.get("moq_unit"),
            vigente_desde=vigente_desde,
            vigente_hasta=evento.fecha,
        ))
        vigente_desde = evento.fecha
    actual = (propuesta.revisiones or 0) + 1
    versiones.append(PropuestaVersionResponse(
        version=actual,
        actual=True,
        elegida=False,
        precio_ofrecido_usd=propuesta.precio_ofrecido_usd,
        tiempo_estimado_entrega=propuesta.tiempo_estimado_entrega,
        condiciones_adicionales=proyectar_condiciones_adicionales(propuesta.condiciones_adicionales, rol),
        cantidad=propuesta.cantidad,
        moq_unit=propuesta.moq_unit,
        # La última edición (o el envío): así cada versión empieza donde terminó la anterior.
        vigente_desde=vigente_desde,
    ))
    if propuesta.version_elegida:
        for version in versiones:
            version.elegida = version.version == propuesta.version_elegida
    return list(reversed(versiones))


@propuestas_router.post("/{propuesta_id}/enviar", response_model=PropuestaResponse)
async def enviar_borrador_propuesta(
    propuesta_id: str,
    current_user: dict = Depends(requiere("propuestas")),
    db: Session = Depends(get_db)
):
    """
    Envía al comprador un borrador de la empresa, lo haya redactado quien lo
    haya redactado, previa validación de congruencia de categoría. A partir de
    aquí la propuesta es visible para el comprador.
    """
    from uuid import UUID as PyUUID

    try:
        propuesta_id_str = str(PyUUID(propuesta_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propuesta no encontrada")

    propuesta_db = db.query(Propuesta).filter(Propuesta.id == propuesta_id_str).first()
    if not propuesta_db:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propuesta no encontrada")

    if propuesta_db.importador_id != current_user.get("importador_id"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado sobre esta propuesta")

    if propuesta_db.estado != EstadoPropuesta.borrador.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Solo se puede enviar una propuesta en estado borrador")

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == propuesta_db.cotizacion_id).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    db.refresh(propuesta_db, with_for_update=True)
    if propuesta_db.estado != EstadoPropuesta.borrador.value:
        raise HTTPException(status_code=400, detail="Solo se puede enviar una propuesta en estado borrador")
    from services.plazo_solicitud import vencio_recepcion
    if cotizacion.estado not in ("abierta", "dirigida", "propuestas_recibidas") or vencio_recepcion(cotizacion, datetime.utcnow()):
        raise HTTPException(status_code=409, detail="El plazo para enviar propuestas terminó.")

    _validar_asignada(cotizacion, propuesta_db.importador_id, db)
    _validar_congruencia_categoria(cotizacion, propuesta_db.importador_id, db)
    _validar_cupo_propuestas(db, cotizacion)

    # Un borrador se guarda a medias; al comprador no le llega sin estar completo.
    from services import formulario_propuesta as formato
    from services.formulario_propuesta import falta_para_enviar, leer, renovar_vigencia

    datos_borrador = leer(propuesta_db.condiciones_adicionales)
    falta = None
    if datos_borrador or formato.SOLO_FORMATO_UNICO:
        falta = falta_para_enviar((datos_borrador or {}).get("formulario") or {})
    if falta:
        raise HTTPException(status_code=422, detail=falta)
    propuesta_db.condiciones_adicionales = renovar_vigencia(propuesta_db.condiciones_adicionales)

    propuesta_db.estado = EstadoPropuesta.pendiente
    # La fecha que cuenta es la del envío al cliente, no la del borrador.
    propuesta_db.fecha_envio = datetime.utcnow()
    propuesta_db.enviada_por_usuario_id = str(current_user["user_id"])
    if cotizacion.estado in ("abierta", "dirigida", EstadoCotizacion.abierta.value, EstadoCotizacion.dirigida.value):
        cotizacion.estado = EstadoCotizacion.propuestas_recibidas

    from services.eventos import TiposEvento, evento_propuesta

    evento_propuesta(
        db, TiposEvento.PROPUESTA_ENVIADA, propuesta_db, cotizacion, usuario=current_user,
        estado_anterior=EstadoPropuesta.borrador.value, estado_nuevo=EstadoPropuesta.pendiente.value,
        datos={"desde_borrador": True},
    )

    _notificar_propuesta_enviada(db, cotizacion=cotizacion, propuesta=propuesta_db)
    _avisar_cupo_lleno(db, cotizacion)

    db.commit()
    db.refresh(propuesta_db)

    if config.redis_client and cotizacion.modalidad == "abierta":
        try:
            config.redis_client.hset(f"cotizacion_abierta:{cotizacion.id}", propuesta_db.importador_id, "respondido")
            config.redis_client.incr(f"cotizacion_abierta:{cotizacion.id}:respuestas")
        except Exception:
            logger.warning("No se pudo actualizar el estado de matching en Redis para %s", cotizacion.id)

    return propuesta_db

def _resumen_empresas(db: Session, importador_ids: List[str]) -> dict:
    """Nombre y cumplimiento de cada empresa, para el comparador del comprador."""
    from models.orden import Orden
    from models.resena import ResenaImportador

    ids = list({str(i) for i in importador_ids if i})
    if not ids:
        return {}
    resenas = dict(db.query(ResenaImportador.importador_id, func.count(ResenaImportador.id)).filter(
        ResenaImportador.importador_id.in_(ids)
    ).group_by(ResenaImportador.importador_id).all())
    from models.orden import ESTADOS_ENTREGADOS, ESTADOS_FINALES

    entregados = dict(db.query(Orden.importador_id, func.count(Orden.id)).filter(
        Orden.importador_id.in_(ids), Orden.estado.in_(ESTADOS_ENTREGADOS)
    ).group_by(Orden.importador_id).all())
    en_curso = dict(db.query(Orden.importador_id, func.count(Orden.id)).filter(
        Orden.importador_id.in_(ids), Orden.estado.notin_(ESTADOS_FINALES)
    ).group_by(Orden.importador_id).all())
    from services.perfil_confianza import confianza_por_importador

    empresas = db.query(Importador).filter(Importador.id.in_(ids)).all()
    confianza = confianza_por_importador(db, empresas)
    return {
        str(e.id): {
            "importador_id": str(e.id),
            "nombre_empresa": e.nombre_empresa,
            "logo_url": e.logo_url,
            "verificado": bool(e.verificado),
            "calificacion_promedio": float(e.calificacion_promedio or 0),
            "total_resenas": int(resenas.get(str(e.id), 0)),
            "pedidos_entregados": int(entregados.get(str(e.id), 0)),
            "pedidos_en_curso": int(en_curso.get(str(e.id), 0)),
            "confianza": confianza.get(str(e.id)),
        }
        for e in empresas
    }


@router.get("/{cotizacion_id}/propuestas", response_model=List[PropuestaResponse])
async def listar_propuestas(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Listar las propuestas de una cotización.

    - **solicitante** dueño de la cotización: ve todas las propuestas enviadas
      por las empresas (los borradores en redacción siguen ocultos).
    - **empresa** (dueño o asesor): ve **solo las propuestas de su propia
      empresa**, incluidos sus borradores. Antes recibía un 403 aquí y no tenía
      forma de consultar por API lo que ella misma había enviado.

    - **cotizacion_id**: ID de la cotización (UUID)
    """
    from uuid import UUID as PyUUID

    user_id_str = str(PyUUID(current_user["user_id"]))  # Convertir a string para SQLite
    rol = current_user["rol"]

    if rol not in ("solicitante", "importador", "asesor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para ver las propuestas de esta cotización"
        )

    try:
        cotizacion_id_str = str(PyUUID(cotizacion_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de cotización inválido"
        )

    consulta = db.query(Propuesta).filter(Propuesta.cotizacion_id == cotizacion_id_str)

    if rol == "solicitante":
        # Verificar que el solicitante es el dueño de la cotización
        cotizacion = db.query(Cotizacion).filter(
            Cotizacion.id == cotizacion_id_str,
            Cotizacion.solicitante_id == user_id_str
        ).first()
        if not cotizacion:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cotización no encontrada"
            )
        # Los borradores en redacción del asesor no se muestran hasta que la
        # empresa los envía.
        consulta = consulta.filter(Propuesta.estado != EstadoPropuesta.borrador.value)
    else:
        importador_id_str = current_user.get("importador_id")
        if not importador_id_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La cuenta no está asociada a ninguna empresa importadora"
            )
        cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
        if not cotizacion:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cotización no encontrada"
            )
        # Nunca se exponen las propuestas de la competencia en una cotización abierta.
        consulta = consulta.filter(Propuesta.importador_id == importador_id_str)

    # Orden de llegada, nunca por precio: el comparador muestra precio, plazo,
    # lo que incluye y el cumplimiento al mismo nivel.
    propuestas = consulta.order_by(Propuesta.fecha_envio.asc()).all()
    empresas = _resumen_empresas(db, [p.importador_id for p in propuestas]) if rol == "solicitante" else {}
    quienes = {}
    if rol in ("importador", "asesor"):
        quienes = permisos_empresa.nombres_de(
            db, current_user.get("importador_id"), [p.enviada_por_usuario_id for p in propuestas])

    return [
        PropuestaResponse(
            id=str(p.id),
            cotizacion_id=p.cotizacion_id,
            importador_id=p.importador_id,
            precio_ofrecido_usd=p.precio_ofrecido_usd,
            tiempo_estimado_entrega=p.tiempo_estimado_entrega,
            incoterm=incoterm_para(p, rol),
            condiciones_adicionales=proyectar_condiciones_adicionales(p.condiciones_adicionales, rol),
            estado=p.estado.value if isinstance(p.estado, EstadoPropuesta) else p.estado,
            creado_por_usuario_id=p.creado_por_usuario_id,
            preaceptada_por_solicitante=p.preaceptada_por_solicitante,
            preaceptada_por_empresa=p.preaceptada_por_empresa,
            elegida_en=p.elegida_en,
            confirmar_hasta=p.confirmar_hasta,
            version_elegida=p.version_elegida,
            cantidad=p.cantidad,
            fecha_envio=p.fecha_envio,
            revisiones=p.revisiones or 0,
            fecha_modificacion=p.fecha_modificacion,
            actualizacion_pedida_en=p.actualizacion_pedida_en,
            motivo_descarte=p.motivo_descarte,
            motivo_descarte_detalle=p.motivo_descarte_detalle,
            empresa=empresas.get(p.importador_id),
            contacto_asesor=p.contacto_asesor,
            enviada_por=quienes.get(str(p.enviada_por_usuario_id)),
        )
        for p in propuestas
    ]

@router.get("/{cotizacion_id}/matching-status", response_model=MatchingStatusResponse)
async def obtener_estado_matching(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante"))
):
    """
    Obtiene el estado de difusión de una cotización abierta a la red de importadores:
    cuántos importadores la recibieron, cuántos ya respondieron con una propuesta y
    cuáles siguen pendientes. Corresponde al wireframe "Panel de Propuestas Recibidas"
    (Pantalla 6), que muestra el contador "X de Y importadores respondieron" y la
    sección "Pendientes de Responder".

    Solo el solicitante dueño de la cotización puede consultar este estado, y solo
    aplica a cotizaciones en modalidad "abierta".
    """
    from uuid import UUID as PyUUID
    from services.matching_service import obtener_estado_matching_detallado

    user_id_str = str(PyUUID(current_user["user_id"]))  # Convertir a string para SQLite

    try:
        cotizacion_id_str = str(PyUUID(cotizacion_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de cotización inválido"
        )

    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id_str,
        Cotizacion.solicitante_id == user_id_str
    ).first()

    if not cotizacion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cotización no encontrada"
        )

    if cotizacion.modalidad != "abierta":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El estado de matching solo aplica a cotizaciones en modalidad abierta"
        )

    estado_matching = obtener_estado_matching_detallado(cotizacion_id_str)

    importadores_pendientes = []
    if estado_matching["ids_pendientes"]:
        importadores = db.query(Importador).filter(
            Importador.id.in_(estado_matching["ids_pendientes"])
        ).all()
        importadores_pendientes = [
            ImportadorPendienteResponse(
                importador_id=str(importador.id),
                nombre_empresa=importador.nombre_empresa,
                logo_url=importador.logo_url
            )
            for importador in importadores
        ]

    return MatchingStatusResponse(
        total_matching=estado_matching["total_matching"],
        respondidos=estado_matching["respondidos"],
        pendientes=estado_matching["pendientes"],
        importadores_pendientes=importadores_pendientes
    )

@router.put("/{cotizacion_id}/propuestas/aceptar", response_model=CotizacionResponse)
async def aceptar_propuesta(
    cotizacion_id: str,
    solicitud: PropuestaAceptadaRequest,
    current_user: dict = Depends(require_rol("solicitante")),
):
    """Ruta heredada: la negociación solo se abre tras la confirmación mutua."""
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="El chat se abre después de que ambas partes confirmen la propuesta elegida.",
    )


@router.post("/{cotizacion_id}/desbloquear", response_model=CotizacionResponse)
async def desbloquear_cotizacion_por_punto(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante")),
):
    """Consume un punto para habilitar una cotización que supera el tier del cotizante."""
    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
        user_id_str = str(UUID(current_user["user_id"]))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID inválido")

    cotizacion = db.query(Cotizacion).filter(
        Cotizacion.id == cotizacion_id_str,
        Cotizacion.solicitante_id == user_id_str,
    ).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")
    if not cotizacion.bloqueada:
        return cotizacion

    from services.tier_service import SinPuntosParaDesbloquear, consumir_punto_desbloqueo

    try:
        consumir_punto_desbloqueo(db, usuario_id=user_id_str, cotizacion_id=cotizacion_id_str)
    except SinPuntosParaDesbloquear:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_SIN_PUNTOS)

    db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).update(
        {Cotizacion.desbloqueada_por_puntos: True},
        synchronize_session=False,
    )
    db.commit()
    db.refresh(cotizacion)
    return cotizacion


@propuestas_router.post("/{propuesta_id}/no-confirmar", response_model=PropuestaResponse)
async def no_confirmar_propuesta(
    propuesta_id: str,
    solicitud: NoConfirmarPropuestaRequest,
    current_user: dict = Depends(requiere("confirmar_eleccion")),
    db: Session = Depends(get_db),
):
    propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id).first()
    if not propuesta:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    if propuesta.importador_id != current_user.get("importador_id"):
        raise HTTPException(status_code=403, detail="No autorizado sobre esta propuesta")
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == propuesta.cotizacion_id).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    db.refresh(propuesta, with_for_update=True)
    if propuesta.estado != EstadoPropuesta.pendiente.value or not propuesta.preaceptada_por_solicitante:
        raise HTTPException(status_code=409, detail="La propuesta no está esperando confirmación.")
    from services.plazo_eleccion import vencer_eleccion

    if vencer_eleccion(db, cotizacion, propuesta, datetime.utcnow()):
        db.commit()
        raise HTTPException(status_code=409, detail="El plazo para confirmar esta elección venció.")

    if solicitud.solo_cantidad:
        return _no_puedo_con_la_cantidad(db, propuesta, cotizacion, solicitud.motivo, current_user)

    propuesta.preaceptada_por_solicitante = False
    propuesta.preaceptada_por_empresa = False
    propuesta.estado = EstadoPropuesta.rechazada.value
    cotizacion.motivo_eleccion = None
    cotizacion.motivo_eleccion_detalle = None
    from services.eventos import registrar_evento
    from services.notificacion_service import notificar

    ahora = datetime.utcnow()
    registrar_evento(
        db, "propuesta_no_confirmada", cotizacion_id=cotizacion.id, propuesta_id=propuesta.id,
        importador_id=propuesta.importador_id, usuario=current_user,
        estado_anterior=EstadoPropuesta.pendiente.value, estado_nuevo=EstadoPropuesta.rechazada.value,
        motivo_detalle=solicitud.motivo, datos={"version_elegida": propuesta.version_elegida}, fecha=ahora,
    )
    from services.suspension_rotacion import registrar_fallo

    registrar_fallo(db, propuesta.importador_id, ahora)
    notificar(
        db, usuario_id=cotizacion.solicitante_id, tipo="propuesta",
        titulo="La importadora no puede confirmar la propuesta",
        mensaje=f"Motivo: {solicitud.motivo}. Puedes elegir otra propuesta disponible.",
        data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
        enlace_relativo="/cotizaciones",
    )
    db.commit()
    db.refresh(propuesta)
    respuesta = PropuestaResponse.model_validate(propuesta)
    respuesta.incoterm = incoterm_para(propuesta, current_user.get("rol"))
    respuesta.condiciones_adicionales = proyectar_condiciones_adicionales(
        propuesta.condiciones_adicionales, current_user.get("rol")
    )
    return respuesta


def _no_puedo_con_la_cantidad(db: Session, propuesta: Propuesta, cotizacion: Cotizacion, motivo: str,
                              usuario: dict) -> PropuestaResponse:
    """La importadora no puede con la cantidad elegida: la elección se retira y la
    propuesta sigue en pie para que el comprador elija otra cantidad. No cuenta
    como incumplimiento."""
    from services.eventos import registrar_evento
    from services.notificacion_service import notificar

    cantidad = propuesta.cantidad
    propuesta.preaceptada_por_solicitante = False
    propuesta.preaceptada_por_empresa = False
    propuesta.elegida_en = None
    propuesta.confirmar_hasta = None
    propuesta.version_elegida = None
    cotizacion.motivo_eleccion = None
    cotizacion.motivo_eleccion_detalle = None
    registrar_evento(
        db, "cantidad_no_confirmada", cotizacion_id=cotizacion.id, propuesta_id=propuesta.id,
        importador_id=propuesta.importador_id, usuario=usuario, motivo_detalle=motivo,
        datos={"cantidad": cantidad}, fecha=datetime.utcnow(),
    )
    notificar(
        db, usuario_id=cotizacion.solicitante_id, tipo="propuesta",
        titulo=f"La importadora no puede con {_cantidades(cantidad or 0)} unidades",
        mensaje=f"Motivo: {motivo}. Elige otra cantidad en la misma propuesta u otra propuesta.",
        data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
        enlace_relativo="/cotizaciones",
    )
    db.commit()
    db.refresh(propuesta)
    respuesta = PropuestaResponse.model_validate(propuesta)
    respuesta.incoterm = incoterm_para(propuesta, usuario.get("rol"))
    respuesta.condiciones_adicionales = proyectar_condiciones_adicionales(
        propuesta.condiciones_adicionales, usuario.get("rol"))
    return respuesta


@propuestas_router.post("/{propuesta_id}/pre-aceptar", response_model=PropuestaResponse)
async def pre_aceptar_propuesta(
    propuesta_id: str,
    solicitud: PreaceptarPropuestaRequest,
    current_user: dict = Depends(require_rol_in("solicitante", "importador", "asesor")),
    db: Session = Depends(get_db)
):
    """
    Marca (o revierte) la pre-aceptación de tu lado sobre una propuesta enviada
    (doble aceptación mutua, Semana 4).

    - El **solicitante** dueño de la cotización marca/revierte el lado "solicitante".
    - Solo un **administrador** de la empresa marca/revierte el lado "empresa":
      el cotizador prepara y envía la propuesta, pero no confirma la Conexión.

    Cuando ambos lados quedan en `True` (sin importar el orden), la propuesta
    se finaliza automáticamente en la misma transacción:
    - Pasa a `estado="aceptada"`; las demás propuestas de la cotización se rechazan.
    - La cotización pasa a `estado="orden_activa"` y se fija `importador_id` a la
      empresa ganadora (también en modalidad abierta, donde antes quedaba NULL).
    - Se crea la **Orden automáticamente** (sin pago de por medio: la plataforma
      solo conecta, no se responsabiliza del cumplimiento entre las partes).
    - Se crea el chat de la Conexión asociado a la orden, solo después de ambas
      confirmaciones. La empresa coordina internamente con su asesor por
      `POST /chat/interno`.

    Mientras el otro lado no haya aceptado, cualquiera de las dos partes puede
    revertir su propia marca (`aceptar: false`). Una vez finalizada (ambos lados
    en `True`), la propuesta queda bloqueada y este endpoint ya no admite cambios.
    """
    from uuid import UUID as PyUUID, uuid4 as gen_uuid
    from models.orden import Orden, HistorialEstadosOrden, EstadoOrden
    from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat
    from models.usuario import Usuario as UsuarioModel

    user_id_str = str(PyUUID(current_user["user_id"]))

    try:
        propuesta_id_str = str(PyUUID(propuesta_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propuesta no encontrada")

    propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id_str).first()
    if not propuesta:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Propuesta no encontrada")

    if propuesta.estado != EstadoPropuesta.pendiente.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se puede pre-aceptar una propuesta enviada (pendiente); si ya fue aceptada, quedó bloqueada"
        )

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == propuesta.cotizacion_id).with_for_update().first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    db.refresh(propuesta, with_for_update=True)
    if propuesta.estado != EstadoPropuesta.pendiente.value:
        raise HTTPException(status_code=400, detail="La propuesta ya no está pendiente.")

    rol = current_user["rol"]
    lado = None

    if rol == "solicitante" and cotizacion.solicitante_id == user_id_str:
        lado = "solicitante"
    elif rol == "importador" and current_user.get("importador_id") == propuesta.importador_id:
        # La confirmación de la empresa la da un administrador.
        lado = "empresa"
    elif rol == "asesor" and current_user.get("importador_id") == propuesta.importador_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "La elección la confirma un administrador de tu empresa. "
                "El chat se habilita cuando ambas partes confirman."
            )
        )

    if lado is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado para pre-aceptar esta propuesta"
        )

    if lado == "empresa" and solicitud.aceptar:
        from services.comisiones import bloqueo_por_deuda

        bloqueo = bloqueo_por_deuda(db, propuesta.importador_id)
        if bloqueo:
            # La pantalla muestra el motivo y lleva a «Mi cuenta con Zarpi».
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=bloqueo)

    from services.plazo_eleccion import vencer_eleccion

    if vencer_eleccion(db, cotizacion, propuesta, datetime.utcnow()):
        if lado == "empresa":
            db.commit()
            raise HTTPException(status_code=409, detail="El plazo para confirmar esta elección venció.")

    if lado == "empresa" and solicitud.aceptar and not propuesta.preaceptada_por_solicitante:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El comprador debe elegir la propuesta antes de que la empresa la confirme.")

    if lado == "solicitante" and solicitud.aceptar:
        otra_elegida = db.query(Propuesta).filter(
            Propuesta.cotizacion_id == cotizacion.id,
            Propuesta.id != propuesta.id,
            Propuesta.estado == EstadoPropuesta.pendiente.value,
            Propuesta.preaceptada_por_solicitante.is_(True),
        ).with_for_update().first()
        if otra_elegida and vencer_eleccion(db, cotizacion, otra_elegida, datetime.utcnow()):
            otra_elegida = None
        if otra_elegida:
            raise HTTPException(status_code=409, detail="Ya elegiste otra propuesta. Retira esa elección antes de elegir una distinta.")

    if lado == "solicitante" and solicitud.aceptar and not propuesta.preaceptada_por_solicitante:
        from services.formulario_propuesta import vencio_el

        vencida = vencio_el(propuesta.condiciones_adicionales)
        if vencida:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Esta propuesta venció el {vencida.day}/{vencida.month}/{vencida.year}. "
                    "Pídele a la importadora que la actualice."
                ),
            )

    if lado == "empresa" and (solicitud.motivo_eleccion or solicitud.motivo_detalle):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El motivo de la elección solo lo indica el comprador"
        )

    from services.eventos import TiposEvento, evento_propuesta

    if solicitud.cantidad is not None or solicitud.cantidades:
        if lado != "solicitante" or not solicitud.aceptar:
            raise HTTPException(status_code=400, detail="La cantidad solo la elige el comprador al elegir la propuesta.")
        if propuesta.preaceptada_por_solicitante and (
                (solicitud.cantidad is not None and solicitud.cantidad != propuesta.cantidad) or solicitud.cantidades):
            raise HTTPException(status_code=409, detail="Retira tu elección para cambiar la cantidad.")
        if not propuesta.preaceptada_por_solicitante:
            _cambiar_cantidad(db, propuesta, cotizacion, solicitud.cantidad, current_user, solicitud.cantidades)

    if lado == "solicitante":
        era_elegida = propuesta.preaceptada_por_solicitante
        propuesta.preaceptada_por_solicitante = solicitud.aceptar
        if solicitud.aceptar and not era_elegida:
            propuesta.version_elegida = (propuesta.revisiones or 0) + 1
            from utils.dias_habiles import fin_dias_habiles

            propuesta.elegida_en = datetime.utcnow()
            from services import parametros_importacion as parametros

            propuesta.confirmar_hasta = fin_dias_habiles(propuesta.elegida_en, parametros.numero(db, "dias_confirmar_eleccion"))
        elif not solicitud.aceptar:
            propuesta.elegida_en = None
            propuesta.confirmar_hasta = None
            propuesta.version_elegida = None
        # Por qué eligió esta propuesta: se convierte en el motivo de descarte
        # de las demás cuando la orden se cierre. Si retira la aceptación, el
        # motivo deja de valer.
        if solicitud.aceptar:
            if solicitud.motivo_eleccion:
                cotizacion.motivo_eleccion = solicitud.motivo_eleccion
                cotizacion.motivo_eleccion_detalle = (solicitud.motivo_detalle or "").strip() or None
        else:
            cotizacion.motivo_eleccion = None
            cotizacion.motivo_eleccion_detalle = None
        # La empresa se entera de que el cliente movió ficha, aunque todavía
        # falte su propia confirmación.
        # Confirma un administrador, pero el aviso también va a quien cotiza.
        _notificar_empresa(
            db,
            importador_id=propuesta.importador_id,
            tipo="propuesta",
            titulo="El comprador aceptó la propuesta" if solicitud.aceptar else "El comprador retiró su aceptación",
            mensaje=(
                f"Cotización de {cotizacion.nombre_producto}. "
                + (
                    ("Un administrador de la empresa debe confirmarla para abrir la Conexión."
                     + (f" Plazo: {(propuesta.confirmar_hasta - timedelta(hours=5)):%d/%m/%Y} al final del día (hora de Colombia)." if propuesta.confirmar_hasta else ""))
                    if solicitud.aceptar
                    else "La elección quedó retirada. Puedes elegir otra propuesta disponible."
                )
            ),
            data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id),
                  "confirmar_hasta": propuesta.confirmar_hasta.isoformat() if solicitud.aceptar and propuesta.confirmar_hasta else None},
            enlace_relativo="/cotizaciones",
        )
    else:
        propuesta.preaceptada_por_empresa = solicitud.aceptar
        from services.notificacion_service import notificar as _notificar_usuario

        # Si con esta confirmación se cierra la orden, el aviso es el de la orden (abajo).
        if not (solicitud.aceptar and propuesta.preaceptada_por_solicitante):
            _notificar_usuario(
                db,
                usuario_id=cotizacion.solicitante_id,
                tipo="propuesta",
                titulo="La empresa confirmó la propuesta" if solicitud.aceptar else "La empresa retiró su confirmación",
                mensaje=f"Cotización de {cotizacion.nombre_producto}.",
                data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
                enlace_relativo="/cotizaciones",
            )

    evento_propuesta(
        db, TiposEvento.PROPUESTA_PREACEPTADA, propuesta, cotizacion, usuario=current_user,
        datos={"lado": lado, "aceptar": solicitud.aceptar, "version_elegida": propuesta.version_elegida,
               "confirmar_hasta": propuesta.confirmar_hasta.isoformat() if propuesta.confirmar_hasta else None,
               "condiciones_elegidas": {
                   "precio_ofrecido_usd": propuesta.precio_ofrecido_usd,
                   "tiempo_estimado_entrega": propuesta.tiempo_estimado_entrega,
                   "incoterm": propuesta.incoterm,
                   "condiciones_adicionales": propuesta.condiciones_adicionales,
                   "cantidad": propuesta.cantidad,
                   "moq_unit": propuesta.moq_unit,
               } if lado == "solicitante" and solicitud.aceptar and not era_elegida else None},
        motivo=solicitud.motivo_eleccion if lado == "solicitante" and solicitud.aceptar else None,
        motivo_detalle=(solicitud.motivo_detalle or None) if lado == "solicitante" and solicitud.aceptar else None,
    )

    if propuesta.preaceptada_por_solicitante and propuesta.preaceptada_por_empresa:
        # --- Finalización: doble aceptación mutua confirmada ---
        propuesta.estado = EstadoPropuesta.aceptada

        otras = db.query(Propuesta).filter(
            Propuesta.cotizacion_id == cotizacion.id,
            Propuesta.id != propuesta.id,
            Propuesta.estado.in_([EstadoPropuesta.pendiente.value, EstadoPropuesta.borrador.value])
        ).all()
        ahora = datetime.utcnow()
        for p in otras:
            estado_previo = p.estado.value if isinstance(p.estado, EstadoPropuesta) else p.estado
            p.estado = EstadoPropuesta.rechazada
            # Un borrador nunca llegó al cliente: no "perdió", solo se cierra.
            if estado_previo != EstadoPropuesta.pendiente.value:
                continue
            p.motivo_descarte = cotizacion.motivo_eleccion
            p.motivo_descarte_detalle = cotizacion.motivo_eleccion_detalle
            p.fecha_descarte = ahora
            evento_propuesta(
                db, TiposEvento.PROPUESTA_DESCARTADA, p, cotizacion, usuario=current_user,
                estado_anterior=estado_previo, estado_nuevo=EstadoPropuesta.rechazada.value,
                motivo=cotizacion.motivo_eleccion or "sin_motivo",
                motivo_detalle=cotizacion.motivo_eleccion_detalle,
                datos={"propuesta_ganadora_id": str(propuesta.id)},
            )

        # Orden creada en la misma transacción → estado operativo de la cotización.
        cotizacion.estado = EstadoCotizacion.orden_activa
        # En abiertas el importador_id era NULL; fijarlo a la empresa ganadora.
        cotizacion.importador_id = propuesta.importador_id

        nueva_orden = db.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
        if not nueva_orden:
            # La marca de embarque se congela aquí: hasta este momento, en una
            # cotización abierta ni siquiera se sabía qué empresa pondría el
            # prefijo. A partir de ahora es un dato del embarque, no del perfil.
            from utils.shipping_mark import componer_shipping_mark

            empresa_ganadora = db.query(Importador).filter(
                Importador.id == propuesta.importador_id
            ).first()
            marca = componer_shipping_mark(
                empresa_ganadora.shipping_mark_prefijo if empresa_ganadora else None,
                cotizacion.shipping_mark_sufijo,
            )

            from services import cuenta_registrada

            nueva_orden = Orden(
                id=str(gen_uuid()),
                cotizacion_id=cotizacion.id,
                cuenta_id=cuenta_registrada.para_operacion_nueva(
                    db, propuesta.importador_id, solicitud.cuenta_id if lado != "solicitante" else None),
                importador_id=propuesta.importador_id,
                solicitante_id=cotizacion.solicitante_id,
                asesor_asignado_id=cotizacion.asesor_asignado_id,
                estado=EstadoOrden.cotizacion_aceptada,
                precio_acordado_usd=propuesta.precio_ofrecido_usd,
                tiempo_estimado_entrega=propuesta.tiempo_estimado_entrega,
                condiciones_adicionales=propuesta.condiciones_adicionales,
                shipping_mark=marca,
                flujo_operativo_v2=True,
            )
            db.add(nueva_orden)
            db.flush()
            from services.pagos_orden import crear_hitos_pago_orden

            crear_hitos_pago_orden(db, nueva_orden)
            db.add(HistorialEstadosOrden(
                orden_id=nueva_orden.id,
                estado_anterior=None,
                estado_nuevo=EstadoOrden.cotizacion_aceptada.value,
                usuario_id=user_id_str,
            ))
            from services.eventos import evento_pedido

            evento_pedido(
                db, nueva_orden, estado_anterior=None, estado_nuevo=EstadoOrden.cotizacion_aceptada.value,
                usuario=current_user, cotizacion=cotizacion,
            )
            # Carpeta de pagos de la operación en la gestión documental del
            # cliente: ahí sube el comprobante que la empresa confirma.
            try:
                from services.pagos_orden import carpeta_de_pagos

                with db.begin_nested():
                    carpeta_de_pagos(db, nueva_orden)
            except Exception:
                logger.warning("No se pudo crear la carpeta de pagos de la orden %s", nueva_orden.id)

        from services.comisiones import registrar_comision_orden

        registrar_comision_orden(db, nueva_orden, user_id_str)

        evento_propuesta(
            db, TiposEvento.PROPUESTA_ACEPTADA, propuesta, cotizacion, usuario=current_user,
            estado_anterior=EstadoPropuesta.pendiente.value, estado_nuevo=EstadoPropuesta.aceptada.value,
            orden_id=nueva_orden.id,
            motivo=cotizacion.motivo_eleccion,
            motivo_detalle=cotizacion.motivo_eleccion_detalle,
        )

        try:
            generate_order_documents(
                db,
                orden=nueva_orden,
                cotizacion=cotizacion,
                propuesta=propuesta,
            )
        except Exception:
            logger.warning("No se pudieron generar documentos PDF automáticos para la orden %s", nueva_orden.id)

        # La conversación de la Conexión se crea solo después de ambas confirmaciones.
        dueño = permisos_empresa.cuenta_duena(db, propuesta.importador_id)
        dueño_id = str(dueño.id) if dueño else None
        asesor_ganador = db.query(UsuarioModel).filter(
            UsuarioModel.id == cotizacion.asesor_asignado_id,
            UsuarioModel.importador_id == propuesta.importador_id,
        ).first() if cotizacion.asesor_asignado_id else None
        responsable_id = str(asesor_ganador.id) if asesor_ganador else dueño_id
        if not asesor_ganador:
            cotizacion.asesor_asignado_id = None
            nueva_orden.asesor_asignado_id = None

        conversacion = db.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion.id
        ).first()

        if conversacion and not conversacion.orden_id:
            conversacion.cotizacion_id = None
            db.flush()
            conversacion = None

        if not conversacion and responsable_id:
            conversacion = ConversacionChat(
                id=str(gen_uuid()),
                cotizacion_id=cotizacion.id,
                solicitante_id=cotizacion.solicitante_id,
                importador_usuario_id=responsable_id
            )
            db.add(conversacion)
            db.flush()
        elif conversacion and responsable_id:
            conversacion.importador_usuario_id = responsable_id

        if conversacion:
            conversacion.orden_id = nueva_orden.id
            from services.formulario_propuesta import monto_a_pagar
            from services.pagos_orden import codigo as codigo_orden, texto_primer_pago

            # Se pide la primera etapa de pago (el anticipo), no el total. Sin
            # calendario de pagos (flujo anterior), el total acordado.
            primer_pago = texto_primer_pago(db, nueva_orden)
            precio_pago = monto_a_pagar(propuesta.condiciones_adicionales) or f"US${propuesta.precio_ofrecido_usd:,.2f}"
            solicitud_pago = (
                f"realiza el pago del {primer_pago}" if primer_pago
                else f"realiza el pago acordado de {precio_pago}"
            )
            db.add(MensajeChat(
                id=str(gen_uuid()),
                conversacion_id=conversacion.id,
                remitente_id=responsable_id or user_id_str,
                contenido=(
                    f"La empresa confirmó la propuesta y se generó la orden {codigo_orden(nueva_orden)} (anticipo pendiente). "
                    "Esta conversación pasa a ser el seguimiento del embarque: "
                    "aquí se irán informando los cambios de estado.\n\n"
                    f"Solicitud de pago: {solicitud_pago} y sube el "
                    "comprobante en la sección «Pago» de la operación. Paga solo a la Cuenta "
                    "Registrada de la importadora que ves en la operación. Cuando la empresa "
                    "confirme el anticipo, la orden pasa a ser la operación OP con el mismo número."
                ),
                tipo=TipoMensajeChat.sistema,
                metadata_json={
                    "tipo_evento": "solicitud_pago_orden",
                    "orden_id": str(nueva_orden.id),
                    "monto_usd": propuesta.precio_ofrecido_usd,
                },
            ))

        if config.redis_client:
            try:
                config.redis_client.publish(
                    f"cotizacion:{cotizacion.id}:notificaciones",
                    str({"tipo": "propuesta_aceptada_doble", "cotizacion_id": cotizacion.id, "orden_id": nueva_orden.id})
                )
            except Exception:
                logger.warning("No se pudo publicar notificación de doble aceptación para %s", cotizacion.id)

        # El cotizante se entera por correo (notificaciones@) de que ya hay orden de compra.
        from services.notificacion_service import notificar as _notificar_orden

        from services.formulario_propuesta import monto_a_pagar

        from services.pagos_orden import texto_primer_pago as _texto_primer_pago

        monto_cop = monto_a_pagar(propuesta.condiciones_adicionales)
        primer_pago_aviso = _texto_primer_pago(db, nueva_orden)
        precio = (
            f" Precio acordado: {monto_cop}." if monto_cop
            else f" Precio acordado: US${propuesta.precio_ofrecido_usd:,.2f}." if propuesta.precio_ofrecido_usd
            else ""
        )
        _notificar_orden(
            db,
            usuario_id=cotizacion.solicitante_id,
            tipo="orden",
            titulo="Orden generada: anticipo pendiente",
            mensaje=(
                f"{_nombre_empresa(db, propuesta.importador_id)} confirmó la propuesta para "
                f"{cotizacion.nombre_producto} y se generó la orden.{precio}"
                + (f" Realiza el pago del {primer_pago_aviso} y sube" if primer_pago_aviso
                   else " Realiza el pago acordado y sube")
                + " el comprobante en la sección «Pago» de la operación (paga solo a la Cuenta Registrada "
                "de la importadora que ves allí): "
                "cuando la empresa lo confirme, la orden pasa a ser la operación OP con el mismo número. "
                "Te avisaremos de cada cambio de estado del embarque."
            ),
            data={"cotizacion_id": str(cotizacion.id), "orden_id": str(nueva_orden.id)},
            enlace_relativo="/ordenes",
        )

        # Una orden nueva suma al desempeño del cotizante (órdenes y valor USD).
        from services.tier_service import recalcular_tier_best_effort

        recalcular_tier_best_effort(db, cotizacion.solicitante_id)

    db.commit()
    db.refresh(propuesta)

    respuesta = PropuestaResponse.model_validate(propuesta)
    respuesta.incoterm = incoterm_para(propuesta, current_user.get("rol"))
    respuesta.condiciones_adicionales = proyectar_condiciones_adicionales(
        propuesta.condiciones_adicionales, current_user.get("rol")
    )
    return respuesta

# ==================== Rechazo de una cotización por la empresa ====================

@router.post("/{cotizacion_id}/cerrar-sin-elegir", response_model=CotizacionResponse)
async def cerrar_sin_elegir(
    cotizacion_id: str,
    datos: CierreSinEleccionRequest,
    current_user: dict = Depends(require_rol("solicitante")),
    db: Session = Depends(get_db),
):
    """«Cerrar sin elegir» (decisión E): el comprador termina una solicitud con
    propuestas sin quedarse con ninguna y dice por qué.

    Las propuestas pendientes quedan descartadas y sus importadoras reciben el
    aviso, sin el motivo. Mientras una elección espera la confirmación de la
    importadora no se puede: primero hay que retirarla. La solicitud deja de
    contar para el límite de abiertas en curso.
    """
    from services import cierre_sin_eleccion

    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitud no encontrada")
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).with_for_update().first()
    if not cotizacion or cotizacion.solicitante_id != str(UUID(current_user["user_id"])):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitud no encontrada")
    if cotizacion.estado != EstadoCotizacion.propuestas_recibidas.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Solo se cierra sin elegir una solicitud que tiene propuestas y no está conectada.")
    if cierre_sin_eleccion.eleccion_en_curso(cotizacion):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Ya elegiste una propuesta. Retira esa elección antes de cerrar la solicitud.")
    cierre_sin_eleccion.cerrar(
        db, cotizacion, motivo=datos.motivo, detalle=datos.detalle,
        ahora=datetime.utcnow(), usuario=current_user,
    )
    db.commit()
    db.refresh(cotizacion)
    return cotizacion


@router.post("/{cotizacion_id}/rechazar", response_model=CotizacionResponse)
async def rechazar_cotizacion(
    cotizacion_id: str,
    datos: RechazoCotizacionRequest,
    current_user: dict = Depends(requiere("propuestas")),
    db: Session = Depends(get_db),
):
    """La empresa (administrador o cotizador) no toma la cotización y explica por qué. El
    motivo le llega al cotizante por correo (notificaciones@) y en la campana.

    - Dirigida: pasa a `rechazada` y el motivo queda en la cotización.
    - Abierta: sale de la bandeja de esta empresa y sigue para las demás.

    Con orden creada ya no se puede; un borrador o una propuesta pendiente de la empresa
    se retira.
    """
    from models.recepcion_cotizacion import RecepcionCotizacion
    from services.notificacion_service import notificar

    importador_id_str = current_user.get("importador_id")
    if not importador_id_str:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="La cuenta no está asociada a ninguna empresa importadora")
    user_id_str = str(UUID(current_user["user_id"]))
    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    dirigida_a_mi = cotizacion.modalidad == "dirigida" and cotizacion.importador_id == importador_id_str
    from services.asignacion import esta_asignada

    if not dirigida_a_mi and not (cotizacion.modalidad == "abierta"
                                  and esta_asignada(db, importador_id_str, cotizacion_id_str)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")
    abiertas_a_respuesta = (EstadoCotizacion.creada.value, EstadoCotizacion.dirigida.value,
                            EstadoCotizacion.abierta.value, EstadoCotizacion.propuestas_recibidas.value)
    if cotizacion.estado not in abiertas_a_respuesta:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Esta cotización ya no se puede rechazar (ya tiene operación o se cerró)")

    responsable = cotizacion.asesor_asignado_id

    ahora = datetime.utcnow()
    motivo = datos.motivo.strip()
    recepcion = db.query(RecepcionCotizacion).filter(
        RecepcionCotizacion.importador_id == importador_id_str,
        RecepcionCotizacion.cotizacion_id == cotizacion_id_str,
    ).first()
    if recepcion is None:
        recepcion = RecepcionCotizacion(importador_id=importador_id_str, cotizacion_id=cotizacion_id_str,
                                        modalidad=cotizacion.modalidad, origen="dirigida")
        db.add(recepcion)
    recepcion.rechazada_en = ahora
    recepcion.rechazada_por = user_id_str
    recepcion.motivo_rechazo = motivo

    # Lo que la empresa tenía en curso sobre esta cotización se retira.
    for propuesta in db.query(Propuesta).filter(
        Propuesta.cotizacion_id == cotizacion_id_str,
        Propuesta.importador_id == importador_id_str,
        Propuesta.estado.in_([EstadoPropuesta.borrador.value, EstadoPropuesta.pendiente.value]),
    ).all():
        propuesta.estado = EstadoPropuesta.rechazada

    if responsable:
        cuenta = db.query(Usuario).filter(Usuario.id == responsable).first()
        if cuenta and cuenta.importador_id == importador_id_str:
            cotizacion.asesor_asignado_id = None

    empresa = _nombre_empresa(db, importador_id_str)
    if dirigida_a_mi:
        cotizacion.estado = EstadoCotizacion.rechazada.value
        cotizacion.motivo_rechazo = motivo
        titulo = f"{empresa} rechazó tu cotización"
        mensaje = f"Cotización de {cotizacion.nombre_producto}. Motivo: {motivo}"
    else:
        titulo = f"{empresa} no tomará tu cotización"
        mensaje = (f"Cotización de {cotizacion.nombre_producto}. Motivo: {motivo} "
                   "Tu cotización sigue abierta para las demás empresas.")
    notificar(
        db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion", titulo=titulo, mensaje=mensaje,
        data={"evento": "cotizacion_rechazada", "cotizacion_id": cotizacion_id_str, "importador_id": importador_id_str},
        enlace_relativo="/cotizaciones", whatsapp=False,
    )
    db.commit()
    db.refresh(cotizacion)
    return _vista_para_empresa(cotizacion, importador_id_str)


# ==================== Recreación de cotización por error (Fase 3 - créditos) ====================

@router.post(
    "/{cotizacion_id}/solicitar-recreacion",
    response_model=SolicitudRecreacionResponse,
    status_code=status.HTTP_201_CREATED
)
async def solicitar_recreacion(
    cotizacion_id: str,
    solicitud: SolicitarRecreacionRequest,
    current_user: dict = Depends(require_rol_in("solicitante", "importador", "asesor")),
    db: Session = Depends(get_db)
):
    """
    Solicita anular y recrear una cotización que tuvo un error durante la
    negociación (una vez aceptada, la cotización es "one-time": para corregirla
    hay que crear una completamente nueva). Un admin decide qué parte fue
    responsable en `PUT /admin/recreaciones/{id}/resolver`; si es la empresa
    importadora, se exime al solicitante del costo de la cotización de reemplazo.
    """
    try:
        cotizacion_id_str = str(UUID(cotizacion_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id_str).first()
    if not cotizacion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cotización no encontrada")

    user_id_str = str(UUID(current_user["user_id"]))
    rol = current_user["rol"]
    empresa_id = current_user.get("importador_id")

    # IDOR: solicitante dueño, o miembro de la empresa ganadora.
    # En abiertas históricas `cotizacion.importador_id` podía ser NULL: se valida
    # también contra la propuesta aceptada.
    es_solicitante_dueño = rol == "solicitante" and cotizacion.solicitante_id == user_id_str
    es_empresa_involucrada = False
    if rol in ("importador", "asesor") and empresa_id:
        permisos_empresa.exigir(current_user, "aceptar_cambios")
        if cotizacion.importador_id == empresa_id:
            es_empresa_involucrada = True
        else:
            propuesta_ganadora = db.query(Propuesta).filter(
                Propuesta.cotizacion_id == cotizacion_id_str,
                Propuesta.importador_id == empresa_id,
                Propuesta.estado == EstadoPropuesta.aceptada.value
            ).first()
            es_empresa_involucrada = propuesta_ganadora is not None
    if not (es_solicitante_dueño or es_empresa_involucrada):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado sobre esta cotización")

    if cotizacion.estado not in (EstadoCotizacion.cotizacion_aceptada.value, EstadoCotizacion.orden_activa.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se puede solicitar la recreación de una cotización ya aceptada"
        )

    from uuid import uuid4 as gen_uuid
    from models.solicitud_recreacion import SolicitudRecreacion

    nueva_solicitud = SolicitudRecreacion(
        id=str(gen_uuid()),
        cotizacion_origen_id=cotizacion_id_str,
        solicitado_por_usuario_id=user_id_str,
        motivo=solicitud.motivo,
        parte_atribuida_sugerida=solicitud.parte_atribuida_sugerida
    )
    db.add(nueva_solicitud)
    db.commit()
    db.refresh(nueva_solicitud)

    return nueva_solicitud
