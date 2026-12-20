import { useState } from "react";
import { Check, ChevronRight, MapPin, Minus } from "lucide-react";
import { clsx } from "clsx";

import {
  conceptosFuera, conIva, desglose, llegaATuBodega, numeroCorto, pesos, puestoEn, textoDias, type DatosPropuesta,
} from "./calculo";
import { LineasReferencias, tieneReferencias } from "./LineasReferencias";

/**
 * El precio por unidad puesto en la bodega del comprador: lo primero y lo más
 * grande, igual en la lista, el detalle y la vista previa de la importadora. Si
 * el precio no llega a su bodega, lo dice en ámbar.
 */
export function PrecioEnBodega({ datos, tamano = "md", conDias = true }: {
  datos: DatosPropuesta; tamano?: "md" | "lg"; conDias?: boolean;
}) {
  const t = datos.totales;
  // Varias referencias: el precio por unidad no dice nada; manda el total, y debajo una línea por referencia.
  const varias = tieneReferencias(datos);
  return (
    <div>
      {llegaATuBodega(datos)
        ? <p className="text-xs font-medium text-muted-foreground">{puestoEn(datos)}</p>
        : (
          <p className="inline-flex items-center gap-1 rounded-md border border-yellow-300 bg-yellow-50 px-2 py-0.5 text-xs font-semibold text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
            <MapPin className="h-3 w-3 flex-shrink-0" />{puestoEn(datos)}
          </p>
        )}
      <p className={clsx("mt-0.5 font-bold tracking-tight", tamano === "lg" ? "text-4xl" : "text-2xl")}>
        {varias
          ? <>{pesos(t.total_cop)} <span className="text-base font-semibold text-muted-foreground">total</span></>
          : <>{pesos(t.unitario_cop)} <span className="text-base font-semibold text-muted-foreground">c/u</span></>}
      </p>
      <p className={clsx("text-xs", conIva(datos) ? "text-muted-foreground" : "font-semibold text-yellow-800 dark:text-yellow-200")}>
        {conIva(datos) ? "IVA incluido" : "Sin IVA"}
      </p>
      {varias && (
        <div className="mt-2">
          <p className="mb-1.5 text-xs text-muted-foreground">{(datos.formulario.referencias?.length ?? 0) + 1} referencias · una operación</p>
          <LineasReferencias datos={datos} conMotivo={tamano === "lg"} />
        </div>
      )}
      <dl className="mt-2 space-y-1 text-sm">
        {!varias && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">Total {numeroCorto(datos.formulario.cantidad, 2)} u</dt>
            <dd className="font-semibold">{pesos(t.total_cop)}</dd>
          </div>
        )}
        {conDias && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">Llega{llegaATuBodega(datos) ? "" : ` a ${datos.formulario.bodega_ciudad}`}</dt>
            <dd className="font-semibold">{textoDias(datos.formulario)}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}

/** «Incluye todo hasta tu bodega…», o lo que no está en el precio. */
export function QueIncluye({ datos, deQuien = "tu" }: { datos: DatosPropuesta; deQuien?: "tu" | "su" }) {
  const fuera = conceptosFuera(datos);
  if (fuera.length) {
    return (
      <p className="flex items-start gap-1.5 text-sm font-medium text-yellow-800 dark:text-yellow-200">
        <Minus className="mt-0.5 h-4 w-4 flex-shrink-0" />No incluye: {fuera.join(", ")}
      </p>
    );
  }
  return (
    <p className="flex items-start gap-1.5 text-sm text-green-700 dark:text-green-300">
      <Check className="mt-0.5 h-4 w-4 flex-shrink-0" />
      Incluye todo hasta {deQuien} bodega: producto, flete, nacionalización, IVA y entrega
    </p>
  );
}

/** «Cómo se arma el precio»: las mismas líneas para todas, sumando el precio en bodega. */
export function DesglosePrecio({ datos, abierto = false }: { datos: DatosPropuesta; abierto?: boolean }) {
  const [ver, setVer] = useState(abierto);
  const lineas = desglose(datos);
  if (!lineas) return null;
  return (
    <div>
      <button type="button" aria-expanded={ver} onClick={() => setVer((v) => !v)}
        className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline dark:text-accent">
        Ver cómo se arma el precio
        <ChevronRight className={clsx("h-4 w-4 transition-transform", ver && "rotate-90")} />
      </button>
      {ver && (
        <div className="mt-3 rounded-lg border border-border p-3">
          <p className="text-sm font-semibold">De China a tu bodega</p>
          <p className="mb-2 text-xs text-muted-foreground">Por unidad, {numeroCorto(datos.formulario.cantidad, 2)} u</p>
          <dl className="space-y-1.5 text-sm">
            {lineas.map(({ etiqueta, valor }) => (
              <div key={etiqueta} className="flex justify-between gap-3">
                <dt className="text-muted-foreground">{etiqueta}</dt>
                <dd className={valor === null ? "text-yellow-800 dark:text-yellow-200" : "font-medium"}>{valor === null ? "No incluido" : pesos(valor)}</dd>
              </div>
            ))}
            <div className="flex justify-between gap-3 border-t border-border pt-2 font-semibold">
              <dt>{puestoEn(datos)}</dt><dd>{pesos(datos.totales.unitario_cop)}</dd>
            </div>
          </dl>
        </div>
      )}
    </div>
  );
}

export function NotaPrecio() {
  return <p className="text-[11px] text-muted-foreground">Zarpi no vende ni garantiza el precio: es la oferta de la importadora.</p>;
}
