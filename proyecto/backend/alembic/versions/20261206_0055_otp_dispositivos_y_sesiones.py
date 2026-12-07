"""OTP por dispositivo y revocación global de sesiones.

Revision ID: 20261206_0055
Revises: 20261205_0054
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261206_0055"
down_revision: Union[str, None] = "20261205_0054"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "usuarios",
        sa.Column("session_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "codigos_otp",
        sa.Column("device_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "codigos_otp",
        sa.Column("intentos", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "dispositivos_confiables",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("usuario_id", sa.String(length=36), nullable=False),
        sa.Column("device_hash", sa.String(length=64), nullable=False),
        sa.Column("creado_en", sa.DateTime(), nullable=False),
        sa.Column("ultimo_uso_en", sa.DateTime(), nullable=False),
        sa.Column("revocado_en", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"]),
        sa.UniqueConstraint("usuario_id", "device_hash", name="uq_dispositivo_usuario_hash"),
    )
    op.create_index(
        "ix_dispositivos_confiables_usuario_id",
        "dispositivos_confiables",
        ["usuario_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_dispositivos_confiables_usuario_id", table_name="dispositivos_confiables")
    op.drop_table("dispositivos_confiables")
    op.drop_column("codigos_otp", "intentos")
    op.drop_column("codigos_otp", "device_hash")
    op.drop_column("usuarios", "session_version")
