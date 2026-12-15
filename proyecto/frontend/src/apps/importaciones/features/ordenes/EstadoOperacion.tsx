import { Badge } from "@shared/ui/design-system";
import { orderStateLabel } from "./constants";
import type { Order } from "./types";

/** El estado de la operación con el mismo nombre en la lista, el detalle y la línea de tiempo. */
export function EstadoOperacion({ order }: { order: Pick<Order, "status" | "stage"> }) {
  const variante = order.status === "cerrada" ? "success" : order.status === "cancelada" ? "neutral" : "active-order";
  return <Badge variant={variante} label={order.stage || orderStateLabel(order.status)} />;
}
