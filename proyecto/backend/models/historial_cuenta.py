"""Historial de las cuentas bancarias (de las importadoras y la de Zarpi). Nadie lo borra ni lo edita."""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, event

from database import Base


class HistorialCuenta(Base):
    __tablename__ = "historial_cuentas"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    # None = la cuenta de Zarpi para recibir comisiones.
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=True, index=True)
    cuenta_id = Column(String(36), nullable=True)
    # pedida | verificada | rechazada | detenida | principal | bloqueada | cancelada
    accion = Column(String(20), nullable=False)
    usuario_id = Column(String(36), nullable=True)
    quien = Column(String(200), nullable=False)
    # Enmascaradas: «Bancolombia · Ahorros · ****7788».
    antes = Column(String(150), nullable=True)
    despues = Column(String(150), nullable=True)
    nota = Column(Text, nullable=True)
    ip = Column(String(64), nullable=True)
    dispositivo = Column(String(100), nullable=True)
    fecha = Column(DateTime, nullable=False, default=datetime.utcnow)


def _solo_se_agrega(mapper, connection, fila):
    raise ValueError("El historial de cuentas no se edita ni se borra.")


event.listen(HistorialCuenta, "before_update", _solo_se_agrega)
event.listen(HistorialCuenta, "before_delete", _solo_se_agrega)
