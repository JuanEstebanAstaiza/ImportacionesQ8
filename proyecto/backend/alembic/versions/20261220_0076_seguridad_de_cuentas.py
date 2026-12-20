"""Varias cuentas por importadora, código para cambiarlas e historial.

Cada cuenta existente queda como la principal de su empresa, verificada o por verificar
según estaba, y las operaciones creadas conservan esa misma cuenta.

Revision ID: 20261220_0076
Revises: 20261220_0075
"""
import sqlalchemy as sa
from alembic import op

revision = "20261220_0076"
down_revision = "20261220_0075"
branch_labels = None
depends_on = None

TABLA = "cuentas_registradas"
INDICE = "ix_cuentas_registradas_importador_id"
COLUMNAS = {
    TABLA: [
        sa.Column("nit_titular", sa.String(30), nullable=True),
        sa.Column("certificacion_archivo_id", sa.String(36), nullable=True),
        sa.Column("certificacion_fecha", sa.Date(), nullable=True),
        sa.Column("estado", sa.String(20), nullable=False, server_default="por_verificar"),
        sa.Column("principal", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("reemplaza_id", sa.String(36), nullable=True),
        sa.Column("motivo_rechazo", sa.Text(), nullable=True),
        sa.Column("creada_por", sa.String(36), nullable=True),
        sa.Column("activa_desde", sa.DateTime(), nullable=True),
        sa.Column("freno_token_hash", sa.String(64), nullable=True),
        sa.Column("fecha_creacion", sa.DateTime(), nullable=True),
    ],
    "codigos_otp": [
        sa.Column("contexto_hash", sa.String(64), nullable=True),
        sa.Column("bloqueado_hasta", sa.DateTime(), nullable=True),
    ],
    "ordenes": [sa.Column("cuenta_id", sa.String(36), nullable=True)],
}


def upgrade() -> None:
    bind = op.get_bind()
    for tabla, columnas in COLUMNAS.items():
        existentes = {c["name"] for c in sa.inspect(bind).get_columns(tabla)}
        for columna in columnas:
            if columna.name not in existentes:
                op.add_column(tabla, columna)

    # Una empresa ya puede tener varias. MySQL exige otro índice para la llave foránea antes de quitar el único.
    if INDICE not in {i["name"] for i in sa.inspect(bind).get_indexes(TABLA)}:
        op.create_index(INDICE, TABLA, ["importador_id"])
    if bind.dialect.name == "mysql":
        for indice in sa.inspect(bind).get_indexes(TABLA):
            if indice["unique"] and indice["column_names"] == ["importador_id"]:
                op.drop_index(indice["name"], table_name=TABLA)

    if not sa.inspect(bind).has_table("historial_cuentas"):
        op.create_table(
            "historial_cuentas",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("importador_id", sa.String(36), sa.ForeignKey("importadores.id"), nullable=True, index=True),
            sa.Column("cuenta_id", sa.String(36), nullable=True),
            sa.Column("accion", sa.String(20), nullable=False),
            sa.Column("usuario_id", sa.String(36), nullable=True),
            sa.Column("quien", sa.String(200), nullable=False),
            sa.Column("antes", sa.String(150), nullable=True),
            sa.Column("despues", sa.String(150), nullable=True),
            sa.Column("nota", sa.Text(), nullable=True),
            sa.Column("ip", sa.String(64), nullable=True),
            sa.Column("dispositivo", sa.String(100), nullable=True),
            sa.Column("fecha", sa.DateTime(), nullable=False),
        )

    bind.execute(sa.text(
        f"UPDATE {TABLA} SET estado = CASE WHEN verificada_en IS NULL THEN 'por_verificar' ELSE 'verificada' END, "
        "principal = 1, activa_desde = verificada_en, fecha_creacion = COALESCE(fecha_creacion, fecha_actualizacion), "
        "nit_titular = (SELECT nit FROM importadores WHERE importadores.id = cuentas_registradas.importador_id)"))
    bind.execute(sa.text(
        "UPDATE ordenes SET cuenta_id = (SELECT c.id FROM cuentas_registradas c "
        "WHERE c.importador_id = ordenes.importador_id) WHERE cuenta_id IS NULL"))


def downgrade() -> None:
    op.drop_table("historial_cuentas")
    for tabla, columnas in COLUMNAS.items():
        with op.batch_alter_table(tabla) as lote:
            for columna in reversed(columnas):
                lote.drop_column(columna.name)
