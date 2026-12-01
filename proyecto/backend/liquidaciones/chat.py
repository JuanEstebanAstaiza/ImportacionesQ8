"""Mensajes embebidos de Liquidaciones y compatibilidad con el historial anterior."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, Iterable, Optional
from uuid import uuid4

from pymongo.database import Database
from pymongo.errors import PyMongoError
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from liquidaciones.identidad import cuenta_de
from models.chat import ConversacionChat, MensajeChat, TipoConversacion
from models.usuario import Usuario

logger = logging.getLogger("importacionesq8")

CAMPO_EN_SUITE = "chat_en_suite"
AUTOR_EQUIPO = "Soporte Zarpi"
# Clave de `metadata` que solo escribe el backend (nombre del autor y documento
# adjunto). Lo que mande el cliente con esta clave se descarta.
CLAVE_METADATA = "liquidaciones"
ERRORES_CHAT = (SQLAlchemyError, PyMongoError, ValueError)


def _cuenta_de_usuario(usuario: Usuario) -> str:
    return cuenta_de({"user_id": str(usuario.id), "rol": usuario.rol, "importador_id": usuario.importador_id})


def actualizar_resumen(mongo: Database, sql: Session, operacion_id: str) -> None:
    """Contador y fecha del último mensaje en la operación (para el monitoreo)."""
    total, ultimo = sql.query(func.count(MensajeChat.id), func.max(MensajeChat.fecha_envio)).filter(
        MensajeChat.conversacion_id == operacion_id
    ).one()
    valores: Dict[str, Any] = {"total_mensajes": total}
    if ultimo:
        valores["ultimo_mensaje_en"] = ultimo
    try:
        mongo.operaciones.update_one({"_id": operacion_id}, {"$max": valores})
    except PyMongoError:
        logger.exception("No se pudo actualizar el resumen del chat de reserva %s", operacion_id)


def cuenta_participa(operacion: Dict, usuario: dict) -> bool:
    return lado_de_cuenta(operacion, cuenta_de(usuario)) is not None


def lado_de_cuenta(operacion: Dict, cuenta: str) -> Optional[str]:
    if cuenta == operacion["cuenta_comprador"]:
        return "comprador"
    if cuenta == operacion["cuenta_vendedor"]:
        return "vendedor"
    return None


def lados_de_usuarios(sql: Session, operacion: Dict, usuario_ids: Iterable[Any]) -> Dict[str, str]:
    """Lado de cada usuario (comprador, vendedor o equipo) en una sola consulta."""
    ids = {str(i) for i in usuario_ids if i}
    if not ids:
        return {}
    return {str(u.id): lado_de_cuenta(operacion, _cuenta_de_usuario(u)) or "equipo"
            for u in sql.query(Usuario).filter(Usuario.id.in_(ids)).all()}


def operacion_de_conversacion(mongo: Database, conversacion: ConversacionChat) -> Optional[Dict]:
    if conversacion.tipo != TipoConversacion.reserva.value:
        return None
    return mongo.operaciones.find_one({"_id": str(conversacion.id)})


def registrar_mensaje(mongo: Database, sql: Optional[Session], operacion: Dict, *, contenido: str, tipo: str = "texto",
                      remitente_id: Optional[str] = None, autor: Optional[str] = None,
                      archivo: Optional[Dict] = None, remitente_cuenta: Optional[str] = None) -> Dict:
    """Guarda mensajes nuevos en la base propia de Liquidaciones."""
    mensaje = {
        "_id": str(uuid4()), "operacion_id": str(operacion["_id"]),
        "remitente_id": remitente_id, "remitente_cuenta": remitente_cuenta,
        "remitente_nombre": autor, "contenido": contenido, "tipo": tipo,
        "archivo": archivo, "fecha": datetime.utcnow(),
    }
    mongo.mensajes.insert_one(mensaje)
    mongo.operaciones.update_one(
        {"_id": operacion["_id"]},
        {"$max": {"ultimo_mensaje_en": mensaje["fecha"]}, "$inc": {"total_mensajes": 1}},
    )
    return mensaje


def avisar_en_chat(mongo: Database, sql: Optional[Session], operacion: Dict, contenido: str, *,
                   tipo: str = "sistema", remitente_id: Optional[str] = None,
                   archivo: Optional[Dict] = None, remitente_cuenta: Optional[str] = None,
                   autor: Optional[str] = None) -> None:
    """Mensaje informativo que acompaña una acción ya hecha (reservar, cancelar,
    vencer, adjuntar). Si el chat falla, la acción no se deshace ni responde con
    error: se registra en el log y el resto sigue."""
    try:
        registrar_mensaje(mongo, sql, operacion, contenido=contenido, tipo=tipo,
                          remitente_id=remitente_id, archivo=archivo,
                          remitente_cuenta=remitente_cuenta, autor=autor)
    except ERRORES_CHAT:
        if sql is not None:
            sql.rollback()
        logger.exception("No se pudo registrar el aviso en el chat de la reserva %s", operacion["_id"])


def limpiar_metadata_cliente(metadata: Optional[Dict]) -> Optional[Dict]:
    """Quita de la metadata que manda un cliente la clave reservada al backend:
    con ella se podía firmar un mensaje como «Soporte Zarpi» o poner un enlace
    cualquiera con apariencia de documento de la reserva."""
    if not isinstance(metadata, dict) or CLAVE_METADATA not in metadata:
        return metadata
    return {k: v for k, v in metadata.items() if k != CLAVE_METADATA} or None
