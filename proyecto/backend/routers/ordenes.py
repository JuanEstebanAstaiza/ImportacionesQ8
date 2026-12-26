import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from typing import List, Optional
from uuid import UUID as PyUUID, uuid4
from datetime import datetime

import config
from schemas.orden import (
    OrdenResponse, EstadoOrdenUpdate, DocumentoOrdenItem, DocumentoOrdenCreate,
    ReportarProblemaRequest, ResolverDisputaRequest, NovedadRecepcionRequest, ComprobantePagoOrdenCreate, RechazoComprobanteOrden,
    SoporteEtapaOrdenCreate, AdjuntarFacturaRequest, CerrarOperacionRequest,
    FotosLoteRequest, RecibidoRequest, TextoFotosRequest,
)
from models.orden import (
    Orden, DocumentoOrden, EstadoOrden, TipoDocumentoOrden,
)
from services import pagos_orden
from models.usuario import Usuario
from models.usuario import ROLES_PLATAFORMA
from utils.dependencies import get_db, get_current_user, require_rol, require_rol_in, requiere
from services.formulario_propuesta import proyectar_condiciones_adicionales
from services import factura_orden, fotos_operacion, operacion_estado, permisos_empresa, recepcion_operacion
from services.operacion_estado import ETIQUETAS_ESTADO  # noqa: F401 (las pruebas las leen de aquí)

logger = logging.getLogger("importacionesq8")

router = APIRouter(prefix="/ordenes", tags=["Órdenes"])


def _cliente(db: Session, orden: Orden, rol: Optional[str]) -> Optional[dict]:
    """El comprador para la importadora: ya hubo Conexión, así que ve sus datos de contacto."""
    if rol == "solicitante":
        return None
    comprador = db.query(Usuario).filter(Usuario.id == str(orden.solicitante_id)).first()
    if comprador is None:
        return None
    nombre = " ".join(p for p in (comprador.nombre, comprador.apellido) if p).strip()
    return {
        "nombre": comprador.razon_social or nombre or comprador.email,
        "negocio": comprador.nombre_negocio or comprador.tipo_negocio,
        "ciudad": comprador.ciudad,
        "email": comprador.email,
        "telefono": " ".join(p for p in (comprador.indicativo_pais_telefono, comprador.telefono) if p) or None,
        "whatsapp": comprador.whatsapp,
    }

def _a_respuesta(db: Session, orden: Orden, current_user: dict, *, detalle: bool = False) -> OrdenResponse:
    """La operación tal como la ve quien la pide. `detalle` suma el recibido y los datos del comprador."""
    rol = current_user.get("rol")
    asignado = db.query(Usuario).filter(Usuario.id == orden.asesor_asignado_id).first() if orden.asesor_asignado_id else None
    # «por {nombre}»: solo para la importadora y el equipo de Zarpi.
    quienes = {} if rol == "solicitante" else permisos_empresa.nombres_de(
        db, orden.importador_id,
        [h.usuario_id for h in orden.historial_estados] + [d.subido_por for d in orden.documentos_adjuntos]
        + [orden.cerrada_por],
    )
    return OrdenResponse(
        id=str(orden.id),
        cotizacion_id=orden.cotizacion_id,
        importador_id=orden.importador_id,
        solicitante_id=orden.solicitante_id,
        asesor_asignado_id=orden.asesor_asignado_id,
        asesor_nombre=permisos_empresa.nombre_visible(asignado),
        estado=orden.estado.value if isinstance(orden.estado, EstadoOrden) else orden.estado,
        precio_acordado_usd=orden.precio_acordado_usd,
        tiempo_estimado_entrega=orden.tiempo_estimado_entrega,
        condiciones_adicionales=proyectar_condiciones_adicionales(orden.condiciones_adicionales, rol),
        shipping_mark=orden.shipping_mark,
        codigo=pagos_orden.codigo(orden),
        etapa=pagos_orden.etiqueta_etapa(orden),
        en_disputa=orden.en_disputa,
        motivo_disputa=orden.motivo_disputa,
        conversacion_id=orden.conversacion_id,
        recepcion=recepcion_operacion.a_dict(db, orden, rol, current_user.get("user_id")) if detalle else None,
        fotos=fotos_operacion.a_dict(db, orden, current_user) if detalle else None,
        # También en la lista: la importadora ve a quién le vende, no su propio nombre.
        cliente=_cliente(db, orden, rol),
        factura=factura_orden.a_dict(db, orden, current_user) if detalle else None,
        cerrada_en=orden.cerrada_en,
        cerrada_por=quienes.get(str(orden.cerrada_por)),
        unida_a_orden_id=orden.unida_a_orden_id,
        historial_estados=[
            {
                "id": str(h.id),
                "orden_id": h.orden_id,
                "estado_anterior": h.estado_anterior,
                "estado_nuevo": h.estado_nuevo.value if isinstance(h.estado_nuevo, EstadoOrden) else h.estado_nuevo,
                "fecha_cambio": h.fecha_cambio,
                "por": quienes.get(str(h.usuario_id)),
            }
            for h in orden.historial_estados
        ],
        documentos_adjuntos=[
            {
                "id": str(d.id),
                "orden_id": d.orden_id,
                "nombre": d.nombre,
                "url": d.url,
                "tipo": d.tipo.value if isinstance(d.tipo, TipoDocumentoOrden) else d.tipo,
                "por": quienes.get(str(d.subido_por)),
                "fecha": d.fecha_creacion,
            }
            for d in orden.documentos_adjuntos
        ],
    )


