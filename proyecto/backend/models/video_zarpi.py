"""Videos que explican Zarpi. Uno por lugar; el admin los cambia en Contenido › Videos."""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String

from database import Base


class VideoZarpi(Base):
    __tablename__ = "videos_zarpi"

    lugar = Column(String(40), primary_key=True)
    # Enlace tal como lo pegó el admin; el reproductor se arma al leerlo (services/videos_zarpi.py).
    url_vertical = Column(String(500), nullable=True)
    url_horizontal = Column(String(500), nullable=True)
    portada_vertical = Column(String(500), nullable=True)
    portada_horizontal = Column(String(500), nullable=True)
    titulo = Column(String(120), nullable=False)
    # «Juan Pablo, fundador de Zarpi · 30 s»
    pie = Column(String(160), nullable=True)
    boton_texto = Column(String(40), nullable=True)
    activo = Column(Boolean, nullable=False, default=False)
    actualizado_por = Column(String(36), ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
