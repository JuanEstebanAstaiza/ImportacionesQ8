"""Planes de acceso con pago manual (ver services/planes.py).

Público: la sección «Planes» del home y la inscripción (`/planes/inscripcion`),
que funciona sin sesión. Admin: editar los planes y revisar las inscripciones.
"""
import json
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field, ValidationError, model_validator
from sqlalchemy.orm import Session

from models.usuario import Usuario
from schemas.landing import VideoRotativo
from services import planes as svc
from services import videos_planes
from utils.dependencies import get_db, get_optional_current_user, require_rol
from utils.limiter import RATE_LIMIT_PLANES, limiter

router = APIRouter(prefix="/planes", tags=["Planes"])


# ── Esquemas ─────────────────────────────────────────────────────────────────

class DatosInscripcion(BaseModel):
    """Lo que se pide para crear la cuenta y facturar (los mismos datos del registro)."""
    email: EmailStr
    tipo_persona: Literal["natural", "juridica"] = "natural"
    nombre: Optional[str] = Field(None, max_length=120)
    apellido: Optional[str] = Field(None, max_length=120)
    tipo_documento: Optional[str] = Field(None, max_length=30)
    numero_documento: Optional[str] = Field(None, max_length=50)
    razon_social: Optional[str] = Field(None, max_length=255)
    nit: Optional[str] = Field(None, max_length=50)
    indicativo_pais_telefono: str = Field("+57", pattern=r"^\+\d{1,4}$")
    telefono: str = Field(..., min_length=7, max_length=30)
    ciudad: Optional[str] = Field(None, max_length=100)
    sector: str = Field(..., max_length=80)  # qué le interesa traer: Textil, Tecnología, Televenta…
    acepto_condiciones: bool
    acepto_datos: bool

    @model_validator(mode="after")
    def validar(self):
        for campo in ("nombre", "apellido", "tipo_documento", "numero_documento", "razon_social", "nit",
                      "telefono", "ciudad"):
            valor = getattr(self, campo)
            if isinstance(valor, str):
                setattr(self, campo, valor.strip() or None)
        self.email = self.email.lower()
        self.sector = _sector(self.sector)
        requeridos = ("razon_social", "nit") if self.tipo_persona == "juridica" else (
            "nombre", "apellido", "tipo_documento", "numero_documento")
        faltan = [c for c in requeridos if not getattr(self, c)]
        if faltan:
            raise ValueError(f"Faltan: {', '.join(faltan)}")
        if not self.acepto_condiciones:
            raise ValueError("Debes aceptar las condiciones de los planes")
        if not self.acepto_datos:
            raise ValueError("Debes autorizar el tratamiento de tus datos")
        return self


def _sector(valor: str) -> str:
    sector = " ".join(valor.split())
    if len(sector) < 2:
        raise ValueError("Elige tu sector")
    return sector


class DatosListaEspera(BaseModel):
    """Lista de espera: lo justo para escribirle y saber qué quiere traer."""
    email: EmailStr
    nombre: str = Field(..., min_length=2, max_length=120)
    indicativo_pais_telefono: str = Field("+57", pattern=r"^\+\d{1,4}$")
    telefono: str = Field(..., min_length=7, max_length=30)  # WhatsApp
    sector: str = Field(..., max_length=80)
    interes: str = Field(..., min_length=3, max_length=500)  # «¿Qué te gustaría importar?»
    acepto_datos: bool
    # De qué página llega: sin valor, la apertura de Zarpi; «marketplace», Zarpi Marketplace.
    producto: Optional[Literal["marketplace"]] = None

    @model_validator(mode="after")
    def validar(self):
        self.email = self.email.lower()
        self.nombre = self.nombre.strip()
        self.telefono = self.telefono.strip()
        self.interes = " ".join(self.interes.split())
        self.sector = _sector(self.sector)
        if len(self.nombre) < 2:
            raise ValueError("Escribe tu nombre")
        if len(self.interes) < 3:
            raise ValueError("Cuéntanos qué te gustaría importar")
        if not self.acepto_datos:
            raise ValueError("Debes autorizar el tratamiento de tus datos")
        return self


class PlanCampos(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=80)
    para_quien: Optional[str] = Field(None, max_length=200)
    precio_cop: int = Field(..., ge=0, le=1_000_000_000)
    iva_pct: int = Field(19, ge=0, le=100)
    solicitudes_incluidas: int = Field(0, ge=0, le=10000)
    vigencia_meses: int = Field(12, ge=1, le=120)
    dias_tendencias: Optional[int] = Field(None, ge=1, le=3650)
    precio_solicitud_adicional_cop: Optional[int] = Field(None, ge=0, le=100_000_000)
    incluye: List[str] = Field(default_factory=list, max_length=12)
    cupos_totales: Optional[int] = Field(None, ge=0, le=100000)
    destacado: bool = False
    orden: int = Field(0, ge=0, le=1000)
    activo: bool = True


