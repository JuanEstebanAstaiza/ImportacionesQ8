from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

PREFIJO_ARCHIVO = "/documentos/archivos/"


class VideoPublico(BaseModel):
    titulo: str
    pie: Optional[str] = None
    boton_texto: Optional[str] = None
    vertical: Optional["Encuadre"] = None
    horizontal: Optional["Encuadre"] = None


class Encuadre(BaseModel):
    proveedor: str
    embed_url: str
    portada: Optional[str] = None


class VideoAdmin(BaseModel):
    lugar: str
    nombre: str
    donde: str
    con_boton: bool
    url_vertical: Optional[str] = None
    url_horizontal: Optional[str] = None
    portada_vertical: Optional[str] = None
    portada_horizontal: Optional[str] = None
    titulo: str
    pie: Optional[str] = None
    boton_texto: Optional[str] = None
    activo: bool
    actualizado_por: Optional[str] = None
    fecha_actualizacion: Optional[datetime] = None
    vista: VideoPublico


class VideoGuardar(BaseModel):
    url_vertical: Optional[str] = Field(None, max_length=500)
    url_horizontal: Optional[str] = Field(None, max_length=500)
    portada_vertical: Optional[str] = Field(None, max_length=500)
    portada_horizontal: Optional[str] = Field(None, max_length=500)
    titulo: str = Field(..., min_length=3, max_length=120)
    pie: Optional[str] = Field(None, max_length=160)
    boton_texto: Optional[str] = Field(None, max_length=40)
    activo: bool = False

    @field_validator("*", mode="before")
    @classmethod
    def sin_espacios(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @field_validator("portada_vertical", "portada_horizontal")
    @classmethod
    def portada_subida(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.startswith(PREFIJO_ARCHIVO):
            raise ValueError("La portada debe subirse a Zarpi")
        return v


VideoPublico.model_rebuild()
