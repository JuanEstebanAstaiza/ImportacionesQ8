import type { Quote } from "@/types/quote";

/**
 * Cupos de propuesta de una abierta: el tope es el parámetro
 * `propuestas_por_abierta`; una propuesta ocupa cupo al enviarse (el borrador no).
 * `null` en las dirigidas o si el backend no lo informa.
 */
export function cupoDe(quote: Pick<Quote, "propuestasEnviadas" | "cupoPropuestas">): { enviadas: number; tope: number; quedan: number; lleno: boolean } | null {
  if (quote.cupoPropuestas == null || quote.propuestasEnviadas == null) return null;
  const quedan = Math.max(0, quote.cupoPropuestas - quote.propuestasEnviadas);
  return { enviadas: quote.propuestasEnviadas, tope: quote.cupoPropuestas, quedan, lleno: quedan === 0 };
}
