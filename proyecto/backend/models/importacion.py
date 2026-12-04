"""Tablas del flujo de Importación de punta a punta (documento «Flujos en
pantallas», sección 1): preguntas antes de la Conexión, versiones de una
propuesta, hitos de pago de la Operación y comisión de Zarpi.

Las columnas nuevas de tablas existentes (cotizaciones, propuestas, ordenes,
documentos_orden, importadores) viven en sus propios modelos.
"""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint

from database import Base


class PreguntaImportacion(Base):
    """Aclaración sobre una solicitud (la pide la importadora) o pregunta sobre
    una propuesta (la hace el comprador). Reemplaza al chat antes de la Conexión:
    el texto pasa por el filtro de contacto y la respuesta tiene plazo."""
    __tablename__ = "preguntas_importacion"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    cotizacion_id = Column(String(36), ForeignKey("cotizaciones.id"), nullable=False, index=True)
    # Solo en preguntas del comprador sobre una propuesta.
    propuesta_id = Column(String(36), ForeignKey("propuestas.id"), nullable=True, index=True)
    # La importadora que pregunta (aclaración) o a la que se le pregunta (propuesta).
    importador_id = Column(String(36), nullable=False, index=True)
    # "aclaracion" (importadora → comprador) o "propuesta" (comprador → importadora).
    tipo = Column(String(20), nullable=False)
    pregunta = Column(Text, nullable=False)
    respuesta = Column(Text, nullable=True)
    # Lo que el filtro ocultó, para el equipo de Zarpi: [{tipo, valor}].
    contacto_detectado = Column(JSON, nullable=True)
    preguntada_por = Column(String(36), nullable=False)
    respondida_por = Column(String(36), nullable=True)
    limite_respuesta_en = Column(DateTime, nullable=True)
    respondida_en = Column(DateTime, nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)


class VersionPropuesta(Base):
    """Copia de cada versión enviada de una propuesta. Si la importadora cambia
    el precio después de una pregunta sube una versión nueva y la anterior queda
    aquí; la elección del comprador guarda el número exacto que eligió."""
    __tablename__ = "versiones_propuesta"
    __table_args__ = (UniqueConstraint("propuesta_id", "version", name="uq_version_propuesta"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    propuesta_id = Column(String(36), ForeignKey("propuestas.id"), nullable=False, index=True)
    version = Column(Integer, nullable=False)
    total_cop = Column(Float, nullable=True)
    # Lo que vio el comprador en esa versión (sin el desglose privado).
    datos = Column(JSON, nullable=False)
    creada_por = Column(String(36), nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)


class EstadoHito:
    BLOQUEADO = "bloqueado"      # todavía no se puede pagar (p. ej. falta la guía de embarque)
    PENDIENTE = "pendiente"      # habilitado: el comprador puede pagar
    REGISTRADO = "registrado"    # la importadora registró el pago con su comprobante
    CONFIRMADO = "confirmado"    # el comprador confirmó
    OBSERVADO = "observado"      # el comprador lo objetó; la importadora corrige


class HitoPagoOperacion(Base):
    """Un pago por etapa de la Operación (anticipo, al embarcar, contra entrega…).
    Zarpi no recibe el dinero: la importadora registra lo recibido y el comprador
    lo confirma u observa."""
    __tablename__ = "hitos_pago_operacion"
    __table_args__ = (UniqueConstraint("orden_id", "numero", name="uq_hito_orden_numero"),)

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, index=True)
    numero = Column(Integer, nullable=False)
    nombre = Column(String(60), nullable=False)
    porcentaje = Column(Float, nullable=False)
    monto_cop = Column(Float, nullable=False)
    # Qué lo habilita: "conexion", "embarque" (guía cargada) o "entrega".
    momento = Column(String(20), nullable=False)
    estado = Column(String(20), nullable=False, default=EstadoHito.BLOQUEADO)
    comprobante_url = Column(String(500), nullable=True)
    nota = Column(String(500), nullable=True)
    observacion = Column(String(500), nullable=True)
    registrado_por = Column(String(36), nullable=True)
    registrado_en = Column(DateTime, nullable=True)
    confirmado_por = Column(String(36), nullable=True)
    confirmado_en = Column(DateTime, nullable=True)


class EstadoComision:
    PENDIENTE = "pendiente"        # causada; ninguna fracción por pagar todavía o dentro del plazo
    VENCIDA = "vencida"            # alguna fracción pasó su fecha sin pagarse: bloquea nuevas Conexiones
    EN_REVISION = "en_revision"    # la importadora la objetó con soporte
    PAGADA = "pagada"


class Comision(Base):
    """Comisión de Zarpi sobre una Operación. Se calcula con la configuración
    vigente al causarse y queda fija (cambiar los porcentajes no la altera)."""
    __tablename__ = "comisiones"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False, unique=True)
    importador_id = Column(String(36), nullable=False, index=True)
    valor_base_cop = Column(Float, nullable=False)
    tramos = Column(JSON, nullable=False)          # [{hasta, porcentaje}] usados en el cálculo
    detalle = Column(JSON, nullable=False)         # [{desde, hasta, porcentaje, base, valor}]
    comision_cop = Column(Float, nullable=False)
    iva_pct = Column(Float, nullable=False, default=19.0)
    estado = Column(String(20), nullable=False, default=EstadoComision.PENDIENTE)
    objecion = Column(Text, nullable=True)
    objecion_soporte_url = Column(String(500), nullable=True)
    objetada_en = Column(DateTime, nullable=True)
    limite_revision_en = Column(DateTime, nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)


class FraccionComision(Base):
    """Parte de la comisión que corresponde a un hito de pago: se debe en la
    misma proporción y dentro de los 2 días hábiles siguientes a que el
    comprador confirma ese pago (cl. 10)."""
    __tablename__ = "fracciones_comision"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comision_id = Column(String(36), ForeignKey("comisiones.id"), nullable=False, index=True)
    hito_id = Column(String(36), ForeignKey("hitos_pago_operacion.id"), nullable=True)
    numero = Column(Integer, nullable=False)
    nombre = Column(String(60), nullable=False)
    porcentaje = Column(Float, nullable=False)
    monto_cop = Column(Float, nullable=False)
    # "por_causar" (el pago del comprador no ha llegado), "por_pagar", "pagada".
    estado = Column(String(20), nullable=False, default="por_causar")
    vence_en = Column(DateTime, nullable=True)
    pagada_en = Column(DateTime, nullable=True)
    marcada_por = Column(String(36), nullable=True)


class CambioConfigComision(Base):
    """Historial de la configuración de la comisión (quién y cuándo)."""
    __tablename__ = "cambios_config_comision"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    tramos = Column(JSON, nullable=False)
    iva_pct = Column(Float, nullable=False)
    usuario_id = Column(String(36), nullable=True)
    nota = Column(String(255), nullable=True)
    fecha = Column(DateTime, nullable=False, default=datetime.utcnow)


__all__ = [
    "PreguntaImportacion", "VersionPropuesta", "HitoPagoOperacion", "EstadoHito",
    "Comision", "FraccionComision", "EstadoComision", "CambioConfigComision",
]
