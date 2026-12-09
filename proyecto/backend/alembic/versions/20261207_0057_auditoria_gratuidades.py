"""Bitácora de cambios de gratuidad de la plataforma.

Revision ID: 20261207_0057
Revises: 20261207_0056
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0057"
down_revision: Union[str, None] = "20261207_0056"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cambios_configuracion_plataforma",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("clave", sa.String(length=80), nullable=False),
        sa.Column("valor_anterior", sa.String(length=10), nullable=False),
        sa.Column("valor_nuevo", sa.String(length=10), nullable=False),
        sa.Column("usuario_id", sa.String(length=36), nullable=False),
        sa.Column("fecha", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_cambios_configuracion_clave_fecha",
        "cambios_configuracion_plataforma",
        ["clave", "fecha"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_cambios_configuracion_clave_fecha", table_name="cambios_configuracion_plataforma")
    op.drop_table("cambios_configuracion_plataforma")
