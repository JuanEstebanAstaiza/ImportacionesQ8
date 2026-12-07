"""Suspensión temporal de la rotación por elecciones no confirmadas."""
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models.evento import Evento
from models.importador import Importador
from models.usuario import Usuario
from services.eventos import registrar_evento
from services.notificacion_service import crear_notificacion

FALLOS = ("eleccion_vencida", "propuesta_no_confirmada")
SUSPENSION = "suspension_rotacion"


def _hace_un_ano(ahora: datetime) -> datetime:
    try:
        return ahora.replace(year=ahora.year - 1)
    except ValueError:
        return ahora.replace(year=ahora.year - 1, day=28)


def suspendida_hasta(db: Session, importador_id: str, ahora: datetime) -> Optional[datetime]:
    ultima = db.query(Evento).filter(
        Evento.importador_id == str(importador_id),
        Evento.tipo == SUSPENSION,
        Evento.fecha <= ahora,
    ).order_by(Evento.fecha.desc()).with_for_update().first()
    if ultima and ahora < ultima.fecha + timedelta(days=30):
        return ultima.fecha + timedelta(days=30)
    return None


def registrar_fallo(db: Session, importador_id: str, ahora: datetime) -> None:
    """Cuenta el fallo recién agregado y notifica o suspende sin confirmar la transacción."""
    empresa = db.query(Importador).filter(Importador.id == str(importador_id)).with_for_update().first()
    if empresa is None:
        raise ValueError("No se encontró la importadora de la elección")
    db.flush()
    ultima = db.query(Evento).filter(
        Evento.importador_id == str(importador_id), Evento.tipo == SUSPENSION, Evento.fecha <= ahora,
    ).order_by(Evento.fecha.desc()).with_for_update().first()
    desde = _hace_un_ano(ahora)
    fallos = db.query(Evento).filter(
        Evento.importador_id == str(importador_id), Evento.tipo.in_(FALLOS),
        Evento.fecha >= desde, Evento.fecha <= ahora,
    )
    if ultima:
        fallos = fallos.filter(Evento.fecha > ultima.fecha)
    cantidad = len(fallos.with_for_update().all())
    if ultima and ahora < ultima.fecha + timedelta(days=30):
        return
    if cantidad < 2:
        return
    if cantidad >= 3:
        hasta = ahora + timedelta(days=30)
        registrar_evento(db, SUSPENSION, importador_id=importador_id, fecha=ahora,
                         datos={"hasta": hasta.isoformat(), "fallos": cantidad})
        titulo = "Suspensión temporal de la rotación"
        mensaje = "Tres elecciones sin confirmar en 12 meses suspenden tu participación en la rotación durante 30 días."
    else:
        hasta = None
        titulo = "Aviso sobre elecciones sin confirmar"
        mensaje = "Una tercera elección sin confirmar en 12 meses suspenderá tu participación en la rotación durante 30 días."
    for usuario in db.query(Usuario).filter(
        Usuario.importador_id == str(importador_id), Usuario.rol == "importador", Usuario.activo.is_(True),
    ).all():
        crear_notificacion(
            db, usuario_id=str(usuario.id), tipo="propuesta", titulo=titulo, mensaje=mensaje,
            data={"suspendida_hasta": hasta.isoformat() if hasta else None},
        )
