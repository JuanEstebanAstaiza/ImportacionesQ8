import { useEffect, useState } from "react";
import { clsx } from "clsx";
import { Loader2 } from "lucide-react";

import { InsigniaEstadoOperacion } from "@apps/liquidaciones/features/componentes/Insignias";
import { PanelOperacion } from "@apps/liquidaciones/features/componentes/PanelOperacion";
import { ESTADOS_OPERACION, fechaHora } from "@apps/liquidaciones/features/constantes";
import { useOperaciones } from "@apps/liquidaciones/features/useLiquidaciones";

/**
 * «Mis reservas» (comprador) y «Operaciones» (vendedor): la lista de lotes
 * reservados a la izquierda y la operación elegida a la derecha.
 */
export function OperacionesLotes({
  lado,
  operacionId,
  onElegir,
  onVolver,
  onReportar,
  onIrCatalogo,
}: {
  lado: "comprador" | "vendedor";
  operacionId?: string;
  onElegir: (id: string) => void;
  onVolver?: () => void;
  onReportar?: (referencia: string) => void;
  onIrCatalogo?: () => void;
}) {
  const { data: operaciones, isLoading } = useOperaciones(lado);
  const comprador = lado === "comprador";
  const [mostrarLista, setMostrarLista] = useState(false);

  useEffect(() => {
    if (operacionId) setMostrarLista(false);
  }, [operacionId]);

  // Sin una operación elegida en la URL, se abre la más reciente.
  useEffect(() => {
    if (!operacionId && !mostrarLista && operaciones && operaciones.length > 0) onElegir(operaciones[0].id);
  }, [operacionId, operaciones, onElegir, mostrarLista]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">{comprador ? "Mis reservas" : "Operaciones"}</h1>
        <p className="text-sm text-muted-foreground">
          {comprador ? "Lotes que reservaste. Coordina el pago y la entrega con el vendedor." : "Lotes reservados por compradores. Coordina el pago y la entrega por el chat."}
        </p>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-16 text-sm text-muted-foreground"><Loader2 className="mr-2 h-4 w-4 animate-spin" />Cargando…</div>
      ) : !operaciones || operaciones.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border py-14 text-center">
          <p className="text-sm text-muted-foreground">
            {comprador ? "Aún no has reservado ningún lote." : "Ningún comprador ha reservado tus lotes todavía."}
          </p>
          {comprador && onIrCatalogo && (
            <button type="button" onClick={onIrCatalogo} className="mt-2 text-sm font-medium text-primary hover:underline dark:text-accent">
              Ver oportunidades
            </button>
          )}
        </div>
      ) : (
        <div className="grid min-w-0 gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
          <div className="min-w-0">
            {operacionId&&!mostrarLista&&onVolver&&(
              <button type="button" className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-primary dark:text-accent hover:underline lg:hidden"
                onClick={()=>{setMostrarLista(true);onVolver();}}>
                Volver a mis operaciones
              </button>
            )}
            {operacionId && !mostrarLista && operaciones.length > 1 && (
              <label className="mb-3 block text-sm font-medium lg:hidden">
                Cambiar de operación
                <select
                  value={operacionId}
                  onChange={(event) => onElegir(event.target.value)}
                  className="mt-1 block w-full min-w-0 rounded-lg border border-border bg-white px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 dark:focus-visible:ring-accent/60"
                >
                  {!operaciones.some((op) => op.id === operacionId) && <option value={operacionId}>Operación actual</option>}
                  {operaciones.map((op) => (
                    <option key={op.id} value={op.id}>
                      {op.lote.nombre} · {op.contraparte?.razon_social || "Sin nombre"} · {ESTADOS_OPERACION[op.estado].label} · {fechaHora(op.reservada_en)} · {op.id.slice(0, 8)}
                    </option>
                  ))}
                </select>
              </label>
            )}
          <div className={clsx(operacionId&&!mostrarLista?"hidden lg:block":"block")}>
            <ul className="space-y-1.5">
            {operaciones.map((op) => {
              const activa = op.id === operacionId;
              return (
                <li key={op.id}>
                  <button
                    type="button"
                    onClick={() => {setMostrarLista(false);onElegir(op.id);}}
                    className={clsx(
                      "w-full rounded-lg border px-3 py-2.5 text-left transition",
                      activa ? "border-primary/60 bg-primary/10 dark:border-accent/60 dark:bg-accent/10" : "border-border bg-white hover:border-muted-foreground/30",
                    )}
                  >
                    <p className="line-clamp-2 text-sm font-medium">{op.lote.nombre}</p>
                    <p className="truncate text-xs text-muted-foreground">{op.contraparte?.razon_social}</p>
                    <InsigniaEstadoOperacion estado={op.estado} className="mt-1.5" />
                  </button>
                </li>
              );
            })}
            </ul>
          </div>
          </div>
          <div className={clsx("min-w-0",operacionId&&!mostrarLista?"block":"hidden lg:block")}>
            {operacionId && !mostrarLista && <PanelOperacion key={operacionId} operacionId={operacionId} modo={lado} onReportar={onReportar} />}
          </div>
        </div>
      )}
    </div>
  );
}
