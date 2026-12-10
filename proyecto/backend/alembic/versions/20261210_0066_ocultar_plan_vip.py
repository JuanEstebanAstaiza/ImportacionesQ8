"""Quita del sitio público el Plan VIP de COP 2.000.000.

Revisión del 9 dic: la oferta del VIP seguía visible en el inicio. Se desactiva
(no se borra): las cuentas que ya lo tienen lo conservan, y el admin puede
volver a publicarlo desde Admin › Planes.

Revision ID: 20261210_0066
Revises: 20261210_0065
"""
from typing import Sequence, Union

from alembic import op

revision: str = "20261210_0066"
down_revision: Union[str, None] = "20261210_0065"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE planes SET activo = 0 WHERE clave = 'vip' AND precio_cop = 2000000")


def downgrade() -> None:
    op.execute("UPDATE planes SET activo = 1 WHERE clave = 'vip' AND precio_cop = 2000000")
