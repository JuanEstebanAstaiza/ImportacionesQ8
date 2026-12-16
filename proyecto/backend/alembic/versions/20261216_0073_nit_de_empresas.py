"""El NIT de las empresas creadas por el admin.

El alta desde el panel guardaba el NIT solo en la cuenta dueña (`usuarios.nit`) y la
empresa quedaba sin él. Se copia a `importadores.nit` cuando no lo tiene otra empresa.

Revision ID: 20261216_0073
Revises: 20261215_0072
"""
import sqlalchemy as sa
from alembic import op

revision = "20261216_0073"
down_revision = "20261215_0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    usados = {f[0] for f in bind.execute(sa.text("SELECT nit FROM importadores WHERE nit IS NOT NULL"))}
    filas = bind.execute(sa.text(
        "SELECT i.id, u.nit FROM importadores i JOIN usuarios u ON u.importador_id = i.id "
        "WHERE (i.nit IS NULL OR i.nit = '') AND u.rol = 'importador' AND u.nit IS NOT NULL AND u.nit <> '' "
        "ORDER BY u.fecha_creacion"
    )).fetchall()
    listas = set()
    for importador_id, nit in filas:
        nit = nit.strip()[:50]
        if importador_id in listas or nit in usados or not nit:
            continue
        listas.add(importador_id)
        usados.add(nit)
        bind.execute(sa.text("UPDATE importadores SET nit = :nit WHERE id = :id"), {"nit": nit, "id": importador_id})


def downgrade() -> None:
    pass