# Transiciones de estado válidas para órdenes
ESTADOS_VALIDOS = {
    "cotizacion_aceptada": ["en_produccion"],
    "en_produccion": ["transito_internacional"],
    "transito_internacional": ["aduana_nacionalizacion"],
    "aduana_nacionalizacion": ["bodega_local"],
    "bodega_local": ["entregado"],
    # De «entregado» a «cerrada» solo se pasa con la factura (POST /ordenes/{id}/cerrar).
}

def get_db_now(db: Session) -> datetime:
    """Obtener la fecha/hora actual de forma compatible con SQLite y MySQL"""
    try:
        # Intentar usar db.func.now() (MySQL)
        result = db.execute(db.func.now())
        return result.scalar()
    except Exception:
        # Fallback a datetime.utcnow() (SQLite)
        return datetime.utcnow()

@router.get("", response_model=List[OrdenResponse])
async def listar_ordenes(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Listar órdenes del usuario autenticado.
    
    - Solicitante: solo sus propias órdenes
    - Importador: solo las órdenes asignadas a su empresa
    """
    user_id_str = str(PyUUID(current_user["user_id"]))  # Convertir a string para SQLite
    rol = current_user["rol"]
    
    if rol == "solicitante":
        # Solicitante ve solo sus propias órdenes
        ordenes = db.query(Orden).filter(
            Orden.solicitante_id == user_id_str
        ).order_by(Orden.fecha_creacion.desc()).all()
    elif rol in ("importador", "asesor"):
        # El importador_id de la empresa viene del claim del JWT, no del user_id.
        ordenes = db.query(Orden).filter(
            Orden.importador_id == current_user.get("importador_id")
        ).order_by(Orden.fecha_creacion.desc()).all()
    elif rol in ROLES_PLATAFORMA:
        # El equipo de la plataforma (admin y soporte) ve todas las órdenes (limitado).
        ordenes = db.query(Orden).order_by(
            Orden.fecha_creacion.desc()
        ).limit(50).all()
    else:
        # Cualquier otro rol (diseño, maquiladora...) no tiene órdenes: antes caía
        # en la rama del admin y veía las de todos.
        ordenes = []
    
    return [_a_respuesta(db, o, current_user) for o in ordenes]

@router.get("/importador/{importador_id}/activas", response_model=List[OrdenResponse])
async def listar_ordenes_activas_importador(
    importador_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol_in("importador", "asesor"))
):
    """
    Listar órdenes activas asignadas al importador. Solo el importador puede verlas.
    
    - **importador_id**: ID del importador (UUID)
    """
    try:
        importador_id_str = str(PyUUID(importador_id))  # Validar UUID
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
    
    return [_a_respuesta(db, o, current_user) for o in ordenes]

@router.get("/{orden_id}", response_model=OrdenResponse)
async def obtener_orden(
    orden_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtener detalles de una orden específica. Solo si el usuario tiene acceso.
    
    - **orden_id**: ID de la orden (UUID)
    """
    user_id_str = str(PyUUID(current_user["user_id"]))  # Convertir a string para SQLite
    
    try:
        orden_id_str = str(PyUUID(orden_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de operación inválido"
        )
    
    orden = db.query(Orden).filter(Orden.id == orden_id_str).first()
    
    if not orden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Operación no encontrada"
        )
    
    # Verificar que el usuario tiene acceso a esta orden
    rol = current_user["rol"]
    
    if rol == "solicitante" and orden.solicitante_id != user_id_str:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta operación"
        )
    
    # Importador/asesor solo puede ver si la orden es de su empresa
    if rol in ("importador", "asesor") and orden.importador_id != current_user.get("importador_id"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta operación"
        )
    if rol not in ("solicitante", "importador", "asesor", *ROLES_PLATAFORMA):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes acceso a esta operación")
    
    return _a_respuesta(db, orden, current_user, detalle=True)

