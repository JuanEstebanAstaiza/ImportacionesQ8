import type { Quote } from "@/types/quote";

/**
 * Quién pide, sin decir quién es (I2): tipo de negocio, ciudad y si ya importó.
 * La importadora no conoce el nombre ni el contacto del comprador antes de la Conexión.
 */
export function textoResumenComprador(quote: Pick<Quote, "resumenComprador">): string | null {
  const r = quote.resumenComprador;
  if (!r) return null;
  return [
    r.tipoNegocio || "Tipo de negocio sin indicar",
    r.ciudad || "Ciudad sin indicar",
    r.haImportado ? "Ya ha importado" : "Primera importación",
  ].join(" · ");
}
