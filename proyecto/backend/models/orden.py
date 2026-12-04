from sqlalchemy import Column, String, Float, Boolean, DateTime, Text, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import relationship, object_session
from uuid import uuid4
from datetime import datetime
import enum
from database import Base

class EstadoOrden(str, enum.Enum):
    # «Orden generada · pago pendiente»: el valor se conserva por compatibilidad
    # (eventos, métricas, órdenes ya creadas). No pasa a producción hasta que la
    # empresa confirma un comprobante de pago del cliente (ComprobantePagoOrden).
    cotizacion_aceptada = "cotizacion_aceptada"
    anticipo_pagado = "anticipo_pagado"
    en_produccion = "en_produccion"
    transito_internacional = "transito_internacional"
    aduana_nacionalizacion = "aduana_nacionalizacion"
    bodega_local = "bodega_local"
    entregado = "entregado"
    cerrada = "cerrada"

class TipoDocumentoOrden(str, enum.Enum):
    factura_proforma = "factura_proforma"
    factura_comercial = "factura_comercial"
    packing_list = "packing_list"
    comprobante_pago = "comprobante_pago"

class Orden(Base):
    __tablename__ = "ordenes"

    # Usar String(36) para UUID portable entre MySQL y SQLite
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    # unique=True: una cotización solo puede convertirse en UNA orden (1:1). Esta
    # restricción a nivel de base de datos es la garantía ACID real contra la
    # creación de órdenes duplicadas bajo condiciones de carrera (ej. reintentos
    # del webhook de Wompi o doble clic del usuario).
    cotizacion_id = Column(String(36), ForeignKey("cotizaciones.id"), nullable=False, unique=True)
    importador_id = Column(String(36), nullable=False)
    solicitante_id = Column(String(36), nullable=False)
    # Asesor de la empresa que reclamó la cotización de origen (heredado al
    # crear la orden). NULL si nadie la reclamó antes de aceptar la propuesta.
    asesor_asignado_id = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    estado = Column(String(30), default=EstadoOrden.cotizacion_aceptada)
    precio_acordado_usd = Column(Float, nullable=False)
    tiempo_estimado_entrega = Column(String(100), nullable=True)
    condiciones_adicionales = Column(Text, nullable=True)
    # Copia congelada de la marca de embarque en el momento de crear la orden
    # ("ctl-prendascontrol"). Se guarda y no se recalcula: si la empresa cambia
    # su prefijo más adelante, las cajas ya rotuladas y los documentos emitidos
    # tienen que seguir cuadrando. Ver `utils/shipping_mark.py`.
    shipping_mark = Column(String(60), nullable=True)
    # Disputas (Tarea 3.4, versión ligera): el solicitante puede reportar un problema
    # y el equipo de administración lo revisa/resuelve desde el panel admin.
    en_disputa = Column(Boolean, default=False, nullable=False)
    motivo_disputa = Column(Text, nullable=True)
    # --- Operación en pesos (migración 0048). NULL en órdenes anteriores. ---
    propuesta_id = Column(String(36), nullable=True)
    propuesta_version = Column(Integer, nullable=True)
    subtotal_cop = Column(Float, nullable=True)
    iva_cop = Column(Float, nullable=True)
    total_cop = Column(Float, nullable=True)
    cantidad = Column(Float, nullable=True)
    cerrada_en = Column(DateTime, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relaciones
    cotizacion = relationship("Cotizacion", back_populates="orden")
    historial_estados = relationship("HistorialEstadosOrden", back_populates="orden", cascade="all, delete-orphan")
    documentos_adjuntos = relationship("DocumentoOrden", back_populates="orden", cascade="all, delete-orphan")

    # --- Navegación cruzada (Semana 4 - Fase 7) ---
    @property
    def conversacion_id(self):
        if object_session(self) is None:
            return None
        if self.cotizacion and self.cotizacion.conversacion:
            return str(self.cotizacion.conversacion.id)
        return None

    def __repr__(self):
        return f"<Orden(id={self.id}, estado={self.estado})>"

class HistorialEstadosOrden(Base):
    __tablename__ = "historial_estados_orden"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False)
    estado_anterior = Column(String(30), nullable=True)  # None si es el primer estado
    estado_nuevo = Column(String(30), nullable=False)
    fecha_cambio = Column(DateTime, default=datetime.utcnow)

    # Relaciones
    orden = relationship("Orden", back_populates="historial_estados")

    def __repr__(self):
        return f"<HistorialEstadosOrden(orden_id={self.orden_id}, {self.estado_anterior} → {self.estado_nuevo})>"

class DocumentoOrden(Base):
    __tablename__ = "documentos_orden"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False)
    nombre = Column(String(255), nullable=False)
    url = Column(String(500), nullable=False)
    tipo = Column(String(30), nullable=False)  # "factura_proforma", "factura_comercial", "packing_list", "comprobante_pago"
    # Etapa de la Operación a la que sirve de soporte (migración 0048).
    etapa = Column(String(30), nullable=True)
    subido_por = Column(String(36), nullable=True)
    fecha_subida = Column(DateTime, nullable=True, default=datetime.utcnow)

    # Relaciones
    orden = relationship("Orden", back_populates="documentos_adjuntos")

    def __repr__(self):
        return f"<DocumentoOrden(orden_id={self.orden_id}, tipo={self.tipo})>"


class EstadoComprobanteOrden(str, enum.Enum):
    pendiente = "pendiente"
    confirmado = "confirmado"
    rechazado = "rechazado"


class ComprobantePagoOrden(Base):
    """Comprobante del pago del cliente a la empresa importadora por una orden.

    El cliente lo sube a la carpeta de pagos de la operación (en su gestión
    documental, ver `services/pagos_orden.py`); la empresa lo confirma o lo
    rechaza. Con un comprobante confirmado la orden puede pasar a producción.
    """
    __tablename__ = "comprobantes_pago_orden"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, index=True)
    archivo_id = Column(String(36), ForeignKey("archivos.id"), nullable=False, index=True)
    subido_por = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    # Lo que declara el cliente.
    monto_cop = Column(Integer, nullable=True)
    nota = Column(String(500), nullable=True)
    estado = Column(String(20), nullable=False, default=EstadoComprobanteOrden.pendiente.value, index=True)
    # Lo que decide la empresa.
    motivo_rechazo = Column(String(300), nullable=True)
    revisado_por = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    revisado_en = Column(DateTime, nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)