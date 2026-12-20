"""Cotizar por presupuesto y ajustar la cantidad.

- La solicitud dice cómo se pide: cantidad exacta, aproximada o un presupuesto
  (rango en pesos, puesto en la bodega con IVA). Con presupuesto la cantidad es
  opcional, así que `cantidad_minima` admite vacío.
- La propuesta guarda la cantidad que el comprador pidió fuera de los escalones,
  para que la importadora le actualice el precio en la misma propuesta.

Los escalones van en el JSON de la propuesta, que ya se versiona.

Revision ID: 20261221_0080
Revises: 20261220_0079
"""
import sqlalchemy as sa
from alembic import op

revision = "20261221_0080"
down_revision = "20261220_0079"
branch_labels = None
depends_on = None

COLUMNAS = {
    "cotizaciones": [
        sa.Column("modo_cantidad", sa.String(12), nullable=False, server_default="exacta"),
        sa.Column("presupuesto_min_cop", sa.BigInteger(), nullable=True),
        sa.Column("presupuesto_max_cop", sa.BigInteger(), nullable=True),
    ],
    "propuestas": [sa.Column("cantidad_pedida", sa.Float(), nullable=True)],
}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for tabla, columnas in COLUMNAS.items():
        ya = {c["name"] for c in inspector.get_columns(tabla)}
        for columna in columnas:
            if columna.name not in ya:
                op.add_column(tabla, columna)
    with op.batch_alter_table("cotizaciones") as lote:
        lote.alter_column("cantidad_minima", existing_type=sa.Float(), nullable=True)


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE cotizaciones SET cantidad_minima = 1 WHERE cantidad_minima IS NULL"))
    with op.batch_alter_table("cotizaciones") as lote:
        lote.alter_column("cantidad_minima", existing_type=sa.Float(), nullable=False)
    for tabla, columnas in COLUMNAS.items():
        for columna in columnas:
            op.drop_column(tabla, columna.name)
