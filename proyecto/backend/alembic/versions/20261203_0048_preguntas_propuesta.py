"""Preguntas y respuestas asociadas a una propuesta.

Revision ID: 20261203_0048
Revises: 20261120_0047
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261203_0048"
down_revision: Union[str, None] = "20261120_0047"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "preguntas_propuesta",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("propuesta_id", sa.String(36), sa.ForeignKey("propuestas.id"), nullable=False),
        sa.Column("pregunta", sa.Text(), nullable=False),
        sa.Column("fecha_pregunta", sa.DateTime(), nullable=False),
        sa.Column("respuesta", sa.Text(), nullable=True),
        sa.Column("fecha_respuesta", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_preguntas_propuesta_propuesta_id", "preguntas_propuesta", ["propuesta_id"])


def downgrade() -> None:
    op.drop_index("ix_preguntas_propuesta_propuesta_id", table_name="preguntas_propuesta")
    op.drop_table("preguntas_propuesta")
