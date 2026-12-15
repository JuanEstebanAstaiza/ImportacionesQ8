"""Roles del equipo de la importadora y quién hizo cada cosa.

- `usuarios.roles_empresa`: roles de quien no es administrador, separados por coma.
  Los asesores actuales quedan con cotizador + operaciones; la cuenta dueña
  (`rol='importador'`) ya es el primer administrador.
- `usuarios.desactivado_en` / `desactivado_por`.
- `invitaciones_equipo_importador.roles`.
- Quién envió la propuesta, movió la etapa, subió el documento y respondió la pregunta.

Revision ID: 20261215_0069
Revises: 20261210_0068
"""
import sqlalchemy as sa
from alembic import op

revision = "20261215_0069"
down_revision = "20261210_0068"
branch_labels = None
depends_on = None

COLUMNAS = (
    ("usuarios", "roles_empresa", sa.String(60)),
    ("usuarios", "desactivado_en", sa.DateTime()),
    ("usuarios", "desactivado_por", sa.String(36)),
    ("invitaciones_equipo_importador", "roles", sa.String(80)),
    ("propuestas", "enviada_por_usuario_id", sa.String(36)),
    ("historial_estados_orden", "usuario_id", sa.String(36)),
    ("documentos_orden", "subido_por", sa.String(36)),
    ("documentos_orden", "fecha_creacion", sa.DateTime()),
    ("preguntas_propuesta", "respondida_por", sa.String(36)),
)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for tabla, nombre, tipo in COLUMNAS:
        if nombre not in {c["name"] for c in inspector.get_columns(tabla)}:
            op.add_column(tabla, sa.Column(nombre, tipo, nullable=True))
    op.execute("UPDATE usuarios SET roles_empresa = 'cotizador,operaciones' WHERE rol = 'asesor' AND roles_empresa IS NULL")
    op.execute("UPDATE invitaciones_equipo_importador SET roles = 'cotizador,operaciones' WHERE roles IS NULL")
    # Hasta hoy solo enviaba la cuenta que redactó o la dueña; se toma a quien la dejó como quedó.
    op.execute(
        "UPDATE propuestas SET enviada_por_usuario_id = creado_por_usuario_id "
        "WHERE estado <> 'borrador' AND enviada_por_usuario_id IS NULL"
    )


def downgrade() -> None:
    for tabla, nombre, _ in reversed(COLUMNAS):
        op.drop_column(tabla, nombre)
