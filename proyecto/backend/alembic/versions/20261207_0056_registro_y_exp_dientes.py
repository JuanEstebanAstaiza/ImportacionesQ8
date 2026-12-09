"""Registro de compradores, expedientes y revisión de altas.

Revision ID: 20261207_0056
Revises: 20261206_0055
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0056"
down_revision: Union[str, None] = "20261206_0055"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("nombre_negocio", sa.String(length=255), nullable=True))
    op.add_column("usuarios", sa.Column("tipo_negocio", sa.String(length=120), nullable=True))
    op.add_column("usuarios", sa.Column("ciudad", sa.String(length=120), nullable=True))
    op.add_column(
        "usuarios",
        sa.Column("en_lista_espera", sa.Boolean(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("importadores", sa.Column("nit", sa.String(length=50), nullable=True))
    op.create_unique_constraint("uq_importadores_nit", "importadores", ["nit"])
    op.add_column(
        "importadores",
        sa.Column("estado_expediente", sa.String(length=30), server_default="verificada", nullable=False),
    )
    op.add_column("importadores", sa.Column("enviado_a_revision_en", sa.DateTime(), nullable=True))
    op.add_column("importadores", sa.Column("fecha_verificacion", sa.DateTime(), nullable=True))
    op.add_column("importadores", sa.Column("proxima_verificacion_en", sa.DateTime(), nullable=True))
    op.add_column("importadores", sa.Column("aviso_reverificacion_en", sa.DateTime(), nullable=True))

    op.create_table(
        "consentimientos_registro",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("usuario_id", sa.String(length=36), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("aceptado", sa.Boolean(), nullable=False),
        sa.Column("version", sa.String(length=50), nullable=False),
        sa.Column("texto_aceptado", sa.Text(), nullable=False),
        sa.Column("fecha_hora", sa.DateTime(), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.UniqueConstraint("usuario_id", "tipo", "version", name="uq_consentimiento_usuario_tipo_version"),
    )
    op.create_index("ix_consentimientos_registro_usuario_id", "consentimientos_registro", ["usuario_id"])

    op.create_table(
        "documentos_expediente_importador",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("importador_id", sa.String(length=36), sa.ForeignKey("importadores.id"), nullable=False),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("archivo_id", sa.String(length=36), sa.ForeignKey("archivos.id"), nullable=False),
        sa.Column("fecha_emision", sa.DateTime(), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("nota_revision", sa.Text(), nullable=True),
        sa.Column("subido_por_usuario_id", sa.String(length=36), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
        sa.Column("fecha_actualizacion", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("importador_id", "tipo", name="uq_expediente_importador_tipo"),
    )
    op.create_index("ix_documentos_expediente_importador_importador_id", "documentos_expediente_importador", ["importador_id"])

    op.create_table(
        "revisiones_altas_importadores",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("importador_id", sa.String(length=36), sa.ForeignKey("importadores.id"), nullable=False),
        sa.Column("usuario_id", sa.String(length=36), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("accion", sa.String(length=30), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("fecha_hora", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_revisiones_altas_importadores_importador_id", "revisiones_altas_importadores", ["importador_id"])

    op.create_table(
        "invitaciones_equipo_importador",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("importador_id", sa.String(length=36), sa.ForeignKey("importadores.id"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("creada_por_usuario_id", sa.String(length=36), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("usuario_aceptacion_id", sa.String(length=36), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
        sa.Column("expira_en", sa.DateTime(), nullable=False),
        sa.Column("aceptada_en", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_invitaciones_equipo_importador_importador_id", "invitaciones_equipo_importador", ["importador_id"])
    op.create_index("ix_invitaciones_equipo_importador_email", "invitaciones_equipo_importador", ["email"])


def downgrade() -> None:
    op.drop_index("ix_invitaciones_equipo_importador_email", table_name="invitaciones_equipo_importador")
    op.drop_index("ix_invitaciones_equipo_importador_importador_id", table_name="invitaciones_equipo_importador")
    op.drop_table("invitaciones_equipo_importador")
    op.drop_index("ix_revisiones_altas_importadores_importador_id", table_name="revisiones_altas_importadores")
    op.drop_table("revisiones_altas_importadores")
    op.drop_index("ix_documentos_expediente_importador_importador_id", table_name="documentos_expediente_importador")
    op.drop_table("documentos_expediente_importador")
    op.drop_index("ix_consentimientos_registro_usuario_id", table_name="consentimientos_registro")
    op.drop_table("consentimientos_registro")
    op.drop_column("importadores", "aviso_reverificacion_en")
    op.drop_column("importadores", "proxima_verificacion_en")
    op.drop_column("importadores", "fecha_verificacion")
    op.drop_column("importadores", "enviado_a_revision_en")
    op.drop_column("importadores", "estado_expediente")
    op.drop_constraint("uq_importadores_nit", "importadores", type_="unique")
    op.drop_column("importadores", "nit")
    op.drop_column("usuarios", "en_lista_espera")
    op.drop_column("usuarios", "ciudad")
    op.drop_column("usuarios", "tipo_negocio")
    op.drop_column("usuarios", "nombre_negocio")
