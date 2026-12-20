"""Varias referencias en una solicitud.

La primera referencia sigue en los campos de siempre (nombre, cantidad, fotos,
enlace); de la segunda a la décima van en `cotizaciones.referencias_extra`. La
propuesta cotiza cada una en su JSON, que ya se versiona y se copia a la operación.

Revision ID: 20261222_0081
Revises: 20261221_0080
"""
import sqlalchemy as sa
from alembic import op

revision = "20261222_0081"
down_revision = "20261221_0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columnas = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("cotizaciones")}
    if "referencias_extra" not in columnas:
        op.add_column("cotizaciones", sa.Column("referencias_extra", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("cotizaciones", "referencias_extra")
