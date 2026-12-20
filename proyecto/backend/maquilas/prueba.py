"""Maquilas de prueba: las que tienen entre sus miembros una cuenta marcada por el admin.

Misma regla que el resto de Zarpi (services/cuentas_prueba.py): una cuenta de prueba solo ve
maquilas de prueba, y al revés. El equipo ve todas.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pymongo.database import Database
from sqlalchemy.orm import Session

from models.usuario import ROLES_EQUIPO
from services import cuentas_prueba


def ids(db: Database, sql: Optional[Session]) -> List[str]:
    if sql is None:
        return []
    usuarios = list(cuentas_prueba.ids_usuarios(sql))
    return db.miembros.distinct("maquiladora_id", {"_id": {"$in": usuarios}}) if usuarios else []


def filtro(db: Database, sql: Optional[Session], usuario: Optional[dict]) -> Dict[str, Any]:
    """Condición sobre `maquiladoras._id` según quién mira."""
    if usuario and usuario.get("rol") in ROLES_EQUIPO:
        return {}
    return {"_id": {"$in" if usuario and usuario.get("es_prueba") else "$nin": ids(db, sql)}}
