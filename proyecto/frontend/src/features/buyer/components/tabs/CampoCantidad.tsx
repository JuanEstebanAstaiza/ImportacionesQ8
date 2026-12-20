import { clsx } from "clsx";
import { Info } from "lucide-react";

import type { ModoCantidad } from "@/utils/formatos";

/**
 * «¿Cómo quieres cotizar?» en la nueva solicitud (bloque 1, punto 9): con la
 * cantidad (exacta o aproximada) o con un presupuesto en pesos, puesto en la
 * bodega con IVA. Con presupuesto la cantidad es opcional.
 */

export type Unidad = "unidades" | "m3";

export interface ValoresCantidad {
  modoCantidad: ModoCantidad;
  minQuantity: string;
  unit: Unidad;
  /** Solo dígitos. */
  presupuestoDesde: string;
  presupuestoHasta: string;
}

const soloDigitos = (v: string) => v.replace(/\D/g, "").slice(0, 12);
const conPuntos = (digitos: string) => (digitos ? Number(digitos).toLocaleString("es-CO") : "");

export function leerCantidad(v: Pick<ValoresCantidad, "minQuantity">): number | null {
  const texto = v.minQuantity.trim();
  if (!texto) return null;
  const n = Number(texto.replace(",", "."));
  return Number.isFinite(n) ? n : NaN;
}

/** El primer problema de la cantidad, o "". Los mismos textos del backend. */
export function errorCantidad(v: ValoresCantidad): string {
  const cantidad = leerCantidad(v);
  const malaCantidad = cantidad !== null && (!(cantidad > 0) || (v.unit === "unidades" && !Number.isInteger(cantidad)));
  if (malaCantidad || (v.modoCantidad !== "presupuesto" && cantidad === null)) {
    return "Indica una cantidad mayor a cero; las unidades deben ser enteras.";
  }
  if (v.modoCantidad !== "presupuesto") return "";
  const desde = Number(v.presupuestoDesde || 0);
  const hasta = Number(v.presupuestoHasta || 0);
  if (!desde || !hasta) return "Escribe cuánto quieres invertir: desde y hasta.";
  if (hasta <= desde) return "El valor «hasta» debe ser mayor que «desde».";
  return "";
}

/** Lo que va a la API. */
export function cantidadParaEnviar(v: ValoresCantidad) {
  const cantidad = leerCantidad(v);
  const presupuesto = v.modoCantidad === "presupuesto";
  return {
    cantidad_minima: cantidad ?? null,
    modo_cantidad: v.modoCantidad,
    presupuesto_min_cop: presupuesto ? Number(v.presupuestoDesde) : null,
    presupuesto_max_cop: presupuesto ? Number(v.presupuestoHasta) : null,
  };
}

const CLASE_INPUT =
  "w-full h-10 bg-card border border-border rounded-lg text-sm text-foreground placeholder:text-muted-foreground/60 focus:outline-none focus:ring-2 focus:ring-primary/20 dark:focus:ring-accent/20 focus:border-primary dark:focus:border-accent px-3 transition-colors";

function Opciones<T extends string>({ valor, opciones, onCambio, etiqueta }: {
  valor: T; opciones: Array<[T, string]>; onCambio: (v: T) => void; etiqueta: string;
}) {
  return (
    <div className="flex rounded-lg border border-border bg-muted/40 p-0.5" role="radiogroup" aria-label={etiqueta}>
      {opciones.map(([clave, texto]) => (
        <button key={clave} type="button" role="radio" aria-checked={valor === clave} onClick={() => onCambio(clave)}
          className={clsx("flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
            valor === clave
              ? "bg-primary text-primary-foreground dark:bg-accent dark:text-accent-foreground"
              : "text-muted-foreground hover:text-foreground")}>
          {texto}
        </button>
      ))}
    </div>
  );
}

