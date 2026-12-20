import { Layers } from "lucide-react";

import type { ReferenciaExtra } from "@/types/quote";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { safeHttpUrl } from "@/utils/safe-url";

/**
 * Las otras referencias de una solicitud (bloque 1, punto 7), tal como las pidió
 * el comprador. La primera es el producto de siempre; esta lista va debajo.
 */
export function ListaReferencias({ referencias, primera, className }: {
  referencias?: ReferenciaExtra[];
  /** «Botella de vidrio 1 L · 650 u», la primera referencia. */
  primera: string;
  className?: string;
}) {
  if (!referencias?.length) return null;
  return (
    <div className={className}>
      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Layers className="h-3.5 w-3.5" />{referencias.length + 1} referencias · una sola operación
      </p>
      <ol className="mt-2 divide-y divide-border rounded-lg border border-border">
        <li className="flex items-center gap-3 px-3 py-2 text-sm"><span className="w-5 text-xs text-muted-foreground">1</span>{primera}</li>
        {referencias.map((r, i) => {
          const enlace = safeHttpUrl(r.enlace ?? "");
          return (
            <li key={r.id} className="flex items-start gap-3 px-3 py-2 text-sm">
              <span className="w-5 pt-0.5 text-xs text-muted-foreground">{i + 2}</span>
              {r.fotos[0] && <ImagenArchivo src={r.fotos[0]} alt="" className="h-10 w-10 flex-shrink-0 rounded-md border border-border object-cover" />}
              <div className="min-w-0 flex-1">
                <p className="font-medium">{r.nombre} · {r.cantidad.toLocaleString("es-CO")} u</p>
                {r.descripcion && <p className="text-xs text-muted-foreground">{r.descripcion}</p>}
                {enlace && <a href={enlace} target="_blank" rel="noreferrer" className="break-all text-xs text-primary hover:underline dark:text-accent">{enlace}</a>}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
