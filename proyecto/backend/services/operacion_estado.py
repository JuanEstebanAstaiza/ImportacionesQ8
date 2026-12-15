"""Aplicar el cambio de etapa de una operación de Importación.

Lo usan el botón «Marcar …» (`PUT /ordenes/{id}/estado`) y el cierre, que ya no
se marca a mano: la operación pasa a «Cerrada» sola cuando están el recibido del
comprador y la factura electrónica de la importadora (`cerrar_si_completa`), sin
importar cuál de los dos llegue primero.

Las validaciones de cada camino (quién puede, pagos, soportes) las hace quien
llama; aquí solo se aplica el cambio con todo lo que lo acompaña: historial,
evento, constancia en el chat, aviso al comprador y comisión con pagos apagados.
"""
import logging
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

import config
from models.orden import ESTADOS_ENTREGADOS, EstadoOrden, HistorialEstadosOrden, Orden

logger = logging.getLogger("importacionesq8")

# Cómo se lee cada estado fuera del código: los mensajes que ve el cliente no
# pueden decir "aduana_nacionalizacion".
# Son los nombres de etapa del documento (services/pagos_orden.ETAPAS), en minúscula.
ETIQUETAS_ESTADO = {
    # La orden nace esperando el anticipo del cliente (ver services/pagos_orden.py).
    "cotizacion_aceptada": "anticipo pendiente",
    "en_produccion": "en producción",
    "transito_internacional": "en tránsito",
    "aduana_nacionalizacion": "en aduana",
    "bodega_local": "en bodega / en ruta",
    "entregado": "entregado · por facturar",
    "cerrada": "cerrada",
    "cancelada": "cancelada",
}

MENSAJE_FALTA_FACTURA = (
    "Adjunta la factura electrónica por el total antes de cerrar la operación: sin factura no se cierra."
)
MENSAJE_FALTA_RECIBIDO = (
    "El comprador todavía no confirma que recibió la mercancía. La operación se cierra sola cuando "
    "lo confirme (o venza su plazo) y la factura electrónica esté adjunta."
)


def _valor(estado) -> str:
    return estado.value if isinstance(estado, EstadoOrden) else str(estado)


def de_producto(db: Session, orden: Orden) -> str:
    """« de <producto>» para los avisos al cotizante, si se conoce."""
    from models.cotizacion import Cotizacion

    nombre = db.query(Cotizacion.nombre_producto).filter(Cotizacion.id == orden.cotizacion_id).scalar()
    return f" de {nombre}" if nombre else ""


def anotar_en_chat(db: Session, *, orden: Orden, remitente_id: str, contenido: str,
                   metadata: Optional[dict] = None) -> None:
    """Constancia en el chat de seguimiento. Best-effort: sin hilo, el cambio no falla."""
    try:
        from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat

        conversacion = db.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == orden.cotizacion_id
        ).first()
        if not conversacion:
            return
        db.add(MensajeChat(
            id=str(uuid4()),
            conversacion_id=conversacion.id,
            remitente_id=str(remitente_id),
            contenido=contenido,
            tipo=TipoMensajeChat.sistema.value,
            metadata_json=metadata,
        ))
    except Exception:
        logger.warning("No se pudo anotar en el chat de la orden %s", orden.id)


