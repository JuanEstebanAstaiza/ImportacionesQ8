import type { FocusEvent } from "react";
import { Check } from "lucide-react";
import { clsx } from "clsx";

import {
  CONCEPTOS_INCLUIDOS, LINEAS_PRECIO, leerNumero, mismaCiudad, numeroEnCampo, pesos,
  type ConceptoIncluido, type IvaPct, type LineaPrecio, type LineasPrecio, type TotalesPropuestaLeidos,
} from "./calculo";
import { Aviso, CLASE_INPUT, ConPrefijo, Etiqueta, Seccion } from "./campos";

/**
 * «Precio por unidad, de China a la bodega del comprador»: las mismas cinco
 * líneas para todas. El IVA y «Puesto en bodega» se calculan, no se escriben.
 */

export type LineasEscritas = Record<LineaPrecio, string>;

export function lineasIniciales(l?: LineasPrecio | null): LineasEscritas {
  return Object.fromEntries(LINEAS_PRECIO.map(({ clave }) => [clave, numeroEnCampo(l?.[clave])])) as LineasEscritas;
}

/** En pesos enteros; null si la línea está vacía. Lo que no se incluye va en cero. */
export function leerLineas(escritas: LineasEscritas, incluye: ConceptoIncluido[]): LineasPrecio {
  return Object.fromEntries(LINEAS_PRECIO.map(({ clave, concepto }) => {
    if (concepto && !incluye.includes(concepto)) return [clave, 0];
    const n = leerNumero(escritas[clave]);
    return [clave, Number.isFinite(n) ? Math.round(n) : null];
  })) as LineasPrecio;
}

type Props = {
  cantidad: string;
  onCantidad: (v: string) => void;
  /** Con escalones, la cantidad de arriba es la del primero. */
  etiquetaCantidad?: string;
  lineas: LineasEscritas;
  onLinea: (linea: LineaPrecio, valor: string) => void;
  incluye: ConceptoIncluido[];
  onIncluye: (incluye: ConceptoIncluido[]) => void;
  iva: IvaPct;
  onIva: (v: IvaPct) => void;
  totales: TotalesPropuestaLeidos;
  ciudadDestino: string;
  /** Dónde queda el producto si la importadora no entrega en la bodega del comprador. */
  bodega: { ciudad: string; direccion: string; flete: string };
  onBodega: (cambio: Partial<{ ciudad: string; direccion: string; flete: string }>) => void;
  revisar: boolean;
};

const seleccionar = (e: FocusEvent<HTMLInputElement>) => e.currentTarget.select();

