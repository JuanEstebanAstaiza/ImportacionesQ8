"""Aclaraciones previas a propuesta y suspensión de plazo dirigido.

Revision ID: 20261203_0052
Revises: 20261203_0051
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0052"
down_revision: Union[str, None] = "20261203_0051"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cotizaciones", sa.Column("plazo_suspendido_en", sa.DateTime(), nullable=True))
    op.add_column("cotizaciones", sa.Column("plazo_restante_segundos", sa.Float(), nullable=True))
    op.create_table(
        "aclaraciones_cotizacion",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("cotizacion_id", sa.String(36), sa.ForeignKey("cotizaciones.id"), nullable=False),
        sa.Column("importador_id", sa.String(36), sa.ForeignKey("importadores.id"), nullable=False),
        sa.Column("pregunta", sa.Text(), nullable=False),
        sa.Column("fecha_pregunta", sa.DateTime(), nullable=False),
        sa.Column("respuesta", sa.Text(), nullable=True),
        sa.Column("fecha_respuesta", sa.DateTime(), nullable=True),
        sa.Column("respondida_por_usuario_id", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=True),
    )
    op.create_index("ix_aclaraciones_cotizacion_cotizacion_id", "aclaraciones_cotizacion", ["cotizacion_id"])
    op.create_index("ix_aclaraciones_cotizacion_empresa", "aclaraciones_cotizacion", ["cotizacion_id", "importador_id"])


def downgrade() -> None:
    op.drop_index("ix_aclaraciones_cotizacion_empresa", table_name="aclaraciones_cotizacion")
    op.drop_index("ix_aclaraciones_cotizacion_cotizacion_id", table_name="aclaraciones_cotizacion")
    op.drop_table("aclaraciones_cotizacion")
    op.drop_column("cotizaciones", "plazo_restante_segundos")
    op.drop_column("cotizaciones", "plazo_suspendido_en")
