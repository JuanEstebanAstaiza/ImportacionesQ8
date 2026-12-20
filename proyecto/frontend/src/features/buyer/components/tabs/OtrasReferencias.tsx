import { Plus, Trash2, X } from "lucide-react";
import { toast } from "sonner";

import type { ModoCantidad } from "@/utils/formatos";
import type { ReferenciaExtra } from "@/types/quote";
import { toApiPath } from "@/services/api-client";
import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";

/**
 * «Agregar otra referencia» en la nueva solicitud (bloque 1, punto 7): botella,
 * tapa y caja del mismo proveedor van en una sola solicitud y llegan en una sola
 * operación. La primera referencia es la de arriba; aquí van hasta 9 más.
 */

export const REFERENCIAS_MAXIMAS = 10;
const FOTOS_POR_REFERENCIA = 5;

export interface OtraReferencia {
  id: string;
  nombre: string;
  cantidad: string;
  fotos: string[];
  enlace: string;
  descripcion: string;
}

const nuevoId = () => Math.random().toString(36).slice(2, 10);

export function otraReferenciaVacia(): OtraReferencia {
  return { id: nuevoId(), nombre: "", cantidad: "", fotos: [], enlace: "", descripcion: "" };
}

export function otrasDesdeSolicitud(refs: ReferenciaExtra[] | undefined): OtraReferencia[] {
  return (refs ?? []).map((r) => ({
    id: r.id, nombre: r.nombre, cantidad: String(r.cantidad), fotos: r.fotos ?? [], enlace: r.enlace ?? "", descripcion: r.descripcion ?? "",
  }));
}

/** Lo primero que le falta a las otras referencias, o null. */
export function errorOtrasReferencias(otras: OtraReferencia[], modo: ModoCantidad): string | null {
  if (!otras.length) return null;
  if (modo === "presupuesto") return "Con varias referencias, escribe la cantidad de cada una en lugar del presupuesto.";
  for (const [i, r] of otras.entries()) {
    const n = i + 2;
    if (!r.nombre.trim()) return `Escribe qué producto es la referencia ${n}.`;
    const cantidad = Number(r.cantidad);
    if (!(cantidad > 0) || !Number.isInteger(cantidad)) return `Escribe la cantidad de «${r.nombre.trim()}» en unidades enteras.`;
    if (!r.fotos.length && !r.enlace.trim()) return `Muestra «${r.nombre.trim()}»: agrega una foto o un enlace.`;
  }
  return null;
}

export function otrasParaEnviar(otras: OtraReferencia[]): ReferenciaExtra[] {
  return otras.map((r) => ({
    id: r.id, nombre: r.nombre.trim(), cantidad: Number(r.cantidad), fotos: r.fotos,
    enlace: r.enlace.trim() || null, descripcion: r.descripcion.trim() || null,
  }));
}

const CLASE = "h-10 w-full rounded-lg border border-border bg-background px-3 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary/20 dark:focus:border-accent dark:focus:ring-accent/20";