@router.put("/{orden_id}/estado", response_model=dict)
async def actualizar_estado_orden(
    orden_id: str,
    nuevo_estado: EstadoOrdenUpdate,
    current_user: dict = Depends(requiere("operar")),
    db: Session = Depends(get_db)
):
    """
    Actualizar el estado de una orden.

    Lo mueve un administrador o alguien con el rol de operaciones, sobre
    cualquier operación de su empresa. No cierra: eso va por `POST /ordenes/{id}/cerrar`.

    - **orden_id**: ID de la orden (UUID)
    - **nuevo_estado**: Nuevo estado de la orden

    Validaciones:
    1. La orden debe existir y ser de la empresa del usuario autenticado
    2. El nuevo estado debe ser una transición válida según el ciclo de vida del pedido
    """
    try:
        orden_id_str = str(PyUUID(orden_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de operación inválido"
        )

    # Verificar que la orden existe y pertenece a la empresa del usuario autenticado
    orden = db.query(Orden).filter(
        Orden.id == orden_id_str,
        Orden.importador_id == current_user.get("importador_id")
    ).first()

    if not orden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Operación no encontrada o no asignada a este importador"
        )

    if nuevo_estado.estado == EstadoOrden.cerrada.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=operacion_estado.MENSAJE_CIERRE_APARTE,
        )

    # Verificar que el nuevo estado es válido (transición permitida)
    estado_actual = orden.estado.value if isinstance(orden.estado, EstadoOrden) else orden.estado
    nuevo_estado_valor = nuevo_estado.estado
    
    estados_permitidos = ESTADOS_VALIDOS.get(estado_actual, [])
    
    if nuevo_estado_valor not in estados_permitidos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Transición de estado inválida: {estado_actual} → {nuevo_estado_valor}. Estados permitidos: {estados_permitidos}"
        )

    from services import pagos_orden

    # Con el módulo de pagos apagado el pago es opcional: no frena la etapa, pero
    # la comisión de los hitos de la etapa que se deja se causa igual (abajo).
    pagos_obligatorios = pagos_orden.pagos_obligatorios(db)
    if orden.flujo_operativo_v2:
        if pagos_obligatorios and not pagos_orden.pagos_de_etapa_confirmados(db, orden, estado_actual):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=pagos_orden.MENSAJE_FALTA_ANTICIPO
                if nuevo_estado_valor == EstadoOrden.en_produccion.value else pagos_orden.MENSAJE_FALTA_PAGO,
            )
        if not pagos_orden.soporte_de_etapa_presente(db, orden_id_str, nuevo_estado_valor):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Adjunta el soporte de la etapa antes de actualizar el estado de la operación.",
            )
    elif (
        pagos_obligatorios
        and nuevo_estado_valor == EstadoOrden.en_produccion.value
        and not pagos_orden.pago_confirmado(db, orden_id_str)
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=pagos_orden.MENSAJE_FALTA_ANTICIPO)

    falta_fotos = fotos_operacion.bloqueo(orden)
    if falta_fotos:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=falta_fotos)

    operacion_estado.aplicar_cambio(db, orden, nuevo_estado_valor, current_user)
    db.commit()
    
    return {"success": True, "nuevo_estado": nuevo_estado_valor}

