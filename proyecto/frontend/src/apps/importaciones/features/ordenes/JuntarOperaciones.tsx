import { useCallback, useEffect, useState } from "react";
import { Check, Layers, Loader2 } from "lucide-react";
import { clsx } from "clsx";
import { toast } from "sonner";

import { Button, Card } from "@shared/ui/design-system";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { mensajeError } from "@apps/importaciones/features/catalogos/comun";
import { pesos } from "@apps/importaciones/features/propuestas/calculo";
import { ESTADO_UNION, juntarService, type GrupoCandidatas, type UnionOperacion } from "./juntar";

/** Operaciones › Juntar (importadora): propuestas aceptadas del mismo comprador, antes del anticipo. */
export function JuntarOperaciones({ onVerOperacion }: { onVerOperacion: (id: string) => void }) {
  const [grupos, setGrupos] = useState<GrupoCandidatas[] | null>(null);
  const [uniones, setUniones] = useState<UnionOperacion[]>([]);
  const [elegidas, setElegidas] = useState<string[]>([]);
  const [enviando, setEnviando] = useState(false);
  const [ventana, confirmar] = useConfirmacion();

  const cargar = useCallback(async () => {
    try {
      const datos = await juntarService.candidatas();
      setGrupos(datos.grupos);
      setUniones(datos.uniones);
    } catch (e) {
      toast.error(mensajeError(e, "No pudimos cargar las operaciones."));
      setGrupos([]);
    }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);

  const grupoElegido = grupos?.find((g) => g.ordenes.some((o) => elegidas.includes(o.id)));
  const total = grupoElegido?.ordenes.filter((o) => elegidas.includes(o.id)).reduce((s, o) => s + (o.total_cop ?? 0), 0) ?? 0;

  function alternar(id: string, solicitanteId: string) {
    setElegidas((actual) => {
      // Solo del mismo comprador: elegir en otro grupo empieza de nuevo.
      const mismoGrupo = grupos?.find((g) => g.solicitante_id === solicitanteId)?.ordenes.map((o) => o.id) ?? [];
      const base = actual.filter((x) => mismoGrupo.includes(x));
      return base.includes(id) ? base.filter((x) => x !== id) : [...base, id];
    });
  }

  async function proponer() {
    if (!grupoElegido) return;
    const ok = await confirmar({
      titulo: `¿Propones juntar ${elegidas.length} operaciones?`,
      descripcion: <>
        <p>{grupoElegido.comprador ?? "El comprador"} las verá como una sola: un total de {pesos(total)} COP, un anticipo, un embarque y una factura.</p>
        <p>Se juntan solo si el comprador acepta, antes de pagar el anticipo.</p>
      </>,
      confirmar: "Proponer",
      irreversible: false,
    });
    if (!ok) return;
    setEnviando(true);
    try {
      await juntarService.proponer(elegidas);
      toast.success("Le enviamos la propuesta al comprador.");
      setElegidas([]);
      await cargar();
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo proponer. Intenta de nuevo."));
    } finally {
      setEnviando(false);
    }
  }

  async function retirar(union: UnionOperacion) {
    try {
      await juntarService.retirar(union.id);
      toast.success("Retiraste la propuesta.");
      await cargar();
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo retirar."));
    }
  }

  if (grupos === null) return <div className="flex justify-center py-16"><Loader2 className="w-5 h-5 animate-spin text-muted-foreground" /></div>;

  const pendientes = uniones.filter((u) => u.estado === "pendiente");
  const anteriores = uniones.filter((u) => u.estado !== "pendiente").slice(0, 10);

  return (
    <div className="space-y-5 max-w-3xl">
      {ventana}
      <p className="text-sm text-muted-foreground">
        Junta propuestas aceptadas del mismo comprador en una sola operación: un total, un anticipo, un embarque y una factura.
        Solo antes del anticipo, y el comprador confirma.
      </p>

      {pendientes.length > 0 && (
        <Card padding="md">
          <h2 className="text-sm font-semibold mb-3">Esperando al comprador</h2>
          <div className="space-y-3">{pendientes.map((u) => (
            <div key={u.id} className="flex flex-col sm:flex-row sm:items-center gap-2 justify-between">
              <div className="min-w-0">
                <p className="text-sm font-medium">{u.ordenes.map((o) => o.codigo).join(" + ")}</p>
                <p className="text-xs text-muted-foreground">{u.comprador} · {u.vista_previa ? `${pesos(u.vista_previa.total_cop)} COP` : "Revisa las operaciones"}</p>
              </div>
              <Button variant="secondary" size="sm" onClick={() => void retirar(u)}>Retirar</Button>
            </div>
          ))}</div>
        </Card>
      )}

      {grupos.length === 0 ? (
        <Card padding="lg" className="border-dashed">
          <div className="flex flex-col items-center text-center py-6 gap-2">
            <Layers className="w-9 h-9 text-muted-foreground/40" />
            <p className="font-medium">No hay operaciones para juntar</p>
            <p className="text-sm text-muted-foreground">Aparecen aquí las operaciones aceptadas que todavía no tienen el anticipo.</p>
          </div>
        </Card>
      ) : grupos.map((g) => (
        <Card key={g.solicitante_id} padding="md">
          <h2 className="text-sm font-semibold">Propuestas aceptadas de {g.comprador ?? "un comprador"}</h2>
          <div className="mt-3 space-y-2">{g.ordenes.map((o) => {
            const marcada = elegidas.includes(o.id);
            return (
              <button key={o.id} type="button" disabled={!o.se_puede} onClick={() => alternar(o.id, g.solicitante_id)}
                aria-pressed={marcada}
                className={clsx("w-full text-left rounded-xl border px-3 py-2.5 flex items-start gap-3 transition-colors",
                  o.se_puede ? "border-border hover:border-primary/60" : "border-border/60 opacity-70 cursor-not-allowed",
                  marcada && "border-primary bg-primary/5 dark:border-accent dark:bg-accent/10")}>
                <span className={clsx("mt-0.5 w-4 h-4 shrink-0 rounded border flex items-center justify-center",
                  marcada ? "bg-primary border-primary text-primary-foreground dark:bg-accent dark:border-accent dark:text-accent-foreground" : "border-muted-foreground/50")}>
                  {marcada && <Check className="w-3 h-3" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium">{o.codigo} · {o.producto ?? o.cotizacion_codigo}</span>
                  <span className="block text-xs text-muted-foreground">
                    {o.cotizacion_codigo}{o.total_cop != null && ` · ${pesos(o.total_cop)} COP`}
                  </span>
                  {o.motivo && <span className="block text-xs text-amber-600 dark:text-amber-400 mt-0.5">{o.motivo}</span>}
                </span>
                <span className={clsx("text-xs shrink-0", o.se_puede ? "text-muted-foreground" : "text-amber-600 dark:text-amber-400")}>
                  {o.se_puede ? "Se puede" : "No se puede"}
                </span>
              </button>
            );
          })}</div>
          {grupoElegido?.solicitante_id === g.solicitante_id && (
            <div className="mt-4 pt-3 border-t border-border flex flex-col sm:flex-row sm:items-center gap-3 justify-between">
              <p className="text-sm">{elegidas.length} operaciones · <span className="font-semibold">{pesos(total)} COP</span></p>
              <Button disabled={elegidas.length < 2 || enviando} onClick={() => void proponer()}
                icon={enviando ? <Loader2 className="w-4 h-4 animate-spin" /> : <Layers className="w-4 h-4" />}>
                {elegidas.length < 2 ? "Elige al menos dos" : "Proponer operación conjunta"}
              </Button>
            </div>
          )}
          <p className="text-xs text-muted-foreground mt-3">El comprador debe aceptar juntarlas antes de pagar el anticipo.</p>
        </Card>
      ))}

      {anteriores.length > 0 && (
        <Card padding="md">
          <h2 className="text-sm font-semibold mb-3">Anteriores</h2>
          <div className="space-y-2">{anteriores.map((u) => (
            <div key={u.id} className="flex items-center justify-between gap-2 text-sm">
              <span className="min-w-0 truncate">{u.ordenes.map((o) => o.codigo).join(" + ")} · {u.comprador}</span>
              {u.estado === "confirmada"
                ? <button type="button" className="text-xs font-medium text-primary dark:text-accent shrink-0" onClick={() => onVerOperacion(u.orden_base_id)}>Ver operación</button>
                : <span className="text-xs text-muted-foreground shrink-0" title={u.motivo ?? undefined}>{ESTADO_UNION[u.estado]}</span>}
            </div>
          ))}</div>
        </Card>
      )}
    </div>
  );
}
