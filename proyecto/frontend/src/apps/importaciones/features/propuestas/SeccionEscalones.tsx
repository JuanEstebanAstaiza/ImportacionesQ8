import { AlertTriangle, Plus, Wallet, X } from "lucide-react";
import { clsx } from "clsx";

import { rangoPesos } from "@/utils/formatos";
import {
  ESCALONES_MAXIMOS, calcular, calcularEmpaque, escalarLineas, leerNumero, numeroCorto, numeroEnCampo, pesos,
  type CamposEmpaque, type ConceptoIncluido, type EscalonPropuesta, type IvaPct, type LineasPrecio,
} from "./calculo";
import { Aviso, CLASE_INPUT } from "./campos";

/**
 * «Escalones de cantidad» (bloque 1, punto 9): hasta tres cantidades con su precio
 * por unidad, para que el comprador elija. El primero es la cantidad y las líneas
 * de arriba; los demás solo piden cantidad y precio sin IVA. Cada fila muestra su
 * total, cajas y m³, y se marca sola la que cabe en el presupuesto.
 */

export interface EscalonEscrito { cantidad: string; precio: string }

export interface Presupuesto { desde: number; hasta: number }

export function escalonesIniciales(previa?: { escalones?: EscalonPropuesta[] | null } | null): EscalonEscrito[] {
  const escalones = [...(previa?.escalones ?? [])].sort((a, b) => a.cantidad - b.cantidad);
  return escalones.slice(1).map((e) => ({ cantidad: numeroEnCampo(e.cantidad), precio: numeroEnCampo(e.precio_unidad) }));
}

/** El primer problema de los escalones, o null. */
export function errorEscalones(base: number, extras: EscalonEscrito[]): string | null {
  const cantidades = extras.map((e) => leerNumero(e.cantidad));
  if (cantidades.some((c) => !(c > 0) || !Number.isInteger(c))) return "Escribe la cantidad de cada escalón, en unidades enteras.";
  if (cantidades.some((c) => c <= base)) return "Cada escalón debe tener una cantidad mayor que la del primero.";
  if (new Set(cantidades).size !== cantidades.length) return "Cada escalón debe tener una cantidad distinta.";
  if (extras.some((e) => !(leerNumero(e.precio) > 0))) return "Escribe el precio por unidad de cada escalón.";
  return null;
}

interface Fila {
  cantidad: number;
  precio: number;
  unitario: number;
  total: number;
  cajas: string | null;
  enRango: boolean;
}

export function filasDeEscalones(
  base: { cantidad: number; lineas: LineasPrecio }, extras: EscalonEscrito[], incluye: ConceptoIncluido[], iva: IvaPct,
  empaque: CamposEmpaque, presupuesto: Presupuesto | null,
): Fila[] {
  const precioBase = Object.values(base.lineas).reduce<number>((s, v) => s + (v ?? 0), 0);
  const filas = [{ cantidad: base.cantidad, precio: precioBase }, ...extras.map((e) => ({
    cantidad: leerNumero(e.cantidad), precio: Math.round(leerNumero(e.precio)),
  }))];
  return filas.map(({ cantidad, precio }) => {
    const valido = cantidad > 0 && precio > 0 && precioBase > 0;
    const lineas = precio === precioBase ? base.lineas : escalarLineas(base.lineas, precio);
    const t = valido ? calcular({ lineas, incluye, iva_pct: iva, cantidad }) : null;
    const e = valido ? calcularEmpaque({ ...empaque, cantidad }) : null;
    const total = t?.total_cop ?? 0;
    return {
      cantidad, precio, unitario: t?.unitario_cop ?? 0, total,
      cajas: e ? `${numeroCorto(e.cajas)} · ${numeroCorto(e.m3_total, 2)}` : null,
      enRango: Boolean(presupuesto && t && total >= presupuesto.desde && total <= presupuesto.hasta),
    };
  });
}

/** Lo que va en el formulario: el primero con las líneas de arriba y los demás con su precio. */
export function escalonesParaEnviar(base: { cantidad: number; lineas: LineasPrecio }, extras: EscalonEscrito[]): EscalonPropuesta[] {
  if (!extras.length) return [];
  return [
    { cantidad: base.cantidad, lineas: base.lineas },
    ...extras.map((e) => ({ cantidad: leerNumero(e.cantidad), precio_unidad: Math.round(leerNumero(e.precio)) || null })),
  ];
}

type Props = {
  filas: Fila[];
  extras: EscalonEscrito[];
  onExtras: (extras: EscalonEscrito[]) => void;
  presupuesto: Presupuesto | null;
  /** Cantidad que el comprador pidió fuera de los escalones. */
  cantidadPedida: number | null;
  onCantidadPedida: () => void;
  error: string | null;
  revisar: boolean;
};