@router.post("/{orden_id}/documentos", response_model=DocumentoOrdenItem, status_code=status.HTTP_201_CREATED)
async def agregar_documento_orden(
    orden_id: str,
    documento: DocumentoOrdenCreate,
    current_user: dict = Depends(requiere("operar")),
    db: Session = Depends(get_db)
):
    """
    Agregar un documento a una orden: administradores y operaciones de la empresa.
    
    - **orden_id**: ID de la orden (UUID)
    - **documento**: Datos del documento (nombre, url, tipo)
    """
    try:
        orden_id_str = str(PyUUID(orden_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de operación inválido"
        )
    
    # Verificar que la orden existe y pertenece a la empresa del usuario autenticado
    orden = db.query(Orden).filter(
        Orden.id == orden_id_str,
        Orden.importador_id == current_user.get("importador_id")
    ).first()
    
    if not orden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Operación no encontrada o no asignada a este importador"
        )
    
    # Crear nuevo documento
    nuevo_documento = DocumentoOrden(
        id=str(uuid4()),
        orden_id=orden_id_str,
        nombre=documento.nombre,
        url=documento.url,
        tipo=documento.tipo,
        subido_por=str(current_user["user_id"]),
    )
    db.add(nuevo_documento)
    db.commit()
    db.refresh(nuevo_documento)
    
    return DocumentoOrdenItem(
        id=str(nuevo_documento.id),
        orden_id=nuevo_documento.orden_id,
        nombre=nuevo_documento.nombre,
        url=nuevo_documento.url,
        tipo=nuevo_documento.tipo.value if isinstance(nuevo_documento.tipo, TipoDocumentoOrden) else nuevo_documento.tipo
    )


@router.post("/{orden_id}/soportes", status_code=status.HTTP_201_CREATED)
def agregar_soporte_etapa_orden(
    orden_id: str,
    datos: SoporteEtapaOrdenCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("operar")),
):
    """Adjunta un archivo propio de la empresa a la siguiente etapa de la operación."""
    from services import pagos_orden

    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    usuario = db.query(Usuario).filter(Usuario.id == str(current_user["user_id"])).first()
    soporte = pagos_orden.agregar_soporte(
        db, orden, usuario, archivo_id=datos.archivo_id, estado=datos.estado,
    )
    db.commit()
    return pagos_orden.soporte_a_dict(db, soporte)


# ==================== Factura y cierre ====================
# Solo administradores de la importadora. Ver services/factura_orden.py.

@router.post("/{orden_id}/factura", response_model=OrdenResponse, status_code=status.HTTP_201_CREATED)
def adjuntar_factura(
    orden_id: str,
    datos: AdjuntarFacturaRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("cerrar")),
):
    """Guarda el archivo de la factura. No cierra la operación ni le avisa al comprador."""
    orden = factura_orden.adjuntar(db, _id_orden(orden_id), current_user, datos.archivo_id)
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


@router.delete("/{orden_id}/factura", response_model=OrdenResponse)
def quitar_factura(
    orden_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("cerrar")),
):
    """Quita la factura mientras la operación no esté cerrada."""
    orden = factura_orden.quitar(db, _id_orden(orden_id), current_user)
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


@router.post("/{orden_id}/cerrar", response_model=OrdenResponse)
def cerrar_operacion(
    orden_id: str,
    datos: CerrarOperacionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("cerrar")),
):
    """Cierra la operación con la factura adjunta. Repetirlo no la cierra ni avisa dos veces."""
    orden = factura_orden.cerrar(
        db, _id_orden(orden_id), current_user,
        numero=datos.numero, valor_cop=datos.valor_cop, fecha_emision=datos.fecha_emision,
    )
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


# ==================== Pago del cliente a la empresa ====================
# Cada orden tiene su carpeta de pagos en la gestión documental del cliente; ahí
# sube el comprobante y la empresa lo confirma. Ver services/pagos_orden.py.

