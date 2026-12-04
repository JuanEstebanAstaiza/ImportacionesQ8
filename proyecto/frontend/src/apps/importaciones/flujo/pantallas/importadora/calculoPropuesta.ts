import type { FormularioPropuesta, HitoPago, MomentoPago } from "@apps/importaciones/flujo/tipos";

/**
 * Réplica de `calcular()` y de las validaciones de `FormularioPropuestaV3`
 * (backend/importacion/propuesta.py) para mostrar las cifras en vivo y decir
 * qué falta antes de enviar. El backend vuelve a calcular y validar todo.
 */

/** `round()` de Python: redondeo al par en las mitades exactas (banker's rounding). */
export function redondear(x: number): number {
  const piso = Math.floor(x);
  const resto = x - piso;
  if (resto === 0.5) return piso % 2 === 0 ? piso : piso + 1;
  return Math.round(x);
}

export const ORDEN_MOMENTOS: MomentoPago[] = ["conexion", "embarque", "entrega"];

export interface Calculo {
  subtotal: number;
  iva: number;
  total: number;
  unitarioConIva: number;
  montos: number[];
}

export function calcular(precio: number, cantidad: number, ivaPct: number, hitos: { porcentaje: number }[]): Calculo | null {
  if (!(precio > 0) || !(cantidad > 0)) return null;
  const subtotal = redondear(precio * cantidad);
  const iva = redondear((subtotal * ivaPct) / 100);
  const total = subtotal + iva;
  return {
    subtotal,
    iva,
    total,
    unitarioConIva: redondear(total / cantidad),
    montos: hitos.map((h) => (Number.isFinite(h.porcentaje) ? redondear((total * h.porcentaje) / 100) : 0)),
  };
}

export function sumaPorcentajes(hitos: { porcentaje: number }[]): number {
  return Math.round(hitos.reduce((s, h) => s + (Number.isFinite(h.porcentaje) ? h.porcentaje : 0), 0) * 100) / 100;
}

export function hitosEnOrden(hitos: Pick<HitoPago, "momento">[]): boolean {
  const idx = hitos.map((h) => ORDEN_MOMENTOS.indexOf(h.momento));
  return idx.every((v, i) => i === 0 || v >= idx[i - 1]);
}

const texto = (v: string | null | undefined, min = 2) => (v ?? "").trim().length >= min;
const entre = (v: number, min: number, max: number) => Number.isFinite(v) && v >= min && v <= max;
const entero = (v: number, min: number, max: number) => Number.isInteger(v) && v >= min && v <= max;

/** Lo que falta o está mal, en palabras para la importadora. Vacío = se puede enviar. */
export function faltantes(
  f: FormularioPropuesta,
  topes: { antes_compra: number; en_produccion: number; embarcado: number },
  minimoFaltantes = 3,
): string[] {
  const falta: string[] = [];
  if (!entre(f.precio_unitario_cop, 0.01, 10_000_000_000)) falta.push("Precio por unidad antes de IVA");
  if (!entre(f.cantidad, 0.0001, 100_000_000)) falta.push("Cantidad cotizada");
  if (!entre(f.cantidad_minima, 0.0001, 100_000_000)) falta.push("Cantidad mínima");
  else if (Number.isFinite(f.cantidad) && f.cantidad < f.cantidad_minima) falta.push("La cantidad cotizada no puede ser menor que la mínima");
  if (!texto(f.lugar_entrega)) falta.push("Lugar de entrega");
  if (!entero(f.dias_entrega, 1, 730)) falta.push("Días de entrega (de 1 a 730)");
  if (f.hitos_pago.length < 1 || f.hitos_pago.length > 4) falta.push("Entre 1 y 4 pagos por etapas");
  if (f.hitos_pago.some((h) => !texto(h.nombre))) falta.push("Nombre de cada pago");
  if (f.hitos_pago.some((h) => !(h.porcentaje > 0 && h.porcentaje <= 100))) falta.push("Porcentaje de cada pago");
  else if (sumaPorcentajes(f.hitos_pago) !== 100) falta.push(`Los pagos deben sumar 100 % (suman ${sumaPorcentajes(f.hitos_pago).toLocaleString("es-CO")} %)`);
  if (!hitosEnOrden(f.hitos_pago)) falta.push("Ordena los pagos: al confirmar, al embarcar y contra entrega");
  if (f.incluye.length < 1) falta.push("Marca al menos una cosa en «Qué incluye»");
  if (!texto(f.permisos)) falta.push("Registros o permisos (escribe «Ninguno» si no aplica)");
  if (!texto(f.supuestos)) falta.push("Supuestos que pueden mover el precio");
  if (!entre(f.tolerancia_pct, 0, 20)) falta.push("Tolerancia en cantidad (de 0 a 20 %)");
  if (!texto(f.seguro_transporte)) falta.push("Seguro de transporte");
  if (!entero(f.dias_reporte_faltantes, minimoFaltantes, 60)) falta.push(`Días para reportar faltantes (mínimo ${minimoFaltantes})`);
  if (f.cancelacion.antes_compra !== 0) falta.push("Cancelación antes de la compra: 0 %");
  if (!entre(f.cancelacion.en_produccion, 0, topes.en_produccion)) falta.push(`Cancelación en producción (hasta ${topes.en_produccion} %)`);
  if (!entre(f.cancelacion.embarcado, 0, topes.embarcado)) falta.push(`Cancelación con la mercancía embarcada (hasta ${topes.embarcado} %)`);
  if (!texto(f.documentos)) falta.push("Documentos que entregas y cuándo");
  if (!texto(f.descargue)) falta.push("Descargue y recepción");
  if (!entero(f.vigencia_dias, 1, 90)) falta.push("Vigencia de la propuesta (de 1 a 90 días)");
  return falta;
}
