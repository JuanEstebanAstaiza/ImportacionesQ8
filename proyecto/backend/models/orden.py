from sqlalchemy import BigInteger, Column, Date, String, Float, Boolean, DateTime, JSON, Text, ForeignKey, Integer, UniqueConstraint, false
from sqlalchemy.orm import relationship, object_session
from uuid import uuid4
from datetime import datetime
import enum
from database import Base

class EstadoOrden(str, enum.Enum):
    # «Anticipo pendiente» (antes «Orden generada · pago pendiente»): el valor se conserva por compatibilidad
    # (eventos, métricas, órdenes ya creadas). No pasa a producción hasta que la
    # empresa confirma un comprobante de pago del cliente (ComprobantePagoOrden).
    cotizacion_aceptada = "cotizacion_aceptada"
    en_produccion = "en_produccion"
    transito_internacional = "transito_internacional"
    aduana_nacionalizacion = "aduana_nacionalizacion"
    bodega_local = "bodega_local"
    # «Entregado · por facturar»: la mercancía llegó, falta la factura electrónica.
    entregado = "entregado"
    # Estado final: un administrador de la importadora cerró con la factura (FacturaOrden).
    cerrada = "cerrada"
    # Anulada al aprobarse una recreación de la solicitud (admin). No es una
    # etapa: no se llega a ella avanzando y de ella no se sale.
    cancelada = "cancelada"


# Estados en los que la mercancía ya llegó al comprador (métricas, reseñas, tiers).
ESTADOS_ENTREGADOS = (EstadoOrden.entregado.value, EstadoOrden.cerrada.value)
# Las que ya no están en curso.
ESTADOS_FINALES = (EstadoOrden.entregado.value, EstadoOrden.cerrada.value, EstadoOrden.cancelada.value)

class TipoDocumentoOrden(str, enum.Enum):
    factura_proforma = "factura_proforma"
    factura_comercial = "factura_comercial"
    packing_list = "packing_list"
    comprobante_pago = "comprobante_pago"
    # Lo que se adjunta desde el chat: no es la factura de cierre (esa es
    # `FacturaOrden`), así que no se le pone un tipo fiscal.
    otro = "otro"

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
    # La cuenta con la que nació: se conserva aunque la importadora cambie la suya.
    cuenta_id = Column(String(36), nullable=True)
    # Asesor de la empresa que reclamó la cotización de origen (heredado al
    # crear la orden). NULL si nadie la reclamó antes de aceptar la propuesta.
    asesor_asignado_id = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    estado = Column(String(30), default=EstadoOrden.cotizacion_aceptada)
    precio_acordado_usd = Column(Float, nullable=False)
    tiempo_estimado_entrega = Column(String(100), nullable=True)
    condiciones_adicionales = Column(Text, nullable=True)
    # server_default igual al de la migración 0053: las filas creadas por SQL
    # directo (migraciones de datos, restauraciones) quedan en el flujo anterior.
    flujo_operativo_v2 = Column(Boolean, default=False, server_default=false(), nullable=False)
    # ORD-… desde la aceptación mutua; OP-… (mismo número) desde que se confirma el
    # anticipo o, con los pagos apagados, desde que se marca la primera etapa.
    operacion_desde = Column(DateTime, nullable=True)
    # Recepción (punto 51 de la revisión del 9 dic): al marcar «Entregado» el comprador
    # tiene `importacion.dias_confirmar_recibido` días hábiles para confirmar que lo
    # recibió completo o reportar una novedad; sin respuesta se confirma solo. Con el
    # recibido, un administrador sube la factura y cierra (services/factura_orden.py).
    entregado_en = Column(DateTime, nullable=True)
    recibido_confirmado_en = Column(DateTime, nullable=True)
    recibido_automatico = Column(Boolean, default=False, server_default=false(), nullable=False)
    novedad_recepcion = Column(Text, nullable=True)
    novedad_reportada_en = Column(DateTime, nullable=True)
    # Fotos del lote antes del despacho (services/fotos_operacion.py): el comprador tiene
    # hasta `objetar_hasta` para decir que algo no se ve como la propuesta.
    fotos_enviadas_en = Column(DateTime, nullable=True)
    objetar_hasta = Column(DateTime, nullable=True)
    fotos_aceptadas_en = Column(DateTime, nullable=True)
    objecion_texto = Column(Text, nullable=True)
    objecion_en = Column(DateTime, nullable=True)
    objecion_respuesta = Column(Text, nullable=True)
    objecion_respondida_en = Column(DateTime, nullable=True)
    # «¿Llegó lo de la foto?» → «No coincide». Cuenta en la valoración de la importadora.
    producto_no_coincide = Column(Boolean, default=False, server_default=false(), nullable=False)
    cerrada_en = Column(DateTime, nullable=True)
    cerrada_por = Column(String(36), nullable=True)
    # Juntar operaciones (bloque 1, punto 7): esta se juntó con aquella y quedó cancelada.
    unida_a_orden_id = Column(String(36), nullable=True, index=True)
    # Copia congelada de la marca de embarque en el momento de crear la orden
    # ("ctl-prendascontrol"). Se guarda y no se recalcula: si la empresa cambia
    # su prefijo más adelante, las cajas ya rotuladas y los documentos emitidos
    # tienen que seguir cuadrando. Ver `utils/shipping_mark.py`.
    shipping_mark = Column(String(60), nullable=True)
    # Disputas (Tarea 3.4, versión ligera): el solicitante puede reportar un problema
    # y el equipo de administración lo revisa/resuelve desde el panel admin.
    en_disputa = Column(Boolean, default=False, nullable=False)
    motivo_disputa = Column(Text, nullable=True)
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

