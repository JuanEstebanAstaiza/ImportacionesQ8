export type QuoteStatus = "created" | "review" | "returned" | "rejected-review" | "directed" | "open" | "responses" | "accepted" | "active-order" | "rejected-importer" | "expired";
export type QuoteMode = "Dirigida" | "Abierta";
export type ResponseStatus = "resp-nueva" | "resp-vista" | "resp-aceptada" | "resp-rechazada";
export type ResponseFrom = "responses" | "quote-detail";

export interface Quote {
  id: string;
  code: string;
  date: string;
  product: string;
  importer: string;
  importadorId?: string | null;
  mode: QuoteMode;
  status: QuoteStatus;
  /** La operación que salió de esta solicitud ya se cerró. */
  operacionCerrada?: boolean;
  updatedAt: string;
  country: string;
  productLine: string;
  quality: string;
  /** Vacía si cotiza por presupuesto sin saber la cantidad. */
  minQuantity: string;
  /** Unidad de la cantidad: "unidades" o "m3". */
  unit?: "unidades" | "m3";
  /** Cantidad exacta, aproximada (la final se elige en la propuesta) o presupuesto. */
  modoCantidad?: "exacta" | "aprox" | "presupuesto";
  /** Presupuesto en pesos, puesto en su bodega con IVA. */
  presupuestoMin?: number | null;
  presupuestoMax?: number | null;
  /** De la segunda referencia en adelante (la primera es `product`). */
  referenciasExtra?: ReferenciaExtra[];
  targetPrice: string;
  targetPriceCurrency?: string;
  incoterm: string;
  description?: string;
  notes?: string;
  referenceLink?: string;
  /** «Lo que no puede cambiar»: lo que la propuesta tiene que respetar. */
  noPuedeCambiar?: string | null;
  productPhotoUrls?: string[];
  personalizationLevel?: string;
  importMode?: string;
  /** Marca de embarque ya compuesta ("ctl-prendascontrol"), si se conoce la empresa. */
  shippingMark?: string | null;
  /** Lo que escribió el cliente antes de normalizar ("prendas control"). */
  shippingMarkSufijo?: string | null;
  /** Ciudad a la que el comprador quiere el producto. */
  deliveryCity?: string | null;
  /** «¿Dónde lo recibes?» (bodega, oficina, domicilio…). */
  receivePlace?: string | null;
  dimensions?: string | null;
  color?: string | null;
  /** AAAA-MM-DD en que el comprador lo necesita. */
  neededBy?: string | null;
  tieneProveedor?: boolean | null;
  cotizacionProveedorArchivoId?: string | null;
  /** Por qué la rechazó la empresa a la que iba dirigida. */
  motivoRechazo?: string | null;
  customFields?: Record<string, unknown> | null;
  requesterId?: string;
  tierMinimoRequerido?: string;
  solicitanteTier?: string;
  solicitantePuntosCotizacion?: number;
  bloqueada?: boolean;
  abiertaEnCurso?: boolean;
  fechaLimitePropuestas?: string | null;
  /** Abiertas: propuestas enviadas (cupos ocupados) y el tope. */
  propuestasEnviadas?: number | null;
  cupoPropuestas?: number | null;
  /** Para el comprador: importadoras que la tienen y aún no le responden. */
  importadorasCotizando?: number | null;
  /** Vista de la importadora: comprador anónimo (tipo de negocio, ciudad, si ya importó). */
  resumenComprador?: { tipoNegocio: string | null; ciudad: string | null; haImportado: boolean } | null;
  /** Estado para el comprador (ver `EstadoSolicitud`) y decisión E. */
  estadoPublico?: string | null;
  cierreSinEleccionEn?: string | null;
  motivoCierre?: string | null;
  motivoCierreDetalle?: string | null;
  cerradaEn?: string | null;
  plazoSuspendidoEn?: string | null;
  aclaracionesPreviasHabilitadas?: boolean;
}
/** Una referencia más de la solicitud (bloque 1, punto 7). */
export interface ReferenciaExtra {
  id: string;
  nombre: string;
  descripcion?: string | null;
  cantidad: number;
  fotos: string[];
  enlace?: string | null;
}
