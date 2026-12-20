import enum
from uuid import uuid4
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, Integer

from database import Base


class PropositoOtp(str, enum.Enum):
    verificacion_email = "verificacion_email"
    login_tardio = "login_tardio"
    # Cambiar la cuenta adonde llega la plata (services/codigo_seguridad.py).
    cuenta_empresa = "cuenta_empresa"
    cuenta_zarpi = "cuenta_zarpi"


class CodigoOtp(Base):
    """
    OTP de un solo uso para verificación de email al registrarse y para
    re-autenticación de dispositivos nuevos, equipo Zarpi y sesiones inactivas.
    El código, el challenge y el identificador de dispositivo se guardan hasheados.
    """
    __tablename__ = "codigos_otp"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=False, index=True)
    proposito = Column(String(30), nullable=False, index=True)
    otp_hash = Column(String(64), nullable=False)
    challenge_token_hash = Column(String(64), nullable=True, unique=True, index=True)
    device_hash = Column(String(64), nullable=True)
    # Resumen de los datos que confirma: si cambian, el código no sirve.
    contexto_hash = Column(String(64), nullable=True)
    bloqueado_hasta = Column(DateTime, nullable=True)
    expira_en = Column(DateTime, nullable=False)
    intentos = Column(Integer, default=0, server_default="0", nullable=False)
    usado = Column(Boolean, default=False, nullable=False)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<CodigoOtp(id={self.id}, proposito={self.proposito}, usado={self.usado})>"