export function SeccionPrecio({
  cantidad, onCantidad, etiquetaCantidad, lineas, onLinea, incluye, onIncluye, iva, onIva, totales, ciudadDestino, bodega, onBodega, revisar,
}: Props) {
  const leidas = leerLineas(lineas, incluye);
  const faltaLinea = LINEAS_PRECIO.some(({ clave }) => leidas[clave] === null) || !leidas.producto;
  const entrega = incluye.includes("entrega");
  const puestoEn = entrega ? `Puesto en la bodega del comprador${ciudadDestino ? ` (${ciudadDestino})` : ""}` : `Puesto en ${bodega.ciudad.trim() || "tu bodega"}`;

  return (
    <Seccion numero={2} titulo="Precio por unidad, de China a la bodega del comprador">
      <div className="sm:w-48">
        <Etiqueta texto={etiquetaCantidad ?? "Cantidad (unidades)"}>
          <input className={CLASE_INPUT} inputMode="numeric" value={cantidad} onFocus={seleccionar} onChange={(e) => onCantidad(e.target.value)} />
        </Etiqueta>
        {revisar && !(leerNumero(cantidad) > 0) && <Aviso>Indica la cantidad.</Aviso>}
      </div>

      <div className="divide-y divide-border/60">
        {LINEAS_PRECIO.map(({ clave, etiqueta, concepto }) => {
          const fuera = Boolean(concepto && !incluye.includes(concepto));
          return (
            <label key={clave} className="flex items-center justify-between gap-3 py-2">
              <span className={clsx("text-sm", fuera && "text-muted-foreground line-through")}>
                {etiqueta}{clave === "transporte_bodega" && ciudadDestino && ` (${ciudadDestino})`}
              </span>
              {fuera
                ? <span className="text-xs font-medium text-yellow-800 dark:text-yellow-200">No incluido</span>
                : (
                  <span className="w-36 flex-shrink-0">
                    <ConPrefijo prefijo="$">
                      <input className={clsx(CLASE_INPUT, "!pl-7 text-right", revisar && (leidas[clave] === null || (clave === "producto" && !leidas[clave])) && "!border-destructive")}
                        inputMode="numeric" value={lineas[clave]} onFocus={seleccionar} onChange={(e) => onLinea(clave, e.target.value)}
                        onBlur={() => { const n = leerNumero(lineas[clave]); if (Number.isFinite(n)) onLinea(clave, numeroEnCampo(Math.round(n))); }} />
                    </ConPrefijo>
                  </span>
                )}
            </label>
          );
        })}
        <div className="flex items-center justify-between gap-3 py-2.5 text-sm">
          <span className="flex flex-wrap items-center gap-2">
            IVA
            {incluye.includes("iva") && (
              <span className="flex rounded-md border border-border p-0.5" role="radiogroup" aria-label="Tarifa de IVA">
                {([19, 5, 0] as const).map((v) => (
                  <button key={v} type="button" role="radio" aria-checked={iva === v} onClick={() => onIva(v)}
                    className={clsx("rounded px-1.5 text-[11px] font-semibold", iva === v ? "bg-primary text-white dark:bg-accent dark:text-accent-foreground" : "text-muted-foreground")}>
                    {v} %
                  </button>
                ))}
              </span>
            )}
          </span>
          {incluye.includes("iva")
            ? <span>{pesos(totales.iva_unitario_cop)} <span className="text-xs text-muted-foreground">(calculado)</span></span>
            : <span className="text-xs font-medium text-yellow-800 dark:text-yellow-200">No incluido</span>}
        </div>
        <div className="flex items-center justify-between gap-3 py-3">
          <span className="text-sm font-semibold">{puestoEn}</span>
          <span className="text-xl font-bold">{pesos(totales.unitario_cop)}</span>
        </div>
      </div>
      {revisar && faltaLinea && <Aviso>Completa todas las líneas del precio.</Aviso>}

      <fieldset>
        <legend className="mb-2 text-sm">Incluye <span className="text-xs text-muted-foreground">(marca todo; lo que no marques sale como «No incluye»)</span></legend>
        <div className="flex flex-wrap gap-2">
          {CONCEPTOS_INCLUIDOS.map(({ clave, etiqueta }) => {
            const activo = incluye.includes(clave);
            return (
              <label key={clave} className={clsx("flex items-center gap-2 rounded-lg border px-3 py-2 text-sm",
                activo ? "border-primary bg-primary/5 dark:border-accent dark:bg-accent/10" : "border-border text-muted-foreground",
                clave === "producto" ? "cursor-default" : "cursor-pointer")}>
                {/* El producto siempre va: sin él no hay propuesta. */}
                <input type="checkbox" className="sr-only peer" checked={activo} disabled={clave === "producto"}
                  onChange={() => onIncluye(activo ? incluye.filter((x) => x !== clave) : [...incluye, clave])} />
                <span className={clsx("flex h-4 w-4 items-center justify-center rounded border peer-focus-visible:ring-2 peer-focus-visible:ring-primary/40",
                  activo ? "border-primary bg-primary text-white dark:border-accent dark:bg-accent dark:text-accent-foreground" : "border-border")}>
                  {activo && <Check className="h-3 w-3" />}
                </span>
                {etiqueta}
              </label>
            );
          })}
        </div>
      </fieldset>

      {!entrega && (
        <div className="space-y-3 rounded-lg border border-yellow-300 bg-yellow-50 p-3 dark:border-yellow-500/40 dark:bg-yellow-500/10">
          <p className="text-sm text-yellow-900 dark:text-yellow-200">
            Sin entrega en bodega, el comprador ve «Puesto en {bodega.ciudad.trim() || "tu ciudad"}» marcado en la tarjeta, en la propuesta y al comparar.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <Etiqueta texto="Ciudad donde queda el producto">
                <input className={CLASE_INPUT} value={bodega.ciudad} maxLength={100} onChange={(e) => onBodega({ ciudad: e.target.value })} placeholder="Bogotá" />
              </Etiqueta>
              {revisar && bodega.ciudad.trim().length < 2 && <Aviso>Escribe en qué ciudad queda el producto.</Aviso>}
            </div>
            <Etiqueta texto="Dirección (opcional)">
              <input className={CLASE_INPUT} value={bodega.direccion} maxLength={200} onChange={(e) => onBodega({ direccion: e.target.value })} />
            </Etiqueta>
          </div>
          {ciudadDestino && !mismaCiudad(bodega.ciudad, ciudadDestino) && (
            <Etiqueta texto={`Flete aproximado a ${ciudadDestino}, todo el pedido (opcional)`} ayuda="No suma a tu precio: le sirve al comprador para saber cuánto le falta.">
              <ConPrefijo prefijo="$"><input className={CLASE_INPUT} inputMode="numeric" value={bodega.flete} onChange={(e) => onBodega({ flete: e.target.value })} placeholder="220.000" /></ConPrefijo>
            </Etiqueta>
          )}
        </div>
      )}
    </Seccion>
  );
}
