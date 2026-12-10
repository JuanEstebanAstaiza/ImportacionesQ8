"""Recepción de la operación: el comprador confirma que recibió o reporta una novedad.

Punto 51 de la revisión del 9 dic. Al marcar «Entregado» queda `entregado_en`;
el comprador confirma (`recibido_confirmado_en`) o reporta una novedad
(`novedad_recepcion`, `novedad_reportada_en`). Si no responde en
`importacion.dias_confirmar_recibido` días hábiles se confirma solo
(`recibido_automatico`). La operación se cierra con el recibido y la factura.

Las operaciones ya cerradas quedan con el recibido confirmado en su fecha de
cierre; las que están en «Entregado» toman como entrega la fecha del historial.

Revision ID: 20261210_0065
Revises: 20261208_0064
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261210_0065"
down_revision: Union[str, None] = "20261208_0064"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("ordenes", sa.Column("entregado_en", sa.DateTime(), nullable=True))
    op.add_column("ordenes", sa.Column("recibido_confirmado_en", sa.DateTime(), nullable=True))
    op.add_column("ordenes", sa.Column("recibido_automatico", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("ordenes", sa.Column("novedad_recepcion", sa.Text(), nullable=True))
    op.add_column("ordenes", sa.Column("novedad_reportada_en", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE ordenes SET entregado_en = (SELECT MAX(h.fecha_cambio) FROM historial_estados_orden h "
        "WHERE h.orden_id = ordenes.id AND h.estado_nuevo = 'entregado') "
        "WHERE estado IN ('entregado', 'cerrada')"
    )
    op.execute(
        "UPDATE ordenes SET entregado_en = COALESCE(entregado_en, fecha_actualizacion, fecha_creacion) "
        "WHERE estado IN ('entregado', 'cerrada')"
    )
    op.execute(
        "UPDATE ordenes SET recibido_confirmado_en = COALESCE((SELECT MAX(h.fecha_cambio) FROM historial_estados_orden h "
        "WHERE h.orden_id = ordenes.id AND h.estado_nuevo = 'cerrada'), fecha_actualizacion, fecha_creacion) "
        "WHERE estado = 'cerrada'"
    )


def downgrade() -> None:
    for columna in ("novedad_reportada_en", "novedad_recepcion", "recibido_automatico",
                    "recibido_confirmado_en", "entregado_en"):
        op.drop_column("ordenes", columna)
