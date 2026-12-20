import { AlertTriangle, Minus, Plus } from "lucide-react";
import { clsx } from "clsx";

import {
  anticipoDe, calcular, conCantidad, escalonesDe, escalonPara, numeroCorto, pesos, rangoDeCantidad, textoEmpaque,
  type DatosPropuesta,
} from "./calculo";

/**
 * «Elige cuántas unidades» (bloque 1, punto 9). El comprador toca un escalón o
 * escribe la cantidad que quiera; precio, cajas, total y anticipo se recalculan
 * con el escalón que le toca. Fuera de los escalones, el botón principal pide el
 * precio a la importadora en la misma propuesta.
 */
export function ElegirCantidad({ datos, cantidad, onCantidad, presupuesto, cantidadPedida }: {
  datos: DatosPropuesta;
  cantidad: number;
  onCantidad: (cantidad: number) => void;
  presupuesto?: { desde: number; hasta: number } | null;
  cantidadPedida?: number | null;
}) {
  const f = datos.formulario;
  const escalones = escalonesDe(f);
  const rango = rangoDeCantidad(f);
  if (!f.incluye || !escalones.length || !rango) return null;

  const filas = escalones.map((e) => ({
    ...e, ...calcular({ lineas: e.lineas, incluye: f.incluye ?? [], iva_pct: f.iva_pct, cantidad: e.cantidad }),
  }));
  const fuera = cantidad < rango.desde || cantidad > rango.hasta;
  const vista = fuera ? null : conCantidad(datos, cantidad);
  const anticipo = vista ? anticipoDe(vista) : null;
  const escalon = escalonPara(filas, cantidad);
  const siguiente = filas.find((e) => e.cantidad > cantidad);
  const minimo = filas[0];
  const noAlcanza = presupuesto && minimo.total_cop > presupuesto.hasta;
  const paso = (n: number) => onCantidad(Math.max(1, cantidad + n));

  return (
    <section className="rounded-xl border border-border bg-card p-4">
      <h2 className="text-sm font-semibold">Elige cuántas unidades</h2>
      {noAlcanza && (
        <p className="mt-2 flex items-start gap-2 rounded-lg border border-yellow-300 bg-yellow-50 px-3 py-2 text-sm text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          Con tu presupuesto no se alcanza el mínimo. Lo mínimo son {numeroCorto(minimo.cantidad)} u por {pesos(minimo.total_cop)}.
        </p>
      )}
      {filas.length > 1 && (
        <div className="mt-3 grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Escalones de cantidad">
          {filas.map((e) => {
            const activo = e.cantidad === cantidad;
            const enRango = presupuesto && e.total_cop >= presupuesto.desde && e.total_cop <= presupuesto.hasta;
            const ahorro = minimo.unitario_cop - e.unitario_cop;
            return (
              <button key={e.cantidad} type="button" role="radio" aria-checked={activo} onClick={() => onCantidad(e.cantidad)}
                className={clsx("rounded-lg border px-3 py-2 text-left transition-colors",
                  activo ? "border-primary bg-primary/5 ring-1 ring-primary/30 dark:border-accent dark:bg-accent/10 dark:ring-accent/30" : "border-border hover:bg-muted/50")}>
                <span className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-semibold">{numeroCorto(e.cantidad)} u</span>
                  <span className="text-sm font-semibold">{pesos(e.total_cop)}</span>
                </span>
                <span className="mt-0.5 block text-xs text-muted-foreground">
                  {pesos(e.unitario_cop)} por unidad
                  {enRango ? " · En tu presupuesto" : ahorro > 0 ? ` · ahorras ${pesos(ahorro)} c/u` : ""}
                </span>
              </button>
            );
          })}
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <span className="text-sm text-muted-foreground">Otra cantidad</span>
        <div className="flex items-center rounded-lg border border-border">
          <button type="button" aria-label="Menos" onClick={() => paso(-10)} className="flex h-9 w-9 items-center justify-center hover:bg-muted"><Minus className="h-4 w-4" /></button>
          <input aria-label="Cantidad" inputMode="numeric" className="h-9 w-24 border-x border-border bg-background text-center text-sm outline-none"
            value={cantidad ? String(cantidad) : ""} onChange={(e) => onCantidad(Number(e.target.value.replace(/\D/g, "").slice(0, 9)) || 0)} />
          <button type="button" aria-label="Más" onClick={() => paso(10)} className="flex h-9 w-9 items-center justify-center hover:bg-muted"><Plus className="h-4 w-4" /></button>
        </div>
      </div>

      {vista && escalon ? (
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm sm:grid-cols-4">
          <div><dt className="text-xs text-muted-foreground">Precio c/u</dt><dd className="font-medium">{pesos(vista.totales.unitario_cop)}</dd></div>
          {vista.empaque && <div><dt className="text-xs text-muted-foreground">Empaque</dt><dd className="font-medium">{textoEmpaque(vista.empaque)}</dd></div>}
          <div><dt className="text-xs text-muted-foreground">Total</dt><dd className="font-semibold">{pesos(vista.totales.total_cop)}</dd></div>
          {anticipo && <div><dt className="text-xs text-muted-foreground">Anticipo {anticipo.pct} %</dt><dd className="font-medium">{pesos(anticipo.monto)}</dd></div>}
        </dl>
      ) : cantidad > 0 && (
        <p className="mt-3 text-sm text-muted-foreground">
          {cantidad < rango.desde
            ? `Esta propuesta empieza en ${numeroCorto(rango.desde)} u.`
            : `Esta propuesta llega hasta ${numeroCorto(rango.hasta)} u.`}{" "}
          La importadora te dice si puede con {numeroCorto(cantidad)} y a qué precio, sin crear otra solicitud.
          {cantidadPedida === cantidad && " Ya se lo pediste: te avisamos cuando actualice la propuesta."}
        </p>
      )}
      {vista && siguiente && (
        <p className="mt-2 text-xs text-muted-foreground">
          Con {numeroCorto(siguiente.cantidad)} u pagas {pesos(siguiente.unitario_cop)} c/u.
        </p>
      )}
      <p className="mt-2 text-xs text-muted-foreground">La importadora confirma la cantidad antes de crear la operación.</p>
    </section>
  );
}
