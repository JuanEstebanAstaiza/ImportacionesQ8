"""Tendencias con datos de mercado (revisión 9 dic, punto 52).

Campos opcionales en `tendencias_items`: precio FOB, precio de venta en
Colombia, cantidad mínima, requisitos y tiempo de embarque. El margen se
calcula al leer; no se guarda.

Revision ID: 20261210_0068
Revises: 20261210_0067
"""
import sqlalchemy as sa
from alembic import op

revision = "20261210_0068"
down_revision = "20261210_0067"
branch_labels = None
depends_on = None

COLUMNAS = (
    ("precio_fob_usd", sa.Float()),
    ("precio_venta_cop", sa.Integer()),
    ("cantidad_minima", sa.Integer()),
    ("cantidad_unidad", sa.String(20)),
    ("requisitos", sa.Text()),
    ("tiempo_embarque", sa.String(60)),
)


def upgrade() -> None:
    existentes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("tendencias_items")}
    for nombre, tipo in COLUMNAS:
        if nombre not in existentes:
            op.add_column("tendencias_items", sa.Column(nombre, tipo, nullable=True))


def downgrade() -> None:
    for nombre, _ in reversed(COLUMNAS):
        op.drop_column("tendencias_items", nombre)
