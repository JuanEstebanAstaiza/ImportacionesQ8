"""Flujo de Importación de punta a punta.

- cotizaciones: datos nuevos del formulario, revisión del equipo, plazos en
  días hábiles, elección y Conexión.
- propuestas: precio en firme en pesos, vigencia y desglose privado.
- ordenes: valores en pesos de la Operación y cierre.
- documentos_orden: etapa del soporte, quién y cuándo.
- importadores: fuera de rotación y Cuenta Registrada.
- Tablas nuevas: preguntas_importacion, versiones_propuesta,
  hitos_pago_operacion, comisiones, fracciones_comision, cambios_config_comision.

Los estados nuevos de la solicitud y de la Operación son valores de columnas
String: no hace falta tocar tipos.

Revision ID: 20261204_0048
Revises: 20261120_0047
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0048"
down_revision: Union[str, None] = "20261120_0047"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNAS = {
    "cotizaciones": [
        sa.Column("proveedor_exterior", sa.Boolean, nullable=True),
        sa.Column("cotizacion_proveedor_url", sa.String(500), nullable=True),
        sa.Column("lugar_recepcion", sa.String(60), nullable=True),
        sa.Column("medidas", sa.String(255), nullable=True),
        sa.Column("color", sa.String(120), nullable=True),
        sa.Column("fecha_requerida", sa.Date, nullable=True),
        sa.Column("revisada_por", sa.String(36), nullable=True),
        sa.Column("revisada_en", sa.DateTime, nullable=True),
        sa.Column("mensaje_revision", sa.Text, nullable=True),
        sa.Column("contacto_detectado", sa.JSON, nullable=True),
        sa.Column("publicada_en", sa.DateTime, nullable=True),
        sa.Column("propuestas_max", sa.Integer, nullable=True),
        sa.Column("limite_propuestas_en", sa.DateTime, nullable=True),
        sa.Column("plazo_pausado_desde", sa.DateTime, nullable=True),
        sa.Column("propuesta_elegida_id", sa.String(36), nullable=True),
        sa.Column("elegida_version", sa.Integer, nullable=True),
        sa.Column("elegida_en", sa.DateTime, nullable=True),
        sa.Column("limite_confirmacion_en", sa.DateTime, nullable=True),
        sa.Column("conexion_en", sa.DateTime, nullable=True),
        sa.Column("cerrada_en", sa.DateTime, nullable=True),
        sa.Column("motivo_cierre", sa.String(255), nullable=True),
    ],
    "propuestas": [
        sa.Column("subtotal_cop", sa.Float, nullable=True),
        sa.Column("iva_cop", sa.Float, nullable=True),
        sa.Column("total_cop", sa.Float, nullable=True),
        sa.Column("precio_unitario_cop", sa.Float, nullable=True),
        sa.Column("vigencia_hasta", sa.DateTime, nullable=True),
        sa.Column("desglose_privado", sa.JSON, nullable=True),
        sa.Column("compartir_desglose_con_zarpi", sa.Boolean, nullable=False, server_default="0"),
    ],
    "ordenes": [
        sa.Column("propuesta_id", sa.String(36), nullable=True),
        sa.Column("propuesta_version", sa.Integer, nullable=True),
        sa.Column("subtotal_cop", sa.Float, nullable=True),
        sa.Column("iva_cop", sa.Float, nullable=True),
        sa.Column("total_cop", sa.Float, nullable=True),
        sa.Column("cantidad", sa.Float, nullable=True),
        sa.Column("cerrada_en", sa.DateTime, nullable=True),
    ],
    "documentos_orden": [
        sa.Column("etapa", sa.String(30), nullable=True),
        sa.Column("subido_por", sa.String(36), nullable=True),
        sa.Column("fecha_subida", sa.DateTime, nullable=True),
    ],
    "importadores": [
        sa.Column("fuera_rotacion_hasta", sa.DateTime, nullable=True),
        sa.Column("cuenta_registrada", sa.JSON, nullable=True),
    ],
}


def _crear_tablas(existentes):
    if "preguntas_importacion" not in existentes:
        op.create_table(
            "preguntas_importacion",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("cotizacion_id", sa.String(36), sa.ForeignKey("cotizaciones.id"), nullable=False, index=True),
            sa.Column("propuesta_id", sa.String(36), sa.ForeignKey("propuestas.id"), nullable=True, index=True),
            sa.Column("importador_id", sa.String(36), nullable=False, index=True),
            sa.Column("tipo", sa.String(20), nullable=False),
            sa.Column("pregunta", sa.Text, nullable=False),
            sa.Column("respuesta", sa.Text, nullable=True),
            sa.Column("contacto_detectado", sa.JSON, nullable=True),
            sa.Column("preguntada_por", sa.String(36), nullable=False),
            sa.Column("respondida_por", sa.String(36), nullable=True),
            sa.Column("limite_respuesta_en", sa.DateTime, nullable=True),
            sa.Column("respondida_en", sa.DateTime, nullable=True),
            sa.Column("fecha_creacion", sa.DateTime, nullable=False),
        )
    if "versiones_propuesta" not in existentes:
        op.create_table(
            "versiones_propuesta",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("propuesta_id", sa.String(36), sa.ForeignKey("propuestas.id"), nullable=False, index=True),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("total_cop", sa.Float, nullable=True),
            sa.Column("datos", sa.JSON, nullable=False),
            sa.Column("creada_por", sa.String(36), nullable=True),
            sa.Column("fecha_creacion", sa.DateTime, nullable=False),
            sa.UniqueConstraint("propuesta_id", "version", name="uq_version_propuesta"),
        )
    if "hitos_pago_operacion" not in existentes:
        op.create_table(
            "hitos_pago_operacion",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False, index=True),
            sa.Column("numero", sa.Integer, nullable=False),
            sa.Column("nombre", sa.String(60), nullable=False),
            sa.Column("porcentaje", sa.Float, nullable=False),
            sa.Column("monto_cop", sa.Float, nullable=False),
            sa.Column("momento", sa.String(20), nullable=False),
            sa.Column("estado", sa.String(20), nullable=False),
            sa.Column("comprobante_url", sa.String(500), nullable=True),
            sa.Column("nota", sa.String(500), nullable=True),
            sa.Column("observacion", sa.String(500), nullable=True),
            sa.Column("registrado_por", sa.String(36), nullable=True),
            sa.Column("registrado_en", sa.DateTime, nullable=True),
            sa.Column("confirmado_por", sa.String(36), nullable=True),
            sa.Column("confirmado_en", sa.DateTime, nullable=True),
            sa.UniqueConstraint("orden_id", "numero", name="uq_hito_orden_numero"),
        )
    if "comisiones" not in existentes:
        op.create_table(
            "comisiones",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False, unique=True),
            sa.Column("importador_id", sa.String(36), nullable=False, index=True),
            sa.Column("valor_base_cop", sa.Float, nullable=False),
            sa.Column("tramos", sa.JSON, nullable=False),
            sa.Column("detalle", sa.JSON, nullable=False),
            sa.Column("comision_cop", sa.Float, nullable=False),
            sa.Column("iva_pct", sa.Float, nullable=False),
            sa.Column("estado", sa.String(20), nullable=False),
            sa.Column("objecion", sa.Text, nullable=True),
            sa.Column("objecion_soporte_url", sa.String(500), nullable=True),
            sa.Column("objetada_en", sa.DateTime, nullable=True),
            sa.Column("limite_revision_en", sa.DateTime, nullable=True),
            sa.Column("fecha_creacion", sa.DateTime, nullable=False),
        )
    if "fracciones_comision" not in existentes:
        op.create_table(
            "fracciones_comision",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("comision_id", sa.String(36), sa.ForeignKey("comisiones.id"), nullable=False, index=True),
            sa.Column("hito_id", sa.String(36), sa.ForeignKey("hitos_pago_operacion.id"), nullable=True),
            sa.Column("numero", sa.Integer, nullable=False),
            sa.Column("nombre", sa.String(60), nullable=False),
            sa.Column("porcentaje", sa.Float, nullable=False),
            sa.Column("monto_cop", sa.Float, nullable=False),
            sa.Column("estado", sa.String(20), nullable=False),
            sa.Column("vence_en", sa.DateTime, nullable=True),
            sa.Column("pagada_en", sa.DateTime, nullable=True),
            sa.Column("marcada_por", sa.String(36), nullable=True),
        )
    if "cambios_config_comision" not in existentes:
        op.create_table(
            "cambios_config_comision",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("tramos", sa.JSON, nullable=False),
            sa.Column("iva_pct", sa.Float, nullable=False),
            sa.Column("usuario_id", sa.String(36), nullable=True),
            sa.Column("nota", sa.String(255), nullable=True),
            sa.Column("fecha", sa.DateTime, nullable=False),
        )


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for tabla, columnas in COLUMNAS.items():
        existentes = {c["name"] for c in inspector.get_columns(tabla)}
        for columna in columnas:
            if columna.name not in existentes:
                op.add_column(tabla, columna)
    _crear_tablas(set(inspector.get_table_names()))


def downgrade() -> None:
    for tabla in ("cambios_config_comision", "fracciones_comision", "comisiones", "hitos_pago_operacion",
                  "versiones_propuesta", "preguntas_importacion"):
        op.drop_table(tabla)
    for tabla, columnas in COLUMNAS.items():
        for columna in columnas:
            op.drop_column(tabla, columna.name)
