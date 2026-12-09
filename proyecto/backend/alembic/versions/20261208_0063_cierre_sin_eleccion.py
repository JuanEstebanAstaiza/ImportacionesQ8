"""Cerrada sin elección (decisión E del documento).

El comprador que no elige cierra la solicitud con un motivo, o se cierra sola
`importacion.dias_cierre_sin_eleccion` días hábiles después del plazo de
propuestas, con aviso un día antes. El estado nuevo (`cerrada_sin_eleccion`)
cabe en la columna de texto `estado`; aquí solo van el motivo, la fecha de
cierre y la del aviso.

Revision ID: 20261208_0063
Revises: 20261208_0062
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0063"
down_revision: Union[str, None] = "20261208_0062"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cotizaciones", sa.Column("motivo_cierre", sa.String(20), nullable=True))
    op.add_column("cotizaciones", sa.Column("motivo_cierre_detalle", sa.Text(), nullable=True))
    op.add_column("cotizaciones", sa.Column("cerrada_en", sa.DateTime(), nullable=True))
    op.add_column("cotizaciones", sa.Column("aviso_cierre_en", sa.DateTime(), nullable=True))


def downgrade() -> None:
    for columna in ("aviso_cierre_en", "cerrada_en", "motivo_cierre_detalle", "motivo_cierre"):
        op.drop_column("cotizaciones", columna)