class PlanCrear(PlanCampos):
    clave: str = Field(..., min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")


class PlanActualizar(BaseModel):
    clave: Optional[str] = Field(None, min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")
    nombre: Optional[str] = Field(None, min_length=2, max_length=80)
    para_quien: Optional[str] = Field(None, max_length=200)
    precio_cop: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    iva_pct: Optional[int] = Field(None, ge=0, le=100)
    solicitudes_incluidas: Optional[int] = Field(None, ge=0, le=10000)
    vigencia_meses: Optional[int] = Field(None, ge=1, le=120)
    dias_tendencias: Optional[int] = Field(None, ge=1, le=3650)
    precio_solicitud_adicional_cop: Optional[int] = Field(None, ge=0, le=100_000_000)
    incluye: Optional[List[str]] = Field(None, max_length=12)
    cupos_totales: Optional[int] = Field(None, ge=0, le=100000)
    destacado: Optional[bool] = None
    orden: Optional[int] = Field(None, ge=0, le=1000)
    activo: Optional[bool] = None


class Rechazo(BaseModel):
    motivo: str = Field(..., min_length=3, max_length=500)


class OtorgarPlan(BaseModel):
    """Plan para un comprador que ya tiene cuenta: no pasa por el comprobante."""
    usuario_id: str
    plan_id: str


def _usuario_opcional(db: Session, current_user: Optional[dict]) -> Optional[Usuario]:
    if not current_user:
        return None
    return db.query(Usuario).filter(Usuario.id == current_user["user_id"], Usuario.activo.is_(True)).first()


def _admin(db: Session, current_user: dict) -> Usuario:
    return db.query(Usuario).filter(Usuario.id == current_user["user_id"]).first()


def _datos(crudo: str) -> dict:
    """Los datos llegan como JSON en un campo del formulario (junto al archivo)."""
    try:
        return DatosInscripcion.model_validate(json.loads(crudo)).model_dump()
    except (json.JSONDecodeError, TypeError):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Datos inválidos")
    except ValidationError as exc:
        primero = exc.errors()[0]
        mensaje = str(primero.get("msg", "Datos inválidos")).removeprefix("Value error, ")
        campo = ".".join(str(x) for x in primero.get("loc", ()) if x != "__root__")
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"{campo}: {mensaje}" if campo else mensaje)


# ── Público ──────────────────────────────────────────────────────────────────

@router.get("")
def listar_planes(db: Session = Depends(get_db)):
    """Planes activos con precio, IVA, lo que incluyen y cupos restantes."""
    from services import comprobantes
    from services import modulos

    return {
        "planes": svc.listar(db),
        "datos_pago": comprobantes.datos_pago(db),
        "gratuidad_activa": modulos.activo(db, "gratuidad_planes"),
        "venta_activa": modulos.activo(db, "venta_planes"),
    }


@router.post("/{clave}/inscripcion", status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_PLANES)
async def inscribirse(
    request: Request,
    clave: str,
    datos: str = Form(...),
    comprobante: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """Inscripción pública; el comprobante se exige solo cuando el plan es pago."""
    from services import modulos

    if not modulos.activo(db, "venta_planes"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="La venta de planes está en pausa. Déjanos tus datos en la lista de espera.")
    limpios = _datos(datos)
    plan = svc.por_clave(db, clave)
    contenido = await comprobante.read(svc.MAX_COMPROBANTE_BYTES + 1) if comprobante else None
    ins = svc.inscribir(
        db, plan, limpios,
        archivo_nombre=(comprobante.filename or "comprobante") if comprobante else None,
        archivo=contenido,
        usuario=_usuario_opcional(db, current_user),
    )
    db.commit()
    return {"id": ins.id, "estado": ins.estado, "total_cop": ins.total_cop}


@router.post("/lista-espera", status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_PLANES)
async def entrar_lista_espera_apertura(
    request: Request,
    datos: DatosListaEspera,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """«Avísame cuando abra»: lista de espera de la apertura al público."""
    plan = svc.plan_de_la_apertura(db)
    limpios = datos.model_dump()
    producto = limpios.pop("producto", None)
    ins = svc.lista_espera(db, plan, limpios, _usuario_opcional(db, current_user),
                           origen=svc.ORIGEN_MARKETPLACE if producto == "marketplace" else svc.ORIGEN_APERTURA)
    db.commit()
    return {"id": ins.id, "estado": ins.estado}


@router.post("/{clave}/lista-espera", status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_PLANES)
async def entrar_lista_espera(
    request: Request,
    clave: str,
    datos: DatosListaEspera,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(get_optional_current_user),
):
    """Lista de espera de un plan sin cupos."""
    plan = svc.por_clave(db, clave)
    limpios = datos.model_dump()
    limpios.pop("producto", None)
    ins = svc.lista_espera(db, plan, limpios, _usuario_opcional(db, current_user))
    db.commit()
    return {"id": ins.id, "estado": ins.estado}


# ── Admin ────────────────────────────────────────────────────────────────────

@router.get("/admin/planes")
def admin_planes(db: Session = Depends(get_db), current_user: dict = Depends(require_rol("admin"))):
    return svc.listar(db, admin=True)


@router.post("/admin/planes", status_code=status.HTTP_201_CREATED)
def admin_crear_plan(datos: PlanCrear, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_rol("admin"))):
    plan = svc.crear(db, datos.model_dump())
    db.commit()
    return svc.a_dict(db, plan, admin=True)


@router.put("/admin/planes/{plan_id}")
def admin_actualizar_plan(plan_id: str, datos: PlanActualizar, db: Session = Depends(get_db),
                          current_user: dict = Depends(require_rol("admin"))):
    """Cambiar el precio no toca las inscripciones ya hechas: guardan lo que costaba."""
    plan = svc.actualizar(db, plan_id, datos.model_dump(exclude_unset=True))
    db.commit()
    return svc.a_dict(db, plan, admin=True)


@router.put("/admin/planes/{plan_id}/video")
def admin_guardar_video_plan(plan_id: str, datos: VideoRotativo, db: Session = Depends(get_db),
                             current_user: dict = Depends(require_rol("admin"))):
    """Video de la tarjeta del plan, en horizontal, vertical o los dos (como los
    de «Quiénes somos»). Solo archivos subidos a Documentos."""
    video = videos_planes.guardar(db, plan_id, datos.model_dump(exclude={"id"}))
    db.commit()
    return {"video": video}


@router.delete("/admin/planes/{plan_id}/video")
def admin_quitar_video_plan(plan_id: str, db: Session = Depends(get_db),
                            current_user: dict = Depends(require_rol("admin"))):
    videos_planes.guardar(db, plan_id, None)
    db.commit()
    return {"video": None}


@router.get("/admin/inscripciones")
def admin_inscripciones(
    estado: Optional[str] = Query(None, pattern="^(pendiente|activa|rechazada|lista_espera)$"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_rol("admin")),
):
    inscripciones = svc.listar_inscripciones(db, estado)
    extras = svc.extras_inscripciones(db, [i.id for i in inscripciones])
    return [svc.ins_a_dict(db, i, extras) for i in inscripciones]


@router.get("/admin/inscripciones/{inscripcion_id}/comprobante")
def admin_comprobante(inscripcion_id: str, db: Session = Depends(get_db),
                      current_user: dict = Depends(require_rol("admin"))):
    ins = svc.obtener_inscripcion(db, inscripcion_id)
    ruta = svc.ruta_comprobante(ins)
    if ruta is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Esta inscripción no tiene comprobante")
    return FileResponse(ruta, media_type=ins.comprobante_mime or "application/octet-stream",
                        filename=ins.comprobante_nombre or ruta.name)


@router.post("/admin/inscripciones/{inscripcion_id}/activar")
def admin_activar(inscripcion_id: str, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_rol("admin"))):
    ins = svc.activar(db, inscripcion_id, _admin(db, current_user))
    db.commit()
    return svc.ins_a_dict(db, ins)


@router.post("/admin/otorgar", status_code=status.HTTP_201_CREATED)
def admin_otorgar(datos: OtorgarPlan, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_rol("admin"))):
    """Acredita un plan a un comprador que ya existe, sin crear otra cuenta."""
    ins = svc.otorgar_a_cuenta(db, datos.usuario_id, datos.plan_id, _admin(db, current_user))
    db.commit()
    return svc.ins_a_dict(db, ins)


@router.post("/admin/inscripciones/{inscripcion_id}/rechazar")
def admin_rechazar(inscripcion_id: str, datos: Rechazo, db: Session = Depends(get_db),
                   current_user: dict = Depends(require_rol("admin"))):
    ins = svc.rechazar(db, inscripcion_id, _admin(db, current_user), datos.motivo)
    db.commit()
    return svc.ins_a_dict(db, ins)
