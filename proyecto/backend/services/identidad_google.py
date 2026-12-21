"""Comprueba la credencial que entrega el botón «Continuar con Google».

Google firma la credencial; aquí se valida la firma con sus llaves públicas, que sea para
Zarpi (`GOOGLE_CLIENT_ID`), que no haya vencido y que el correo esté verificado.
"""
from __future__ import annotations

from typing import NamedTuple, Optional

import jwt
from fastapi import HTTPException, status

import config

_LLAVES = "https://www.googleapis.com/oauth2/v3/certs"
_EMISORES = ("accounts.google.com", "https://accounts.google.com")
_cliente: Optional[jwt.PyJWKClient] = None


class IdentidadGoogle(NamedTuple):
    sub: str
    email: str
    nombre: str
    apellido: str


def _llave(credencial: str):
    global _cliente
    if _cliente is None:
        _cliente = jwt.PyJWKClient(_LLAVES, cache_keys=True, timeout=5)
    return _cliente.get_signing_key_from_jwt(credencial).key


def verificar(credencial: str) -> IdentidadGoogle:
    if not config.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrar con Google no está disponible")
    try:
        datos = jwt.decode(credencial, _llave(credencial), algorithms=["RS256"], audience=config.GOOGLE_CLIENT_ID,
                           options={"require": ["exp", "iat", "aud", "iss", "sub"]}, leeway=30)
    except jwt.PyJWKClientConnectionError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="No pudimos comunicarnos con Google. Entra con tu correo.") from error
    except jwt.PyJWTError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Google no confirmó tu cuenta. Inténtalo de nuevo.") from error
    if datos["iss"] not in _EMISORES or datos.get("email_verified") not in (True, "true") or not datos.get("email"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Google no confirmó tu correo. Entra con tu correo y contraseña.")
    return IdentidadGoogle(str(datos["sub"]), str(datos["email"]).strip().lower(),
                           str(datos.get("given_name") or datos.get("name") or "").strip()[:120],
                           str(datos.get("family_name") or "").strip()[:120])
