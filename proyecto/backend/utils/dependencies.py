from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

try:
    from database import get_db as _get_db
except Exception:
    def _get_db():
        return None

from utils.security import decode_access_token, JWTError
from services.token_revocation import jti_revocado
from models.usuario import ROLES_EQUIPO
from services import permisos_empresa
import config

security = HTTPBearer(auto_error=False)


def get_db():
    gen = _get_db()
    if gen is None:
        yield None
        return
    yield from gen


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> dict:
    """
    Valida JWT, comprueba blacklist (logout), y revalida en DB que el usuario
    siga activo. Los claims rol/importador_id se toman de la BD (fuente de verdad).
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No se proporcionaron credenciales",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials

    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        jti = payload.get("jti")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not jti:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if db is not None and jti_revocado(db, jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión revocada",
            headers={"WWW-Authenticate": "Bearer"},
        )

    from models.usuario import Usuario

    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Base de datos no disponible",
        )

    usuario = db.query(Usuario).filter(Usuario.id == str(user_id)).first()
    if not usuario or not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta desactivada o no encontrada",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        token_session_version = int(payload.get("session_version", 0))
        auth_time = float(payload.get("auth_time") or payload.get("iat"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if token_session_version != usuario.session_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión revocada",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if usuario.rol in ROLES_EQUIPO:
        limite_sesion = config.SESION_EQUIPO_MAX_HORAS * 60 * 60
        if datetime.now(timezone.utc).timestamp() - auth_time >= limite_sesion:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="La sesión del equipo expiró; inicia sesión nuevamente",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return {
        "user_id": str(usuario.id),
        "rol": usuario.rol,
        "importador_id": usuario.importador_id,
        "roles_empresa": permisos_empresa.sesion_de(usuario)["roles_empresa"],
        "es_prueba": usuario.cuenta_prueba,
        "jti": jti,
        "exp": payload.get("exp"),
        "auth_time": auth_time,
        "session_version": token_session_version,
        "token": token,
    }


async def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> Optional[dict]:
    """Igual que `get_current_user`, pero devuelve None en lugar de fallar.

    Para rutas donde conviven contenido público y privado (portada del catálogo y
    vista previa de un curso frente al material de pago): sin token se sirve solo
    lo público, con token válido se amplía el acceso.
    """
    if credentials is None:
        return None
    try:
        return await get_current_user(credentials=credentials, db=db)
    except HTTPException:
        return None


def _detalle_rol_insuficiente(rol_actual: str, roles_requeridos: tuple) -> str:
    """Mensaje de 403 que dice qué rol hace falta y cuál se está usando.

    El texto anterior era solo "No autorizado - Rol insuficiente": al aparecer en
    pantalla no había forma de saber qué llamada lo provocó ni con qué cuenta,
    y se confundía con un fallo de la acción que el usuario acababa de hacer.
    Revelar el propio rol no filtra nada: es de quien pregunta.
    """
    esperado = " o ".join(roles_requeridos)
    return (
        f"No autorizado - esta operación requiere el rol '{esperado}' "
        f"y tu sesión es de tipo '{rol_actual}'."
    )


def require_rol(rol: str):
    async def verificar_rol(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["rol"] != rol:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_detalle_rol_insuficiente(current_user["rol"], (rol,)),
            )
        return current_user

    return verificar_rol


def require_rol_in(*roles: str):
    async def verificar_rol(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["rol"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_detalle_rol_insuficiente(current_user["rol"], roles),
            )
        return current_user

    return verificar_rol


def requiere(accion: str):
    """Deja pasar a quien puede `accion` en su importadora (services/permisos_empresa.py)."""
    if accion not in permisos_empresa.PERMISOS:
        raise ValueError(f"Acción desconocida: {accion}")

    async def verificar(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["rol"] not in permisos_empresa.ROLES_USUARIO_EMPRESA:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=_detalle_rol_insuficiente(current_user["rol"], permisos_empresa.ROLES_USUARIO_EMPRESA),
            )
        permisos_empresa.exigir(current_user, accion)
        return current_user

    return verificar


async def solo_operan(
    request: Request,
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> None:
    """En Liquidaciones y Maquilas actúan los administradores y operaciones; el resto
    del equipo de la importadora solo mira. Va en el router entero para que una ruta
    nueva que cambie algo quede cubierta sin acordarse. No afecta a otras cuentas."""
    if request.method in ("GET", "HEAD", "OPTIONS") or request.url.path.endswith("/leida"):
        return
    if current_user and current_user["rol"] in permisos_empresa.ROLES_USUARIO_EMPRESA:
        permisos_empresa.exigir(current_user, "operar")


def get_current_solicitante(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["rol"] != "solicitante":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Se requiere rol de comprador",
        )
    return current_user


def get_current_importador(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["rol"] != "importador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Se requiere rol de importador",
        )
    return current_user


def get_current_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user["rol"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No autorizado - Se requiere rol de administrador",
        )
    return current_user
