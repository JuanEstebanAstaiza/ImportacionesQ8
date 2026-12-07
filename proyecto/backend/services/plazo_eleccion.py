from datetime import datetime

from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion
from models.propuesta import EstadoPropuesta, Propuesta
from services.eventos import registrar_evento
from services.notificacion_service import crear_notificacion


def vencer_eleccion(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, ahora: datetime) -> bool:
    """Requiere que ambas filas estén bloqueadas en ese orden."""
    if not (
        propuesta.estado == EstadoPropuesta.pendiente.value
        and propuesta.preaceptada_por_solicitante
        and not propuesta.preaceptada_por_empresa
        and propuesta.confirmar_hasta is not None
        and ahora > propuesta.confirmar_hasta
    ):
        return False
    propuesta.preaceptada_por_solicitante = False
    cotizacion.motivo_eleccion = None
    cotizacion.motivo_eleccion_detalle = None
    registrar_evento(
        db, "eleccion_vencida", cotizacion_id=cotizacion.id, propuesta_id=propuesta.id,
        importador_id=propuesta.importador_id,
        datos={"version": propuesta.version_elegida, "confirmar_hasta": propuesta.confirmar_hasta.isoformat()},
        fecha=ahora,
    )
    from services.suspension_rotacion import registrar_fallo

    registrar_fallo(db, propuesta.importador_id, ahora)
    crear_notificacion(
        db, usuario_id=cotizacion.solicitante_id, tipo="propuesta",
        titulo="La elección venció sin confirmación",
        mensaje="Puedes elegir otra propuesta disponible.",
        data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
    )
    return True


def vencer_elecciones(db: Session, ahora: datetime) -> int:
    candidatas = db.query(Propuesta.id, Propuesta.cotizacion_id).filter(
        Propuesta.estado == EstadoPropuesta.pendiente.value,
        Propuesta.preaceptada_por_solicitante.is_(True),
        Propuesta.preaceptada_por_empresa.is_(False),
        Propuesta.confirmar_hasta < ahora,
    ).order_by(Propuesta.cotizacion_id, Propuesta.id).all()
    total = 0
    for propuesta_id, cotizacion_id in candidatas:
        cotizacion = db.query(Cotizacion).filter(Cotizacion.id == cotizacion_id).with_for_update().first()
        propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id).with_for_update().populate_existing().first()
        if cotizacion and propuesta and vencer_eleccion(db, cotizacion, propuesta, ahora):
            total += 1
        db.commit()
    return total
