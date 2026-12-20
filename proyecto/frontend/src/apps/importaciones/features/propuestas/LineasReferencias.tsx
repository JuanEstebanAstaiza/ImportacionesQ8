import { Ban } from "lucide-react";

import { numeroCorto, pesos, type DatosPropuesta } from "./calculo";

/**
 * Una línea por referencia (bloque 1, punto 7): cantidad y total de cada una.
 * Las que la importadora no trabaja se ven apagadas, con su motivo, y no cuentan
 * en el total.
 */

export function tieneReferencias(d: DatosPropuesta | null | undefined): boolean {
  return Boolean(d?.formulario.referencias?.length);
}

/** «la tapa de bambú» o «2 referencias»: lo que la importadora no cotiza. */
export function sinCotizar(d: DatosPropuesta | null | undefined): string | null {
  const fuera = (d?.formulario.referencias ?? []).filter((r) => r.no_la_trabajo);
  if (!fuera.length) return null;
  return fuera.length === 1 ? `«${fuera[0].nombre ?? "una referencia"}»` : `${fuera.length} referencias`;
}

export function LineasReferencias({ datos: d, conMotivo = true }: { datos: DatosPropuesta; conMotivo?: boolean }) {
  const f = d.formulario;
  const t = d.totales;
  const referencias = f.referencias ?? [];
  if (!referencias.length) return null;
  const totalDe = (id: string) => t.referencias?.find((x) => x.ref_id === id);
  return (
    <dl className="space-y-1.5 text-sm">
      <div className="flex justify-between gap-3">
        <dt className="min-w-0 text-muted-foreground">{f.nombre_principal ?? "Referencia 1"} · {numeroCorto(f.cantidad)} u</dt>
        <dd className="flex-shrink-0 font-semibold">{pesos(t.principal_total_cop ?? 0)}</dd>
      </div>
      {referencias.map((r) => {
        const total = totalDe(r.ref_id);
        if (r.no_la_trabajo || !total) {
          return (
            <div key={r.ref_id} className="text-muted-foreground/70">
              <div className="flex justify-between gap-3">
                <dt className="flex min-w-0 items-center gap-1.5 line-through decoration-muted-foreground/40"><Ban className="h-3.5 w-3.5 flex-shrink-0 no-underline" />{r.nombre}</dt>
                <dd className="flex-shrink-0 text-xs">No la cotiza</dd>
              </div>
              {conMotivo && r.motivo && <p className="pl-5 text-xs">{r.motivo}</p>}
            </div>
          );
        }
        return (
          <div key={r.ref_id} className="flex justify-between gap-3">
            <dt className="min-w-0 text-muted-foreground">{r.nombre} · {numeroCorto(total.cantidad)} u</dt>
            <dd className="flex-shrink-0 font-semibold">{pesos(total.total_cop)}</dd>
          </div>
        );
      })}
    </dl>
  );
}
