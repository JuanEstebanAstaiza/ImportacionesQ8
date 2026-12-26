import re
from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Literal, Any, Dict, List, Optional
from datetime import datetime

from schemas.certificacion import CertificacionOtorgadaResponse
from utils.shipping_mark import LONGITUD_MAX_PREFIJO, normalizar_segmento
from utils.urls import canonicalize_resource_url

TIERS_EMPRESA = ("Bronze", "Silver", "Gold", "Élite")
LIMITE_COTIZACIONES_DIARIAS_MAX = 10000


def _tier_valido(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    if v not in TIERS_EMPRESA:
        raise ValueError("Tier inválido. Usa Bronze, Silver, Gold o Élite")
    return v

# Claves de `perfil_publico` que guardan imágenes y se normalizan igual que
# `logo_url`: si quedaran como URL absoluta al host donde se editó el perfil,
# dejarían de resolver desde otro entorno (Dev Tunnel, producción).
CLAVES_IMAGEN_PERFIL = ("banner_url", "banner")

# El alta de empresas usa `AdminCrearImportadorRequest` (empresa + cuenta dueño).
# No existe un esquema de "crear solo la ficha": ese camino dejaba importadoras
# sin representante legal y por eso no se expone.

class AsesorPublicoResponse(BaseModel):
    """Quién atiende en la empresa, tal como sale en su ficha pública."""
    id: str
    nombre: str
    # "asesor", o "importador" para la cuenta responsable cuando la empresa
    # todavía no tiene asesores activos.
    rol: str


class VerificacionZarpi(BaseModel):
    tipo: str
    nombre: str
    fecha: Optional[datetime] = None


class VideoEmpresa(BaseModel):
    url: str
    titulo: str
    duracion_segundos: Optional[float] = None


class FotoBodega(BaseModel):
    url: str
    titulo: str


class ConfianzaImportadora(BaseModel):
    """Lo que el comprador ve para confiar (ver `services/perfil_confianza.py`)."""
    verificada: bool = False
    verificada_en: Optional[datetime] = None
    verificaciones: List[VerificacionZarpi] = Field(default_factory=list)
    solicitudes_recibidas: int = 0
    # None mientras haya menos de 3 solicitudes recibidas en 90 días.
    tasa_respuesta_pct: Optional[int] = None
    operaciones_entregadas: int = 0
    n_calificaciones: int = 0
    # None mientras haya menos de 3 calificaciones: «Sin valoraciones aún».
    calificacion_promedio: Optional[float] = None
    video: Optional[VideoEmpresa] = None
    fotos_bodega: List[FotoBodega] = Field(default_factory=list)
    tarifa_m3_ref: Optional[float] = None
    miembro_desde: Optional[datetime] = None


class ImportadorCatalogoPublico(BaseModel):
    id: str
    nombre_empresa: str
    ciudad: Optional[str] = None
    especialidad_producto: List[str]
    verificado: bool


class ImportadorResponse(BaseModel):
    id: str
    nombre_empresa: str
    # Solo para el admin y la propia empresa (`routers/importadores._recorte`).
    nit: Optional[str] = None
    logo_url: Optional[str]
    # Sellos que la plataforma le otorgó y su peso agregado. `puntaje_publicidad`
    # es lo que ordena el catálogo del solicitante.
    certificaciones: List["CertificacionOtorgadaResponse"] = Field(default_factory=list)
    puntaje_publicidad: Optional[float] = 0.0
    # Órdenes que la empresa llevó hasta "entregado". La ficha pública lo enseña
    # como "N proyectos"; antes el frontend dibujaba un 0 fijo para todas.
    proyectos_completados: int = 0
    # Personas reales que atienden (ver `services/asesores_publicos.py`).
    asesores: List[AsesorPublicoResponse] = Field(default_factory=list)
    especialidad_producto: List[str]
    paises_origen: List[str]
    calificacion_promedio: Optional[float]
    tiempo_respuesta_promedio: Optional[str]
    capacidad_volumen: Optional[int]
    perfil_publico: Optional[Dict[str, Any]] = None
    estado: str  # "activo" o "inactivo"
    solo_cotizaciones_directas: bool = False
    verificado: bool = False
    es_prueba: bool = False
    # Prefijo de la empresa en el shipping mark (ej. "ctl"). Es público a
    # propósito: el solicitante lo ve al elegir empresa y así entiende cómo
    # quedará rotulada su carga antes de pedir la cotización.
    shipping_mark_prefijo: Optional[str] = None
    # Nivel mínimo que la empresa exige al cotizante (ver `POST /cotizaciones`).
    tier_minimo_requerido: str = "Bronze"
    # Tope de cotizaciones que la empresa acepta recibir por día (None = sin límite).
    limite_cotizaciones_diarias: Optional[int] = None
    # Pedido mínimo que acepta la empresa (criterio de encaje para asignar).
    pedido_minimo: Optional[float] = None
    pedido_minimo_unidad: Optional[str] = None
    fecha_registro: datetime
    confianza: Optional[ConfianzaImportadora] = None

    model_config = {"from_attributes": True}

class ImportadorUpdate(BaseModel):
    """Autoservicio de personalización del perfil de la empresa (Fase 2)."""
    nombre_empresa: Optional[str] = Field(None, min_length=1)
    nit: Optional[str] = Field(None, max_length=50)
    logo_url: Optional[str] = None
    especialidad_producto: Optional[List[str]] = None
    paises_origen: Optional[List[str]] = None
    tiempo_respuesta_promedio: Optional[str] = Field(None, min_length=1)
    capacidad_volumen: Optional[int] = None
    perfil_publico: Optional[Dict[str, Any]] = None
    solo_cotizaciones_directas: Optional[bool] = None
    shipping_mark_prefijo: Optional[str] = Field(
        None,
        max_length=LONGITUD_MAX_PREFIJO,
        description="Prefijo de la empresa en el shipping mark (ej. 'ctl'). Cadena vacía para quitarlo.",
    )
    tier_minimo_requerido: Optional[str] = Field(
        None,
        description="Tier mínimo del cotizante: Bronze, Silver, Gold o Élite. "
        "También se acepta dentro de `perfil_publico` por compatibilidad.",
    )

    limite_cotizaciones_diarias: Optional[int] = Field(
        None,
        ge=1,
        le=LIMITE_COTIZACIONES_DIARIAS_MAX,
        description="Máximo de cotizaciones (dirigidas + abiertas) a recibir por día. "
        "Enviar null para quitar el límite.",
    )
    pedido_minimo: Optional[float] = Field(
        None, gt=0, description="Pedido mínimo que acepta la empresa. Enviar null para quitarlo."
    )
    pedido_minimo_unidad: Optional[Literal["unidades", "m3"]] = Field(
        None, description="Unidad del pedido mínimo: 'unidades' o 'm3'"
    )

    @field_validator("nit")
    @classmethod
    def nit_valido(cls, v: Optional[str]) -> Optional[str]:
        texto = (v or "").strip()
        if not texto:
            return None
        if not re.fullmatch(r"[0-9][0-9.\- ]*", texto) or not 6 <= sum(c.isdigit() for c in texto) <= 11:
            raise ValueError("Escribe el NIT como aparece en el RUT, solo con números (ej. 900123456-1).")
        return texto

    @field_validator("tier_minimo_requerido")
    @classmethod
    def tier_permitido(cls, v: Optional[str]) -> Optional[str]:
        return _tier_valido(v)

    @field_validator("shipping_mark_prefijo")
    @classmethod
    def prefijo_normalizado(cls, v: Optional[str]) -> Optional[str]:
        """El prefijo sí se guarda ya normalizado: es un dato de la empresa que
        se repite en todos sus embarques, y conviene que sea el mismo texto que
        acaba impreso en la caja. El sufijo del cliente, en cambio, se conserva
        tal cual lo escribió para poder mostrárselo."""
        if v is None:
            return None
        if not v.strip():
            return None  # cadena vacía = quitar el prefijo
        normalizado = normalizar_segmento(v)
        if not normalizado:
            raise ValueError("El prefijo del shipping mark debe contener al menos una letra o un número")
        return normalizado

    @field_validator("logo_url")
    @classmethod
    def logo_seguro(cls, v: Optional[str]) -> Optional[str]:
        return canonicalize_resource_url(v, campo="logo_url")

    @field_validator("perfil_publico")
    @classmethod
    def imagenes_perfil_seguras(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not v:
            return v
        limpio = dict(v)
        for clave in CLAVES_IMAGEN_PERFIL:
            valor = limpio.get(clave)
            if isinstance(valor, str) and valor.strip():
                limpio[clave] = canonicalize_resource_url(valor, campo=clave)
        # Tarifa de referencia por m³ (opcional): número en pesos o vacío.
        if "tarifa_m3_ref" in limpio:
            tarifa = limpio["tarifa_m3_ref"]
            if tarifa in (None, ""):
                limpio.pop("tarifa_m3_ref")
            else:
                try:
                    tarifa = float(str(tarifa).replace(".", "").replace(",", ".")) if isinstance(tarifa, str) else float(tarifa)
                except ValueError:
                    raise ValueError("La tarifa por m³ debe ser un número")
                if tarifa <= 0:
                    raise ValueError("La tarifa por m³ debe ser mayor que cero")
                limpio["tarifa_m3_ref"] = tarifa
        return limpio

class AdminCrearImportadorRequest(BaseModel):
    """El admin crea la empresa Y la cuenta dueña ('rol=importador') en un solo paso."""
    nombre_empresa: str = Field(..., min_length=1)
    logo_url: Optional[str] = None
    especialidad_producto: List[str] = Field(...)
    paises_origen: List[str] = Field(...)
    calificacion_promedio: float = 0.0
    tiempo_respuesta_promedio: str = Field(..., min_length=1)
    capacidad_volumen: Optional[int] = None
    perfil_publico: Optional[Dict[str, Any]] = None
    solo_cotizaciones_directas: bool = False
    shipping_mark_prefijo: Optional[str] = Field(
        None,
        max_length=LONGITUD_MAX_PREFIJO,
        description="Prefijo de la empresa en el shipping mark (ej. 'ctl'). La empresa puede cambiarlo después.",
    )
    tier_minimo_requerido: str = Field("Bronze", description="Tier mínimo del cotizante")
    email_dueño: EmailStr = Field(..., description="Email de la cuenta dueña de la empresa")
    password_dueño: str = Field(..., min_length=8, description="Contraseña inicial de la cuenta dueña")
    nombre_dueño: Optional[str] = None
    # Datos legales de la empresa y de su representante (los del registro de
    # persona jurídica). Se guardan en la cuenta dueña.
    nit: Optional[str] = Field(None, max_length=50)
    razon_social: Optional[str] = Field(None, max_length=255)
    apellido_dueño: Optional[str] = Field(None, max_length=120)
    tipo_documento_dueño: Optional[str] = Field(None, max_length=30)
    numero_documento_dueño: Optional[str] = Field(None, max_length=50)
    indicativo_dueño: Optional[str] = Field(None, pattern=r"^\+\d{1,4}$")
    telefono_dueño: Optional[str] = Field(None, max_length=30)

    @field_validator("tier_minimo_requerido")
    @classmethod
    def tier_permitido(cls, v: str) -> str:
        return _tier_valido(v)

    @field_validator("shipping_mark_prefijo")
    @classmethod
    def prefijo_normalizado(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        normalizado = normalizar_segmento(v)
        if not normalizado:
            raise ValueError("El prefijo del shipping mark debe contener al menos una letra o un número")
        return normalizado

    # El alta desde el panel de administración ya sube logo y banner, así que
    # necesita la misma normalización que el autoservicio de la empresa: sin
    # ella una URL absoluta al host de turno deja de resolver en otro entorno.
    @field_validator("logo_url")
    @classmethod
    def logo_seguro(cls, v: Optional[str]) -> Optional[str]:
        return canonicalize_resource_url(v, campo="logo_url")

    @field_validator("perfil_publico")
    @classmethod
    def imagenes_perfil_seguras(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not v:
            return v
        limpio = dict(v)
        for clave in CLAVES_IMAGEN_PERFIL:
            valor = limpio.get(clave)
            if isinstance(valor, str) and valor.strip():
                limpio[clave] = canonicalize_resource_url(valor, campo=clave)
        return limpio

class AdminCrearImportadorResponse(BaseModel):
    importador: ImportadorResponse
    usuario_dueño_id: str
    email_dueño: str


class CupoDiarioResponse(BaseModel):
    """Uso del cupo diario de cotizaciones de la empresa (`GET /importadores/cupo-diario`)."""
    importador_id: str
    limite_cotizaciones_diarias: Optional[int] = None
    recibidas_hoy: int
    disponibles_hoy: Optional[int] = None
    cupo_agotado: bool
    reinicia_en: datetime = Field(..., description="Momento (UTC) en que el contador vuelve a cero")
