"""Formato único de propuesta: «Lo que no puede cambiar», pedir que se actualice una
propuesta vencida y las fotos de la operación. Suma la guía «Cómo hacer una propuesta
que gana» a la ayuda de las importadoras.

Las propuestas no necesitan columnas: sus líneas y fotos van en el JSON que ya se
versiona y se copia a la operación.

Revision ID: 20261220_0079
Revises: 20261220_0078
"""
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "20261220_0079"
down_revision = "20261220_0078"
branch_labels = None
depends_on = None

COLUMNAS = {
    "cotizaciones": [sa.Column("no_puede_cambiar", sa.String(300), nullable=True)],
    "propuestas": [sa.Column("actualizacion_pedida_en", sa.DateTime(), nullable=True)],
    "ordenes": [
        sa.Column("fotos_enviadas_en", sa.DateTime(), nullable=True),
        sa.Column("objetar_hasta", sa.DateTime(), nullable=True),
        sa.Column("fotos_aceptadas_en", sa.DateTime(), nullable=True),
        sa.Column("objecion_texto", sa.Text(), nullable=True),
        sa.Column("objecion_en", sa.DateTime(), nullable=True),
        sa.Column("objecion_respuesta", sa.Text(), nullable=True),
        sa.Column("objecion_respondida_en", sa.DateTime(), nullable=True),
        sa.Column("producto_no_coincide", sa.Boolean(), nullable=False, server_default="0"),
    ],
}
FOTOS = "fotos_orden"
AYUDA = "articulos_ayuda"
TITULO = "Cómo hacer una propuesta que gana"
RESUMEN = "Las cinco líneas del precio, fotos reales y decir la verdad si el producto no es idéntico."
CONTENIDO = (
    "El comprador compara las propuestas lado a lado por el **precio puesto en su bodega**, los días y las fotos. Todas las importadoras llenan lo mismo.\n\n"
    "**El precio, en cinco líneas por unidad y en pesos**\n\n"
    "1. Producto en China.\n2. Flete internacional.\n3. Aranceles y nacionalización.\n4. Transporte a la bodega del comprador.\n5. Servicio de la importadora.\n\n"
    "El IVA y el total se calculan solos, y el comprador ve cómo se arma el precio. Si no entregas en su bodega, desmarca esa casilla: el precio sale como «puesto en» tu ciudad.\n\n"
    "**Las fotos**\n\n"
    "• Mínimo 3, del proveedor o de una muestra. No uses imágenes de internet.\n• Buena luz y fondo limpio.\n• Una foto que muestre el tamaño.\n• El video es opcional, pero ayuda.\n\n"
    "**Si no es idéntico, dilo**\n\n"
    "Mira la referencia del comprador y lo que no puede cambiar. Si lo tuyo es parecido, elige «Alternativa similar» y explica qué cambia y por qué.\n\n"
    "**Después de que te elijan**\n\n"
    "Antes del despacho subes fotos del lote. El comprador tiene unos días para decir si algo no se ve igual. Al recibir, compara el producto con las fotos de tu propuesta: si no coincide, cuenta en la valoración de tu empresa."
)


def _tablas() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for tabla, columnas in COLUMNAS.items():
        ya = {c["name"] for c in inspector.get_columns(tabla)}
        for columna in columnas:
            if columna.name not in ya:
                op.add_column(tabla, columna)
    tablas = _tablas()
    if FOTOS not in tablas:
        op.create_table(
            FOTOS,
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("orden_id", sa.String(36), sa.ForeignKey("ordenes.id"), nullable=False, index=True),
            sa.Column("momento", sa.String(20), nullable=False),
            sa.Column("ronda", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("archivo_id", sa.String(36), sa.ForeignKey("archivos.id"), nullable=False, index=True),
            sa.Column("tomada_el", sa.Date(), nullable=True),
            sa.Column("subida_por", sa.String(36), sa.ForeignKey("usuarios.id"), nullable=False),
            sa.Column("fecha_creacion", sa.DateTime(), nullable=False),
        )
    if AYUDA in tablas:
        t = sa.table(AYUDA, *(sa.column(c) for c in ("id", "titulo", "resumen", "contenido", "categoria")),
                     sa.column("roles", sa.JSON), sa.column("orden", sa.Integer), sa.column("publicado", sa.Boolean),
                     *(sa.column(c, sa.Integer) for c in ("vistas", "votos_util", "votos_inutil")),
                     sa.column("fecha_creacion", sa.DateTime), sa.column("fecha_actualizacion", sa.DateTime))
        bind = op.get_bind()
        if not bind.execute(sa.select(t.c.id).where(t.c.titulo == TITULO)).first():
            bind.execute(t.insert().values(
                id=str(uuid4()), titulo=TITULO, resumen=RESUMEN, contenido=CONTENIDO,
                categoria="Propuestas y negociación", roles=["importadora", "asesor"], orden=0, publicado=True,
                vistas=0, votos_util=0, votos_inutil=0,
                fecha_creacion=sa.func.now(), fecha_actualizacion=sa.func.now(),
            ))
        _ayuda_del_despacho(bind)


def _ayuda_del_despacho(bind) -> None:
    """Suma las fotos del lote al artículo de los estados, si sigue como lo dejó Zarpi."""
    t = sa.table(AYUDA, sa.column("titulo"), sa.column("contenido"))
    antes = "2. **En producción**: el proveedor está fabricando.\n"
    ahora = antes[:-1] + (" Antes del despacho, la importadora sube fotos del lote y el comprador tiene unos días para decir "
                          "si algo no se ve como la propuesta.\n")
    bind.execute(t.update().where(t.c.titulo == "Los estados de una orden y en qué orden van")
                 .values(contenido=sa.func.replace(t.c.contenido, antes, ahora)))


def downgrade() -> None:
    op.drop_table(FOTOS)
    for tabla, columnas in COLUMNAS.items():
        for columna in columnas:
            op.drop_column(tabla, columna.name)