export function SeccionEscalones({ filas, extras, onExtras, presupuesto, cantidadPedida, onCantidadPedida, error, revisar }: Props) {
  const cambiar = (i: number, cambio: Partial<EscalonEscrito>) =>
    onExtras(extras.map((e, j) => (j === i ? { ...e, ...cambio } : e)));
  const sube = filas.some((f, i) => i > 0 && f.unitario > 0 && filas[i - 1].unitario > 0 && f.unitario > filas[i - 1].unitario);
  const ninguno = presupuesto && filas.every((f) => f.total > 0) && !filas.some((f) => f.enRango);
  const yaEsta = cantidadPedida != null && filas.some((f) => f.cantidad === cantidadPedida);

  return (
    <section className="rounded-xl border border-border bg-card p-5">
      <h2 className="text-sm font-semibold">Escalones de cantidad <span className="font-normal text-muted-foreground">({presupuesto ? "recomendado" : "opcional"})</span></h2>
      <p className="mt-1 text-xs text-muted-foreground">
        Hasta {ESCALONES_MAXIMOS} cantidades con su precio. El comprador elige una o escribe la suya, y se le cobra el precio del escalón que alcanza.
      </p>

      {presupuesto && (
        <p className="mt-3 flex items-center gap-2 rounded-lg bg-primary/5 px-3 py-2 text-sm dark:bg-accent/10">
          <Wallet className="h-4 w-4 flex-shrink-0 text-primary dark:text-accent" />
          Presupuesto del comprador: <strong>{rangoPesos(presupuesto.desde, presupuesto.hasta)}</strong>, puesto en su bodega con IVA.
        </p>
      )}
      {cantidadPedida != null && !yaEsta && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-yellow-300 bg-yellow-50 px-3 py-2 text-sm text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
          <span>El comprador pidió precio para <strong>{numeroCorto(cantidadPedida)} unidades</strong>.</span>
          <button type="button" onClick={onCantidadPedida} className="text-xs font-semibold underline">Cotizar esa cantidad</button>
        </div>
      )}

      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[520px] text-sm">
          <thead>
            <tr className="text-left text-xs text-muted-foreground">
              <th className="py-1.5 pr-2 font-medium">Cantidad</th>
              <th className="py-1.5 pr-2 font-medium">Precio c/u sin IVA</th>
              <th className="py-1.5 pr-2 font-medium">Puesto c/u</th>
              <th className="py-1.5 pr-2 font-medium">Cajas · m³</th>
              <th className="py-1.5 pr-2 text-right font-medium">Total</th>
              <th className="w-8" />
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60">
            {filas.map((f, i) => (
              <tr key={i} className="align-middle">
                <td className="py-2 pr-2">
                  {i === 0
                    ? <span>{f.cantidad > 0 ? `${numeroCorto(f.cantidad)} u` : "—"} <span className="text-xs text-muted-foreground">(arriba)</span></span>
                    : <input aria-label={`Cantidad del escalón ${i + 1}`} className={clsx(CLASE_INPUT, "!w-24")} inputMode="numeric"
                        value={extras[i - 1].cantidad} onChange={(e) => cambiar(i - 1, { cantidad: e.target.value.replace(/[^\d.]/g, "") })} placeholder="800" />}
                </td>
                <td className="py-2 pr-2">
                  {i === 0
                    ? <span>{f.precio > 0 ? pesos(f.precio) : "—"}</span>
                    : <span className="relative block w-32">
                        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">$</span>
                        <input aria-label={`Precio por unidad del escalón ${i + 1}`} className={clsx(CLASE_INPUT, "!pl-6 text-right")} inputMode="numeric"
                          value={extras[i - 1].precio} onChange={(e) => cambiar(i - 1, { precio: e.target.value.replace(/[^\d.]/g, "") })}
                          onBlur={() => { const n = leerNumero(extras[i - 1].precio); if (n > 0) cambiar(i - 1, { precio: numeroEnCampo(Math.round(n)) }); }} />
                      </span>}
                </td>
                <td className="py-2 pr-2">{f.unitario > 0 ? pesos(f.unitario) : "—"}</td>
                <td className="py-2 pr-2 text-muted-foreground">{f.cajas ?? "—"}</td>
                <td className="py-2 pr-2 text-right">
                  <span className="font-semibold">{f.total > 0 ? pesos(f.total) : "—"}</span>
                  {f.enRango && <span className="ml-1.5 whitespace-nowrap rounded-full bg-green-100 px-1.5 py-0.5 text-[11px] font-semibold text-green-800 dark:bg-green-500/15 dark:text-green-300">En el rango</span>}
                </td>
                <td className="py-2 text-right">
                  {i > 0 && (
                    <button type="button" aria-label={`Quitar el escalón ${i + 1}`} onClick={() => onExtras(extras.filter((_, j) => j !== i - 1))}
                      className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground">
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {filas.length < ESCALONES_MAXIMOS && (
        <button type="button" onClick={() => onExtras([...extras, { cantidad: "", precio: "" }])}
          className="mt-2 inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline dark:text-accent">
          <Plus className="h-4 w-4" />Agregar escalón
        </button>
      )}
      {sube && (
        <p className="mt-3 flex items-start gap-2 rounded-lg border border-yellow-300 bg-yellow-50 px-3 py-2 text-xs text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
          El precio por unidad sube con más cantidad. Revisa que sea correcto: el comprador lo va a notar.
        </p>
      )}
      {ninguno && (
        <p className="mt-3 text-xs text-muted-foreground">
          Ningún escalón cabe en el presupuesto. El comprador verá que no alcanza y cuál es el mínimo.
        </p>
      )}
      {revisar && error && <Aviso>{error}</Aviso>}
    </section>
  );
}
