"""Preguntas antes de la Conexión, sin chat (pasos 3 y 6).

- **Aclaración**: la importadora pregunta sobre una solicitud y el comprador
  responde. En una dirigida, el plazo de la propuesta se suspende mientras el
  comprador responde. En una abierta, las aclaraciones respondidas las ven todas
  las importadoras que la recibieron, sin decir quién preguntó (D).
- **Pregunta sobre una propuesta**: el comprador pregunta y la importadora
  responde en 1 día hábil. Si el precio cambia, la importadora sube una versión
  nueva de la propuesta (la anterior queda guardada).

Todo texto pasa por el filtro de contacto: un teléfono escrito en una pregunta
no llega al otro lado.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from importacion import ciclo, parametros
from models.cotizacion import Cotizacion
from models.importacion import PreguntaImportacion
from models.propuesta import Propuesta
from services.filtro_contacto import filtrar
from utils.dias_habiles import limite_habil


class ErrorPregunta(Exception):
    def __init__(self, mensaje: str, codigo: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


def _limpio(texto: str, minimo: int = 5) -> tuple:
    texto = (texto or "").strip()
    if len(texto) < minimo:
        raise ErrorPregunta(f"Escribe al menos {minimo} caracteres")
    if len(texto) > 2000:
        raise ErrorPregunta("Máximo 2000 caracteres")
    resultado = filtrar(texto)
    return resultado.texto, resultado.hallazgos


def pedir_aclaracion(db: Session, cotizacion: Cotizacion, importador_id: str, usuario: dict,
                     texto: str) -> PreguntaImportacion:
    from services.notificacion_service import notificar

    if getattr(cotizacion.estado, "value", cotizacion.estado) not in ciclo.RECIBE_PROPUESTAS:
        raise ErrorPregunta("Esta solicitud ya no recibe aclaraciones", 409)
    pregunta, hallazgos = _limpio(texto)
    ahora = datetime.utcnow()
    fila = PreguntaImportacion(
        cotizacion_id=cotizacion.id, importador_id=importador_id, tipo="aclaracion", pregunta=pregunta,
        contacto_detectado=hallazgos or None, preguntada_por=str(usuario["user_id"]),
        limite_respuesta_en=limite_habil(ahora, parametros.numero(db, "dias_respuesta")),
    )
    db.add(fila)
    ciclo.pausar_plazo(cotizacion, ahora)
    notificar(db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
              titulo="Una importadora pide una aclaración",
              mensaje=f"Sobre «{cotizacion.nombre_producto}»: {pregunta[:200]}",
              data={"cotizacion_id": str(cotizacion.id), "evento": "aclaracion"},
              enlace_relativo="/cotizaciones", whatsapp=False)
    return fila


def responder_aclaracion(db: Session, fila: PreguntaImportacion, cotizacion: Cotizacion, usuario: dict,
                         texto: str) -> None:
    from routers.cotizaciones import _notificar_empresa

    if fila.tipo != "aclaracion" or fila.respondida_en:
        raise ErrorPregunta("Esta aclaración ya fue respondida", 409)
    fila.respuesta, hallazgos = _limpio(texto, 2)
    if hallazgos:
        fila.contacto_detectado = (fila.contacto_detectado or []) + hallazgos
    fila.respondida_por = str(usuario["user_id"])
    fila.respondida_en = datetime.utcnow()
    db.flush()
    pendientes = db.query(PreguntaImportacion).filter(
        PreguntaImportacion.cotizacion_id == cotizacion.id, PreguntaImportacion.tipo == "aclaracion",
        PreguntaImportacion.respondida_en.is_(None),
    ).count()
    if not pendientes:
        ciclo.reanudar_plazo(cotizacion, fila.respondida_en)
    _notificar_empresa(db, importador_id=fila.importador_id, tipo="cotizacion",
                       titulo="El comprador respondió tu aclaración",
                       mensaje=f"Solicitud de {cotizacion.nombre_producto}: {fila.respuesta[:200]}",
                       data={"cotizacion_id": str(cotizacion.id)}, enlace_relativo="/cotizaciones")


def preguntar_propuesta(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, usuario: dict,
                        texto: str) -> PreguntaImportacion:
    from routers.cotizaciones import _notificar_empresa

    if str(propuesta.cotizacion_id) != str(cotizacion.id):
        raise ErrorPregunta("La propuesta no es de esta solicitud", 404)
    pregunta, hallazgos = _limpio(texto)
    ahora = datetime.utcnow()
    fila = PreguntaImportacion(
        cotizacion_id=cotizacion.id, propuesta_id=propuesta.id, importador_id=propuesta.importador_id,
        tipo="propuesta", pregunta=pregunta, contacto_detectado=hallazgos or None,
        preguntada_por=str(usuario["user_id"]),
        limite_respuesta_en=limite_habil(ahora, parametros.numero(db, "dias_respuesta")),
    )
    db.add(fila)
    _notificar_empresa(db, importador_id=propuesta.importador_id, tipo="propuesta",
                       titulo="Te hicieron una pregunta sobre tu propuesta",
                       mensaje=f"Solicitud de {cotizacion.nombre_producto}: {pregunta[:200]}",
                       data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
                       enlace_relativo="/cotizaciones")
    return fila


def responder_pregunta(db: Session, fila: PreguntaImportacion, cotizacion: Cotizacion, usuario: dict,
                       texto: str) -> None:
    from services.notificacion_service import notificar

    if fila.tipo != "propuesta" or fila.respondida_en:
        raise ErrorPregunta("Esta pregunta ya fue respondida", 409)
    fila.respuesta, hallazgos = _limpio(texto, 2)
    if hallazgos:
        fila.contacto_detectado = (fila.contacto_detectado or []) + hallazgos
    fila.respondida_por = str(usuario["user_id"])
    fila.respondida_en = datetime.utcnow()
    notificar(db, usuario_id=cotizacion.solicitante_id, tipo="propuesta",
              titulo="Respondieron tu pregunta",
              mensaje=f"Sobre la propuesta para {cotizacion.nombre_producto}: {fila.respuesta[:200]}",
              data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(fila.propuesta_id)},
              enlace_relativo="/cotizaciones", whatsapp=False)


def visibles(db: Session, cotizacion: Cotizacion, *, comprador: bool, importador_id: Optional[str]) -> List[dict]:
    filas = (db.query(PreguntaImportacion).filter(PreguntaImportacion.cotizacion_id == cotizacion.id)
             .order_by(PreguntaImportacion.fecha_creacion.asc()).all())
    salida = []
    for f in filas:
        propia = importador_id is not None and str(f.importador_id) == str(importador_id)
        if not comprador and not propia:
            # Otra importadora: solo aclaraciones ya respondidas de una abierta, sin decir quién preguntó.
            if not (f.tipo == "aclaracion" and f.respondida_en and cotizacion.modalidad == "abierta"):
                continue
        salida.append({
            "id": f.id, "tipo": f.tipo, "propuesta_id": f.propuesta_id, "pregunta": f.pregunta,
            "respuesta": f.respuesta, "limite_respuesta_en": f.limite_respuesta_en,
            "respondida_en": f.respondida_en, "fecha": f.fecha_creacion, "propia": propia,
        })
    return salida
