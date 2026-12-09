"""Suspensión temporal de la rotación por elecciones no confirmadas."""
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models.evento import Evento
from models.importador import Importador
from models.usuario import Usuario
from services import parametros_importacion as parametros
from services.eventos import registrar_evento
from services.notificacion_service import crear_notificacion

FALLOS = ("eleccion_vencida", "propuesta_no_confirmada")
SUSPENSION = "suspension_rotacion"


def _hace_meses(ahora: datetime, meses: int) -> datetime:
    """La misma fecha `meses` atrás (el 31 cae al último día del mes si no existe)."""
    total = ahora.year * 12 + ahora.month - 1 - meses
    anio, mes = divmod(total, 12)
    for dia in (ahora.day, 30, 29, 28):
        try:
            return ahora.replace(year=anio, month=mes + 1, day=dia)
        except ValueError:
            continue
    return ahora.replace(year=anio, month=mes + 1, day=28)


def _fin(suspension: Optional[Evento]) -> Optional[datetime]:
    """Fin de una suspensión: guarda su `hasta` (los días fuera vigentes al suspender)."""
    if suspension is None:
        return None
    try:
        hasta = datetime.fromisoformat(str((suspension.datos or {}).get("hasta") or ""))
    except ValueError:
        hasta = None
    return hasta or suspension.fecha + timedelta(days=30)


def _reglas(db: Session) -> tuple:
    """(fallos que suspenden, meses de la ventana, días fuera), editables en el admin."""
    return (parametros.numero(db, "rotacion_fallos"), parametros.numero(db, "rotacion_meses"),
            parametros.numero(db, "rotacion_dias_fuera"))


def suspendida_hasta(db: Session, importador_id: str, ahora: datetime) -> Optional[datetime]:
    ultima = db.query(Evento).filter(
        Evento.importador_id == str(importador_id),
        Evento.tipo == SUSPENSION,
        Evento.fecha <= ahora,
    ).order_by(Evento.fecha.desc()).with_for_update().first()
    hasta = _fin(ultima)
    return hasta if hasta and ahora < hasta else None


def registrar_fallo(db: Session, importador_id: str, ahora: datetime) -> None:
    """Cuenta el fallo recién agregado y notifica o suspende sin confirmar la transacción."""
    empresa = db.query(Importador).filter(Importador.id == str(importador_id)).with_for_update().first()
    if empresa is None:
        raise ValueError("No se encontró la importadora de la elección")
    db.flush()
    ultima = db.query(Evento).filter(
        Evento.importador_id == str(importador_id), Evento.tipo == SUSPENSION, Evento.fecha <= ahora,
    ).order_by(Evento.fecha.desc()).with_for_update().first()
    fallos_para_suspender, meses, dias_fuera = _reglas(db)
    desde = _hace_meses(ahora, meses)
    fallos = db.query(Evento).filter(
        Evento.importador_id == str(importador_id), Evento.tipo.in_(FALLOS),
        Evento.fecha >= desde, Evento.fecha <= ahora,
    )
    if ultima:
        fallos = fallos.filter(Evento.fecha > ultima.fecha)
    cantidad = len(fallos.with_for_update().all())
    fin = _fin(ultima)
    if fin and ahora < fin:
        return
    if cantidad < fallos_para_suspender - 1:
        return
    if cantidad >= fallos_para_suspender:
        hasta = ahora + timedelta(days=dias_fuera)
        registrar_evento(db, SUSPENSION, importador_id=importador_id, fecha=ahora,
                         datos={"hasta": hasta.isoformat(), "fallos": cantidad})
        titulo = "Suspensión temporal de la rotación"
        mensaje = (f"{fallos_para_suspender} elecciones sin confirmar en {meses} meses suspenden tu participación "
                   f"en la rotación durante {dias_fuera} días.")
    else:
        hasta = None
        titulo = "Aviso sobre elecciones sin confirmar"
        mensaje = (f"Una elección más sin confirmar en {meses} meses suspenderá tu participación en la rotación "
                   f"durante {dias_fuera} días.")
    for usuario in db.query(Usuario).filter(
        Usuario.importador_id == str(importador_id), Usuario.rol == "importador", Usuario.activo.is_(True),
    ).all():
        crear_notificacion(
            db, usuario_id=str(usuario.id), tipo="propuesta", titulo=titulo, mensaje=mensaje,
            data={"suspendida_hasta": hasta.isoformat() if hasta else None},
        )
