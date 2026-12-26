from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Literal
from datetime import date, datetime

class EstadoOrdenItem(BaseModel):
    id: str
    orden_id: str
    estado_anterior: Optional[str]
    estado_nuevo: str
    fecha_cambio: datetime
    # Quién lo hizo; solo del lado de la importadora.
    por: Optional[str] = None

    model_config = {"from_attributes": True}

class DocumentoOrdenItem(BaseModel):
    id: str
    orden_id: str
    nombre: str
    url: str
    tipo: str  # "factura_proforma", "factura_comercial", "packing_list", "comprobante_pago"
    por: Optional[str] = None
    fecha: Optional[datetime] = None

    model_config = {"from_attributes": True}

class OrdenCreate(BaseModel):
    cotizacion_id: str
    importador_id: str
    solicitante_id: str
    asesor_asignado_id: Optional[str] = None

class RecepcionOrden(BaseModel):
    """«¿Lo recibiste bien?»: ver services/recepcion_operacion.py."""
    entregado_en: Optional[datetime] = None
    confirmar_hasta: Optional[datetime] = None
    recibido_confirmado_en: Optional[datetime] = None
    recibido_automatico: bool = False
    novedad: Optional[str] = None
    novedad_reportada_en: Optional[datetime] = None
    novedad_abierta: bool = False
    puede_confirmar: bool = False
    puede_reportar: bool = False
    # Qué sigue para cerrarla (el recibido o la factura), si está entregada.
    falta_para_cerrar: Optional[str] = None


class FotoOperacion(BaseModel):
    id: str
    url: str
    tomada_el: Optional[date] = None
    fecha: datetime


class FotosOperacion(BaseModel):
    """Las fotos que se comparan: propuesta, lote antes del despacho y lo recibido.
    Ver services/fotos_operacion.py."""
    de_la_propuesta: List[str] = []
    del_lote: List[FotoOperacion] = []
    recibidas: List[FotoOperacion] = []
    enviadas_en: Optional[datetime] = None
    objetar_hasta: Optional[datetime] = None
    aceptadas_en: Optional[datetime] = None
    duda: Optional[str] = None
    duda_en: Optional[datetime] = None
    respuesta: Optional[str] = None
    respondida_en: Optional[datetime] = None
    puede_subir: bool = False
    puede_responder: bool = False
    puede_objetar: bool = False
    puede_aceptar: bool = False
    # Por qué todavía no se puede marcar el despacho.
    bloqueo: Optional[str] = None


class ClienteOrden(BaseModel):
    """El comprador, tal como lo ve la importadora después de la Conexión."""
    nombre: str
    negocio: Optional[str] = None
    ciudad: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    whatsapp: Optional[str] = None


class ArchivoFactura(BaseModel):
    id: str
    nombre: str
    extension: Optional[str] = None
    url: str


class FacturaOperacion(BaseModel):
    """Tarjeta «Factura de la operación»: ver services/factura_orden.py."""
    archivo: Optional[ArchivoFactura] = None
    numero: Optional[str] = None
    valor_cop: Optional[int] = None
    fecha_emision: Optional[date] = None
    subida_en: Optional[datetime] = None
    subida_por: Optional[str] = None
    total_operacion_cop: Optional[int] = None
    # Lo que falta por confirmar de los pagos; solo lo ve la empresa.
    saldo_pendiente_cop: Optional[int] = None
    # La emisión va entre este día (creación de la operación) y hoy.
    fecha_minima: date
    puede_cerrar: bool = False


class AdjuntarFacturaRequest(BaseModel):
    archivo_id: str


class CerrarOperacionRequest(BaseModel):
    numero: str = Field(..., max_length=100)
    valor_cop: int = Field(..., gt=0, le=1_000_000_000_000)
    fecha_emision: date


