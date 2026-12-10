"""Pone plazo a las solicitudes publicadas que nacieron sin fecha límite.

Revisión del 9 dic (punto 7): había solicitudes abiertas desde hace semanas que no
vencían porque no tenían `fecha_limite_propuestas`. Se les asigna el plazo normal
(`dias_propuestas` días hábiles desde la publicación o la creación); la pasada
periódica las vence o las cierra sin elección. No tiene vuelta atrás útil: el
downgrade no borra los plazos.

Revision ID: 20261210_0067
Revises: 20261210_0066
"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy.orm import Session

revision: str = "20261210_0067"
down_revision: Union[str, None] = "20261210_0066"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from services.plazo_solicitud import rellenar_plazos

    db = Session(bind=op.get_bind())
    rellenar_plazos(db)
    db.flush()


def downgrade() -> None:
    pass
