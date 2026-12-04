"""Revisión de solicitudes por el equipo de Zarpi (paso 2, pantalla Z1).

Objetivo: publicar solo solicitudes que se pueden cotizar, y que ninguna quede
sin revisar. El sistema detecta teléfonos, correos, enlaces y redes y los oculta
al publicar; la categoría es obligatoria porque decide qué importadoras la
reciben. Zarpi no edita el contenido: si falta algo, la devuelve al comprador
con un mensaje. Cada acción queda en la bitácora de eventos (quién, fecha y hora).
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from importacion import ciclo, parametros
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.importacion import PreguntaImportacion
from services.eventos import TiposEvento, evento_solicitud
from services.filtro_contacto import filtrar
from utils.dias_habiles import limite_habil

E = EstadoCotizacion
CAMPOS_FILTRADOS = ("nombre_producto", "descripcion_cliente", "notas_adicionales", "medidas", "color")


class ErrorRevision(Exception):
    def __init__(self, mensaje: str, codigo: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


def _estado(valor) -> str:
    return getattr(valor, "value", valor)


def detectar(cotizacion: Cotizacion) -> List[Dict[str, str]]:
    hallazgos = []
    for campo in CAMPOS_FILTRADOS:
        for h in filtrar(getattr(cotizacion, campo, None)).hallazgos:
            hallazgos.append({**h, "campo": campo})
    return hallazgos


def limite_revision(db: Session, cotizacion: Cotizacion) -> datetime:
    # Reenviada tras devolverla: el plazo corre desde el reenvío.
    base = cotizacion.fecha_actualizacion if cotizacion.mensaje_revision else cotizacion.fecha_creacion
    return limite_habil(base or datetime.utcnow(), parametros.numero(db, "dias_revision"))


def cola(db: Session) -> List[Cotizacion]:
    return (db.query(Cotizacion).filter(Cotizacion.estado == E.en_revision.value)
            .order_by(Cotizacion.fecha_creacion.asc()).all())


def por_vencer(db: Session, ahora: Optional[datetime] = None) -> Dict[str, list]:
    """Lo que vence en menos de 1 día hábil: revisiones, cupos libres, elecciones
    sin confirmar y preguntas sin responder."""
    ahora = ahora or datetime.utcnow()
    corte = limite_habil(ahora, 1)
    revisiones = [c for c in cola(db) if limite_revision(db, c) <= corte]
    cupos = [
        c for c in db.query(Cotizacion).filter(
            Cotizacion.estado.in_(ciclo.RECIBE_PROPUESTAS),
            Cotizacion.limite_propuestas_en.isnot(None),
            Cotizacion.limite_propuestas_en <= corte,
            Cotizacion.limite_propuestas_en >= ahora,
        ).all()
        if (ciclo.resumen_cupos(db, c)["libres"] or 0) > 0
    ]
    elecciones = db.query(Cotizacion).filter(Cotizacion.estado == E.elegida_por_confirmar.value).all()
    preguntas = db.query(PreguntaImportacion).filter(
        PreguntaImportacion.respondida_en.is_(None),
        PreguntaImportacion.limite_respuesta_en.isnot(None),
        PreguntaImportacion.limite_respuesta_en <= corte,
    ).all()
    return {"revisiones": revisiones, "cupos": cupos, "elecciones": elecciones, "preguntas": preguntas}


def _exigir_en_revision(cotizacion: Cotizacion) -> None:
    if _estado(cotizacion.estado) != E.en_revision.value:
        raise ErrorRevision("Esta solicitud ya no está en revisión", 409)


def publicar(db: Session, cotizacion: Cotizacion, admin: dict, categoria: Optional[str]) -> None:
    """Oculta los datos de contacto, fija la categoría y publica. Hace commit."""
    _exigir_en_revision(cotizacion)
    categoria = (categoria or cotizacion.linea_producto or "").strip()
    if not categoria:
        raise ErrorRevision("Elige la categoría: decide qué importadoras reciben la solicitud")
    hallazgos = detectar(cotizacion)
    for campo in CAMPOS_FILTRADOS:
        valor = getattr(cotizacion, campo, None)
        if valor:
            setattr(cotizacion, campo, filtrar(valor).texto)
    cotizacion.linea_producto = categoria[:100]
    cotizacion.contacto_detectado = hallazgos or None
    cotizacion.revisada_por = str(admin["user_id"])
    cotizacion.revisada_en = datetime.utcnow()
    ciclo.publicar(db, cotizacion, usuario=admin)


def devolver(db: Session, cotizacion: Cotizacion, admin: dict, mensaje: str) -> None:
    from services.notificacion_service import notificar

    _exigir_en_revision(cotizacion)
    texto = (mensaje or "").strip()
    if len(texto) < 10:
        raise ErrorRevision("Escribe para el comprador qué le falta a la solicitud (mínimo 10 caracteres)")
    cotizacion.estado = E.devuelta.value
    cotizacion.mensaje_revision = texto[:2000]
    cotizacion.revisada_por = str(admin["user_id"])
    cotizacion.revisada_en = datetime.utcnow()
    evento_solicitud(db, TiposEvento.SOLICITUD_DEVUELTA, cotizacion, usuario=admin,
                     estado_anterior=E.en_revision.value, estado_nuevo=E.devuelta.value, motivo_detalle=texto[:2000])
    notificar(db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
              titulo="Completa tu solicitud para publicarla",
              mensaje=f"«{cotizacion.nombre_producto}»: {texto[:300]}",
              data={"cotizacion_id": str(cotizacion.id), "evento": "solicitud_devuelta"},
              enlace_relativo="/cotizaciones", whatsapp=False)
    db.commit()


def rechazar(db: Session, cotizacion: Cotizacion, admin: dict, motivo: str) -> None:
    from services.notificacion_service import notificar
    from services.tokens_cotizacion import devolver_unidad

    _exigir_en_revision(cotizacion)
    texto = (motivo or "").strip()
    if len(texto) < 5:
        raise ErrorRevision("Indica el motivo del rechazo")
    cotizacion.estado = E.rechazada_revision.value
    cotizacion.mensaje_revision = texto[:2000]
    cotizacion.revisada_por = str(admin["user_id"])
    cotizacion.revisada_en = datetime.utcnow()
    cotizacion.cerrada_en = cotizacion.revisada_en
    devolver_unidad(db, cotizacion, "Solicitud no publicada en la revisión")
    evento_solicitud(db, TiposEvento.SOLICITUD_RECHAZADA, cotizacion, usuario=admin,
                     estado_anterior=E.en_revision.value, estado_nuevo=E.rechazada_revision.value,
                     motivo_detalle=texto[:2000])
    notificar(db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
              titulo="No pudimos publicar tu solicitud",
              mensaje=f"«{cotizacion.nombre_producto}»: {texto[:300]}",
              data={"cotizacion_id": str(cotizacion.id), "evento": "solicitud_rechazada"},
              enlace_relativo="/cotizaciones", whatsapp=False)
    db.commit()


def reenviar(db: Session, cotizacion: Cotizacion, usuario: dict) -> None:
    """El comprador corrigió una solicitud devuelta: vuelve a la cola."""
    if _estado(cotizacion.estado) != E.devuelta.value:
        raise ErrorRevision("Solo puedes reenviar una solicitud devuelta para completar", 409)
    cotizacion.estado = E.en_revision.value
    cotizacion.fecha_actualizacion = datetime.utcnow()
    evento_solicitud(db, TiposEvento.SOLICITUD_REENVIADA, cotizacion, usuario=usuario,
                     estado_anterior=E.devuelta.value, estado_nuevo=E.en_revision.value)
