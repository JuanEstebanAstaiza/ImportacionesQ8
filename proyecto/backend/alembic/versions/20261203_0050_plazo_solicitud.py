"""Fechas de publicación y plazo de propuestas.

Revision ID: 20261203_0050
Revises: 20261203_0049
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0050"
down_revision: Union[str, None] = "20261203_0049"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cotizaciones", sa.Column("fecha_publicacion", sa.DateTime(), nullable=True))
    op.add_column("cotizaciones", sa.Column("fecha_limite_propuestas", sa.DateTime(), nullable=True))
    op.create_index("ix_cotizaciones_fecha_limite_propuestas", "cotizaciones", ["fecha_limite_propuestas"])


def downgrade() -> None:
    op.drop_index("ix_cotizaciones_fecha_limite_propuestas", table_name="cotizaciones")
    op.drop_column("cotizaciones", "fecha_limite_propuestas")
    op.drop_column("cotizaciones", "fecha_publicacion")
