"""Entrar a Zarpi con el correo, con un código o con Google, y elegir perfil."""
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from config import RATE_LIMIT_LOGIN, RATE_LIMIT_OTP, RATE_LIMIT_REGISTER
from models.usuario import Usuario
from schemas.auth import LoginResponse, RegistroPendienteResponse
from schemas.entrada import (
    AgregarCompradorRequest, CodigoRequest, CodigoResponse, CorreoRequest, CorreoResponse, CrearCuentaRequest,
    ElegirPerfilRequest, GoogleCrearRequest, GoogleRequest,
)
from services import entrada
from utils.dependencies import get_current_user, get_db
from utils.limiter import RATE_LIMIT_ENTRAR, limitar_por_correo, limiter

router = APIRouter(prefix="/auth", tags=["Autenticación"])


def _origen(request: Request) -> dict:
    return {"ip_address": request.client.host if request.client else None, "user_agent": request.headers.get("user-agent")}


def _usuario(db: Session, current_user: dict) -> Usuario:
    return db.query(Usuario).filter(Usuario.id == current_user["user_id"]).first()


@router.post("/entrar", response_model=CorreoResponse)
@limiter.limit(RATE_LIMIT_ENTRAR)
def entrar_con_correo(request: Request, datos: CorreoRequest, db: Session = Depends(get_db)):
    """Si el correo ya tiene cuenta. Limitado por IP y por correo para que no sirva para adivinar."""
    limitar_por_correo("entrar", datos.email, "10/10minute")
    return entrada.consultar(db, datos.email)


@router.post("/entrar/codigo", response_model=CodigoResponse)
@limiter.limit(RATE_LIMIT_OTP)
def pedir_codigo_de_entrada(request: Request, datos: CodigoRequest, db: Session = Depends(get_db)):
    """Código al correo en vez de contraseña. Se confirma en `/auth/login/verificar-otp`."""
    return entrada.pedir_codigo(db, datos.email, datos.device_token)


@router.post("/crear-cuenta", response_model=RegistroPendienteResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_REGISTER)
def crear_cuenta(request: Request, datos: CrearCuentaRequest, db: Session = Depends(get_db)):
    return entrada.crear_cuenta(db, datos, **_origen(request))


@router.post("/google")
@limiter.limit(RATE_LIMIT_LOGIN)
def entrar_con_google(request: Request, datos: GoogleRequest, db: Session = Depends(get_db)):
    """`{nuevo: false, sesion}` si ya tenía cuenta; si no, `{nuevo: true, email, nombre, apellido}`."""
    return entrada.con_google(db, datos.credencial, datos.device_token)


@router.post("/google/crear-cuenta", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(RATE_LIMIT_REGISTER)
def crear_cuenta_con_google(request: Request, datos: GoogleCrearRequest, db: Session = Depends(get_db)):
    return entrada.crear_con_google(db, datos, **_origen(request))


@router.post("/perfil", response_model=LoginResponse)
def elegir_perfil(datos: ElegirPerfilRequest, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    """Pasa al otro perfil del mismo correo, sin volver a pedir la contraseña."""
    return entrada.cambiar_perfil(db, _usuario(db, current_user), datos.perfil, datos.recordar, current_user["auth_time"])


@router.post("/perfil/comprador", status_code=status.HTTP_201_CREATED)
def agregar_perfil_comprador(
    request: Request, datos: AgregarCompradorRequest, db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Quien entra con su empresa también puede comprar, con el mismo correo."""
    return {"perfiles": entrada.agregar_comprador(db, _usuario(db, current_user), **_origen(request))}
