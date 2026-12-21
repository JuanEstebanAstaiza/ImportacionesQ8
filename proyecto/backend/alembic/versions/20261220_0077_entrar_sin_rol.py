"""Entrar con el correo, sin elegir rol.

Un correo puede tener dos perfiles (comprador y empresa), cada uno en su fila: la unicidad
pasa de `email` a `email` + `perfil`. Además abre el registro de compradores, deja de exigir
plan para publicar y saca a quienes estaban en la lista de espera. Las dos cosas se siguen
cambiando en Admin › Módulos.

Revision ID: 20261220_0077
Revises: 20261220_0076
"""
import sqlalchemy as sa
from alembic import op

revision = "20261220_0077"
down_revision = "20261220_0076"
branch_labels = None
depends_on = None

TABLA = "usuarios"
UNICO = "uq_usuarios_email_perfil"
COLUMNAS = [
    sa.Column("perfil", sa.String(15), nullable=False, server_default="comprador"),
    sa.Column("recordar_perfil", sa.Boolean(), nullable=False, server_default="0"),
    sa.Column("google_sub", sa.String(64), nullable=True),
    sa.Column("vende_lotes", sa.Boolean(), nullable=False, server_default="0"),
]


def _indices() -> dict:
    return {i["name"]: i for i in sa.inspect(op.get_bind()).get_indexes(TABLA)}


def upgrade() -> None:
    bind = op.get_bind()
    existentes = {c["name"] for c in sa.inspect(bind).get_columns(TABLA)}
    for columna in COLUMNAS:
        if columna.name not in existentes:
            op.add_column(TABLA, columna)
    bind.execute(sa.text(
        "UPDATE usuarios SET perfil = CASE WHEN rol = 'solicitante' THEN 'comprador' "
        "WHEN rol IN ('importador', 'asesor') THEN 'empresa' WHEN rol = 'maquiladora' THEN 'maquila' ELSE 'equipo' END"))

    if UNICO not in _indices():
        op.create_index(UNICO, TABLA, ["email", "perfil"], unique=True)
    for nombre, indice in _indices().items():
        if indice["unique"] and indice["column_names"] == ["email"]:
            op.drop_index(nombre, table_name=TABLA)
    if "ix_usuarios_email" not in _indices():
        op.create_index("ix_usuarios_email", TABLA, ["email"])
    if "ix_usuarios_google_sub" not in _indices():
        op.create_index("ix_usuarios_google_sub", TABLA, ["google_sub"])

    for clave, valor in (("modulos.registro", "1"), ("modulos.solo_con_plan", "0")):
        bind.execute(sa.text("DELETE FROM configuracion_plataforma WHERE clave = :c"), {"c": clave})
        bind.execute(sa.text(
            "INSERT INTO configuracion_plataforma (clave, valor, fecha_actualizacion) VALUES (:c, :v, CURRENT_TIMESTAMP)"),
            {"c": clave, "v": valor})
    bind.execute(sa.text("UPDATE usuarios SET en_lista_espera = 0 WHERE en_lista_espera = 1"))


def downgrade() -> None:
    # Falla si ya hay correos con dos perfiles: hay que decidir a mano cuál se queda.
    op.drop_index("ix_usuarios_email", table_name=TABLA)
    op.create_index("ix_usuarios_email", TABLA, ["email"], unique=True)
    op.drop_index(UNICO, table_name=TABLA)
    op.drop_index("ix_usuarios_google_sub", table_name=TABLA)
    with op.batch_alter_table(TABLA) as lote:
        for columna in COLUMNAS:
            lote.drop_column(columna.name)
