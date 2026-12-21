from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

from schemas.usuario import AsesorResponse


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
    nit: Optional[str] = None
    faltantes: list[str]
    documentos: list[ExpedienteDocumentoResponse]


class InvitarEquipoImportadorRequest(BaseModel):
    email: EmailStr
    # El servicio valida nombre y roles con los textos de la pantalla.
    nombre: Optional[str] = Field(None, max_length=255)
    roles: list[str] = Field(default_factory=list, max_length=4)


class InvitacionEquipoResponse(BaseModel):
    id: str
    email: EmailStr
    nombre: Optional[str] = None
    roles: list[str] = []
    # pendiente, vencida o error_envio
    estado: str
    fecha_creacion: datetime
    expira_en: datetime
    correo_enviado: Optional[bool] = None

    model_config = {"from_attributes": True}


class ActividadEquipoItem(BaseModel):
    id: str
    persona: str
    texto: str
    fecha: datetime


class EquipoResponse(BaseModel):
    """Pantalla Equipo: personas, invitaciones abiertas y lo último que hizo cada una."""
    empresa: str
    personas: list[AsesorResponse]
    invitaciones: list[InvitacionEquipoResponse]
    actividad: list[ActividadEquipoItem]


class AceptarAltaImportadorRequest(BaseModel):
    decision: Literal["aprobar", "devolver", "rechazar"]
    motivo: Optional[str] = Field(None, max_length=2000)


class CuentaInscribir(BaseModel):
    """Datos de una cuenta nueva. Con ellos se pide el código; con el código se inscribe."""
    banco: str = Field(min_length=2, max_length=80)
    otro_banco: Optional[str] = Field(None, max_length=80)
    tipo_cuenta: Literal["ahorros", "corriente"]
    titular: str = Field(min_length=2, max_length=150)
    nit_titular: str = Field(min_length=5, max_length=30)
    numero_cuenta: str = Field(min_length=6, max_length=30)
    numero_cuenta_repetido: str = Field(min_length=6, max_length=30)
    certificacion_archivo_id: str = Field(min_length=1, max_length=36)
    certificacion_fecha: date
    # True: al aprobarla deja de usarse la actual. False: quedan las dos.
    reemplaza: bool = True
    nota: Optional[str] = Field(None, max_length=500)


class CuentaConfirmar(CuentaInscribir):
    codigo: str = Field(min_length=6, max_length=6, pattern="^[0-9]{6}$")


class RechazoCuenta(BaseModel):
    motivo: str = Field(min_length=5, max_length=500)


class DetenerCambioCuenta(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class CuentaRegistradaResponse(BaseModel):
    id: Optional[str] = None
    estado: Optional[str] = None
    banco: str
    tipo_cuenta: str
    titular: str
    ultimos_digitos: str
    # Completo solo para la empresa, el admin y el comprador de una operación con Conexión.
    numero_cuenta: Optional[str] = None
    verificada: bool
    verificada_en: Optional[datetime] = None
    actualizada_en: Optional[datetime] = None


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
    # Para compararla con la certificación bancaria antes de aprobar.
    cuenta_registrada: Optional[CuentaRegistradaResponse] = None
