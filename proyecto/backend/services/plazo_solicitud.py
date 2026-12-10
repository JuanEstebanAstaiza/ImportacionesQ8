from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import EstadoPropuesta, Propuesta
from services.eventos import registrar_evento
from services.notificacion_service import crear_notificacion


def vencio_recepcion(cotizacion: Cotizacion, ahora: datetime) -> bool:
    if cotizacion.plazo_suspendido_en is not None:
        return False
    return cotizacion.fecha_limite_propuestas is not None and ahora > cotizacion.fecha_limite_propuestas


def vencer_sin_propuestas(db: Session, cotizacion: Cotizacion, ahora: datetime) -> bool:
    """Requiere la fila de cotización bloqueada."""
    if cotizacion.estado not in (EstadoCotizacion.abierta.value, EstadoCotizacion.dirigida.value):
        return False
    if not vencio_recepcion(cotizacion, ahora):
        return False
    enviada = db.query(Propuesta.id).filter(
        Propuesta.cotizacion_id == cotizacion.id,
        Propuesta.estado != EstadoPropuesta.borrador.value,
    ).with_for_update().first()
    if enviada:
        return False
    anterior = cotizacion.estado
    cotizacion.estado = EstadoCotizacion.vencida.value
    registrar_evento(
        db, "solicitud_vencida", cotizacion_id=cotizacion.id,
        estado_anterior=anterior, estado_nuevo=EstadoCotizacion.vencida.value,
        datos={"fecha_limite_propuestas": cotizacion.fecha_limite_propuestas.isoformat()},
    )
    crear_notificacion(
        db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
        titulo="Tu solicitud venció sin propuestas",
        mensaje="El plazo para recibir propuestas terminó.",
        data={"cotizacion_id": str(cotizacion.id)},
    )
    return True


def vencer_solicitudes(db: Session, ahora: datetime, solicitante_id: Optional[str] = None) -> int:
    consulta = db.query(Cotizacion.id).filter(
        Cotizacion.estado.in_((EstadoCotizacion.abierta.value, EstadoCotizacion.dirigida.value)),
        Cotizacion.fecha_limite_propuestas < ahora,
        Cotizacion.plazo_suspendido_en.is_(None),
    )
    if solicitante_id is not None:
        consulta = consulta.filter(Cotizacion.solicitante_id == str(solicitante_id))
    ids = consulta.order_by(Cotizacion.id).all()
    total = 0
    for (cotizacion_id,) in ids:
        cotizacion = db.query(Cotizacion).filter(
            Cotizacion.id == cotizacion_id,
        ).with_for_update().populate_existing().first()
        if cotizacion and vencer_sin_propuestas(db, cotizacion, ahora):
            total += 1
        db.commit()
    return total


ESTADOS_CON_PLAZO = (
    EstadoCotizacion.abierta.value,
    EstadoCotizacion.dirigida.value,
    EstadoCotizacion.propuestas_recibidas.value,
)


def rellenar_plazos(db: Session) -> int:
    """Pone plazo a las solicitudes publicadas que nacieron sin él (revisión 9 dic, punto 7).

    El plazo se cuenta como en una publicación nueva: `dias_propuestas` días hábiles desde
    la publicación (o la creación, si no hay fecha de publicación). Después, la pasada
    periódica las vence o las cierra sin elección como a cualquier otra. No hace commit.
    """
    from services import parametros_importacion as parametros
    from utils.dias_habiles import fin_dias_habiles

    dias = parametros.numero(db, "dias_propuestas")
    sin_plazo = db.query(Cotizacion).filter(
        Cotizacion.estado.in_(ESTADOS_CON_PLAZO),
        Cotizacion.fecha_limite_propuestas.is_(None),
    ).all()
    total = 0
    for cotizacion in sin_plazo:
        inicio = cotizacion.fecha_publicacion or cotizacion.fecha_creacion
        if inicio is None:
            continue
        cotizacion.fecha_limite_propuestas = fin_dias_habiles(inicio, dias)
        registrar_evento(
            db, "plazo_propuestas_asignado", cotizacion_id=cotizacion.id,
            datos={"fecha_limite_propuestas": cotizacion.fecha_limite_propuestas.isoformat(), "relleno": True},
        )
        total += 1
    return total
