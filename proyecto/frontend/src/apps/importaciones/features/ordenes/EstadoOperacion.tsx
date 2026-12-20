import { Badge } from "@shared/ui/design-system";
import { orderStateLabel } from "./constants";
import type { Order } from "./types";

/** El estado de la operación con el mismo nombre en la lista, el detalle y la línea de tiempo. */
export function EstadoOperacion({ order }: { order: Pick<Order, "status" | "stage"> & { unidaAOrdenId?: string | null } }) {
  const variante = order.status === "cerrada" ? "success" : order.status === "cancelada" ? "neutral" : "active-order";
  // Se juntó con otra (bloque 1, punto 7): no se canceló el negocio, pasó a la operación conjunta.
  const etiqueta = order.unidaAOrdenId ? "Juntada" : order.stage || orderStateLabel(order.status);
  return <Badge variant={variante} label={etiqueta} />;
}
