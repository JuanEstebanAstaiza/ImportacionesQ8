"""Cuentas de prueba.

La marca va en la persona o en la empresa; lo que crearon la hereda por relación
(services/cuentas_prueba.py). De paso quedan marcadas las dos cuentas con las que se prueba
hoy, identificadas por su nombre exacto; las demás se marcan en Admin › Usuarios y Empresas.

Revision ID: 20261220_0075
Revises: 20261216_0074
"""
import sqlalchemy as sa
from alembic import op

revision = "20261220_0075"
down_revision = "20261216_0074"
branch_labels = None
depends_on = None

TABLAS = ("usuarios", "importadores")


def upgrade() -> None:
    for tabla in TABLAS:
        existentes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(tabla)}
        with op.batch_alter_table(tabla) as lote:
            if "es_prueba" not in existentes:
                lote.add_column(sa.Column("es_prueba", sa.Boolean(), nullable=False, server_default="0"))
            if "prueba_marcada_por" not in existentes:
                lote.add_column(sa.Column("prueba_marcada_por", sa.String(36), nullable=True))
            if "prueba_marcada_en" not in existentes:
                lote.add_column(sa.Column("prueba_marcada_en", sa.DateTime(), nullable=True))
    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE importadores SET es_prueba = 1, prueba_marcada_en = CURRENT_TIMESTAMP "
        "WHERE UPPER(TRIM(nombre_empresa)) = 'IMPORTADORA PRUEBA'"))
    bind.execute(sa.text(
        "UPDATE usuarios SET es_prueba = 1, prueba_marcada_en = CURRENT_TIMESTAMP "
        "WHERE rol = 'solicitante' AND UPPER(TRIM(nombre)) = 'PRUEBA'"))


def downgrade() -> None:
    for tabla in TABLAS:
        with op.batch_alter_table(tabla) as lote:
            for columna in ("prueba_marcada_en", "prueba_marcada_por", "es_prueba"):
                lote.drop_column(columna)
