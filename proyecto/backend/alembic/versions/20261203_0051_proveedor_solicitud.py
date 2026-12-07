"""Proveedor y cotización adjunta en solicitudes.

Revision ID: 20261203_0051
Revises: 20261203_0050
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0051"
down_revision: Union[str, None] = "20261203_0050"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cotizaciones", sa.Column("tiene_proveedor", sa.Boolean(), nullable=True))
    op.add_column("cotizaciones", sa.Column("cotizacion_proveedor_archivo_id", sa.String(36), nullable=True))


def downgrade() -> None:
    op.drop_column("cotizaciones", "cotizacion_proveedor_archivo_id")
    op.drop_column("cotizaciones", "tiene_proveedor")