function CampoUnidades({ v, onCambio, placeholder }: {
  v: ValoresCantidad; onCambio: (c: Partial<ValoresCantidad>) => void; placeholder?: string;
}) {
  return (
    <div className="relative flex items-center">
      <input
        id="cantidad-minima"
        type="number"
        min={v.unit === "m3" ? 0.1 : 1}
        step={v.unit === "m3" ? 0.1 : 1}
        inputMode={v.unit === "m3" ? "decimal" : "numeric"}
        placeholder={placeholder ?? (v.unit === "m3" ? "Ej. 2.5" : "Ej. 500")}
        value={v.minQuantity}
        onChange={(e) => {
          const valor = e.target.value;
          onCambio({
            minQuantity: v.unit === "m3" || valor === "" ? valor : String(Math.max(1, Math.round(Number(valor)))),
          });
        }}
        className={clsx(CLASE_INPUT, "pr-28")}
      />
      <div className="absolute right-1 flex rounded-md border border-border bg-muted/40 p-0.5" role="radiogroup" aria-label="Unidad de la cantidad">
        {(["unidades", "m3"] as const).map((u) => (
          <button key={u} type="button" role="radio" aria-checked={v.unit === u}
            onClick={() => onCambio({
              unit: u,
              minQuantity: u === "unidades" && v.minQuantity ? String(Math.max(1, Math.round(Number(v.minQuantity)))) : v.minQuantity,
            })}
            className={clsx("h-7 rounded px-2 text-xs font-medium transition-colors",
              v.unit === u ? "bg-primary text-primary-foreground dark:bg-accent dark:text-accent-foreground" : "text-muted-foreground hover:text-foreground")}>
            {u === "m3" ? "m³" : "Unidades"}
          </button>
        ))}
      </div>
    </div>
  );
}

function Pesos({ id, valor, onCambio, placeholder, etiqueta }: {
  id: string; valor: string; onCambio: (digitos: string) => void; placeholder: string; etiqueta: string;
}) {
  return (
    <label htmlFor={id} className="flex flex-col gap-1">
      <span className="text-xs text-muted-foreground">{etiqueta}</span>
      <span className="relative flex items-center">
        <span className="pointer-events-none absolute left-3 text-sm text-muted-foreground">$</span>
        <input id={id} inputMode="numeric" className={clsx(CLASE_INPUT, "pl-7")} placeholder={placeholder}
          value={conPuntos(valor)} onChange={(e) => onCambio(soloDigitos(e.target.value))} />
      </span>
    </label>
  );
}

export function CampoCantidad({ valores: v, onCambio }: {
  valores: ValoresCantidad; onCambio: (cambio: Partial<ValoresCantidad>) => void;
}) {
  const presupuesto = v.modoCantidad === "presupuesto";
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-foreground">¿Cómo quieres cotizar? <span className="text-xs text-muted-foreground font-normal">(obligatorio)</span></span>
        <Opciones etiqueta="Cómo quieres cotizar" valor={presupuesto ? "presupuesto" : "cantidad"}
          opciones={[["cantidad", "Sé la cantidad"], ["presupuesto", "Tengo un presupuesto"]]}
          onCambio={(m) => onCambio({ modoCantidad: m === "presupuesto" ? "presupuesto" : "exacta" })} />
      </div>

      {!presupuesto ? (
        <div className="flex flex-col gap-1.5">
          <label htmlFor="cantidad-minima" className="text-sm font-medium text-foreground">
            ¿Cuántas {v.unit === "m3" ? "m³" : "unidades"}?
          </label>
          <CampoUnidades v={v} onCambio={onCambio} />
          <Opciones<ModoCantidad> etiqueta="Qué tan segura es la cantidad" valor={v.modoCantidad}
            opciones={[["exacta", "Exacta"], ["aprox", "Aprox."], ["presupuesto", "No sé"]]}
            onCambio={(m) => onCambio({ modoCantidad: m })} />
          <p className="text-xs text-muted-foreground">
            {v.modoCantidad === "aprox"
              ? "Podrás ajustar la cantidad cuando veas el precio."
              : "En la propuesta puedes cambiarla dentro de lo que ofrezca la importadora."}
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-foreground">
              ¿Cuánto quieres invertir? <span className="text-xs text-muted-foreground font-normal">(puesto en tu bodega, IVA incluido)</span>
            </span>
            <div className="grid grid-cols-2 gap-3">
              <Pesos id="presupuesto-desde" etiqueta="Desde" placeholder="8.000.000" valor={v.presupuestoDesde}
                onCambio={(d) => onCambio({ presupuestoDesde: d })} />
              <Pesos id="presupuesto-hasta" etiqueta="Hasta" placeholder="10.000.000" valor={v.presupuestoHasta}
                onCambio={(d) => onCambio({ presupuestoHasta: d })} />
            </div>
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="cantidad-minima" className="text-sm font-medium text-foreground">
              Cantidad aproximada <span className="text-xs text-muted-foreground font-normal">(opcional)</span>
            </label>
            <CampoUnidades v={v} onCambio={onCambio} placeholder="No sé" />
          </div>
          <p className="flex items-start gap-2 rounded-lg bg-muted/50 p-2.5 text-xs text-muted-foreground">
            <Info className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
            Las importadoras te dirán cuántas unidades alcanzas y a qué precio.
          </p>
        </div>
      )}
    </div>
  );
}
