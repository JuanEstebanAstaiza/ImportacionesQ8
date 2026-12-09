"""Cupo diario de cotizaciones por empresa importadora.

Una empresa puede fijar `Importador.limite_cotizaciones_diarias` para no recibir
más cotizaciones de las que su equipo puede atender en un día. Cuentan las
dirigidas a ella y las abiertas que el matching le repartió, desde la medianoche
de `config.CUPO_COTIZACIONES_UTC_OFFSET_HORAS` (Colombia por defecto).

Con el cupo agotado:
- `POST /cotizaciones` dirigida a la empresa responde 409, así el cliente puede
  elegir otra empresa o publicarla abierta sin perder lo que escribió.
- El matching de abiertas la salta. Queda registrada como no entregada
  (`RecepcionCotizacion.entregada=False`) para no enseñársela luego en la
  bandeja ni aceptar propuestas sobre ella: sin ese registro, la lista general
  de la empresa la volvería a mostrar al día siguiente como si le hubiera llegado.
"""
from datetime import datetime, timedelta
from typing import Dict, Iterable, Optional, Set

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import config
from models.recepcion_cotizacion import RecepcionCotizacion


def _desfase() -> timedelta:
    return timedelta(hours=config.CUPO_COTIZACIONES_UTC_OFFSET_HORAS)


def inicio_dia_utc(ahora: Optional[datetime] = None) -> datetime:
    """Medianoche local de hoy, expresada en UTC naive (como `fecha_recepcion`)."""
    ahora = ahora or datetime.utcnow()
    local = ahora + _desfase()
    return local.replace(hour=0, minute=0, second=0, microsecond=0) - _desfase()


def recibidas_hoy(db: Session, importador_ids: Iterable[str], ahora: Optional[datetime] = None) -> Dict[str, int]:
    """Cupo usado hoy por cada empresa.

    Cuentan las recepciones de hoy y, además, las dirigidas creadas hoy que aún
    esperan la revisión de Zarpi: la dirigida ocupa el cupo del día en que se
    crea, no el del día en que se publica. Por eso una dirigida creada otro día
    y publicada hoy no cuenta hoy, y una rechazada en revisión libera su lugar.
    """
    from models.cotizacion import Cotizacion, EstadoCotizacion

    ids = [str(i) for i in importador_ids]
    if not ids:
        return {}
    inicio = inicio_dia_utc(ahora)
    filas = db.query(RecepcionCotizacion.importador_id, func.count(RecepcionCotizacion.id)).outerjoin(
        Cotizacion, Cotizacion.id == RecepcionCotizacion.cotizacion_id,
    ).filter(
        RecepcionCotizacion.importador_id.in_(ids),
        RecepcionCotizacion.entregada.is_(True),
        RecepcionCotizacion.fecha_recepcion >= inicio,
        or_(Cotizacion.id.is_(None), Cotizacion.modalidad != "dirigida", Cotizacion.fecha_creacion >= inicio),
    ).group_by(RecepcionCotizacion.importador_id).all()
    en_revision = db.query(Cotizacion.importador_id, func.count(Cotizacion.id)).filter(
        Cotizacion.importador_id.in_(ids),
        Cotizacion.modalidad == "dirigida",
        Cotizacion.estado.in_((EstadoCotizacion.en_revision.value, EstadoCotizacion.devuelta.value)),
        Cotizacion.fecha_creacion >= inicio,
    ).group_by(Cotizacion.importador_id).all()
    conteo = {importador_id: 0 for importador_id in ids}
    for importador_id, total in list(filas) + list(en_revision):
        conteo[str(importador_id)] = conteo.get(str(importador_id), 0) + int(total)
    return conteo


def cupo_agotado(limite: Optional[int], recibidas: int) -> bool:
    return limite is not None and recibidas >= limite


def estado_cupo(db: Session, importador, ahora: Optional[datetime] = None) -> dict:
    """Resumen para el panel de la empresa (`GET /importadores/cupo-diario`)."""
    ahora = ahora or datetime.utcnow()
    limite = importador.limite_cotizaciones_diarias
    recibidas = recibidas_hoy(db, [importador.id], ahora).get(str(importador.id), 0)
    return {
        "importador_id": str(importador.id),
        "limite_cotizaciones_diarias": limite,
        "recibidas_hoy": recibidas,
        "disponibles_hoy": None if limite is None else max(0, limite - recibidas),
        "cupo_agotado": cupo_agotado(limite, recibidas),
        "reinicia_en": inicio_dia_utc(ahora) + timedelta(days=1),
    }


def registrar_recepcion(
    db: Session,
    *,
    importador_id: str,
    cotizacion_id: str,
    modalidad: str,
    entregada: bool = True,
    origen: Optional[str] = None,
    asignado_por: Optional[dict] = None,
) -> None:
    """Añade la recepción (y su evento `solicitud_asignada`) a la sesión; el
    commit lo hace quien llama.

    `origen`: "dirigida", "automatica" o "manual". `asignado_por` es el usuario
    (dict del token) cuando la asignó el admin.
    """
    origen = origen or ("dirigida" if modalidad == "dirigida" else "automatica")
    db.add(RecepcionCotizacion(
        importador_id=str(importador_id),
        cotizacion_id=str(cotizacion_id),
        modalidad=modalidad,
        entregada=entregada,
        origen=origen,
        asignado_por=str(asignado_por["user_id"]) if asignado_por else None,
    ))
    if entregada:
        from models.cotizacion import Cotizacion
        from services.eventos import TiposEvento, evento_solicitud

        cotizacion = db.query(Cotizacion).filter(Cotizacion.id == str(cotizacion_id)).first()
        if cotizacion is not None:
            evento_solicitud(
                db, TiposEvento.SOLICITUD_ASIGNADA, cotizacion,
                importador_id=str(importador_id), usuario=asignado_por,
                datos={"origen_asignacion": origen},
            )


def registrar_reparto_abierta(db: Session, *, cotizacion_id: str, entregadas: Iterable[str], omitidas: Iterable[str], confirmar: bool = True) -> None:
    """Deja constancia del reparto de una abierta. Idempotente ante reintentos."""
    for importador_id in entregadas:
        registrar_recepcion(db, importador_id=importador_id, cotizacion_id=cotizacion_id, modalidad="abierta")
    for importador_id in omitidas:
        registrar_recepcion(
            db, importador_id=importador_id, cotizacion_id=cotizacion_id, modalidad="abierta", entregada=False,
        )
    if not confirmar:
        db.flush()
        return
    try:
        db.commit()
    except IntegrityError:
        # El matching ya se había ejecutado para esta cotización: lo registrado
        # la primera vez es lo que vale (eventos incluidos).
        db.rollback()


def cotizaciones_omitidas(db: Session, importador_id: Optional[str]) -> Set[str]:
    """Abiertas que el matching no le entregó a la empresa por tener el cupo agotado."""
    if not importador_id:
        return set()
    filas = db.query(RecepcionCotizacion.cotizacion_id).filter(
        RecepcionCotizacion.importador_id == str(importador_id),
        RecepcionCotizacion.entregada.is_(False),
    ).all()
    return {cotizacion_id for (cotizacion_id,) in filas}


def fue_omitida(db: Session, importador_id: str, cotizacion_id: str) -> bool:
    return db.query(RecepcionCotizacion.id).filter(
        RecepcionCotizacion.importador_id == str(importador_id),
        RecepcionCotizacion.cotizacion_id == str(cotizacion_id),
        RecepcionCotizacion.entregada.is_(False),
    ).first() is not None
