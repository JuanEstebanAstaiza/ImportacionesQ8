from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime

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
    # Qué falta para que se cierre sola (factura o recibido), si está entregada.
    falta_para_cerrar: Optional[str] = None


class ClienteOrden(BaseModel):
    """El comprador, tal como lo ve la importadora después de la Conexión."""
    nombre: str
    negocio: Optional[str] = None
    ciudad: Optional[str] = None
    email: Optional[str] = None
    telefono: Optional[str] = None
    whatsapp: Optional[str] = None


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
    # Solo para la importadora (y el equipo de Zarpi): el comprador no se ve a sí mismo.
    cliente: Optional[ClienteOrden] = None
    historial_estados: List[EstadoOrdenItem]
    documentos_adjuntos: List[DocumentoOrdenItem]

    model_config = {"from_attributes": True}

class ReportarProblemaRequest(BaseModel):
    motivo: str = Field(..., min_length=10, description="Descripción del problema reportado")

class NovedadRecepcionRequest(BaseModel):
    motivo: str = Field(..., min_length=10, max_length=1000, description="Qué llegó distinto, incompleto o dañado")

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
        "bodega_local", "entregado", "cerrada",
    ]

class RechazoComprobanteOrden(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=300)

class EstadoOrdenUpdate(BaseModel):
    estado: str  # Nuevo estado de la orden

class DocumentoOrdenCreate(BaseModel):
    nombre: str
    url: str
    tipo: str  # "factura_proforma", "factura_comercial", "packing_list", "comprobante_pago"