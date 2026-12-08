"""Bitácora de la configuración editable de la comisión Zarpi.

Los tramos y el IVA viven en `configuracion_plataforma` (claves `comisiones.*`);
esta tabla guarda cada cambio con su autor, el valor anterior y una nota.

Revision ID: 20261208_0058
Revises: 20261207_0057
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0058"
down_revision: Union[str, None] = "20261207_0057"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cambios_config_comision",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tramos", sa.Text(), nullable=False),
        sa.Column("iva_porcentaje", sa.Numeric(5, 2), nullable=False),
        sa.Column("tramos_anteriores", sa.Text(), nullable=True),
        sa.Column("iva_porcentaje_anterior", sa.Numeric(5, 2), nullable=True),
        sa.Column("usuario_id", sa.String(length=36), nullable=False),
        sa.Column("nota", sa.String(length=255), nullable=True),
        sa.Column("fecha", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cambios_config_comision_fecha", "cambios_config_comision", ["fecha"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cambios_config_comision_fecha", table_name="cambios_config_comision")
    op.drop_table("cambios_config_comision")