def _id_orden(orden_id: str) -> str:
    try:
        return str(PyUUID(orden_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de operación inválido")


@router.get("/{orden_id}/pagos")
def pagos_de_la_orden(
    orden_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Estado del pago de la orden: monto acordado, comprobantes enviados y si
    ya está confirmado. Al cliente le devuelve la carpeta de pagos de la
    operación (`carpeta_id`) para subir ahí el comprobante."""
    from services import pagos_orden

    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    return pagos_orden.resumen(db, orden, current_user)


@router.post("/{orden_id}/pagos", status_code=status.HTTP_201_CREATED)
def enviar_comprobante_orden(
    orden_id: str,
    datos: ComprobantePagoOrdenCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante")),
):
    """El cliente envía a la empresa el comprobante de pago (un archivo ya subido
    a su gestión documental; queda en la carpeta de pagos de la operación)."""
    from services import pagos_orden

    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    usuario = db.query(Usuario).filter(Usuario.id == str(current_user["user_id"])).first()
    comprobante = pagos_orden.subir(
        db, orden, usuario, archivo_id=datos.archivo_id, monto_cop=datos.monto_cop,
        nota=datos.nota, hito_pago_id=datos.hito_pago_id,
    )
    db.commit()
    return pagos_orden.a_dict(db, comprobante)


@router.post("/{orden_id}/pagos/recibidos", status_code=status.HTTP_201_CREATED)
def registrar_pago_recibido(
    orden_id: str,
    datos: ComprobantePagoOrdenCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("operar")),
):
    """La empresa registra un pago que ya recibió, con su comprobante. Queda confirmado."""
    from services import pagos_orden

    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    usuario = db.query(Usuario).filter(Usuario.id == str(current_user["user_id"])).first()
    comprobante = pagos_orden.registrar_recibido(
        db, orden, usuario, current_user, archivo_id=datos.archivo_id, monto_cop=datos.monto_cop,
        nota=datos.nota, hito_pago_id=datos.hito_pago_id,
    )
    db.commit()
    return pagos_orden.a_dict(db, comprobante)


@router.post("/{orden_id}/pagos/{comprobante_id}/confirmar")
def confirmar_pago_orden(
    orden_id: str,
    comprobante_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("operar")),
):
    """La empresa confirma que recibió el pago: desde aquí la orden puede pasar a producción."""
    from services import pagos_orden

    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    comprobante = pagos_orden.confirmar(db, orden, comprobante_id, current_user)
    db.commit()
    return pagos_orden.a_dict(db, comprobante)


@router.post("/{orden_id}/pagos/{comprobante_id}/rechazar")
def rechazar_pago_orden(
    orden_id: str,
    comprobante_id: str,
    datos: RechazoComprobanteOrden,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("operar")),
):
    """La empresa no reconoce el pago (no llegó, monto distinto...): el cliente
    recibe el motivo y puede enviar otro comprobante."""
    from services import pagos_orden

    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    comprobante = pagos_orden.rechazar(db, orden, comprobante_id, current_user, datos.motivo)
    db.commit()
    return pagos_orden.a_dict(db, comprobante)


# NOTA (Semana 4 - Fase 5): `POST /ordenes/crear-orden` fue eliminado. La orden
# ahora se crea automáticamente cuando ambas partes (solicitante y empresa)
# pre-aceptan la misma propuesta - ver
# `routers/cotizaciones.py::pre_aceptar_propuesta` (`POST /propuestas/{id}/pre-aceptar`).
# La plataforma no depende de un pago para crear la orden: solo conecta a las
# partes y no se responsabiliza por el cumplimiento del negocio concretado.

@router.get("/cotizacion/{cotizacion_id}", response_model=OrdenResponse)
async def obtener_orden_por_cotizacion(
    cotizacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Obtener la orden asociada a una cotización. Solo si el usuario tiene acceso.
    
    - **cotizacion_id**: ID de la cotización (UUID)
    """
    user_id_str = str(PyUUID(current_user["user_id"]))  # Convertir a string para SQLite
    
    try:
        cotizacion_id_str = str(PyUUID(cotizacion_id))  # Validar UUID
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ID de cotización inválido"
        )
    
    orden = db.query(Orden).filter(Orden.cotizacion_id == cotizacion_id_str).first()
    
    if not orden:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Operación no encontrada para esta cotización"
        )
    
    # Verificar que el usuario tiene acceso a esta orden
    rol = current_user["rol"]
    
    if rol == "solicitante" and orden.solicitante_id != user_id_str:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta operación"
        )
    
    # Importador/asesor solo puede ver si la orden es de su empresa
    if rol in ("importador", "asesor") and orden.importador_id != current_user.get("importador_id"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta operación"
        )
    if rol not in ("solicitante", "importador", "asesor", *ROLES_PLATAFORMA):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tienes acceso a esta operación")
    
    return _a_respuesta(db, orden, current_user, detalle=True)

# ==================== Fotos del lote antes del despacho ====================

def _orden_bloqueada(db: Session, orden_id: str, current_user: dict) -> Orden:
    """La operación, si es de quien pide, con la fila bloqueada hasta el commit."""
    orden = pagos_orden.orden_visible(db, _id_orden(orden_id), current_user)
    return db.query(Orden).filter(Orden.id == orden.id).with_for_update().populate_existing().one()


@router.post("/{orden_id}/fotos-lote", response_model=OrdenResponse, status_code=status.HTTP_201_CREATED)
def subir_fotos_lote(
    orden_id: str,
    datos: FotosLoteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("operar")),
):
    """La importadora sube fotos del lote real; el comprador las revisa antes de que salga."""
    orden = _orden_bloqueada(db, orden_id, current_user)
    usuario = db.query(Usuario).filter(Usuario.id == str(current_user["user_id"])).one()
    fotos_operacion.subir(db, orden, usuario, datos.fotos, datos.tomada_el)
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


