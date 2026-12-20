from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from schemas.comision import (
    ComprobanteComisionCreate,
    ConfiguracionComisionUpdate,
    CuentaPagoComision,
    CuentaPagoConfirmar,
    ObjecionComisionCreate,
    PagoComisionRegistro,
    ResolucionObjecionComision,
    SimulacionComision,
)
from config import RATE_LIMIT_OTP
from models.usuario import Usuario
from services import comisiones, cuenta_zarpi, historial_cuentas
from utils.dependencies import get_current_user, get_db, require_rol
from utils.limiter import limiter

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


@router.get("/aviso")
def aviso_de_vencimientos(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """Lo vencido o por vencer, para el panel de la importadora (null si está al día)."""
    return {"aviso": comisiones.aviso_vencimientos(db, str(current_user.get("importador_id")))}


@router.get("/cuenta-pago")
def cuenta_pago_comisiones(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Cuenta de Zarpi a la que la importadora paga la comisión (null si falta configurarla)."""
    if current_user.get("rol") != "admin" and not current_user.get("importador_id"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo las importadoras ven la cuenta de pago de Zarpi.")
    return {"cuenta": cuenta_zarpi.vigente(db)}


def _admin(db: Session, current_user: dict) -> Usuario:
    return db.query(Usuario).filter(Usuario.id == str(current_user["user_id"])).first()


@router.get("/admin/cuenta-pago", dependencies=[Depends(require_rol("admin"))])
def panel_cuenta_zarpi(db: Session = Depends(get_db)):
    """La cuenta activa, el cambio que espera sus 24 horas y el historial."""
    return cuenta_zarpi.panel(db)


@router.post("/admin/cuenta-pago/codigo")
@limiter.limit(RATE_LIMIT_OTP)
def pedir_codigo_cuenta_zarpi(
    request: Request,
    datos: CuentaPagoComision,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    return cuenta_zarpi.pedir_codigo(
        db, datos.model_dump(exclude={"password"}), datos.password, _admin(db, current_user))


@router.put("/admin/cuenta-pago")
@limiter.limit(RATE_LIMIT_OTP)
def cambiar_cuenta_zarpi(
    request: Request,
    datos: CuentaPagoConfirmar,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Contraseña, código y nota. Rige 24 horas después."""
    cuenta_zarpi.cambiar(
        db, datos.model_dump(exclude={"password", "codigo", "nota"}), datos.password, datos.codigo, datos.nota,
        _admin(db, current_user), historial_cuentas.origen(request))
    db.commit()
    return cuenta_zarpi.panel(db)


@router.delete("/admin/cuenta-pago/pendiente")
def cancelar_cambio_cuenta_zarpi(
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    cuenta_zarpi.cancelar(db, _admin(db, current_user), historial_cuentas.origen(request))
    db.commit()
    return cuenta_zarpi.panel(db)


@router.post("/fracciones/{fraccion_id}/comprobante", status_code=status.HTTP_201_CREATED)
def enviar_comprobante_comision(
    fraccion_id: str,
    datos: ComprobanteComisionCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("importador")),
):
    """La importadora envía el comprobante de la transferencia a Zarpi por una fracción."""
    importador_id = current_user.get("importador_id")
    if not importador_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cuenta no pertenece a una importadora.")
    fraccion = comisiones.fraccion_de_importador(db, fraccion_id, str(importador_id))
    if not fraccion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Fracción no encontrada.")
    soporte = comisiones.archivo_de_usuario(db, datos.archivo_id, str(current_user["user_id"]))
    if not soporte:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El comprobante no existe o no pertenece a esta cuenta.")
    comisiones.registrar_comprobante(db, fraccion, actor_user_id=str(current_user["user_id"]), soporte=soporte)
    db.commit()
    return {"id": fraccion.id, "referencia": comisiones.referencia_fraccion(fraccion)}


@router.get("/admin", dependencies=[Depends(require_rol("admin"))])
def comisiones_para_administracion(
    db: Session = Depends(get_db),
):
    return comisiones.listar_comisiones(db, admin=True)


def _configuracion_completa(db: Session) -> dict:
    from services import modulos

    return {
        **comisiones.configuracion_actual(db),
        "por_defecto": {"tramos": comisiones.TRAMOS_POR_DEFECTO, "iva_pct": float(comisiones.IVA_PORCENTAJE)},
        "accesos_rapidos": comisiones.ACCESOS_RAPIDOS,
        "gratuidad_activa": modulos.activo(db, "gratuidad_comisiones"),
        "historial": comisiones.historial_configuracion(db),
    }


@router.get("/admin/configuracion", dependencies=[Depends(require_rol("admin"))])
def configuracion_comision(db: Session = Depends(get_db)):
    """Tramos e IVA vigentes, accesos rápidos y quién cambió qué."""
    return _configuracion_completa(db)


@router.put("/admin/configuracion")
def guardar_configuracion_comision(
    datos: ConfiguracionComisionUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    """Guarda tramos e IVA. Solo cambia las comisiones que se causen de aquí en adelante."""
    try:
        comisiones.guardar_configuracion(
            db, [tramo.model_dump() for tramo in datos.tramos], datos.iva_pct,
            current_user["user_id"], datos.nota,
        )
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))
    db.commit()
    return _configuracion_completa(db)


@router.post("/admin/simular", dependencies=[Depends(require_rol("admin"))])
def simular_comision(datos: SimulacionComision, db: Session = Depends(get_db)):
    """Calcula una comisión de ejemplo con los tramos dados (o los vigentes), sin guardar nada."""
    vigente = comisiones.configuracion_actual(db)
    tramos = [tramo.model_dump() for tramo in datos.tramos] if datos.tramos else vigente["tramos"]
    iva = datos.iva_pct if datos.iva_pct is not None else vigente["iva_pct"]
    try:
        return comisiones.simular(datos.subtotal_cop, tramos, iva)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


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
