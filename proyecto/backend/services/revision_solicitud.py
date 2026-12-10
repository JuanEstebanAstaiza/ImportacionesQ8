"""Avisos de la revisión de una solicitud (revisión 9 dic, punto 46).

- Al enviarla (o reenviarla tras una devolución), el comprador recibe «Recibimos tu
  solicitud» con el plazo de revisión (`dias_revision_solicitud` días hábiles), en la
  app y por correo.
- Si el plazo pasa y sigue «en revisión», se avisa una vez al equipo y al comprador.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion, EstadoCotizacion
from models.evento import Evento
from services.eventos import registrar_evento

EVENTO_ATRASO = "revision_atrasada"


def _dias(db: Session) -> int:
    from services import parametros_importacion as parametros

    return parametros.numero(db, "dias_revision_solicitud")


def texto_plazo(dias: int) -> str:
    return f"{dias} día hábil" if dias == 1 else f"{dias} días hábiles"


def _producto(cotizacion: Cotizacion) -> str:
    return cotizacion.nombre_producto or "tu producto"


def avisar_recibida(db: Session, cotizacion: Cotizacion) -> None:
    """El comprador sabe cuánto tarda la revisión. No hace commit."""
    from services.notificacion_service import notificar

    notificar(
        db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
        titulo="Recibimos tu solicitud",
        mensaje=(f"El equipo de Zarpi revisa «{_producto(cotizacion)}» en máximo {texto_plazo(_dias(db))} "
                 "y la publica sin tus datos de contacto. Te avisamos cuando esté publicada."),
        data={"cotizacion_id": str(cotizacion.id)},
        enlace_relativo=f"/cotizaciones/{cotizacion.id}",
        whatsapp=False,
    )


def _inicio_revision(cotizacion: Cotizacion) -> Optional[datetime]:
    # Al reenviarla tras una devolución, el plazo vuelve a contar.
    return cotizacion.fecha_actualizacion or cotizacion.fecha_creacion


def avisar_revisiones_atrasadas(db: Session, ahora: datetime) -> int:
    """Una vez por envío: avisa al equipo y al comprador. Hace commit por solicitud."""
    from models.usuario import Usuario
    from services.notificacion_service import notificar
    from utils.dias_habiles import fin_dias_habiles

    dias = _dias(db)
    total = 0
    pendientes = db.query(Cotizacion).filter(
        Cotizacion.estado == EstadoCotizacion.en_revision.value,
    ).order_by(Cotizacion.fecha_creacion).all()
    for cotizacion in pendientes:
        inicio = _inicio_revision(cotizacion)
        if inicio is None or fin_dias_habiles(inicio, dias) > ahora:
            continue
        ya = db.query(Evento.id).filter(
            Evento.cotizacion_id == str(cotizacion.id),
            Evento.tipo == EVENTO_ATRASO,
            Evento.fecha >= inicio,
        ).first()
        if ya:
            continue
        registrar_evento(db, EVENTO_ATRASO, cotizacion_id=cotizacion.id, fecha=ahora,
                         datos={"dias_revision_solicitud": dias})
        enlace = f"/cotizaciones/{cotizacion.id}"
        for admin in db.query(Usuario).filter(Usuario.rol == "admin", Usuario.activo.is_(True)).all():
            notificar(
                db, usuario_id=str(admin.id), tipo="sistema",
                titulo="Solicitud con la revisión atrasada",
                mensaje=(f"«{_producto(cotizacion)}» lleva más de {texto_plazo(dias)} en revisión. "
                         "Publícala, devuélvela o recházala."),
                data={"cotizacion_id": str(cotizacion.id)},
                enlace_relativo=enlace, whatsapp=False,
            )
        notificar(
            db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
            titulo="Tu solicitud sigue en revisión",
            mensaje=(f"La revisión de «{_producto(cotizacion)}» está tardando más de lo previsto. "
                     "El equipo ya tiene el aviso y te escribimos apenas la publique o si le falta algo."),
            data={"cotizacion_id": str(cotizacion.id)},
            enlace_relativo=enlace, whatsapp=False,
        )
        db.commit()
        total += 1
    return total