@router.post("/{orden_id}/fotos-lote/duda", response_model=OrdenResponse)
def objetar_fotos_lote(
    orden_id: str,
    datos: TextoFotosRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante")),
):
    """«Tengo una duda»: frena el despacho hasta que la importadora responda."""
    orden = _orden_bloqueada(db, orden_id, current_user)
    fotos_operacion.objetar(db, orden, datos.texto)
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


@router.post("/{orden_id}/fotos-lote/respuesta", response_model=OrdenResponse)
def responder_duda_fotos(
    orden_id: str,
    datos: TextoFotosRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(requiere("operar")),
):
    orden = _orden_bloqueada(db, orden_id, current_user)
    fotos_operacion.responder(db, orden, str(current_user["user_id"]), datos.texto)
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


@router.post("/{orden_id}/fotos-lote/aceptar", response_model=OrdenResponse)
def aceptar_fotos_lote(
    orden_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante")),
):
    """«Se ve como la propuesta»: no es obligatorio, pero libera el despacho antes."""
    orden = _orden_bloqueada(db, orden_id, current_user)
    fotos_operacion.aceptar(db, orden)
    db.commit()
    return _a_respuesta(db, orden, current_user, detalle=True)


# ==================== Recepción: «¿lo recibiste bien?» ====================

@router.post("/{orden_id}/recibido", response_model=dict)
def confirmar_recibido_orden(
    orden_id: str,
    datos: Optional[RecibidoRequest] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante")),
):
    """El comprador confirma que recibió el pedido completo. Desde ahí la importadora factura y cierra."""
    orden = db.query(Orden).filter(Orden.id == _id_orden(orden_id)).with_for_update().first()
    if orden is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operación no encontrada")
    recepcion_operacion.confirmar(db, orden, current_user, fotos=datos.fotos if datos else None)
    db.commit()
    return {"success": True}


@router.post("/{orden_id}/novedad", response_model=dict, status_code=status.HTTP_201_CREATED)
def reportar_novedad_recepcion(
    orden_id: str,
    datos: NovedadRecepcionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante")),
):
    """El comprador reporta qué llegó distinto, incompleto o dañado: abre una disputa."""
    orden = db.query(Orden).filter(Orden.id == _id_orden(orden_id)).with_for_update().first()
    if orden is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operación no encontrada")
    disputa_id = recepcion_operacion.reportar_novedad(
        db, orden, current_user, datos.motivo.strip(), fotos=datos.fotos, no_coincide=datos.no_coincide,
        video=datos.video,
    )
    db.commit()
    return {"success": True, "disputa_id": disputa_id}


# ==================== Disputas (dispute room) ====================

@router.put("/{orden_id}/reportar-problema", response_model=dict)
async def reportar_problema_orden(
    orden_id: str,
    datos: ReportarProblemaRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("solicitante"))
):
    """Abre una disputa (sala) sobre la orden y marca en_disputa=True."""
    from models.disputa import Disputa, EstadoDisputa, MensajeDisputa, TipoMensajeDisputa

    user_id_str = str(PyUUID(current_user["user_id"]))

    try:
        orden_id_str = str(PyUUID(orden_id))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ID de operación inválido")

    orden = db.query(Orden).filter(
        Orden.id == orden_id_str,
        Orden.solicitante_id == user_id_str
    ).first()

    if not orden:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operación no encontrada")

    existente = db.query(Disputa).filter(Disputa.orden_id == orden_id_str).first()
    if existente and existente.estado not in (EstadoDisputa.resuelta.value, EstadoDisputa.cerrada.value):
        raise HTTPException(status_code=400, detail="Ya existe una disputa abierta para esta operación")

    orden.en_disputa = True
    orden.motivo_disputa = datos.motivo
    orden.fecha_actualizacion = get_db_now(db)

    disputa = Disputa(
        id=str(uuid4()),
        orden_id=orden_id_str,
        abierta_por_usuario_id=user_id_str,
        estado=EstadoDisputa.abierta.value,
        motivo=datos.motivo,
    )
    db.add(disputa)
    db.flush()
    db.add(MensajeDisputa(
        id=str(uuid4()),
        disputa_id=disputa.id,
        autor_id=user_id_str,
        contenido=f"Disputa abierta: {datos.motivo}",
        tipo=TipoMensajeDisputa.sistema.value,
    ))
    db.commit()

    return {"success": True, "en_disputa": True, "disputa_id": disputa.id}
