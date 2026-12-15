"""Factura de la operación y quién la cerró.

- `facturas_orden`: una por operación. Las que se subieron como soporte de la etapa
  «cerrada» se copian con su archivo (la más reciente); número, valor y fecha de
  emisión quedan vacíos.
- `ordenes.cerrada_en` / `cerrada_por`, tomados del historial.

Revision ID: 20261215_0070
Revises: 20261215_0069
"""
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "20261215_0070"
down_revision = "20261215_0069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "facturas_orden" not in inspector.get_table_names():
        op.create_table(
            "facturas_orden",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False, unique=True),
            sa.Column("archivo_id", sa.String(36), sa.ForeignKey("archivos.id"), nullable=False, index=True),
            sa.Column("numero", sa.String(30), nullable=True),
            sa.Column("valor_cop", sa.BigInteger(), nullable=True),
            sa.Column("fecha_emision", sa.Date(), nullable=True),
            sa.Column("subida_por", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=False),
            sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
        )
    columnas = {c["name"] for c in inspector.get_columns("ordenes")}
    if "cerrada_en" not in columnas:
        op.add_column("ordenes", sa.Column("cerrada_en", sa.DateTime(), nullable=True))
    if "cerrada_por" not in columnas:
        op.add_column("ordenes", sa.Column("cerrada_por", sa.String(36), nullable=True))

    con_factura = {f[0] for f in bind.execute(sa.text("SELECT orden_id FROM facturas_orden")).fetchall()}
    soportes = bind.execute(sa.text(
        "SELECT orden_id, archivo_id, subido_por, fecha_creacion FROM soportes_etapa_orden "
        "WHERE estado = 'cerrada' ORDER BY fecha_creacion DESC"
    )).fetchall()
    for orden_id, archivo_id, subido_por, fecha in soportes:
        if orden_id in con_factura:
            continue
        con_factura.add(orden_id)
        bind.execute(sa.text(
            "INSERT INTO facturas_orden (id, orden_id, archivo_id, subida_por, fecha_creacion) "
            "VALUES (:id, :orden, :archivo, :quien, :fecha)"
        ), {"id": str(uuid4()), "orden": orden_id, "archivo": archivo_id, "quien": subido_por, "fecha": fecha})

    cierres = bind.execute(sa.text(
        "SELECT orden_id, fecha_cambio, usuario_id FROM historial_estados_orden WHERE estado_nuevo = 'cerrada'"
    )).fetchall()
    for orden_id, fecha, usuario_id in cierres:
        bind.execute(sa.text(
            "UPDATE ordenes SET cerrada_en = :fecha, cerrada_por = :quien WHERE id = :orden AND cerrada_en IS NULL"
        ), {"fecha": fecha, "quien": usuario_id, "orden": orden_id})


def downgrade() -> None:
    op.drop_column("ordenes", "cerrada_por")
    op.drop_column("ordenes", "cerrada_en")
    op.drop_table("facturas_orden")
