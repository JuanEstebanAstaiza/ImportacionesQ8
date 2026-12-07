from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from schemas.comision import ObjecionComisionCreate, PagoComisionRegistro, ResolucionObjecionComision
from services import comisiones
from utils.dependencies import get_db, require_rol

router = APIRouter(prefix="/comisiones", tags=["Comisiones Zarpi"])


@router.get("/mi-cuenta")
def mi_cuenta_comisiones(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cuenta no pertenece a una importadora.")
    return comisiones.listar_comisiones(db, importador_id=str(importador_id))


@router.get("/admin", dependencies=[Depends(require_rol("admin"))])
def comisiones_para_administracion(
    db: Session = Depends(get_db),
):
    return comisiones.listar_comisiones(db, admin=True)


@router.post("/fracciones/{fraccion_id}/objeciones", status_code=status.HTTP_201_CREATED)
def crear_objecion_comision(
    fraccion_id: str,
    datos: ObjecionComisionCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cuenta no pertenece a una importadora.")
    fraccion = comisiones.fraccion_de_importador(db, fraccion_id, str(importador_id))
    if not fraccion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fracción no encontrada.")
    if fraccion.estado == comisiones.ESTADO_FRACCION_PAGADA:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No se puede objetar una fracción registrada como pagada.")
    soporte = comisiones.archivo_de_usuario(db, datos.archivo_id, str(current_user["user_id"]))
    if not soporte:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El soporte no existe o no pertenece a esta cuenta.")
    motivo = datos.motivo.strip()
    if len(motivo) < 5:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Explica el motivo de la objeción.")

    objecion = comisiones.registrar_objecion(
        db,
        fraccion,
        actor_user_id=str(current_user["user_id"]),
        motivo=motivo,
        soporte=soporte,
    )
    db.commit()
    return {"id": objecion.id, "estado": objecion.estado}


@router.post("/admin/fracciones/{fraccion_id}/pago")
def registrar_pago_comision(
    fraccion_id: str,
    datos: PagoComisionRegistro,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    fraccion = comisiones.fraccion_por_id(db, fraccion_id, bloquear=True)
    if not fraccion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fracción no encontrada.")
    comisiones.registrar_pago(
        db,
        fraccion,
        actor_user_id=str(current_user["user_id"]),
        referencia=datos.referencia,
    )
    db.commit()
    return {"id": fraccion.id, "estado": fraccion.estado, "pagada_en": fraccion.pagada_en.isoformat()}


@router.post("/admin/objeciones/{objecion_id}/resolver")
def resolver_objecion_comision(
    objecion_id: str,
    datos: ResolucionObjecionComision,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    objecion = comisiones.objecion_por_id(db, objecion_id, bloquear=True)
    if not objecion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Objeción no encontrada.")
    comisiones.resolver_objecion(
        db,
        objecion,
        actor_user_id=str(current_user["user_id"]),
        resolucion=datos.resolucion,
    )
    db.commit()
    return {"id": objecion.id, "estado": objecion.estado, "resuelta_en": objecion.resuelta_en.isoformat()}