export function OtrasReferencias({ valor, onCambio, primera }: {
  valor: OtraReferencia[];
  onCambio: (valor: OtraReferencia[]) => void;
  /** El nombre de la primera referencia, la de arriba. */
  primera: string;
}) {
  const cambiar = (i: number, cambio: Partial<OtraReferencia>) => onCambio(valor.map((r, j) => (j === i ? { ...r, ...cambio } : r)));
  const total = valor.length + 1;
  const lleno = total >= REFERENCIAS_MAXIMAS;

  return (
    <div className="space-y-3 border-t border-border pt-4">
      <div>
        <p className="text-sm font-medium">Referencias <span className="font-normal text-muted-foreground">{total} de {REFERENCIAS_MAXIMAS}</span></p>
        {valor.length > 0 && <p className="text-xs text-muted-foreground">Todo llega en una sola operación.</p>}
      </div>
      {valor.length > 0 && (
        <p className="rounded-lg bg-muted/40 px-3 py-2 text-sm"><span className="text-muted-foreground">1.</span> {primera.trim() || "La de arriba"}</p>
      )}
      {valor.map((r, i) => (
        <div key={r.id} className="space-y-3 rounded-lg border border-border p-3">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-medium">Referencia {i + 2}</p>
            <button type="button" aria-label={`Quitar la referencia ${i + 2}`} onClick={() => onCambio(valor.filter((_, j) => j !== i))}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-destructive">
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
          <div className="grid gap-3 sm:grid-cols-[1fr_9rem]">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium">Qué producto es</span>
              <input className={CLASE} maxLength={255} value={r.nombre} placeholder="Ej. Tapa de bambú" onChange={(e) => cambiar(i, { nombre: e.target.value })} />
            </label>
            <label className="block space-y-1.5">
              <span className="text-xs font-medium">Cantidad (unidades)</span>
              <input className={CLASE} inputMode="numeric" value={r.cantidad} placeholder="500"
                onChange={(e) => cambiar(i, { cantidad: e.target.value.replace(/\D/g, "").slice(0, 9) })} />
            </label>
          </div>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium">Cómo es <span className="font-normal text-muted-foreground">(opcional)</span></span>
            <input className={CLASE} maxLength={1000} value={r.descripcion} placeholder="Material, tamaño, color…" onChange={(e) => cambiar(i, { descripcion: e.target.value })} />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            {r.fotos.map((url, k) => (
              <div key={url} className="relative h-14 w-14 overflow-hidden rounded-md border border-border bg-muted">
                <ImagenArchivo src={url} alt={`Foto ${k + 1} de la referencia ${i + 2}`} className="h-full w-full object-cover" />
                <button type="button" aria-label="Quitar foto" onClick={() => cambiar(i, { fotos: r.fotos.filter((f) => f !== url) })}
                  className="absolute right-0.5 top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-black/60 text-white">
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
            {r.fotos.length < FOTOS_POR_REFERENCIA && (
              <DocumentUploadButton label={r.fotos.length ? "Otra foto" : "Subir foto"} origen="cotizacion"
                accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp" multiple maxArchivos={FOTOS_POR_REFERENCIA - r.fotos.length}
                onUploaded={(archivo) => {
                  const url = toApiPath(archivo.storage_url || `/documentos/archivos/${archivo.id}/descargar`);
                  onCambio(valor.map((x) => (x.id === r.id && !x.fotos.includes(url) && x.fotos.length < FOTOS_POR_REFERENCIA
                    ? { ...x, fotos: [...x.fotos, url] } : x)));
                }}
                onError={(mensaje) => toast.error(mensaje)} />
            )}
          </div>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium">Enlace <span className="font-normal text-muted-foreground">(si no tienes foto)</span></span>
            <input className={CLASE} type="url" maxLength={500} value={r.enlace} placeholder="https://…" onChange={(e) => cambiar(i, { enlace: e.target.value })} />
          </label>
        </div>
      ))}
      <button type="button" disabled={lleno} onClick={() => onCambio([...valor, otraReferenciaVacia()])}
        className="flex w-full items-center justify-center gap-2 rounded-lg border border-dashed border-border px-3 py-2.5 text-sm font-medium text-primary transition-colors hover:bg-muted/40 disabled:cursor-not-allowed disabled:text-muted-foreground dark:text-accent">
        <Plus className="h-4 w-4" />Agregar otra referencia (máximo {REFERENCIAS_MAXIMAS})
      </button>
      {lleno && <p className="text-xs text-muted-foreground">Llegaste al máximo de {REFERENCIAS_MAXIMAS} referencias. Crea otra solicitud para las demás.</p>}
      {valor.length === 0 && (
        <p className="text-xs text-muted-foreground">¿Traes varias cosas del mismo proveedor (botella, tapa y caja)? Agrégalas aquí: un solo anticipo, un embarque y una factura.</p>
      )}
    </div>
  );
}
