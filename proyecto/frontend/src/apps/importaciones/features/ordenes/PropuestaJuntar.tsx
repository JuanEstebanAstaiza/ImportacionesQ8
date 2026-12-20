import { useCallback, useEffect, useState } from "react";
import { Layers, Link2, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button, Card } from "@shared/ui/design-system";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { mensajeError } from "@apps/importaciones/features/catalogos/comun";
import { numeroCorto, pesos } from "@apps/importaciones/features/propuestas/calculo";
import { juntarService, type OperacionResumida, type UnionOperacion } from "./juntar";

/**
 * Lo que el comprador ve cuando la importadora propone juntar operaciones: las líneas,
 * el total y el anticipo de la operación conjunta, con «Juntar» y «Prefiero no».
 * `ordenId` limita a las propuestas que incluyen esa operación.
 */
export function PropuestasJuntar({ ordenId, onJuntadas }: { ordenId?: string; onJuntadas?: (ordenId: string) => void }) {
  const [uniones, setUniones] = useState<UnionOperacion[]>([]);
  const [ocupada, setOcupada] = useState<string | null>(null);
  const [ventana, confirmar] = useConfirmacion();

  const cargar = useCallback(async () => {
    try {
      setUniones(await juntarService.pendientes());
    } catch {
      setUniones([]);
    }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);

  const visibles = uniones.filter((u) => !ordenId || u.ordenes.some((o) => o.id === ordenId));
  if (!visibles.length) return null;

  async function juntar(u: UnionOperacion) {
    const ok = await confirmar({
      titulo: "¿Juntas estas operaciones?",
      descripcion: <p>Quedan en {u.ordenes[0]?.codigo}: un total de {pesos(u.vista_previa?.total_cop)} COP y un solo anticipo. Las demás se cierran y quedan enlazadas.</p>,
      confirmar: "Sí, juntar",
    });
    if (!ok) return;
    setOcupada(u.id);
    try {
      const r = await juntarService.confirmar(u.id);
      toast.success(`Listo: todo quedó en ${u.ordenes[0]?.codigo}.`);
      await cargar();
      onJuntadas?.(r.orden_id);
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo juntar. Intenta de nuevo."));
      await cargar();
    } finally {
      setOcupada(null);
    }
  }

  async function rechazar(u: UnionOperacion) {
    const ok = await confirmar({ titulo: "¿Prefieres seguir con operaciones separadas?", confirmar: "Sí, separadas", irreversible: false });
    if (!ok) return;
    setOcupada(u.id);
    try {
      await juntarService.rechazar(u.id);
      toast.success("Siguen por separado.");
      await cargar();
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo responder."));
    } finally {
      setOcupada(null);
    }
  }

  return (
    <div className="space-y-3">
      {ventana}
      {visibles.map((u) => {
        const v = u.vista_previa;
        return (
          <Card key={u.id} padding="md" className="border-primary/40 dark:border-accent/40">
            <div className="flex items-start gap-3">
              <Layers className="w-5 h-5 mt-0.5 shrink-0 text-primary dark:text-accent" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">{u.empresa ?? "La importadora"} propone juntar {u.ordenes.map((o) => o.codigo).join(" y ")}</p>
                <p className="text-xs text-muted-foreground mt-0.5">Una sola operación: un total, un anticipo, un embarque y una factura. Decide antes de pagar el anticipo.</p>
                {v ? (
                  <dl className="mt-3 space-y-1.5 text-sm">
                    {v.lineas.map((l, i) => (
                      <div key={i} className="flex justify-between gap-3"><dt className="text-muted-foreground min-w-0">{l.nombre} · {numeroCorto(l.cantidad, 2)} u</dt><dd className="shrink-0">{pesos(l.total_cop)}</dd></div>
                    ))}
                    <div className="flex justify-between gap-3 pt-1.5 border-t border-border font-semibold"><dt>Total</dt><dd>{pesos(v.total_cop)} COP</dd></div>
                    {v.anticipo_cop != null && <div className="flex justify-between gap-3 text-xs"><dt className="text-muted-foreground">Anticipo {v.anticipo_pct} %</dt><dd>{pesos(v.anticipo_cop)}</dd></div>}
                    <div className="flex justify-between gap-3 text-xs"><dt className="text-muted-foreground">Llega</dt><dd className="text-right">{v.tiempo}</dd></div>
                  </dl>
                ) : <p className="text-xs text-amber-600 dark:text-amber-400 mt-2">Una de las operaciones cambió. Si la juntas, te diremos qué pasó.</p>}
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button size="sm" disabled={ocupada === u.id} onClick={() => void juntar(u)}
                    icon={ocupada === u.id ? <Loader2 className="w-4 h-4 animate-spin" /> : undefined}>Juntar</Button>
                  <Button size="sm" variant="secondary" disabled={ocupada === u.id} onClick={() => void rechazar(u)}>Prefiero separadas</Button>
                </div>
              </div>
            </div>
          </Card>
        );
      })}
    </div>
  );
}

/** En la operación que quedó: las solicitudes que se juntaron en ella. */
export function SolicitudesUnidas({ ordenId }: { ordenId: string }) {
  const [unidas, setUnidas] = useState<OperacionResumida[]>([]);
  useEffect(() => {
    let vivo = true;
    juntarService.unidasA(ordenId).then((r) => { if (vivo) setUnidas(r); }).catch(() => undefined);
    return () => { vivo = false; };
  }, [ordenId]);
  if (!unidas.length) return null;
  return (
    <div className="mt-2 flex items-start gap-2 text-xs text-muted-foreground">
      <Link2 className="w-3.5 h-3.5 mt-0.5 shrink-0" />
      <span>También incluye {unidas.map((u) => `${u.cotizacion_codigo} (antes ${u.codigo})`).join(", ")}.</span>
    </div>
  );
}
