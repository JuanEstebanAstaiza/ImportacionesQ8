from pydantic import BaseModel, EmailStr, Field, model_validator
from typing import Optional, List
from datetime import datetime

class UsuarioAdminResponse(BaseModel):
    id: str
    email: str
    rol: str
    tier: str = "Bronze"
    tier_manual: bool = False
    puntos_cotizacion: int = 0
    importador_id: Optional[str] = None
    nombre: Optional[str] = None
    activo: bool
    perfil_completo: bool
    fecha_creacion: datetime
    en_lista_espera: bool = False
    # Por su propia marca o por la de su empresa.
    cuenta_prueba: bool = False

    model_config = {"from_attributes": True}


class CuentaPruebaUpdate(BaseModel):
    es_prueba: bool


class AlcanceCuentaPrueba(BaseModel):
    """Cuánto deja de contar al marcar la cuenta (o vuelve a contar al quitarla)."""
    solicitudes: int
    propuestas: int
    operaciones: int
    lotes: int


class UsuarioListaEsperaUpdate(BaseModel):
    """Solo se usa para dejar entrar a una cuenta antes de abrir el registro."""
    en_lista_espera: bool

class UsuarioEstadoUpdate(BaseModel):
    activo: bool


class EnvioCorreoMasivoRequest(BaseModel):
    """Contenido y destinatarios de una campaña iniciada por administración."""

    asunto: str = Field(..., min_length=3, max_length=180)
    cuerpo: str = Field(..., min_length=1, max_length=20_000)
    roles: List[str] = Field(default_factory=list, max_length=5)
    usuarios_ids: List[str] = Field(default_factory=list, max_length=500)
    correos: List[EmailStr] = Field(default_factory=list, max_length=500)
    # Desde qué buzón sale (ver utils/email.BUZONES).
    buzon: str = Field("admin", pattern="^(notificaciones|contacto|pagos|admin)$")


class EnvioCorreoMasivoResponse(BaseModel):
    destinatarios: int
    enviados: int
    fallidos: int
    fallos: List[str] = Field(default_factory=list)
    buzon: Optional[str] = None
    remitente: Optional[str] = None


class RemitenteCorreo(BaseModel):
    buzon: str
    direccion: str
    uso: str

class DisputaOrdenResponse(BaseModel):
    id: str
    cotizacion_id: str
    importador_id: str
    solicitante_id: str
    estado: str
    motivo_disputa: Optional[str] = None
    fecha_actualizacion: datetime

    model_config = {"from_attributes": True}

class ConversacionAdminItem(BaseModel):
    """Fila del supervisor de chats del panel de administración."""
    id: str
    # "negociacion" (solicitante ↔ empresa) o "interna" (empresa ↔ su asesor).
    # Las internas no cuelgan de una cotización ni tienen solicitante.
    tipo: str = "negociacion"
    cotizacion_id: Optional[str] = None
    orden_id: Optional[str] = None
    fecha_creacion: datetime

    solicitante_id: Optional[str] = None
    solicitante_nombre: Optional[str] = None
    solicitante_email: Optional[str] = None

    importador_usuario_id: str
    importador_usuario_nombre: Optional[str] = None
    importador_usuario_email: Optional[str] = None
    importador_id: Optional[str] = None
    empresa_nombre: Optional[str] = None

    total_mensajes: int = 0
    ultimo_mensaje_texto: Optional[str] = None
    ultimo_mensaje_fecha: Optional[datetime] = None

    # Producto de la suite. Los chats de negociación e internos son de
    # Importaciones; los tickets de soporte dicen el suyo.
    modulo: str = "importaciones"
    asunto: Optional[str] = None
    referencia: Optional[str] = None


class ConversacionesAdminResponse(BaseModel):
    items: List[ConversacionAdminItem]
    total: int
    limit: int
    offset: int


class MensajeAdminItem(BaseModel):
    id: str
    conversacion_id: str
    remitente_id: str
    remitente_nombre: Optional[str] = None
    remitente_email: Optional[str] = None
    remitente_rol: Optional[str] = None
    contenido: str
    tipo: str
    fecha_envio: datetime


