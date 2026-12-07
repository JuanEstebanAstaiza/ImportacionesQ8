from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text

from database import Base


class AclaracionCotizacion(Base):
    __tablename__ = "aclaraciones_cotizacion"
    __table_args__ = (
        Index("ix_aclaraciones_cotizacion_empresa", "cotizacion_id", "importador_id"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    cotizacion_id = Column(String(36), ForeignKey("cotizaciones.id"), nullable=False, index=True)
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=False)
    pregunta = Column(Text, nullable=False)
    fecha_pregunta = Column(DateTime, nullable=False, default=datetime.utcnow)
    respuesta = Column(Text, nullable=True)
    fecha_respuesta = Column(DateTime, nullable=True)
    respondida_por_usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
