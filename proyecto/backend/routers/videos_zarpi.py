"""Videos de Zarpi: lectura pública y edición del admin."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from schemas.video_zarpi import VideoAdmin, VideoGuardar, VideoPublico
from services import videos_zarpi
from utils.dependencies import get_db, require_rol_in

router = APIRouter(prefix="/videos", tags=["Videos de Zarpi"])
require_admin = require_rol_in("admin")


@router.get("", response_model=dict[str, VideoPublico])
def ver(db: Session = Depends(get_db)):
    return videos_zarpi.publicos(db)


@router.get("/admin", response_model=list[VideoAdmin])
def panel(db: Session = Depends(get_db), current_user: dict = Depends(require_admin)):
    return videos_zarpi.panel(db)


@router.put("/admin/{lugar}", response_model=list[VideoAdmin])
def guardar(lugar: str, datos: VideoGuardar, db: Session = Depends(get_db),
            current_user: dict = Depends(require_admin)):
    return videos_zarpi.guardar(db, lugar, datos.model_dump(), current_user["user_id"])