class OrdenResponse(BaseModel):
    id: str
    cotizacion_id: str
    importador_id: str
    solicitante_id: str
    asesor_asignado_id: Optional[str]
    asesor_nombre: Optional[str] = None
    estado: str  # "cotizacion_aceptada", "en_produccion", etc.
    # «ORD-XXXXXXXX» hasta el anticipo, «OP-XXXXXXXX» después (ver pagos_orden.codigo).
    codigo: Optional[str] = None
    # Nombre de la etapa tal como la ve la gente («Anticipo pagado», «Entregado · por facturar»).
    etapa: Optional[str] = None
    precio_acordado_usd: float
    tiempo_estimado_entrega: Optional[str]
    condiciones_adicionales: Optional[str]
    # Marca de embarque congelada al crear la orden ("ctl-prendascontrol"): es lo
    # que va rotulado en las cajas de este embarque.
    shipping_mark: Optional[str] = None
    en_disputa: bool = False
    motivo_disputa: Optional[str] = None
    # Navegación cruzada (Fase 7): enlace directo al chat de esta orden, si existe
    conversacion_id: Optional[str] = None
    recepcion: Optional[RecepcionOrden] = None
    # Solo en el detalle de las operaciones con el formato único de propuesta.
    fotos: Optional[FotosOperacion] = None
    # Solo para la importadora (y el equipo de Zarpi): el comprador no se ve a sí mismo.
    cliente: Optional[ClienteOrden] = None
    # Solo en el detalle, desde «Entregado»; el comprador la recibe al cerrar.
    factura: Optional[FacturaOperacion] = None
    cerrada_en: Optional[datetime] = None
    cerrada_por: Optional[str] = None
    # Juntar operaciones: esta pasó a otra operación (quedó cancelada).
    unida_a_orden_id: Optional[str] = None
    historial_estados: List[EstadoOrdenItem]
    documentos_adjuntos: List[DocumentoOrdenItem]

    model_config = {"from_attributes": True}

class ReportarProblemaRequest(BaseModel):
    motivo: str = Field(..., min_length=10, description="Descripción del problema reportado")

class NovedadRecepcionRequest(BaseModel):
    motivo: str = Field(..., min_length=10, max_length=1000, description="Qué llegó distinto, incompleto o dañado")
    # Archivos ya subidos por el comprador. «No coincide» las exige: son la prueba.
    fotos: List[str] = Field(default_factory=list, max_length=10)
    # Un video corto de lo que llegó (revisión 9 dic: la novedad solo admitía texto).
    video: Optional[str] = Field(None, max_length=36)
    no_coincide: bool = False


class RecibidoRequest(BaseModel):
    fotos: List[str] = Field(default_factory=list, max_length=10)


class FotosLoteRequest(BaseModel):
    fotos: List[str] = Field(..., min_length=1, max_length=10)
    tomada_el: Optional[date] = None


class TextoFotosRequest(BaseModel):
    texto: str = Field(..., max_length=1000)

    @field_validator("texto")
    @classmethod
    def con_algo_que_leer(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 5:
            raise ValueError("Escribe un poco más para que se entienda.")
        return v


class ResolverDisputaRequest(BaseModel):
    resolucion: str = Field(..., min_length=5, description="Notas de la resolución aplicada por el admin")

class ComprobantePagoOrdenCreate(BaseModel):
    archivo_id: str
    hito_pago_id: Optional[str] = None
    monto_cop: Optional[int] = Field(None, ge=0, le=100_000_000_000)
    nota: Optional[str] = Field(None, max_length=500)


class SoporteEtapaOrdenCreate(BaseModel):
    archivo_id: str
    estado: Literal[
        "en_produccion", "transito_internacional", "aduana_nacionalizacion",
        "bodega_local", "entregado",
        # Siempre 409: la factura va por POST /ordenes/{id}/factura.
        "cerrada",
    ]

class RechazoComprobanteOrden(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=300)

class EstadoOrdenUpdate(BaseModel):
    estado: str  # Nuevo estado de la orden

class DocumentoOrdenCreate(BaseModel):
    nombre: str
    url: str
    tipo: str  # "factura_proforma", "factura_comercial", "packing_list", "comprobante_pago"