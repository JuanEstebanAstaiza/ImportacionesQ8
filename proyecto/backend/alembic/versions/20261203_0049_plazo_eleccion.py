"""Fechas y versión de elección de propuesta.

Revision ID: 20261203_0049
Revises: 20261203_0048
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0049"
down_revision: Union[str, None] = "20261203_0048"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("propuestas", sa.Column("elegida_en", sa.DateTime(), nullable=True))
    op.add_column("propuestas", sa.Column("confirmar_hasta", sa.DateTime(), nullable=True))
    op.add_column("propuestas", sa.Column("version_elegida", sa.Integer(), nullable=True))
    op.create_index("ix_propuestas_confirmar_hasta", "propuestas", ["confirmar_hasta"])


def downgrade() -> None:
    op.drop_index("ix_propuestas_confirmar_hasta", table_name="propuestas")
    op.drop_column("propuestas", "version_elegida")
    op.drop_column("propuestas", "confirmar_hasta")
    op.drop_column("propuestas", "elegida_en")
