"""ORD → OP: fecha en que la orden pasa a ser operación.

`ordenes.operacion_desde` se fija al confirmarse el anticipo o, con los pagos
apagados, al marcar la primera etapa. Mientras está vacía el código es
ORD-XXXXXXXX; después, OP-XXXXXXXX con el mismo número. Las órdenes que ya
salieron de «Orden generada» o tienen un pago confirmado pasan a OP.

El estado «cerrada» (factura enviada) no necesita migración: `ordenes.estado`
es texto.

Revision ID: 20261208_0060
Revises: 20261208_0059
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0060"
down_revision: Union[str, None] = "20261208_0059"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("ordenes", sa.Column("operacion_desde", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE ordenes SET operacion_desde = COALESCE(fecha_actualizacion, fecha_creacion)"
        " WHERE estado <> 'cotizacion_aceptada'"
        " OR id IN (SELECT orden_id FROM comprobantes_pago_orden WHERE estado = 'confirmado')"
    )


def downgrade() -> None:
    op.drop_column("ordenes", "operacion_desde")
