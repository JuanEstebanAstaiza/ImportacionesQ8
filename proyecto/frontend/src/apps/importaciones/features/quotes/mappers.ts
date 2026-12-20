import type { BackendCotizacion } from "@/services/business.service";
import type { Importer } from "@/types/importer";
import type { Quote } from "@/types/quote";
import { parseBackendDate } from "@/utils/date";

const PRICE_CURRENCIES = ["USD", "EUR", "COP", "MXN", "CLP", "PEN", "GBP"];

// El backend guarda UTC sin zona: se lee como UTC y se muestra el día en Colombia,
// el mismo que usan el historial y los plazos.
function formatShortDate(value: string): string {
  const date = parseBackendDate(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("es-CO", { timeZone: "America/Bogota", day: "2-digit", month: "short" });
}

function backendEstadoToUi(estado: string): Quote["status"] {
  switch (estado) {
    case "creada":
      return "created";
    case "en_revision":
      return "review";
    case "devuelta":
      return "returned";
    case "rechazada_revision":
      return "rejected-review";
    case "dirigida":
      return "directed";
    case "abierta":
      return "open";
    case "propuestas_recibidas":
      return "responses";
    case "aceptada":
      return "accepted";
    case "orden_activa":
      return "active-order";
    case "rechazada":
      return "rejected-importer";
    case "vencida":
      return "expired";
    default:
      return "created";
  }
}

export function parseTargetPriceCurrency(value:string|undefined|null):string { const clean=(value||"").trim().toUpperCase(); if(!clean) return "USD"; return PRICE_CURRENCIES.includes(clean)?clean:"USD"; }

export function mapBackendQuoteToUi(cot: BackendCotizacion, importers: Importer[]): Quote {
  const importerName = cot.importador_id
    ? importers.find((imp) => imp.id === cot.importador_id)?.name ?? "Importadora"
    : "Red abierta";
  const currency = parseTargetPriceCurrency(cot.precio_objetivo_moneda ?? cot.moneda_precio_objetivo ?? "USD");
  const targetPriceValue = Number.isFinite(cot.precio_objetivo_usd as number) ? Number(cot.precio_objetivo_usd) : null;

  return {
    id: cot.id,
    code: `COT-${cot.id.slice(0, 8).toUpperCase()}`,
    date: formatShortDate(cot.fecha_creacion),
    product: cot.nombre_producto,
    importer: importerName,
    importadorId: cot.importador_id,
    mode: cot.modalidad === "dirigida" ? "Dirigida" : "Abierta",
    status: backendEstadoToUi(cot.estado),
    motivoRechazo: cot.motivo_rechazo ?? null,
    updatedAt: formatShortDate(cot.fecha_actualizacion),
    country: cot.pais_importacion,
    productLine: cot.linea_producto,
    quality: cot.tipo_calidad,
    minQuantity: cot.cantidad_minima == null ? "" : String(cot.cantidad_minima),
    modoCantidad: cot.modo_cantidad ?? "exacta",
    presupuestoMin: cot.presupuesto_min_cop ?? null,
    presupuestoMax: cot.presupuesto_max_cop ?? null,
    referenciasExtra: cot.referencias_extra ?? [],
    unit: cot.unidad_cantidad === "m3" ? "m3" : "unidades",
    targetPrice: targetPriceValue !== null ? `${targetPriceValue} ${currency}` : "N/A",
    targetPriceCurrency: currency,
    incoterm: cot.incoterm || "DDP",
    description: cot.descripcion_cliente,
    notes: cot.notas_adicionales ?? "",
    referenceLink: cot.link_referencia ?? "",
    noPuedeCambiar: cot.no_puede_cambiar ?? null,
    productPhotoUrls: cot.fotos_producto?.length ? cot.fotos_producto : (cot.foto_producto ? [cot.foto_producto] : []),
    personalizationLevel: cot.nivel_personalizacion ?? "",
    importMode: cot.modalidad_importacion ?? "",
    shippingMark: cot.shipping_mark ?? null,
    shippingMarkSufijo: cot.shipping_mark_sufijo ?? null,
    deliveryCity: cot.ciudad_entrega ?? null,
    receivePlace: cot.lugar_recepcion ?? null,
    dimensions: cot.medidas ?? null,
    color: cot.color ?? null,
    neededBy: cot.fecha_requerida ?? null,
    tieneProveedor: cot.tiene_proveedor ?? null,
    cotizacionProveedorArchivoId: cot.cotizacion_proveedor_archivo_id ?? null,
    customFields: cot.campos_personalizados_valores ?? null,
    requesterId: cot.solicitante_id ?? undefined,
    tierMinimoRequerido: cot.tier_minimo_requerido ?? "Bronze",
    solicitanteTier: cot.solicitante_tier ?? "Bronze",
    solicitantePuntosCotizacion: cot.solicitante_puntos_cotizacion ?? 0,
    bloqueada: Boolean(cot.bloqueada),
    abiertaEnCurso: cot.modalidad === "abierta" && ["creada", "en_revision", "devuelta", "abierta", "propuestas_recibidas", "cotizacion_aceptada"].includes(cot.estado),
    fechaLimitePropuestas: cot.fecha_limite_propuestas ?? null,
    propuestasEnviadas: cot.propuestas_enviadas ?? null,
    cupoPropuestas: cot.cupo_propuestas ?? null,
    importadorasCotizando: cot.importadoras_cotizando ?? null,
    resumenComprador: cot.resumen_comprador
      ? { tipoNegocio: cot.resumen_comprador.tipo_negocio, ciudad: cot.resumen_comprador.ciudad, haImportado: cot.resumen_comprador.ha_importado }
      : null,
    estadoPublico: cot.estado_publico ?? null,
    cierreSinEleccionEn: cot.cierre_sin_eleccion_en ?? null,
    motivoCierre: cot.motivo_cierre ?? null,
    motivoCierreDetalle: cot.motivo_cierre_detalle ?? null,
    cerradaEn: cot.cerrada_en ?? null,
    plazoSuspendidoEn: cot.plazo_suspendido_en ?? null,
    aclaracionesPreviasHabilitadas: cot.aclaraciones_previas_habilitadas ?? false,
  };
}
