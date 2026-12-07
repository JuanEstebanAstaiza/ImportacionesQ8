"""Pagos por hitos y soportes de etapa de la orden.

Revision ID: 20261204_0053
Revises: 20261203_0052
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261204_0053"
down_revision: Union[str, None] = "20261203_0052"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "hitos_pago_orden" not in tables:
        op.create_table(
            "hitos_pago_orden",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False),
            sa.Column("numero", sa.Integer(), nullable=False),
            sa.Column("nombre", sa.String(100), nullable=False),
            sa.Column("porcentaje", sa.Float(), nullable=False),
            sa.Column("monto_cop", sa.Integer(), nullable=False),
            sa.Column("estado_condicion", sa.String(30), nullable=False),
            sa.Column("condicion", sa.String(500), nullable=False),
            sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("orden_id", "numero", name="uq_hito_pago_orden_numero"),
        )
        op.create_index("ix_hitos_pago_orden_orden_id", "hitos_pago_orden", ["orden_id"])
    if "soportes_etapa_orden" not in tables:
        op.create_table(
            "soportes_etapa_orden",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False),
            sa.Column("estado", sa.String(30), nullable=False),
            sa.Column("archivo_id", sa.String(36), sa.ForeignKey("archivos.id"), nullable=False),
            sa.Column("subido_por", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=False),
            sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("orden_id", "estado", "archivo_id", name="uq_soporte_etapa_archivo"),
        )
        op.create_index("ix_soportes_etapa_orden_orden_id", "soportes_etapa_orden", ["orden_id"])
        op.create_index("ix_soportes_etapa_orden_archivo_id", "soportes_etapa_orden", ["archivo_id"])
    if "hito_pago_id" not in {column["name"] for column in inspector.get_columns("comprobantes_pago_orden")}:
        op.add_column(
            "comprobantes_pago_orden",
            sa.Column("hito_pago_id", sa.String(36), sa.ForeignKey("hitos_pago_orden.id"), nullable=True),
        )
        op.create_index("ix_comprobantes_pago_orden_hito_pago_id", "comprobantes_pago_orden", ["hito_pago_id"])
    if "flujo_operativo_v2" not in {column["name"] for column in inspector.get_columns("ordenes")}:
        op.add_column(
            "ordenes",
            sa.Column("flujo_operativo_v2", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    op.drop_column("ordenes", "flujo_operativo_v2")
    op.drop_index("ix_comprobantes_pago_orden_hito_pago_id", table_name="comprobantes_pago_orden")
    op.drop_column("comprobantes_pago_orden", "hito_pago_id")
    op.drop_index("ix_soportes_etapa_orden_archivo_id", table_name="soportes_etapa_orden")
    op.drop_index("ix_soportes_etapa_orden_orden_id", table_name="soportes_etapa_orden")
    op.drop_table("soportes_etapa_orden")
    op.drop_index("ix_hitos_pago_orden_orden_id", table_name="hitos_pago_orden")
    op.drop_table("hitos_pago_orden")
