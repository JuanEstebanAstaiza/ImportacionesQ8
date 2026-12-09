"""Campos de la nueva solicitud (documento, C1).

`lugar_recepcion` («¿Dónde lo recibes?», una de las opciones del parámetro
`importacion.lugares_recepcion`, exigida al publicar) y los detalles opcionales
`medidas`, `color` y `fecha_requerida`. Las solicitudes anteriores quedan con
NULL: si alguna sigue en revisión, el equipo la devuelve para completar.

Revision ID: 20261208_0062
Revises: 20261208_0061
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0062"
down_revision: Union[str, None] = "20261208_0061"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cotizaciones", sa.Column("lugar_recepcion", sa.String(80), nullable=True))
    op.add_column("cotizaciones", sa.Column("medidas", sa.String(300), nullable=True))
    op.add_column("cotizaciones", sa.Column("color", sa.String(120), nullable=True))
    op.add_column("cotizaciones", sa.Column("fecha_requerida", sa.Date(), nullable=True))


def downgrade() -> None:
    for columna in ("fecha_requerida", "color", "medidas", "lugar_recepcion"):
        op.drop_column("cotizaciones", columna)
