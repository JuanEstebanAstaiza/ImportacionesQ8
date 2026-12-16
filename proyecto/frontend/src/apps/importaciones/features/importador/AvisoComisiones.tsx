import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { clsx } from "clsx";

import { irARuta } from "@/app/rutas";
import { comisionesService, type AvisoComision } from "@/services/comisiones.service";
import { formatFechaColombia } from "@/utils/format";
import { Button } from "@shared/ui/design-system";

const COP = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });

/** En el Dashboard: la comisión vencida (frena las operaciones nuevas) o por vencer. */
export function AvisoComisiones() {
  const [aviso, setAviso] = useState<AvisoComision | null>(null);

  useEffect(() => {
    comisionesService.aviso().then((r) => setAviso(r.aviso)).catch(() => undefined);
  }, []);

  if (!aviso) return null;
  const varias = aviso.cantidad > 1;
  const monto = COP.format(aviso.total_cop);
  return (
    <div
      role="alert"
      className={clsx(
        "flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4",
        aviso.vencida
          ? "border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-200"
          : "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200",
      )}
    >
      <div className="flex min-w-0 items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 flex-shrink-0" />
        <div className="text-sm">
          <p className="font-semibold">
            {aviso.vencida
              ? varias ? `Tienes ${aviso.cantidad} comisiones vencidas por ${monto}` : `Tienes una comisión vencida de ${monto}`
              : varias ? `Tienes ${aviso.cantidad} comisiones por vencer por ${monto}` : `Tienes una comisión de ${monto} por vencer`}
          </p>
          <p>
            {aviso.vencida
              ? `${varias ? "La primera vencía" : "Vencía"} el ${formatFechaColombia(aviso.vence_en)}. Mientras no registremos el pago, no puedes crear operaciones nuevas.`
              : `${varias ? "La primera vence" : "Vence"} el ${formatFechaColombia(aviso.vence_en)}. ${varias ? "Págalas" : "Págala"} a tiempo para seguir creando operaciones.`}
          </p>
        </div>
      </div>
      <Button variant="secondary" size="sm" onClick={() => irARuta("/empresa/cuenta-zarpi")}>Ir a Mi cuenta con Zarpi</Button>
    </div>
  );
}
