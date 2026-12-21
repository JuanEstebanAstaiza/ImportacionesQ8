"""Entrar a Zarpi con el correo: lo que viaja en cada paso (services/entrada.py)."""
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from schemas.auth import ConsentimientosRegistro
from utils.password_policy import password_cumple_politica

TOKEN_DISPOSITIVO = dict(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")


class CorreoRequest(BaseModel):
    email: EmailStr


class CorreoResponse(BaseModel):
    existe: bool
    # Solo el primer nombre, para saludar.
    nombre: Optional[str] = None


class CodigoRequest(CorreoRequest):
    device_token: Optional[str] = Field(None, **TOKEN_DISPOSITIVO)


class CodigoResponse(BaseModel):
    challenge_token: str
    reenviar_en_segundos: int


class _DatosPersona(ConsentimientosRegistro):
    nombre: str = Field(..., min_length=1, max_length=120)
    apellido: str = Field(..., min_length=1, max_length=120)
    indicativo_pais_telefono: str = Field(..., pattern=r"^\+\d{1,4}$")
    telefono: str = Field(..., min_length=7, max_length=20)

    @field_validator("nombre", "apellido", "telefono")
    @classmethod
    def _limpio(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Completa este dato")
        return v


class CrearCuentaRequest(_DatosPersona):
    email: EmailStr
    password: str = Field(..., min_length=8)
    codigo_referido: Optional[str] = None

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if not password_cumple_politica(v):
            raise ValueError("La contraseña debe tener al menos 8 caracteres, una letra y un dígito")
        return v


class GoogleRequest(BaseModel):
    credencial: str = Field(..., min_length=20, max_length=5000)
    device_token: Optional[str] = Field(None, **TOKEN_DISPOSITIVO)


class GoogleCrearRequest(_DatosPersona):
    credencial: str = Field(..., min_length=20, max_length=5000)
    device_token: Optional[str] = Field(None, **TOKEN_DISPOSITIVO)


class ElegirPerfilRequest(BaseModel):
    perfil: Literal["comprador", "empresa"]
    # Sin valor (al cambiar desde la foto) se conserva lo que había elegido.
    recordar: Optional[bool] = None


class AgregarCompradorRequest(ConsentimientosRegistro):
    pass
