import { Badge } from "@shared/ui/design-system";
import type { Quote } from "@/types/quote";

type Variante = Parameters<typeof Badge>[0]["variant"];

/**
 * El único juego de estados que ve el comprador (C0/C2 del documento):
 * En revisión · Devuelta para completar · Publicada · Con propuestas ·
 * Elegida, por confirmar · Conectada · Cerrada sin elección · Vencida sin propuestas.
 * Lo calcula el backend (`estado_publico`); si no viene, se usa el estado de siempre.
 */
export const ESTADOS_PUBLICOS: Record<string, { variante: Variante; etiqueta: string }> = {
  en_revision: { variante: "review", etiqueta: "En revisión" },
  devuelta: { variante: "returned", etiqueta: "Devuelta para completar" },
  publicada: { variante: "open", etiqueta: "Publicada" },
  con_propuestas: { variante: "responses", etiqueta: "Con propuestas" },
  elegida_por_confirmar: { variante: "warning", etiqueta: "Elegida, por confirmar" },
  conectada: { variante: "success", etiqueta: "Conectada" },
  operacion_cerrada: { variante: "success", etiqueta: "Operación cerrada" },
  cerrada_sin_eleccion: { variante: "neutral", etiqueta: "Cerrada sin elección" },
  vencida_sin_propuestas: { variante: "expired", etiqueta: "Vencida sin propuestas" },
  rechazada: { variante: "rejected-review", etiqueta: "Rechazada por Zarpi" },
  rechazada_por_importadora: { variante: "rejected-importer", etiqueta: "Rechazada por la importadora" },
  cancelada: { variante: "neutral", etiqueta: "Cancelada" },
};

export function EstadoSolicitud({ quote }: { quote: Pick<Quote, "estadoPublico" | "status"> }) {
  const estado = quote.estadoPublico ? ESTADOS_PUBLICOS[quote.estadoPublico] : undefined;
  return estado ? <Badge variant={estado.variante} label={estado.etiqueta} /> : <Badge variant={quote.status} />;
}
