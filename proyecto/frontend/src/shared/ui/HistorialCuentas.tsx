import type { CambioDeCuenta } from "@/services/cuentas.service";
import { Card } from "@shared/ui/design-system";

const ACCIONES: Record<string, string> = {
  pedida: "Cambio pedido",
  verificada: "Cuenta verificada por Zarpi",
  rechazada: "Cuenta no aprobada",
  detenida: "Cambio detenido",
  cancelada: "Cambio cancelado",
  bloqueada: "Cambio frenado",
  principal: "Cuenta principal elegida",
};

const fechaHora = (valor: string) => new Date(valor).toLocaleString("es-CO", {
  timeZone: "America/Bogota", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit",
});

/** Quién cambió qué cuenta y cuándo. Solo lectura: nadie puede borrarlo. */
export function HistorialCuentas({ cambios, titulo = "Historial de cambios" }: { cambios: CambioDeCuenta[]; titulo?: string }) {
  return (
    <Card padding="md" className="space-y-3">
      <div>
        <h3 className="font-semibold">{titulo}</h3>
        <p className="text-xs text-muted-foreground">Nadie puede borrarlo ni editarlo.</p>
      </div>
      {cambios.length === 0 ? <p className="text-sm text-muted-foreground">Todavía no hay cambios.</p> : (
        <ol className="divide-y divide-border">
          {cambios.map((c) => (
            <li key={c.id} className="grid gap-1 py-3 text-sm first:pt-0 last:pb-0 sm:grid-cols-[1fr_auto] sm:gap-4">
              <div className="min-w-0">
                <p className="font-medium">{ACCIONES[c.accion] ?? c.accion}{c.quien ? <span className="font-normal text-muted-foreground"> · {c.quien}</span> : null}</p>
                {(c.antes || c.despues) && <p className="text-muted-foreground">{[c.antes, c.despues].filter(Boolean).join(" → ")}</p>}
                {c.nota && <p className="break-words text-muted-foreground">Nota: {c.nota}</p>}
              </div>
              <div className="text-xs text-muted-foreground sm:text-right">
                <p>{fechaHora(c.fecha)}</p>
                <p>{[c.dispositivo, c.ip].filter(Boolean).join(" · ")}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
