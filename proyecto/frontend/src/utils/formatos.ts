export type ModoCantidad = "exacta" | "aprox" | "presupuesto";

/** «$8 a $10 millones» o «$800.000 a $1.200.000». */
export function rangoPesos(desde: number, hasta: number): string {
  const millones = (n: number) => (n / 1e6).toLocaleString("es-CO", { maximumFractionDigits: 1 });
  if (desde >= 1e6 && hasta >= 1e6) return `$${millones(desde)} a $${millones(hasta)} millones`;
  const p = (n: number) => `$${Math.round(n).toLocaleString("es-CO")}`;
  return `${p(desde)} a ${p(hasta)}`;
}

/** Lo que pidió el comprador, en una línea: «500 u», «Aprox. 600 u» o
 *  «Presupuesto $8 a $10 millones · aprox. 600 u». */
export function textoCantidadPedida(q: {
  minQuantity?: string | number | null; unit?: string | null; modoCantidad?: ModoCantidad | null;
  presupuestoMin?: number | null; presupuestoMax?: number | null;
}, largo = false): string {
  const hay = q.minQuantity !== null && q.minQuantity !== undefined && q.minQuantity !== "";
  const cantidad = hay ? cantidadConUnidad(q.minQuantity, q.unit, largo) : "";
  if (q.modoCantidad === "presupuesto" && q.presupuestoMin && q.presupuestoMax) {
    return `Presupuesto ${rangoPesos(q.presupuestoMin, q.presupuestoMax)}${cantidad ? ` · aprox. ${cantidad}` : ""}`;
  }
  if (!cantidad) return "—";
  return q.modoCantidad === "aprox" ? `Aprox. ${cantidad}` : cantidad;
}

export function cantidadConUnidad(
  cantidad: string | number | null | undefined,
  unidad?: string | null,
  largo = false,
): string {
  if (cantidad === null || cantidad === undefined || cantidad === "") return "—";
  const numero = Number(cantidad);
  const texto = Number.isFinite(numero)
    ? numero.toLocaleString("es-CO", { maximumFractionDigits: 2 })
    : String(cantidad);
  if (unidad === "m3") return `${texto} m³`;
  return `${texto} ${largo ? "unidades" : "u"}`;
}

export function formatDateShort(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric" });
}
