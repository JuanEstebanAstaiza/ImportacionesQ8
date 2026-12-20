import { clsx } from "clsx";

import { ESTADOS_HITO_PAGO, hitosDelAnticipo, leerNumero, numeroEnCampo, type EstadoHitoPago } from "./calculo";
import { CLASE_INPUT, Etiqueta } from "./campos";

/**
 * El saldo en más de una etapa. Lo normal es anticipo y saldo (`etapas` null);
 * quien acuerda más pagos los reparte aquí, empezando por el mismo anticipo.
 */

export type EtapaEscrita = { nombre: string; porcentaje: string; estado_condicion: EstadoHitoPago; condicion: string };

const posicion = (estado: EstadoHitoPago) => ESTADOS_HITO_PAGO.findIndex((e) => e.value === estado);

/** Lo que está mal en las etapas, o null. Las mismas reglas del servidor. */
export function errorEtapas(etapas: EtapaEscrita[], anticipo: number | null): string | null {
  const pct = etapas.map((h) => leerNumero(h.porcentaje));
  if (etapas.some((h, i) => !/^\d{1,3}(?:[.,]\d{1,2})?$/.test(h.porcentaje.trim()) || !(pct[i] > 0)
    || h.nombre.trim().length < 2 || h.condicion.trim().length < 2)) return "Completa el nombre, el porcentaje y la condición de cada etapa de pago.";
  const sumar = (indices: number[]) => Number(indices.reduce((s, i) => s + pct[i], 0).toFixed(2));
  if (sumar(pct.map((_, i) => i)) !== 100) return "Los porcentajes de las etapas de pago deben sumar 100 %.";
  if (etapas.some((h, i) => i > 0 && posicion(h.estado_condicion) < posicion(etapas[i - 1].estado_condicion))) {
    return "Las etapas de pago deben seguir el orden de la operación.";
  }
  const alAceptar = sumar(etapas.flatMap((h, i) => (h.estado_condicion === "cotizacion_aceptada" ? [i] : [])));
  if (anticipo !== null && alAceptar !== anticipo) return `Lo que se paga al aceptar la operación debe ser el anticipo: ${anticipo} %.`;
  return null;
}

type Props = {
  etapas: EtapaEscrita[] | null;
  onCambio: (etapas: EtapaEscrita[] | null) => void;
  anticipo: number | null;
  error: string | null;
  revisar: boolean;
};

export function EtapasDePago({ etapas, onCambio, anticipo, error, revisar }: Props) {
  if (!etapas) {
    return (
      <button type="button" disabled={anticipo === null}
        onClick={() => anticipo !== null && onCambio(hitosDelAnticipo(anticipo).map((h) => ({ ...h, porcentaje: numeroEnCampo(h.porcentaje) })))}
        className="text-sm font-semibold text-primary hover:underline disabled:opacity-50 disabled:no-underline dark:text-accent">
        Repartir el saldo en más etapas
      </button>
    );
  }
  const cambiar = (i: number, cambio: Partial<EtapaEscrita>) => onCambio(etapas.map((h, j) => (j === i ? { ...h, ...cambio } : h)));
  return (
    <div className="space-y-3">
      {etapas.map((etapa, i) => (
        <div key={i} className="rounded-lg border border-border p-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Etiqueta texto={`Etapa ${i + 1}`}>
              <input className={CLASE_INPUT} value={etapa.nombre} maxLength={100} onChange={(e) => cambiar(i, { nombre: e.target.value })} placeholder="Nombre acordado" />
            </Etiqueta>
            <Etiqueta texto="Porcentaje del total">
              <input className={CLASE_INPUT} inputMode="decimal" value={etapa.porcentaje} maxLength={6} onChange={(e) => cambiar(i, { porcentaje: e.target.value })} />
            </Etiqueta>
            <Etiqueta texto="Se paga cuando la operación esté">
              <select className={CLASE_INPUT} value={etapa.estado_condicion} onChange={(e) => cambiar(i, { estado_condicion: e.target.value as EstadoHitoPago })}>
                {ESTADOS_HITO_PAGO.map((estado) => <option key={estado.value} value={estado.value}>{estado.label}</option>)}
              </select>
            </Etiqueta>
            <Etiqueta texto="Condición acordada">
              <input className={CLASE_INPUT} value={etapa.condicion} maxLength={500} onChange={(e) => cambiar(i, { condicion: e.target.value })} />
            </Etiqueta>
          </div>
          <button type="button" className="mt-2 text-xs font-medium text-destructive" onClick={() => onCambio(etapas.filter((_, j) => j !== i))}>Quitar etapa</button>
        </div>
      ))}
      {error && <p role={revisar ? "alert" : undefined} className={clsx("text-xs", revisar ? "text-destructive" : "text-muted-foreground")}>{error}</p>}
      <div className="flex flex-wrap gap-4">
        {etapas.length < 10 && (
          <button type="button" className="text-sm font-semibold text-primary hover:underline dark:text-accent"
            onClick={() => onCambio([...etapas, { nombre: "", porcentaje: "", estado_condicion: etapas[etapas.length - 1]?.estado_condicion ?? "bodega_local", condicion: "" }])}>
            + Agregar etapa
          </button>
        )}
        <button type="button" className="text-sm font-medium text-muted-foreground hover:underline" onClick={() => onCambio(null)}>Volver a anticipo y saldo</button>
      </div>
    </div>
  );
}
