"""La ayuda de verificación pide también el NIT y la Cuenta Registrada.

Solo cambia el artículo si sigue como lo dejó la 0072: el que el equipo editó desde
el panel no se toca.

Revision ID: 20261216_0074
Revises: 20261216_0073
"""
import hashlib

import sqlalchemy as sa
from alembic import op

revision = "20261216_0074"
down_revision = "20261216_0073"
branch_labels = None
depends_on = None

TABLA = "articulos_ayuda"
TITULO = "Qué necesita mi empresa para estar verificada"
HUELLA_ANTERIOR = "3ca014a1389304c166f36442e8acb4034985387e98af79582130b4e9ce805ce9"
RESUMEN = "El NIT, los documentos y la Cuenta Registrada en el Expediente, y el perfil de la empresa completo."
CONTENIDO = (
    "El sello de verificación lo otorga el equipo de Zarpi y lo ve el comprador al elegir con quién contratar.\n\n"
    "**Cómo se pide:** en **Expediente** escribes el NIT, el teléfono y la dirección de la empresa, subes los documentos que aparecen en la lista, guardas la **Cuenta Registrada** (la cuenta donde te pagan los compradores) y pulsas **Enviar expediente a revisión**. Sin NIT o sin Cuenta Registrada no se aprueba. Si hay algo por corregir, te lo devolvemos con el motivo.\n\n"
    "**Además, completa en Mi empresa:**\n\n"
    "• Especialidad de producto (sin ella no entras en el reparto de solicitudes abiertas).\n• Países de origen.\n• Prefijo de marca de embarque.\n\n"
    "También revisamos que haya un administrador activo con su correo verificado y que no tengas operaciones en disputa.\n\n"
    "**Suman, pero no bloquean:** logo, descripción pública, material de presentación aprobado, personas activas en tu equipo, actividad real y reseñas de clientes."
)


def upgrade() -> None:
    bind = op.get_bind()
    if TABLA not in sa.inspect(bind).get_table_names():
        return
    t = sa.table(TABLA, sa.column("id", sa.String), sa.column("titulo", sa.String),
                 sa.column("resumen", sa.String), sa.column("contenido", sa.Text))
    for fila in bind.execute(sa.select(t.c.id, t.c.resumen, t.c.contenido).where(t.c.titulo == TITULO)).fetchall():
        texto = f"{fila.resumen}\n{fila.contenido}".replace("\r\n", "\n")
        if hashlib.sha256(texto.encode()).hexdigest() == HUELLA_ANTERIOR:
            bind.execute(t.update().where(t.c.id == fila.id).values(resumen=RESUMEN, contenido=CONTENIDO))
        elif (fila.resumen, fila.contenido) != (RESUMEN, CONTENIDO):
            print(f"Ayuda: «{TITULO}» fue editado desde el panel y se deja como está.")


def downgrade() -> None:
    # El texto anterior no mencionaba requisitos que la aplicación ya exige: no se repone.
    pass
