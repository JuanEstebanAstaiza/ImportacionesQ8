"""Juntar operaciones (bloque 1, punto 7).

La importadora propone juntar operaciones del mismo comprador antes del anticipo
y el comprador confirma. La primera operación recibe las líneas de las demás;
las otras quedan canceladas con `unida_a_orden_id`, para que sus solicitudes
sigan enlazadas a la operación que quedó.

Revision ID: 20261223_0082
Revises: 20261222_0081
"""
import sqlalchemy as sa
from alembic import op

revision = "20261223_0082"
down_revision = "20261222_0081"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columnas = {c["name"] for c in inspector.get_columns("ordenes")}
    if "unida_a_orden_id" not in columnas:
        op.add_column("ordenes", sa.Column("unida_a_orden_id", sa.String(36), nullable=True))
        op.create_index("ix_ordenes_unida_a_orden_id", "ordenes", ["unida_a_orden_id"])
    if "uniones_operacion" not in inspector.get_table_names():
        op.create_table(
            "uniones_operacion",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("importador_id", sa.String(36), nullable=False, index=True),
            sa.Column("solicitante_id", sa.String(36), nullable=False, index=True),
            sa.Column("orden_base_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False),
            sa.Column("ordenes_ids", sa.JSON(), nullable=False),
            sa.Column("estado", sa.String(20), nullable=False, index=True),
            sa.Column("propuesta_por", sa.String(36), nullable=False),
            sa.Column("respondida_por", sa.String(36), nullable=True),
            sa.Column("motivo", sa.String(300), nullable=True),
            sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
            sa.Column("respondida_en", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("uniones_operacion")
    op.drop_index("ix_ordenes_unida_a_orden_id", table_name="ordenes")
    op.drop_column("ordenes", "unida_a_orden_id")
