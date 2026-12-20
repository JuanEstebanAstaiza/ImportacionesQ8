import type { BackendPropuesta } from "@/services/business.service";
import type { QuoteResponse, ResponseStatus } from "@/types/response";
import { conIva, estaVencida, fechaCorta, leerPropuesta, pesos as pesosCop, textoLibre } from "@apps/importaciones/features/propuestas/calculo";
import { entregaDePropuesta } from "@apps/importaciones/features/propuestas/presentacion";

function formatShortDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("es-CO", { day: "2-digit", month: "short" });
}

function mapProposalEstadoToResponseStatus(estado: string): ResponseStatus {
  if (estado === "aceptada") return "resp-aceptada";
  if (estado === "rechazada") return "resp-rechazada";
  if (estado === "enviada") return "resp-vista";
  return "resp-nueva";
}

export function mapBackendProposalToUiResponse(p: BackendPropuesta): QuoteResponse {
  const datos = leerPropuesta(p.condiciones_adicionales);
  return {
    id: p.id,
    importerId: p.importador_id,
    quoteId: p.cotizacion_id,
    price: datos ? `${pesosCop(datos.totales.unitario_cop)} c/u · total ${pesosCop(datos.totales.total_cop)} ${conIva(datos) ? "con IVA" : "sin IVA"}` : `${p.precio_ofrecido_usd} USD`,
    deliveryTime: p.tiempo_estimado_entrega,
    entrega: entregaDePropuesta(p).corta,
    validaHasta: datos ? fechaCorta(datos.vigencia_hasta) : "",
    vencida: datos ? estaVencida(datos) : false,
    propuesta: p,
    date: p.fecha_envio ? formatShortDate(p.fecha_envio) : "Fecha no disponible",
    status: mapProposalEstadoToResponseStatus(p.estado),
    moq: p.cantidad != null ? String(p.cantidad) : "No indicada",
    origin: "N/A",
    production: "N/A",
    customization: "No indicada",
    observations: datos ? (datos.formulario.nota || "Sin observaciones") : (textoLibre(p.condiciones_adicionales) || "Sin observaciones"),
  };
}
