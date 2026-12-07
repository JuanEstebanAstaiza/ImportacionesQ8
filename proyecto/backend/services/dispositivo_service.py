from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from models.dispositivo import DispositivoConfiable
from utils.security import hash_token


def hash_dispositivo(device_token: Optional[str]) -> Optional[str]:
    return hash_token(device_token) if device_token else None


def dispositivo_activo(db: Session, usuario_id: str, device_hash: Optional[str]) -> bool:
    if not device_hash:
        return False
    return db.query(DispositivoConfiable.id).filter(
        DispositivoConfiable.usuario_id == usuario_id,
        DispositivoConfiable.device_hash == device_hash,
        DispositivoConfiable.revocado_en.is_(None),
    ).first() is not None


def registrar_dispositivo(db: Session, usuario_id: str, device_hash: Optional[str]) -> bool:
    """Registra el dispositivo validado y devuelve True si no estaba activo."""
    if not device_hash:
        return False

    ahora = datetime.utcnow()
    dispositivo = db.query(DispositivoConfiable).filter(
        DispositivoConfiable.usuario_id == usuario_id,
        DispositivoConfiable.device_hash == device_hash,
    ).first()
    es_nuevo = dispositivo is None or dispositivo.revocado_en is not None

    if dispositivo is None:
        db.add(DispositivoConfiable(
            usuario_id=usuario_id,
            device_hash=device_hash,
            creado_en=ahora,
            ultimo_uso_en=ahora,
        ))
    else:
        dispositivo.revocado_en = None
        dispositivo.ultimo_uso_en = ahora
    return es_nuevo
