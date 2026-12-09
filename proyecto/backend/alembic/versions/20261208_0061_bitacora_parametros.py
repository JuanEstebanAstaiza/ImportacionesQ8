"""Bitácora de parámetros de Importación: el valor pasa a texto.

`cambios_configuracion_plataforma` registraba solo interruptores ("1"/"0") en
VARCHAR(10). Los parámetros de Importación (`importacion.*`) guardan números y
listas en JSON (opciones de «¿Dónde lo recibes?»), así que el valor anterior y
el nuevo pasan a TEXT.

Revision ID: 20261208_0061
Revises: 20261208_0060
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_0061"
down_revision: Union[str, None] = "20261208_0060"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for columna in ("valor_anterior", "valor_nuevo"):
        op.alter_column("cambios_configuracion_plataforma", columna,
                        existing_type=sa.String(10), type_=sa.Text(), existing_nullable=False)


def downgrade() -> None:
    op.execute("DELETE FROM cambios_configuracion_plataforma WHERE clave LIKE 'importacion.%'")
    for columna in ("valor_anterior", "valor_nuevo"):
        op.alter_column("cambios_configuracion_plataforma", columna,
                        existing_type=sa.Text(), type_=sa.String(10), existing_nullable=False)