class UnionOperacion(Base):
    """La importadora propone juntar operaciones del mismo comprador antes del
    anticipo; el comprador la confirma o no. `ordenes_ids` incluye la base."""
    __tablename__ = "uniones_operacion"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    importador_id = Column(String(36), nullable=False, index=True)
    solicitante_id = Column(String(36), nullable=False, index=True)
    orden_base_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False)
    ordenes_ids = Column(JSON, nullable=False)
    # pendiente → confirmada | rechazada | retirada
    estado = Column(String(20), nullable=False, default="pendiente", index=True)
    propuesta_por = Column(String(36), nullable=False)
    respondida_por = Column(String(36), nullable=True)
    motivo = Column(String(300), nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)
    respondida_en = Column(DateTime, nullable=True)


class HistorialEstadosOrden(Base):
    __tablename__ = "historial_estados_orden"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False)
    estado_anterior = Column(String(30), nullable=True)  # None si es el primer estado
    estado_nuevo = Column(String(30), nullable=False)
    fecha_cambio = Column(DateTime, default=datetime.utcnow)
    usuario_id = Column(String(36), nullable=True)  # quién la movió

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
    subido_por = Column(String(36), nullable=True)
    fecha_creacion = Column(DateTime, nullable=True, default=datetime.utcnow)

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
    hito_pago_id = Column(String(36), ForeignKey("hitos_pago_orden.id"), nullable=True, index=True)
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


class HitoPagoOrden(Base):
    """Condición de pago congelada desde la propuesta aceptada."""
    __tablename__ = "hitos_pago_orden"
    __table_args__ = (
        UniqueConstraint("orden_id", "numero", name="uq_hito_pago_orden_numero"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, index=True)
    numero = Column(Integer, nullable=False)
    nombre = Column(String(100), nullable=False)
    porcentaje = Column(Float, nullable=False)
    monto_cop = Column(Integer, nullable=False)
    estado_condicion = Column(String(30), nullable=False)
    condicion = Column(String(500), nullable=False)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)


class SoporteEtapaOrden(Base):
    """Archivo de respaldo asociado a una etapa operativa de la orden."""
    __tablename__ = "soportes_etapa_orden"
    __table_args__ = (
        UniqueConstraint("orden_id", "estado", "archivo_id", name="uq_soporte_etapa_archivo"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, index=True)
    estado = Column(String(30), nullable=False)
    archivo_id = Column(String(36), ForeignKey("archivos.id"), nullable=False, index=True)
    subido_por = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)


class FotoOrden(Base):
    """Foto de la operación: del lote antes del despacho o de lo que recibió el comprador."""
    __tablename__ = "fotos_orden"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, index=True)
    momento = Column(String(20), nullable=False)  # "predespacho" o "recibido"
    # Las del lote se pueden volver a subir: vale la última ronda.
    ronda = Column(Integer, nullable=False, default=1, server_default="1")
    archivo_id = Column(String(36), ForeignKey("archivos.id"), nullable=False, index=True)
    tomada_el = Column(Date, nullable=True)
    subida_por = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)


class FacturaOrden(Base):
    """Factura electrónica de la operación: una por orden. Ver services/factura_orden.py.

    Número, valor y fecha se guardan al cerrar; están vacíos mientras solo hay archivo.
    """
    __tablename__ = "facturas_orden"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, unique=True)
    archivo_id = Column(String(36), ForeignKey("archivos.id"), nullable=False, index=True)
    numero = Column(String(30), nullable=True)
    valor_cop = Column(BigInteger, nullable=True)
    fecha_emision = Column(Date, nullable=True)
    subida_por = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)
