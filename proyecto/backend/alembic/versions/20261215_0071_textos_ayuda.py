"""Pone al día dos artículos de ayuda sin tener que correr `scripts/seed_ayuda.py`.

Cambia solo la línea vieja dentro de `contenido`: si el equipo reescribió el
artículo desde el panel, la línea ya no está y no se toca nada.

Revision ID: 20261215_0071
Revises: 20261215_0070
"""
import sqlalchemy as sa
from alembic import op

revision = "20261215_0071"
down_revision = "20261215_0070"
branch_labels = None
depends_on = None

TABLA = "articulos_ayuda"

# (título, línea vieja, línea nueva). La nueva es la misma de `scripts/seed_ayuda.py`.
CAMBIOS = [
    (
        "No recibo propuestas a mi cotización",
        "3. **País e incoterm**: sin ellos la empresa no puede cotizar y suele dejarla pasar.",
        "3. **Cantidad y ciudad de entrega**: sin ellas la empresa no puede calcular el precio y suele dejarla pasar.",
    ),
    (
        "Qué información dar al abrir un ticket",
        "• **Códigos**: de cotización (COT-…) o de orden (ORD-…).",
        "• **Códigos**: de cotización (COT-…), de orden (ORD-…, desde que las dos partes aceptan) o de operación "
        "(OP-…, desde que se confirma el anticipo; el número no cambia).",
    ),
]


def _reemplazar(bind, cambios) -> None:
    articulos = sa.table(
        TABLA, sa.column("id", sa.String), sa.column("titulo", sa.String), sa.column("contenido", sa.Text)
    )
    for titulo, viejo, nuevo in cambios:
        filas = bind.execute(
            sa.select(articulos.c.id, articulos.c.contenido).where(articulos.c.titulo == titulo)
        ).fetchall()
        for id_, contenido in filas:
            if contenido and viejo in contenido:
                bind.execute(
                    articulos.update().where(articulos.c.id == id_).values(contenido=contenido.replace(viejo, nuevo))
                )


def upgrade() -> None:
    bind = op.get_bind()
    if TABLA in sa.inspect(bind).get_table_names():
        _reemplazar(bind, CAMBIOS)


def downgrade() -> None:
    bind = op.get_bind()
    if TABLA in sa.inspect(bind).get_table_names():
        _reemplazar(bind, [(titulo, nuevo, viejo) for titulo, viejo, nuevo in CAMBIOS])
