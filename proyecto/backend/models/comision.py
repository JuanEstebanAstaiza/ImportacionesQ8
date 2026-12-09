from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint

from database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ComisionOrden(Base):
    __tablename__ = "comisiones_ordenes"
    __table_args__ = (
        UniqueConstraint("orden_id", name="uq_comision_orden"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    orden_id = Column(String(36), ForeignKey("ordenes.id"), nullable=False)
    importador_id = Column(String(36), nullable=False, index=True)
    subtotal_cop = Column(Integer, nullable=False)
    base_comision_cop = Column(Integer, nullable=False)
    calculo_detalle = Column(Text, nullable=False)
    iva_porcentaje = Column(Numeric(5, 2), nullable=False)
    iva_total_cop = Column(Integer, nullable=False)
    total_cop = Column(Integer, nullable=False)
    factura_estado = Column(String(40), nullable=False, default="pendiente_revision_juridica")
    fecha_causacion = Column(DateTime, nullable=False, default=_utc_now)


class CambioConfigComision(Base):
    """Bitácora de la configuración de la comisión (Admin › Comisiones).

    Cada cambio de tramos o IVA queda con quién, cuándo, el valor anterior y una
    nota. Las comisiones ya causadas guardan su propio cálculo y no cambian.
    """

    __tablename__ = "cambios_config_comision"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    tramos = Column(Text, nullable=False)
    iva_porcentaje = Column(Numeric(5, 2), nullable=False)
    tramos_anteriores = Column(Text, nullable=True)
    iva_porcentaje_anterior = Column(Numeric(5, 2), nullable=True)
    usuario_id = Column(String(36), nullable=False)
    nota = Column(String(255), nullable=True)
    fecha = Column(DateTime, nullable=False, default=_utc_now, index=True)


class FraccionComision(Base):
    """Parte de la comisión que se causa con cada pago de la operación.

    Con el módulo de pagos encendido nace al confirmarse un comprobante
    (`comprobante_id`). Apagado, el pago es opcional: la fracción de cada hito se
    causa cuando la operación deja la etapa del hito (`etapa`), sin comprobante.
    Un hito causa una sola fracción (`hito_pago_id` único), venga de donde venga.
    """
    __tablename__ = "fracciones_comision"
    __table_args__ = (
        UniqueConstraint("comprobante_id", name="uq_fraccion_comprobante"),
        UniqueConstraint("hito_pago_id", name="uq_fraccion_hito"),
        Index("ix_fraccion_comision_vencimiento", "comision_id", "vence_en", "estado"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comision_id = Column(String(36), ForeignKey("comisiones_ordenes.id"), nullable=False)
    comprobante_id = Column(String(36), ForeignKey("comprobantes_pago_orden.id"), nullable=True)
    hito_pago_id = Column(String(36), ForeignKey("hitos_pago_orden.id"), nullable=True)
    # Etapa que dejó la operación cuando se causó sin comprobante (pagos apagados).
    etapa = Column(String(30), nullable=True)
    monto_recaudado_cop = Column(Integer, nullable=False)
    base_comision_cop = Column(Integer, nullable=False)
    iva_cop = Column(Integer, nullable=False)
    total_cop = Column(Integer, nullable=False)
    vence_en = Column(DateTime, nullable=False)
    estado = Column(String(20), nullable=False, default="pendiente")
    factura_estado = Column(String(40), nullable=False, default="pendiente_revision_juridica")
    pagada_en = Column(DateTime, nullable=True)
    pagada_por = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    referencia_pago = Column(String(120), nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=_utc_now)


class ObjecionComision(Base):
    __tablename__ = "objeciones_comision"
    __table_args__ = (
        Index("ix_objecion_comision_fraccion_estado", "fraccion_id", "estado"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    fraccion_id = Column(String(36), ForeignKey("fracciones_comision.id"), nullable=False)
    soporte_archivo_id = Column(String(36), ForeignKey("archivos.id"), nullable=False)
    creada_por = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    motivo = Column(Text, nullable=False)
    estado = Column(String(20), nullable=False, default="pendiente")
    creada_en = Column(DateTime, nullable=False, default=_utc_now)
    resolucion = Column(Text, nullable=True)
    resuelta_por = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    resuelta_en = Column(DateTime, nullable=True)


class EventoComision(Base):
    __tablename__ = "eventos_comision"
    __table_args__ = (
        Index("ix_evento_comision_comision_fecha", "comision_id", "fecha"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comision_id = Column(String(36), ForeignKey("comisiones_ordenes.id"), nullable=False)
    fraccion_id = Column(String(36), ForeignKey("fracciones_comision.id"), nullable=True)
    objecion_id = Column(String(36), ForeignKey("objeciones_comision.id"), nullable=True)
    actor_user_id = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    tipo = Column(String(40), nullable=False)
    datos = Column(Text, nullable=False, default="{}")
    fecha = Column(DateTime, nullable=False, default=_utc_now)