def aplicar_cambio(db: Session, orden: Orden, nuevo_estado: str, usuario: dict,
                   ahora: Optional[datetime] = None) -> None:
    """Pasa la operación a `nuevo_estado`. No hace commit."""
    from services import pagos_orden
    from services.eventos import evento_pedido
    from services.notificacion_service import notificar

    ahora = ahora or datetime.utcnow()
    estado_actual = _valor(orden.estado)
    actor_id = str(usuario["user_id"])
    # Con el anticipo ya pagado la etapa se lee «anticipo pagado», no «pendiente».
    anterior_txt = pagos_orden.etiqueta_etapa(orden).lower()

    if not pagos_orden.pagos_obligatorios(db):
        # Pago opcional: la comisión de los hitos de la etapa que se deja se causa igual.
        from services.comisiones import causar_fracciones_por_etapa

        causar_fracciones_por_etapa(db, orden, estado_actual, actor_id)
    if estado_actual == EstadoOrden.cotizacion_aceptada.value:
        # Con pagos apagados nadie confirma el anticipo: marcar la primera etapa la vuelve operación.
        pagos_orden.pasar_a_operacion(db, orden)

    orden.estado = nuevo_estado
    orden.fecha_actualizacion = ahora
    if nuevo_estado == EstadoOrden.entregado.value:
        orden.entregado_en = ahora
    db.add(HistorialEstadosOrden(
        orden_id=str(orden.id),
        estado_anterior=estado_actual,
        estado_nuevo=nuevo_estado,
        fecha_cambio=ahora,
        usuario_id=actor_id if usuario.get("rol") != "sistema" else None,
    ))
    evento_pedido(db, orden, estado_anterior=estado_actual, estado_nuevo=nuevo_estado, usuario=usuario)

    nuevo_txt = ETIQUETAS_ESTADO.get(nuevo_estado, nuevo_estado)
    anotar_en_chat(
        db, orden=orden, remitente_id=actor_id,
        contenido=f"Estado del embarque actualizado: {anterior_txt} → {nuevo_txt}.",
    )

    mensaje = f"Tu operación{de_producto(db, orden)} pasó de «{anterior_txt}» a «{nuevo_txt}»."
    if pagos_orden.soporte_de_etapa_presente(db, str(orden.id), nuevo_estado):
        mensaje += " La importadora adjuntó el soporte de esta etapa; lo encuentras en la operación."
    titulo = f"Nuevo estado de tu operación: {nuevo_txt}"
    if nuevo_estado == EstadoOrden.entregado.value:
        from services import recepcion_operacion
        from utils.dias_habiles import fecha_colombia_texto

        limite = recepcion_operacion.plazo_confirmacion(db, orden)
        titulo = "¿Recibiste tu pedido completo?"
        mensaje = (
            f"La importadora marcó como entregada tu operación{de_producto(db, orden)}. "
            "Confirma que lo recibiste completo o reporta una novedad desde la operación"
            + (f" antes del final del {fecha_colombia_texto(limite)}" if limite else "")
            + ". Si no respondes, se da por recibido."
        )
    elif nuevo_estado == EstadoOrden.cerrada.value:
        titulo = "Tu operación quedó cerrada"
        mensaje = (
            f"Tu operación{de_producto(db, orden)} quedó cerrada con la factura electrónica de la importadora. "
            "La encuentras en la operación. Cuéntanos cómo te fue calificando a la importadora."
        )
    notificar(
        db,
        usuario_id=orden.solicitante_id,
        tipo="orden",
        titulo=titulo,
        mensaje=mensaje,
        data={"orden_id": str(orden.id), "estado_anterior": estado_actual, "estado_nuevo": nuevo_estado},
        enlace_relativo="/ordenes",
    )

    if config.redis_client:
        try:
            config.redis_client.publish(
                f"orden:{orden.id}:notificaciones",
                str({
                    "tipo": "cambio_estado",
                    "orden_id": str(orden.id),
                    "estado_anterior": estado_actual,
                    "estado_nuevo": nuevo_estado,
                    "fecha_cambio": ahora.isoformat(),
                }),
            )
        except Exception:
            logger.warning("No se pudo publicar notificación Redis para orden %s", orden.id)

    if nuevo_estado in ESTADOS_ENTREGADOS:
        # Llegada y cierre del pedido: momentos naturales para reevaluar el tier.
        from services.tier_service import recalcular_tier_best_effort

        recalcular_tier_best_effort(db, orden.solicitante_id)


def falta_para_cerrar(db: Session, orden: Orden) -> Optional[str]:
    """Lo que impide cerrar una operación entregada, o None si ya se puede."""
    from services import pagos_orden

    if not pagos_orden.soporte_de_etapa_presente(db, str(orden.id), EstadoOrden.cerrada.value):
        return MENSAJE_FALTA_FACTURA
    if orden.recibido_confirmado_en is None:
        return MENSAJE_FALTA_RECIBIDO
    return None


def cerrar_si_completa(db: Session, orden: Orden, usuario: dict, ahora: Optional[datetime] = None) -> bool:
    """Entregada + recibido + factura → «Cerrada». Devuelve si la cerró. No hace commit."""
    if _valor(orden.estado) != EstadoOrden.entregado.value or falta_para_cerrar(db, orden):
        return False
    aplicar_cambio(db, orden, EstadoOrden.cerrada.value, usuario, ahora)
    return True