class CrearAgenteSoporteRequest(BaseModel):
    """Alta de una cuenta del equipo de atención al cliente."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    nombre: str = Field(..., min_length=2, max_length=255)
    telefono: Optional[str] = Field(None, max_length=30)
    # Nivel de la mesa. 1 atiende lo corriente; 3, lo que requiere experiencia.
    nivel: int = Field(1, ge=1, le=3)


class CrearSolicitanteAdminRequest(BaseModel):
    """Alta de un cotizante por el equipo: los mismos datos del registro
    público, sin OTP (queda verificado) y aunque el registro esté cerrado."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    tipo_persona: str = Field(..., pattern="^(natural|juridica)$")
    # Natural
    nombre: Optional[str] = Field(None, max_length=120)
    apellido: Optional[str] = Field(None, max_length=120)
    tipo_documento: Optional[str] = Field(None, max_length=30)
    numero_documento: Optional[str] = Field(None, max_length=50)
    # Jurídica
    nit: Optional[str] = Field(None, max_length=50)
    razon_social: Optional[str] = Field(None, max_length=255)
    # Comunes
    indicativo_pais_telefono: str = Field("+57", pattern=r"^\+\d{1,4}$")
    telefono: str = Field(..., min_length=5, max_length=30)
    # Tokens de cotización con los que arranca (cada cotización consume 1).
    tokens_iniciales: int = Field(0, ge=0, le=10000)
    # Tier con el que entra (lista privada). Si se elige, queda fijo (`tier_manual`)
    # hasta que el admin lo libere en Cotizantes; vacío: Bronze y sube por actividad.
    tier: Optional[str] = Field(None, pattern="^(Bronze|Silver|Gold|Élite)$")
    # Categoría de la lista privada: aplica su tier (si no se eligió otro) y sus
    # días de Tendencias.
    categoria_id: Optional[str] = Field(None, min_length=36, max_length=36)

    @model_validator(mode="after")
    def campos_por_tipo(self):
        from utils.password_policy import password_cumple_politica

        if not password_cumple_politica(self.password):
            raise ValueError("La contraseña debe tener al menos 8 caracteres, una letra y un dígito")
        if self.tipo_persona == "juridica":
            requeridos = ("nit", "razon_social")
        else:
            requeridos = ("nombre", "apellido", "tipo_documento", "numero_documento")
        faltan = [c for c in requeridos if not (getattr(self, c) or "").strip()]
        if faltan:
            raise ValueError(f"Faltan: {', '.join(faltan)}")
        return self


