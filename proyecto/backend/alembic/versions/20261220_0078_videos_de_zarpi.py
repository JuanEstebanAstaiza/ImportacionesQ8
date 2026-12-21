"""Videos de Zarpi: un espacio por lugar, editable en Admin › Contenido › Videos.

Revision ID: 20261220_0078
Revises: 20261220_0077
"""
import sqlalchemy as sa
from alembic import op

revision = "20261220_0078"
down_revision = "20261220_0077"
branch_labels = None
depends_on = None

TABLA = "videos_zarpi"


def upgrade() -> None:
    if TABLA in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        TABLA,
        sa.Column("lugar", sa.String(40), primary_key=True),
        sa.Column("url_vertical", sa.String(500), nullable=True),
        sa.Column("url_horizontal", sa.String(500), nullable=True),
        sa.Column("portada_vertical", sa.String(500), nullable=True),
        sa.Column("portada_horizontal", sa.String(500), nullable=True),
        sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("pie", sa.String(160), nullable=True),
        sa.Column("boton_texto", sa.String(40), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("actualizado_por", sa.String(36), sa.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fecha_actualizacion", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table(TABLA)
