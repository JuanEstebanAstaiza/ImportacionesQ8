import { Ban, Layers } from "lucide-react";
import { clsx } from "clsx";

import type { ReferenciaExtra } from "@/types/quote";
import { resolveApiUrl } from "@/services/api-client";
import {
  calcularEmpaque, enteroDeCampo, leerNumero, numeroCorto, numeroEnCampo, pesos, referenciaCotizada, textoEmpaque,
  type ConceptoIncluido, type IvaPct, type ReferenciaPropuesta, type TotalesPropuestaLeidos,
} from "./calculo";
import { Aviso, CLASE_INPUT, Etiqueta, Opcion } from "./campos";

/**
 * Las otras referencias de la solicitud (bloque 1, punto 7). Cada una con su
 * cantidad, su precio por unidad puesto en la bodega y su empaque, o «No la
 * trabajo» con el motivo, que el comprador ve. La primera referencia es la de
 * «Precio» arriba; el total de la propuesta es la suma.
 */

const LADO_MAXIMO_CM = 300;
const PESO_MAXIMO_KG = 10_000;

export interface ReferenciaEscrita {
  ref_id: string;
  nombre: string;
  noLaTrabajo: boolean;
  motivo: string;
  cantidad: string;
  precio: string;
  unidades: string;
  largo: string;
  ancho: string;
  alto: string;
  peso: string;
}

export function referenciasIniciales(de: ReferenciaExtra[] | undefined, previas?: ReferenciaPropuesta[] | null): ReferenciaEscrita[] {
  const campo = (n: number | null | undefined, decimales = 1) => (n ? numeroCorto(n, decimales) : "");
  return (de ?? []).map((r) => {
    const p = previas?.find((x) => x.ref_id === r.id);
    return {
      ref_id: r.id, nombre: r.nombre, noLaTrabajo: Boolean(p?.no_la_trabajo), motivo: p?.motivo ?? "",
      cantidad: numeroEnCampo(p?.cantidad_cotizada ?? p?.cantidad ?? r.cantidad), precio: numeroEnCampo(p?.precio_unidad ?? null),
      unidades: campo(p?.unidades_por_caja, 0), largo: campo(p?.caja_largo_cm), ancho: campo(p?.caja_ancho_cm),
      alto: campo(p?.caja_alto_cm), peso: campo(p?.caja_peso_kg),
    };
  });
}

function unDecimal(texto: string, maximo: number): number | null {
  const n = leerNumero(texto);
  return n > 0 && n <= maximo ? Math.round(n * 10) / 10 || null : null;
}

/** Lo que se envía y lo primero que falta para enviar. */
export function leerReferencias(escritas: ReferenciaEscrita[]): { referencias: ReferenciaPropuesta[]; falta: string | null } {
  let falta: string | null = null;
  const referencias = escritas.map((r): ReferenciaPropuesta => {
    if (r.noLaTrabajo) {
      if (r.motivo.trim().length < 5) falta ??= `Explica por qué no trabajas «${r.nombre}».`;
      return { ref_id: r.ref_id, nombre: r.nombre, no_la_trabajo: true, motivo: r.motivo.trim() || null };
    }
    const leida: ReferenciaPropuesta = {
      ref_id: r.ref_id, nombre: r.nombre, no_la_trabajo: false, cantidad: enteroDeCampo(r.cantidad), precio_unidad: enteroDeCampo(r.precio),
      unidades_por_caja: enteroDeCampo(r.unidades), caja_largo_cm: unDecimal(r.largo, LADO_MAXIMO_CM),
      caja_ancho_cm: unDecimal(r.ancho, LADO_MAXIMO_CM), caja_alto_cm: unDecimal(r.alto, LADO_MAXIMO_CM),
      caja_peso_kg: unDecimal(r.peso, PESO_MAXIMO_KG),
    };
    if (!leida.cantidad || !leida.precio_unidad) falta ??= `Escribe la cantidad y el precio de «${r.nombre}».`;
    else if (!leida.unidades_por_caja || !leida.caja_largo_cm || !leida.caja_ancho_cm || !leida.caja_alto_cm) {
      falta ??= `Completa el empaque de «${r.nombre}»: unidades por caja y medidas.`;
    }
    return leida;
  });
  return { referencias, falta };
}

