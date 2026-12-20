import { useEffect, useState } from "react";
import { History, Loader2 } from "lucide-react";
import { clsx } from "clsx";

import { Button } from "@shared/ui/design-system";
import { Modal } from "@shared/ui/kit/Modal";
import { businessService, type PropuestaVersion } from "@/services/business.service";
import { formatFechaColombia } from "@/utils/format";
import { ESTADOS_HITO_PAGO, leerPropuesta, pesos, resumenEmpaque, resumenEntrega, textoDias } from "@apps/importaciones/features/propuestas/calculo";

/**
 * Historial de versiones de una propuesta: la actual y cada versión anterior a
 * una edición, con lo que cambió respecto de la versión previa. Lo ven el
 * comprador, la empresa que la envió y el admin; las condiciones llegan ya
 * proyectadas por rol desde el backend.
 */

interface Resumen {
  /** Formulario nuevo (COP con IVA) o propuesta antigua en USD. */
  v2: boolean;
  total: string;
  unitario: string;
  tiempo: string;
  cantidad: string;
  producto: string;
  empaque: string;
  minimo: string;
  entrega: string;
  pagos: string;
  vigencia: string;
  nota: string;
}

const ETIQUETAS: Record<Exclude<keyof Resumen, "v2">, string> = {
  total: "Total con IVA",
  unitario: "Precio por unidad",
  tiempo: "Tiempo de entrega",
  cantidad: "Cantidad",
  producto: "Producto",
  empaque: "Empaque",
  minimo: "Mínimo del proveedor",
  entrega: "Entrega",
  pagos: "Pagos",
  vigencia: "Válida hasta",
  nota: "Nota",
};

function resumir(v: PropuestaVersion): Resumen {
  const datos = leerPropuesta(v.condiciones_adicionales);
  if (!datos) {
    return {
      v2: false,
      total: v.precio_ofrecido_usd != null ? `USD ${v.precio_ofrecido_usd.toLocaleString("es-CO")}` : "—",
      unitario: "—",
      tiempo: v.tiempo_estimado_entrega || "—",
      cantidad: v.cantidad != null ? v.cantidad.toLocaleString("es-CO") : "—",
      producto: "—",
      empaque: "—",
      minimo: "—",
      entrega: "—",
      pagos: "—",
      vigencia: "—",
      nota: v.condiciones_adicionales && !v.condiciones_adicionales.trim().startsWith("{") ? v.condiciones_adicionales : "",
    };
  }
  const f = datos.formulario;
  const empaque = resumenEmpaque(datos);
  const etapa = (valor: string) => ESTADOS_HITO_PAGO.find((e) => e.value === valor)?.label ?? valor;
  return {
    v2: true,
    total: pesos(datos.totales.total_cop),
    unitario: pesos(datos.totales.unitario_cop),
    tiempo: v.tiempo_estimado_entrega || textoDias(f),
    cantidad: (v.cantidad ?? f.cantidad).toLocaleString("es-CO"),
    producto: [
      f.es_alternativa == null ? "" : f.es_alternativa ? `Alternativa similar: ${f.que_cambia}` : "El mismo de la referencia",
      f.fotos?.length ? `${f.fotos.length} fotos` : "",
    ].filter(Boolean).join(" · ") || "—",
    empaque: empaque ? `${empaque.total} (${empaque.caja})` : "—",
    minimo: empaque?.minimo ?? "—",
    entrega: resumenEntrega(f),
    pagos: (f.hitos_pago ?? []).map((h) => `${h.porcentaje} % ${etapa(h.estado_condicion).toLowerCase()}`).join(" · ") || "—",
    vigencia: new Date(`${datos.vigencia_hasta}T12:00:00`).toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric" }),
    nota: f.nota || "",
  };
}

function etiqueta(clave: keyof typeof ETIQUETAS, resumen: Resumen): string {
  return clave === "total" && !resumen.v2 ? "Precio ofrecido" : ETIQUETAS[clave];
}

