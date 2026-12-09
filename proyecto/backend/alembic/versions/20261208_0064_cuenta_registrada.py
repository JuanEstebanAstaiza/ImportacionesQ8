"""Cuenta Registrada de cada importadora (C6 Conexión del documento).

La única cuenta a la que el comprador le paga. Número cifrado con
utils/cifrado.py; Zarpi la verifica contra la certificación bancaria del
expediente (`verificada_por`, `verificada_en`) y cualquier cambio la deja otra
vez por verificar.

Revision ID: 20261208_0064
Revises: 20261208_0063
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0064"
down_revision: Union[str, None] = "20261208_0063"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cuentas_registradas",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("importador_id", sa.String(36), sa.ForeignKey("importadores.id"), nullable=False, unique=True),
        sa.Column("banco", sa.String(80), nullable=False),
        sa.Column("tipo_cuenta", sa.String(20), nullable=False),
        sa.Column("titular", sa.String(150), nullable=False),
        sa.Column("numero_cifrado", sa.Text(), nullable=False),
        sa.Column("ultimos_digitos", sa.String(4), nullable=False),
        sa.Column("verificada_por", sa.String(36), nullable=True),
        sa.Column("verificada_en", sa.DateTime(), nullable=True),
        sa.Column("fecha_actualizacion", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("cuentas_registradas")