type Props = {
  solicitud: ReferenciaExtra[];
  valor: ReferenciaEscrita[];
  onCambio: (valor: ReferenciaEscrita[]) => void;
  incluye: ConceptoIncluido[];
  iva: IvaPct;
  /** Los de toda la propuesta, para mostrar el total. */
  totales: TotalesPropuestaLeidos;
  /** El nombre y la cantidad de la primera referencia. */
  principal: { nombre: string; cantidad: number };
  revisar: boolean;
  falta: string | null;
};

export function SeccionReferencias({ solicitud, valor, onCambio, incluye, iva, totales, principal, revisar, falta }: Props) {
  const cambiar = (i: number, cambio: Partial<ReferenciaEscrita>) => onCambio(valor.map((r, j) => (j === i ? { ...r, ...cambio } : r)));
  const { referencias } = leerReferencias(valor);
  const ivaDe = (precio: number) => (incluye.includes("iva") ? Math.round((precio * iva) / 100) : 0);
  const numerico = (texto: string) => texto.replace(/[^\d.,]/g, "");

  return (
    <section className="rounded-xl border border-border bg-card p-5">
      <h2 className="flex items-center gap-2 text-sm font-semibold">
        <Layers className="h-4 w-4 text-primary dark:text-accent" />
        Las otras {valor.length === 1 ? "referencia" : `${valor.length} referencias`} de la solicitud
      </h2>
      <p className="mt-1 text-xs text-muted-foreground">
        Todo va en un solo envío: un total, un anticipo y una factura. Arriba cotizaste «{principal.nombre}». Si no cotizas
        alguna, márcala «No la trabajo» y explica por qué: el comprador lo ve.
      </p>

      <div className="mt-4 space-y-3">
        {valor.map((r, i) => {
          const pedida = solicitud.find((s) => s.id === r.ref_id);
          const foto = pedida?.fotos?.[0];
          const leida = referencias[i];
          const unidad = leida.precio_unidad ? leida.precio_unidad + ivaDe(leida.precio_unidad) : 0;
          const empaque = !r.noLaTrabajo && leida.cantidad ? calcularEmpaque({ ...leida, cantidad: leida.cantidad }) : null;
          return (
            <div key={r.ref_id} className={clsx("rounded-lg border p-3", r.noLaTrabajo ? "border-dashed border-border bg-muted/30" : "border-border")}>
              <div className="flex items-start gap-3">
                {foto
                  ? <img src={resolveApiUrl(foto)} alt="" className="h-12 w-12 flex-shrink-0 rounded-md border border-border object-cover" />
                  : <div className="h-12 w-12 flex-shrink-0 rounded-md bg-muted" />}
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold">{r.nombre}</p>
                  <p className="text-xs text-muted-foreground">
                    Pidió {pedida?.cantidad ? `${numeroCorto(pedida.cantidad)} u` : "—"}
                    {pedida?.enlace && <> · <a href={pedida.enlace} target="_blank" rel="noreferrer" className="text-primary hover:underline dark:text-accent">ver enlace</a></>}
                  </p>
                  {pedida?.descripcion && <p className="mt-0.5 text-xs text-muted-foreground">{pedida.descripcion}</p>}
                </div>
              </div>
              <div className="mt-3 flex gap-2 sm:w-80" role="radiogroup" aria-label={`¿Cotizas ${r.nombre}?`}>
                <Opcion activa={!r.noLaTrabajo} onClick={() => cambiar(i, { noLaTrabajo: false })} titulo="La cotizo" />
                <Opcion activa={r.noLaTrabajo} onClick={() => cambiar(i, { noLaTrabajo: true })} titulo="No la trabajo" />
              </div>

              {r.noLaTrabajo ? (
                <div className="mt-3">
                  <Etiqueta texto="¿Por qué no la trabajas?" ayuda="Lo ve el comprador. Sin teléfonos, correos ni enlaces.">
                    <input className={CLASE_INPUT} maxLength={300} value={r.motivo} onChange={(e) => cambiar(i, { motivo: e.target.value })}
                      placeholder="No tenemos proveedor de este material" />
                  </Etiqueta>
                  {revisar && r.motivo.trim().length < 5 && <Aviso>Explica por qué no la trabajas.</Aviso>}
                </div>
              ) : (
                <div className="mt-3 space-y-3">
                  <div className="grid gap-3 sm:grid-cols-3">
                    <Etiqueta texto="Cantidad">
                      <input className={CLASE_INPUT} inputMode="numeric" value={r.cantidad} onChange={(e) => cambiar(i, { cantidad: numerico(e.target.value) })} />
                    </Etiqueta>
                    <Etiqueta texto="Precio c/u sin IVA" ayuda="Puesto en la bodega del comprador.">
                      <input className={CLASE_INPUT} inputMode="numeric" value={r.precio} onChange={(e) => cambiar(i, { precio: numerico(e.target.value) })} placeholder="$ 9.160" />
                    </Etiqueta>
                    <div className="text-sm">
                      <p className="text-xs text-muted-foreground">{incluye.includes("iva") ? "Con IVA" : "Por unidad"}</p>
                      <p className="mt-1 font-medium">{unidad ? `${pesos(unidad)} c/u` : "—"}</p>
                      <p className="text-xs text-muted-foreground">{unidad && leida.cantidad ? `Total ${pesos(unidad * leida.cantidad)}` : ""}</p>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                    <Etiqueta texto="Unidades por caja">
                      <input className={CLASE_INPUT} inputMode="numeric" value={r.unidades} onChange={(e) => cambiar(i, { unidades: numerico(e.target.value) })} />
                    </Etiqueta>
                    <Etiqueta texto="Largo cm"><input className={CLASE_INPUT} inputMode="decimal" value={r.largo} onChange={(e) => cambiar(i, { largo: numerico(e.target.value) })} /></Etiqueta>
                    <Etiqueta texto="Ancho cm"><input className={CLASE_INPUT} inputMode="decimal" value={r.ancho} onChange={(e) => cambiar(i, { ancho: numerico(e.target.value) })} /></Etiqueta>
                    <Etiqueta texto="Alto cm"><input className={CLASE_INPUT} inputMode="decimal" value={r.alto} onChange={(e) => cambiar(i, { alto: numerico(e.target.value) })} /></Etiqueta>
                    <Etiqueta texto="Peso kg (opcional)"><input className={CLASE_INPUT} inputMode="decimal" value={r.peso} onChange={(e) => cambiar(i, { peso: numerico(e.target.value) })} /></Etiqueta>
                  </div>
                  {empaque && <p className="text-xs text-muted-foreground">{textoEmpaque(empaque)}</p>}
                  {revisar && !referenciaCotizada(leida) && <Aviso>Escribe la cantidad y el precio.</Aviso>}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <dl className="mt-4 space-y-1 border-t border-border pt-3 text-sm">
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">{principal.nombre} · {numeroCorto(principal.cantidad)} u</dt>
          <dd>{pesos(totales.principal_total_cop ?? totales.total_cop)}</dd>
        </div>
        {(totales.referencias ?? []).map((t) => (
          <div key={t.ref_id} className="flex justify-between gap-3">
            <dt className="text-muted-foreground">{valor.find((r) => r.ref_id === t.ref_id)?.nombre} · {numeroCorto(t.cantidad)} u</dt>
            <dd>{pesos(t.total_cop)}</dd>
          </div>
        ))}
        {valor.filter((r) => r.noLaTrabajo).map((r) => (
          <div key={r.ref_id} className="flex justify-between gap-3 text-muted-foreground">
            <dt className="flex items-center gap-1.5"><Ban className="h-3.5 w-3.5" />{r.nombre}</dt><dd>No la cotizas</dd>
          </div>
        ))}
        <div className="flex justify-between gap-3 border-t border-border pt-2 font-semibold">
          <dt>Total de la propuesta</dt><dd>{pesos(totales.total_cop)}</dd>
        </div>
      </dl>
      {revisar && falta && <Aviso>{falta}</Aviso>}
    </section>
  );
}