class CrearDisenadorRequest(BaseModel):
    """Alta de un designer de Zarpi (portadas de Tendencias)."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    nombre: str = Field(..., min_length=2, max_length=255)
    telefono: Optional[str] = Field(None, max_length=30)


class DisenadorItem(BaseModel):
    id: str
    email: str
    nombre: Optional[str] = None
    activo: bool
    publicados: int = 0
    fecha_creacion: Optional[datetime] = None


class RequisitoVerificacion(BaseModel):
    """Un punto comprobable del expediente de una empresa."""
    clave: str
    titulo: str
    detalle: str
    cumple: bool
    valor: str


class ExpedienteVerificacion(BaseModel):
    """Qué cumple y qué le falta a una empresa para llevar el sello."""
    importador_id: str
    nombre_empresa: str
    verificado: bool
    estado: str
    obligatorios: List[RequisitoVerificacion]
    recomendables: List[RequisitoVerificacion]
    obligatorios_cumplidos: int
    obligatorios_totales: int
    recomendables_cumplidos: int
    recomendables_totales: int
    listo_para_verificar: bool
    pendientes: List[str]


class RetirarVerificacionRequest(BaseModel):
    """Motivo por el que se retira el sello. Queda escrito."""
    motivo: str = Field(..., min_length=5, max_length=500)


class NivelAgenteRequest(BaseModel):
    """Cambio de nivel de un agente ya existente."""
    nivel: int = Field(..., ge=1, le=3)


class AgenteSoporteItem(BaseModel):
    """Ficha de un agente con su desempeño, para el panel."""
    id: str
    email: str
    nombre: Optional[str] = None
    activo: bool
    nivel: Optional[int] = None
    tickets_asignados: int = 0
    tickets_cerrados: int = 0
    calificaciones_recibidas: int = 0
    calificacion_promedio: Optional[float] = None


class MensajeSoporteRequest(BaseModel):
    """Intervención del equipo de la plataforma en una conversación."""
    contenido: str = Field(..., min_length=1, max_length=2000)


class MetricasResponse(BaseModel):
    """Métricas de éxito de la plataforma (sección "Métricas de éxito" del PDF)."""
    total_cotizaciones: int
    cotizaciones_dirigidas: int
    cotizaciones_abiertas: int
    # Revisión 9 dic: el contador no cuadraba con la lista. «Recibiendo propuestas»
    # son las abiertas publicadas (lo que lista el Resumen) y «en revisión» va aparte.
    abiertas_recibiendo_propuestas: int = 0
    cotizaciones_en_revision: int = 0
    tasa_respuesta_abiertas: float  # % de cotizaciones abiertas que recibieron al menos 1 propuesta
    tiempo_promedio_primera_propuesta_horas: Optional[float] = None
    tasa_conversion_a_orden: float  # % de cotizaciones con propuesta aceptada que llegaron a pagarse
    importadores_activos: int
    importadores_verificados: int
    ordenes_en_disputa: int


class CotizanteAdminResponse(BaseModel):
    id: str
    email: str
    nombre: Optional[str] = None
    tier: str
    tier_manual: bool
    categoria_id: Optional[str] = None
    categoria: Optional[str] = None
    puntos_cotizacion: int
    fecha_creacion: datetime


class TierUpdateRequest(BaseModel):
    tier: str


class CategoriaCotizanteCreate(BaseModel):
    """Una categoría de la lista privada: el tier y los días de Tendencias que trae."""
    nombre: str = Field(..., min_length=2, max_length=60)
    descripcion: Optional[str] = Field(None, max_length=300)
    tier: Optional[str] = Field(None, pattern="^(Bronze|Silver|Gold|Élite)$")
    dias_tendencias: Optional[int] = Field(None, ge=1, le=3650)
    activa: bool = True


class CategoriaCotizanteUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=2, max_length=60)
    descripcion: Optional[str] = Field(None, max_length=300)
    tier: Optional[str] = Field(None, pattern="^(Bronze|Silver|Gold|Élite)$")
    dias_tendencias: Optional[int] = Field(None, ge=1, le=3650)
    activa: Optional[bool] = None


class AsignarCategoriaRequest(BaseModel):
    categoria_id: str = Field(..., min_length=36, max_length=36)


class RecalculoTiersResponse(BaseModel):
    evaluados: int
    actualizados: int


class UmbralTierResponse(BaseModel):
    tier: str
    minimo_cotizaciones: int
    minimo_ordenes: int
    minimo_valor_operaciones_usd: float

    model_config = {"from_attributes": True}


class UmbralesTierUpdateRequest(BaseModel):
    umbrales: List[UmbralTierResponse]


class PuntosCotizacionUpdateRequest(BaseModel):
    delta: int = Field(..., ne=0)
    tipo: str = Field(default="recarga", pattern="^(recarga|ajuste)$")
    descripcion: Optional[str] = Field(None, max_length=500)


class MovimientoPuntoCotizacionResponse(BaseModel):
    id: str
    usuario_id: str
    admin_id: Optional[str] = None
    cotizacion_id: Optional[str] = None
    tipo: str
    delta: int
    saldo_resultante: int
    descripcion: Optional[str] = None
    fecha: datetime

    model_config = {"from_attributes": True}


# ==================== Restaurar copia de seguridad desde el panel ====================

class TablaBackupComparada(BaseModel):
    tabla: str
    en_backup: int
    actual: Optional[int] = None  # None: la tabla no existe en el esquema actual


class BackupSubidoResponse(BaseModel):
    """Vista previa de un ZIP subido, antes de restaurarlo."""
    subida_id: str
    nombre_original: str
    tamano_bytes: int
    generado_en: Optional[str] = None
    revision_alembic: Optional[str] = None
    revision_actual: Optional[str] = None
    incluye_archivos: bool
    archivos: int
    total_filas_backup: int
    total_filas_actual: int
    tablas: List[TablaBackupComparada]
    advertencias: List[str] = []


class RestaurarBackupRequest(BaseModel):
    # Hay que escribirlo a mano: es la única barrera ante un clic accidental
    # sobre una acción que reemplaza todos los datos de la plataforma.
    confirmacion: str = Field(..., description='Debe ser exactamente "RESTAURAR"')
    incluir_archivos: bool = True


class RestaurarBackupResponse(BaseModel):
    tablas_restauradas: int
    filas_restauradas: int
    archivos_restaurados: int
    tablas_desconocidas: List[str] = []
    cotizaciones_abiertas_reindexadas: int
    backup_previo: Optional[str] = None
    # False si la cuenta que restauró ya no existe (o no es admin) en los datos
    # restaurados: el panel debe mandar a iniciar sesión de nuevo.
    sesion_vigente: bool
