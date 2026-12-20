"""Juntar operaciones (bloque 1, punto 7). La lógica está en services/juntar_operaciones.py.

Va antes del router de órdenes en main.py: si no, «/ordenes/juntar» caería en «/ordenes/{orden_id}».
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from services import juntar_operaciones as juntar
from utils.dependencies import get_current_user, get_db, require_rol, requiere

router = APIRouter(prefix="/ordenes/juntar", tags=["Juntar operaciones"])

# Juntar cambia el precio y el alcance de las operaciones: lo propone quien puede aceptar esos cambios.
PERMISO = "aceptar_cambios"


class ProponerUnion(BaseModel):
    orden_ids: List[str] = Field(..., min_length=2, max_length=juntar.MAXIMO_LINEAS)


class RechazarUnion(BaseModel):
    motivo: Optional[str] = Field(None, max_length=300)


@router.get("/candidatas")
async def candidatas(current_user: dict = Depends(requiere(PERMISO)), db: Session = Depends(get_db)):
    importador_id = str(current_user["importador_id"])
    return {
        "grupos": juntar.candidatas(db, importador_id),
        "uniones": [juntar.a_dict(db, u) for u in juntar.de_la_empresa_todas(db, importador_id)],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def proponer(datos: ProponerUnion, current_user: dict = Depends(requiere(PERMISO)),
                   db: Session = Depends(get_db)):
    union = juntar.proponer(db, str(current_user["importador_id"]), datos.orden_ids, current_user)
    db.commit()
    return juntar.a_dict(db, union)


@router.post("/{union_id}/retirar")
async def retirar(union_id: str, current_user: dict = Depends(requiere(PERMISO)), db: Session = Depends(get_db)):
    union = juntar.de_la_empresa(db, union_id, str(current_user["importador_id"]))
    juntar.retirar(db, union, current_user)
    db.commit()
    return juntar.a_dict(db, union)


@router.get("/pendientes")
async def pendientes(current_user: dict = Depends(require_rol("solicitante")), db: Session = Depends(get_db)):
    return [juntar.a_dict(db, u) for u in juntar.pendientes_del_comprador(db, str(current_user["user_id"]))]


@router.post("/{union_id}/confirmar")
async def confirmar(union_id: str, current_user: dict = Depends(require_rol("solicitante")),
                    db: Session = Depends(get_db)):
    union = juntar.del_comprador(db, union_id, str(current_user["user_id"]))
    base = juntar.confirmar(db, union, current_user)
    db.commit()
    return {**juntar.a_dict(db, union), "orden_id": str(base.id)}


@router.post("/{union_id}/rechazar")
async def rechazar(union_id: str, datos: RechazarUnion, current_user: dict = Depends(require_rol("solicitante")),
                   db: Session = Depends(get_db)):
    union = juntar.del_comprador(db, union_id, str(current_user["user_id"]))
    juntar.rechazar(db, union, current_user, datos.motivo)
    db.commit()
    return juntar.a_dict(db, union)


@router.get("/de/{orden_id}")
async def unidas_a(orden_id: str, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """Las operaciones que se juntaron en esta (para mostrar sus solicitudes)."""
    from services.pagos_orden import orden_visible

    orden_visible(db, orden_id, current_user)
    return juntar.unidas_a(db, orden_id)
