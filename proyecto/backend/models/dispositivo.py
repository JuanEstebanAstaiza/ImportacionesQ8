from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint

from database import Base


class DispositivoConfiable(Base):
    __tablename__ = "dispositivos_confiables"
    __table_args__ = (
        UniqueConstraint("usuario_id", "device_hash", name="uq_dispositivo_usuario_hash"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=False, index=True)
    device_hash = Column(String(64), nullable=False)
    creado_en = Column(DateTime, default=datetime.utcnow, nullable=False)
    ultimo_uso_en = Column(DateTime, default=datetime.utcnow, nullable=False)
    revocado_en = Column(DateTime, nullable=True)
