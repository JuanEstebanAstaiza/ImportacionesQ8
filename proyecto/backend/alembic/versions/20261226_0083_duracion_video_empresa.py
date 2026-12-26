"""Duración del video de presentación de la empresa.

El perfil de la importadora muestra un video corto que aprueba Zarpi (máximo
90 s). El navegador mide la duración antes de subirlo; se guarda para que el
admin la vea al revisarlo.

Revision ID: 20261226_0083
Revises: 20261223_0082
"""
import sqlalchemy as sa
from alembic import op

revision = "20261226_0083"
down_revision = "20261223_0082"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columnas = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("evidencias_importador")}
    if "duracion_segundos" not in columnas:
        op.add_column("evidencias_importador", sa.Column("duracion_segundos", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("evidencias_importador", "duracion_segundos")
