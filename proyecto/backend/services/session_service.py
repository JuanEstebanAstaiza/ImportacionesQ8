from datetime import datetime

from sqlalchemy.orm import Session

from models.dispositivo import DispositivoConfiable
from models.usuario import Usuario


def invalidar_sesiones_usuario(db: Session, usuario: Usuario) -> None:
    usuario.session_version += 1
    db.query(DispositivoConfiable).filter(
        DispositivoConfiable.usuario_id == usuario.id,
        DispositivoConfiable.revocado_en.is_(None),
    ).update(
        {"revocado_en": datetime.utcnow()},
        synchronize_session=False,
    )
