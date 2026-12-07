from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


TipoDocumentoAlta = Literal[
    "camara_comercio",
    "rut",
    "cedula_representante",
    "certificacion_bancaria",
    "declaraciones_importacion",
    "constancia_dian",
    "referencias_comerciales",
    "seguro_transporte",
    "clientes_propios",
    "contactos_operativos",
    "autorizacion_consultas",
]


class ExpedienteDocumentoCreate(BaseModel):
    tipo: TipoDocumentoAlta
    archivo_id: str = Field(..., min_length=36, max_length=36)
    fecha_emision: Optional[date] = None


class ExpedienteDocumentoResponse(BaseModel):
    tipo: str
    titulo: str
    estado: str
    obligatorio: bool
    por_confirmar: bool
    archivo_id: Optional[str] = None
    fecha_emision: Optional[datetime] = None
    vence_en: Optional[datetime] = None
    nota_revision: Optional[str] = None


class ExpedienteImportadorResponse(BaseModel):
    importador_id: str
    nombre_empresa: str
    estado: str
    enviado_a_revision_en: Optional[datetime] = None
    plazo_revision_hasta: Optional[datetime] = None
    proxima_verificacion_en: Optional[datetime] = None
    motivo_devolucion: Optional[str] = None
    faltantes: list[str]
    documentos: list[ExpedienteDocumentoResponse]


class InvitarEquipoImportadorRequest(BaseModel):
    email: EmailStr
    nombre: Optional[str] = Field(None, max_length=255)


class InvitacionEquipoResponse(BaseModel):
    id: str
    email: EmailStr
    nombre: Optional[str] = None
    estado: str
    fecha_creacion: datetime
    expira_en: datetime
    correo_enviado: Optional[bool] = None

    model_config = {"from_attributes": True}


class AceptarAltaImportadorRequest(BaseModel):
    decision: Literal["aprobar", "devolver", "rechazar"]
    motivo: Optional[str] = Field(None, max_length=2000)


class AltaImportadorAdminItem(BaseModel):
    importador_id: str
    nombre_empresa: str
    nit: Optional[str] = None
    email_representante: Optional[str] = None
    estado: str
    enviado_a_revision_en: Optional[datetime] = None
    plazo_revision_hasta: Optional[datetime] = None
    faltantes: list[str]
    documentos: list[ExpedienteDocumentoResponse]
