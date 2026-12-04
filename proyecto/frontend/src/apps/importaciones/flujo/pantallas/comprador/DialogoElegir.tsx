import { useState } from "react";
import { CalendarClock, HandCoins, Hourglass, UserRoundCheck } from "lucide-react";
import { clsx } from "clsx";
import { toast } from "sonner";

import { Button } from "@shared/ui/design-system";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@shared/ui/kit/dialog";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useParametros } from "@apps/importaciones/flujo/useFlujo";
import { MOTIVOS_ELECCION, mensajeError, pesos } from "@apps/importaciones/flujo/formato";
import type { MotivoEleccion, Propuesta, Solicitud } from "@apps/importaciones/flujo/tipos";
import { leerPropuesta, textoEntrega } from "./comun";

/**
 * C5 · Confirmación previa a elegir una propuesta. La usan la lista de
 * propuestas (C3) y la propuesta completa (C4).
 */
export function DialogoElegir({
  propuesta,
  abierto,
  onCambiar,
  onElegida,
}: {
  propuesta: Propuesta | null;
  abierto: boolean;
  onCambiar: (abierto: boolean) => void;
  onElegida?: (solicitud: Solicitud) => void;
}) {
  const { data: parametros } = useParametros();
  const [motivo, setMotivo] = useState<MotivoEleccion | null>(null);
  const [detalle, setDetalle] = useState("");
  const elegir = useAccion(
    (args: { id: string; motivo?: MotivoEleccion; detalle?: string }) => flujoService.elegir(args.id, args.motivo, args.detalle),
    (solicitud) => {
      toast.success("Elegiste la propuesta. Te avisamos por correo cuando la importadora confirme.");
      onCambiar(false);
      setMotivo(null);
      setDetalle("");
      onElegida?.(solicitud);
    },
  );

  if (!propuesta) return null;
  const l = leerPropuesta(propuesta, parametros);
  const dias = parametros?.dias_confirmar ?? 2;
  const nombre = propuesta.empresa.nombre;

  return (
    <Dialog open={abierto} onOpenChange={(v) => { if (!elegir.isPending) { onCambiar(v); elegir.reset(); } }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Elegir la propuesta de {nombre}</DialogTitle>
          <DialogDescription>Antes de confirmar, esto es lo que pasa al elegir.</DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-muted/40 p-3 text-sm">
          <div>
            <p className="text-xs text-muted-foreground">Total con IVA</p>
            <p className="font-semibold">{pesos(l.total)}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Entrega</p>
            <p>{textoEntrega(l.f)}</p>
            {l.f?.lugar_entrega && <p className="text-xs text-muted-foreground">{l.f.lugar_entrega}</p>}
          </div>
          <div className="col-span-2 text-xs text-muted-foreground">Eliges la versión {propuesta.version} de esta propuesta.</div>
        </div>

        <ul className="space-y-3 text-sm">
          <li className="flex gap-3">
            <CalendarClock className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
            <span>
              {nombre} tiene <strong>{dias} {dias === 1 ? "día hábil" : "días hábiles"}</strong> para confirmar. Confirmar no tiene ningún costo para ti.
            </span>
          </li>
          <li className="flex gap-3">
            <UserRoundCheck className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
            <span>Cuando confirme, se abre la Conexión: los dos ven sus datos de contacto.</span>
          </li>
          <li className="flex gap-3">
            <HandCoins className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
            <span>
              Elegir no es pagar. Le pagas directo a la importadora, por etapas, y el dinero nunca pasa por Zarpi.
            </span>
          </li>
          <li className="flex gap-3">
            <Hourglass className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
            <span>
              Si tienes otra propuesta, queda en espera mientras esté vigente. Si {nombre} no confirma a tiempo, la elección se cancela sola y puedes elegir otra.
            </span>
          </li>
        </ul>

        <fieldset>
          <legend className="mb-2 text-sm font-medium">¿Por qué la eliges? <span className="font-normal text-muted-foreground">(opcional)</span></legend>
          <div className="flex flex-wrap gap-2">
            {MOTIVOS_ELECCION.map((m) => (
              <button
                key={m.valor}
                type="button"
                onClick={() => setMotivo(motivo === m.valor ? null : m.valor)}
                className={clsx(
                  "rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors",
                  motivo === m.valor ? "border-foreground bg-foreground text-background" : "border-border hover:bg-muted",
                )}
              >
                {m.texto}
              </button>
            ))}
          </div>
          {motivo === "otro" && (
            <textarea
              value={detalle}
              onChange={(e) => setDetalle(e.target.value)}
              maxLength={500}
              rows={2}
              placeholder="Cuéntanos brevemente"
              className="mt-2 w-full resize-none rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
            />
          )}
        </fieldset>

        {elegir.error && <p className="text-sm text-destructive">{mensajeError(elegir.error)}</p>}

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="secondary" onClick={() => onCambiar(false)} disabled={elegir.isPending}>Cancelar</Button>
          <Button
            variant="acento"
            loading={elegir.isPending}
            onClick={() => elegir.mutate({ id: propuesta.id, motivo: motivo ?? undefined, detalle: motivo === "otro" && detalle.trim() ? detalle.trim() : undefined })}
          >
            Elegir esta propuesta
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
