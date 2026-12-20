import type { BackendOrder } from "@/services/business.service";
import type { Quote } from "@/types/quote";
import { textoCantidadPedida } from "@/utils/formatos";
import { orderStateLabel } from "@apps/importaciones/features/ordenes/constants";
import { leerPropuesta, pesos, resumenEmpaque } from "@apps/importaciones/features/propuestas/calculo";
import type { Order } from "@apps/importaciones/features/ordenes/types";

function formatShortDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("es-CO", { day: "2-digit", month: "short" });
}

export function mapBackendOrderToUiOrder(order: BackendOrder, quote?: Quote): Order {
  const code = order.codigo || `ORD-${order.id.slice(0, 8).toUpperCase()}`;
  const propuesta = leerPropuesta(order.condiciones_adicionales);
  // El backend no ordena el historial (la relación sale en orden de clave, que
  // es un UUID aleatorio), así que llegaba mezclado: se ordena por fecha para
  // que el seguimiento se lea de arriba abajo y `created` sea la creación real.
  const history = (order.historial_estados ?? [])
    .slice()
    .sort((a, b) => String(a.fecha_cambio).localeCompare(String(b.fecha_cambio)))
    .map((item) => ({
      estado: item.estado_nuevo,
      fecha: item.fecha_cambio,
      // De dónde venía, para poder leer el salto en el seguimiento.
      nota: item.estado_anterior ? `Desde ${orderStateLabel(item.estado_anterior)}` : null,
      por: item.por ?? null,
    }));
  const documents = (order.documentos_adjuntos ?? []).map((doc) => ({
    name: doc.nombre,
    // Los de antes del 15 dic 2026 no tienen fecha guardada.
    date: doc.fecha ? formatShortDate(doc.fecha) : "",
    por: doc.por ?? null,
    status: doc.url ? "Disponible" : "Pendiente",
    url: doc.url,
    type: doc.tipo,
  }));

  return {
    id: order.id,
    code,
    quoteCode: quote?.code || `COT-${order.cotizacion_id.slice(0, 8).toUpperCase()}`,
    product: (quote?.product || "Producto no disponible")
      + (propuesta?.formulario.referencias?.length ? ` y ${propuesta.formulario.referencias.length} ${propuesta.formulario.referencias.length === 1 ? "referencia más" : "referencias más"}` : ""),
    importerId: order.importador_id,
    advisorName: order.asesor_nombre || undefined,
    created: history[0]?.fecha ? formatShortDate(history[0].fecha) : "Sin fecha registrada",
    estimated: order.tiempo_estimado_entrega || "N/D",
    quantity: propuesta?.formulario.referencias?.length
      ? `${propuesta.formulario.referencias.filter((r) => !r.no_la_trabajo).length + 1} referencias`
      : quote ? textoCantidadPedida(quote, true) : "N/D",
    // Las operaciones anteriores al desglose no traen el precio sin IVA: no se pinta «— COP sin IVA».
    unitPrice: propuesta?.formulario.referencias?.length ? "Uno por referencia" : propuesta
      ? (propuesta.totales.unitario_sin_iva_cop == null
        ? `${pesos(propuesta.totales.unitario_cop)} COP con IVA`
        : `${pesos(propuesta.totales.unitario_sin_iva_cop)} COP sin IVA · ${pesos(propuesta.totales.unitario_cop)} COP con IVA`)
      : `${order.precio_acordado_usd} USD/u`,
    totalValue: propuesta
      ? `${pesos(propuesta.totales.total_cop)} COP (IVA incluido)`
      : `${order.precio_acordado_usd} USD`,
    empaque: propuesta ? resumenEmpaque(propuesta) : null,
    conReferencias: propuesta?.formulario.referencias?.length ? propuesta : null,
    incoterm: quote?.incoterm || "N/D",
    originPort: "N/D",
    destPort: "N/D",
    shippingMark: order.shipping_mark ?? null,
    status: order.estado,
    stage: order.etapa || undefined,
    history,
    documents,
    conversationId: order.conversacion_id || undefined,
    recepcion: order.recepcion ?? null,
    cliente: order.cliente ?? null,
    factura: order.factura ?? null,
    fotos: order.fotos ?? null,
    cerradaEn: order.cerrada_en ?? null,
    cerradaPor: order.cerrada_por ?? null,
    unidaAOrdenId: order.unida_a_orden_id ?? null,
  };
}