function cambiosEntre(nueva: Resumen, anterior: Resumen): Array<[string, string, string]> {
  return (Object.keys(ETIQUETAS) as Array<keyof typeof ETIQUETAS>)
    .filter((clave) => nueva[clave] !== anterior[clave])
    .map((clave) => [etiqueta(clave, nueva), anterior[clave] || "—", nueva[clave] || "—"]);
}

export function VersionesPropuesta({ propuestaId, version, className }: { propuestaId: string; version: number; className?: string }) {
  const [abierto, setAbierto] = useState(false);
  const [versiones, setVersiones] = useState<PropuestaVersion[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!abierto || versiones) return;
    let vigente = true;
    businessService.listProposalVersions(propuestaId)
      .then((datos) => { if (vigente) setVersiones(datos); })
      .catch((e) => { if (vigente) setError(e instanceof Error ? e.message : "No se pudieron cargar las versiones."); });
    return () => { vigente = false; };
  }, [abierto, versiones, propuestaId]);

  // Solo tiene sentido si hubo ediciones después del envío.
  if (version <= 1) return null;
  const resumenes = versiones?.map(resumir) ?? [];

  return (
    <>
      <Button variant="ghost" size="sm" icon={<History className="h-3.5 w-3.5" />} className={className} onClick={() => setAbierto(true)}>
        Ver versiones anteriores
      </Button>
      <Modal open={abierto} onClose={() => setAbierto(false)} title="Versiones de la propuesta" width="max-w-2xl">
        {error ? <p className="text-sm text-destructive">{error}</p> : !versiones ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Cargando versiones…</p>
        ) : (
          <ol className="space-y-3">
            {versiones.map((v, i) => {
              const resumen = resumenes[i];
              const anterior = resumenes[i + 1];
              const cambios = anterior ? cambiosEntre(resumen, anterior) : [];
              return (
                <li key={v.version} className={clsx("rounded-xl border p-3", v.actual ? "border-primary/40 dark:border-accent/40" : "border-border")}>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold">Versión {v.version}</p>
                    {v.actual && <span className="rounded bg-sky-50 px-2 py-0.5 text-xs font-medium text-sky-700">Actual</span>}
                    {v.elegida && <span className="rounded bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">Elegida</span>}
                    <span className="text-xs text-muted-foreground">
                      {v.vigente_desde ? `Desde ${formatFechaColombia(v.vigente_desde)}` : ""}
                      {v.vigente_hasta ? ` hasta ${formatFechaColombia(v.vigente_hasta)}` : ""}
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-4">
                    {(["total", "unitario", "tiempo", "cantidad"] as const).map((clave) => (
                      <div key={clave}><p className="text-muted-foreground">{etiqueta(clave, resumen)}</p><p className="font-medium">{resumen[clave]}</p></div>
                    ))}
                  </div>
                  {anterior && (
                    cambios.length ? (
                      <ul className="mt-2 space-y-0.5 border-t border-border/60 pt-2 text-xs">
                        <li className="font-medium">Qué cambió frente a la versión {versiones[i + 1].version}:</li>
                        {cambios.map(([etiqueta, antes, ahora]) => (
                          <li key={etiqueta}><span className="text-muted-foreground">{etiqueta}:</span> <span className="line-through">{antes}</span> → {ahora}</li>
                        ))}
                      </ul>
                    ) : <p className="mt-2 border-t border-border/60 pt-2 text-xs text-muted-foreground">Sin cambios visibles frente a la versión {versiones[i + 1].version}.</p>
                  )}
                </li>
              );
            })}
          </ol>
        )}
        {versiones && versiones.length < version && (
          <p className="mt-3 text-xs text-muted-foreground">
            {version - versiones.length === 1 ? "Una versión anterior no quedó guardada" : `${version - versiones.length} versiones anteriores no quedaron guardadas`}: se editaron antes de que Zarpi guardara el historial de cambios.
          </p>
        )}
      </Modal>
    </>
  );
}
