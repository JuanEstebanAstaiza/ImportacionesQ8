from sqlalchemy import Column, DateTime, Index, String, Text
from datetime import datetime

from database import Base


class ConfiguracionPlataforma(Base):
    """Ajustes de operación que el admin cambia sin desplegar (clave → valor).

    Claves en uso (ver `services/configuracion.py`):
    - `asignacion.modo`: "manual" (el admin asigna cada abierta) o "automatica".
    - `asignacion.cupo_por_solicitud`: máximo de empresas por solicitud.
    - `trm.*`: última TRM oficial consultada y el valor de respaldo del admin.
    - `importacion.*`: plazos, cupos y opciones del flujo (`services/parametros_importacion.py`).
    """
    __tablename__ = "configuracion_plataforma"

    clave = Column(String(80), primary_key=True)
    valor = Column(Text, nullable=True)
    actualizado_por = Column(String(36), nullable=True)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class CambioConfiguracionPlataforma(Base):
    """Bitácora de cambios de los módulos y de los parámetros de Importación.

    El valor es texto: los módulos guardan "1"/"0"; las listas de parámetros, JSON.
    """

    __tablename__ = "cambios_configuracion_plataforma"
    __table_args__ = (
        Index("ix_cambios_configuracion_clave_fecha", "clave", "fecha"),
    )

    id = Column(String(36), primary_key=True)
    clave = Column(String(80), nullable=False)
    valor_anterior = Column(Text, nullable=False)
    valor_nuevo = Column(Text, nullable=False)
    usuario_id = Column(String(36), nullable=False)
    fecha = Column(DateTime, default=datetime.utcnow, nullable=False)
