"""«Mi empresa › Condiciones de tus propuestas» (ver services/formulario_propuesta.py).

Las llena la cuenta dueña una vez; cada propuesta nueva las trae listas. Los
asesores las leen para redactar borradores.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from services import formulario_propuesta as fp
from utils.dependencies import get_db, require_rol, require_rol_in

router = APIRouter(prefix="/condiciones-propuesta", tags=["Propuestas"])


def _empresa(current_user: dict) -> str:
    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="La cuenta no está asociada a ninguna empresa importadora")
    return importador_id


def _respuesta(db: Session, importador_id: str, usuario_id: str = "") -> dict:
    datos = fp.condiciones_de(db, importador_id).model_dump()
    if not datos.get("bodega_ciudad"):
        # Sin bodega en las condiciones, la ciudad de la cuenta (revisión 9 dic, 39).
        from models.usuario import Usuario

        usuario = db.query(Usuario).filter(Usuario.id == str(usuario_id)).first() if usuario_id else None
        if usuario is not None and (usuario.ciudad or "").strip():
            datos["bodega_ciudad"] = usuario.ciudad.strip()
    return {
        **datos,
        # Para avisar en el formulario que conviene llenarlas antes de proponer.
        "configuradas": fp.tiene_condiciones(db, importador_id),
    }


@router.get("")
def ver_condiciones(db: Session = Depends(get_db),
                    current_user: dict = Depends(require_rol_in("importador", "asesor"))):
    return _respuesta(db, _empresa(current_user), str(current_user.get("user_id") or ""))


@router.put("")
def guardar_condiciones(datos: fp.CondicionesPropuesta, db: Session = Depends(get_db),
                        current_user: dict = Depends(require_rol("importador"))):
    importador_id = _empresa(current_user)
    if not datos.forma_pago:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Indica las condiciones de pago de tu empresa.",
        )
    fp.guardar_condiciones(db, importador_id, datos, current_user.get("user_id"))
    db.commit()
    return _respuesta(db, importador_id)
