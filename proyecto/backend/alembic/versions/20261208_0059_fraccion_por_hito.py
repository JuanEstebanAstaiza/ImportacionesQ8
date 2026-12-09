"""Fracción de comisión por hito, con o sin comprobante.

Con el módulo de pagos apagado el pago es opcional y la fracción de cada hito
se causa cuando la operación deja su etapa, sin comprobante. La fracción gana
`hito_pago_id` (único: un hito causa una sola fracción) y `etapa`, y
`comprobante_id` pasa a ser opcional. Las fracciones que ya existen toman el
hito de su comprobante.

Revision ID: 20261208_0059
Revises: 20261208_0058
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0059"
down_revision: Union[str, None] = "20261208_0058"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("fracciones_comision", sa.Column("hito_pago_id", sa.String(length=36), nullable=True))
    op.add_column("fracciones_comision", sa.Column("etapa", sa.String(length=30), nullable=True))
    op.create_foreign_key(
        "fk_fraccion_hito_pago", "fracciones_comision", "hitos_pago_orden", ["hito_pago_id"], ["id"],
    )
    op.create_unique_constraint("uq_fraccion_hito", "fracciones_comision", ["hito_pago_id"])
    op.alter_column(
        "fracciones_comision", "comprobante_id", existing_type=sa.String(length=36), nullable=True,
    )
    op.execute(
        "UPDATE fracciones_comision SET hito_pago_id = ("
        " SELECT c.hito_pago_id FROM comprobantes_pago_orden c"
        " WHERE c.id = fracciones_comision.comprobante_id"
        ") WHERE comprobante_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DELETE FROM fracciones_comision WHERE comprobante_id IS NULL")
    op.alter_column(
        "fracciones_comision", "comprobante_id", existing_type=sa.String(length=36), nullable=False,
    )
    op.drop_constraint("uq_fraccion_hito", "fracciones_comision", type_="unique")
    op.drop_constraint("fk_fraccion_hito_pago", "fracciones_comision", type_="foreignkey")
    op.drop_column("fracciones_comision", "etapa")
    op.drop_column("fracciones_comision", "hito_pago_id")
