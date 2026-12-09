"""Comisiones de Zarpi por recaudo confirmado.

Revision ID: 20261205_0054
Revises: 20261204_0053
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261205_0054"
down_revision: Union[str, None] = "20261204_0053"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "comisiones_ordenes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False),
        sa.Column("importador_id", sa.String(36), nullable=False),
        sa.Column("subtotal_cop", sa.Integer(), nullable=False),
        sa.Column("base_comision_cop", sa.Integer(), nullable=False),
        sa.Column("calculo_detalle", sa.Text(), nullable=False),
        sa.Column("iva_porcentaje", sa.Numeric(5, 2), nullable=False),
        sa.Column("iva_total_cop", sa.Integer(), nullable=False),
        sa.Column("total_cop", sa.Integer(), nullable=False),
        sa.Column("factura_estado", sa.String(40), nullable=False),
        sa.Column("fecha_causacion", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("orden_id", name="uq_comision_orden"),
    )
    op.create_index("ix_comisiones_ordenes_importador_id", "comisiones_ordenes", ["importador_id"])

    op.create_table(
        "fracciones_comision",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("comision_id", sa.String(36), sa.ForeignKey("comisiones_ordenes.id"), nullable=False),
        sa.Column("comprobante_id", sa.String(36), sa.ForeignKey("comprobantes_pago_orden.id"), nullable=False),
        sa.Column("monto_recaudado_cop", sa.Integer(), nullable=False),
        sa.Column("base_comision_cop", sa.Integer(), nullable=False),
        sa.Column("iva_cop", sa.Integer(), nullable=False),
        sa.Column("total_cop", sa.Integer(), nullable=False),
        sa.Column("vence_en", sa.DateTime(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("factura_estado", sa.String(40), nullable=False),
        sa.Column("pagada_en", sa.DateTime(), nullable=True),
        sa.Column("pagada_por", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("referencia_pago", sa.String(120), nullable=True),
        sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("comprobante_id", name="uq_fraccion_comprobante"),
    )
    op.create_index(
        "ix_fraccion_comision_vencimiento",
        "fracciones_comision",
        ["comision_id", "vence_en", "estado"],
    )

    op.create_table(
        "objeciones_comision",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("fraccion_id", sa.String(36), sa.ForeignKey("fracciones_comision.id"), nullable=False),
        sa.Column("soporte_archivo_id", sa.String(36), sa.ForeignKey("archivos.id"), nullable=False),
        sa.Column("creada_por", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("creada_en", sa.DateTime(), nullable=False),
        sa.Column("resolucion", sa.Text(), nullable=True),
        sa.Column("resuelta_por", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("resuelta_en", sa.DateTime(), nullable=True),
    )
    op.create_index(
        "ix_objecion_comision_fraccion_estado",
        "objeciones_comision",
        ["fraccion_id", "estado"],
    )

    op.create_table(
        "eventos_comision",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("comision_id", sa.String(36), sa.ForeignKey("comisiones_ordenes.id"), nullable=False),
        sa.Column("fraccion_id", sa.String(36), sa.ForeignKey("fracciones_comision.id"), nullable=True),
        sa.Column("objecion_id", sa.String(36), sa.ForeignKey("objeciones_comision.id"), nullable=True),
        sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("tipo", sa.String(40), nullable=False),
        sa.Column("datos", sa.Text(), nullable=False),
        sa.Column("fecha", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_evento_comision_comision_fecha", "eventos_comision", ["comision_id", "fecha"])


def downgrade() -> None:
    op.drop_index("ix_evento_comision_comision_fecha", table_name="eventos_comision")
    op.drop_table("eventos_comision")
    op.drop_index("ix_objecion_comision_fraccion_estado", table_name="objeciones_comision")
    op.drop_table("objeciones_comision")
    op.drop_index("ix_fraccion_comision_vencimiento", table_name="fracciones_comision")
    op.drop_table("fracciones_comision")
    op.drop_index("ix_comisiones_ordenes_importador_id", table_name="comisiones_ordenes")
    op.drop_table("comisiones_ordenes")
