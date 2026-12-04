import type { ReactNode } from "react";
import { clsx } from "clsx";
import { toast } from "sonner";
import { AlertCircle, FileText, Loader2 } from "lucide-react";

import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { aFecha, mensajeError } from "@apps/importaciones/flujo/formato";

/**
 * Piezas visuales compartidas por las pantallas comunes (Conexión, Operación) y
 * las del equipo de Zarpi. Aspecto Zarpi: bordes finos, radio de 8 px y el
 * amarillo reservado a la acción principal (`Button variant="acento"`).
 */

export function Tarjeta({ titulo, accion, children, className }: {
  titulo?: ReactNode;
  accion?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={clsx("rounded-lg border border-border bg-white p-4 shadow-sm sm:p-5", className)}>
      {(titulo || accion) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {titulo && <h2 className="text-sm font-semibold text-foreground">{titulo}</h2>}
          {accion}
        </div>
      )}
      {children}
    </section>
  );
}

export function Dato({ etiqueta, children, className }: { etiqueta: string; children: ReactNode; className?: string }) {
  return (
    <div className={clsx("min-w-0", className)}>
      <p className="text-xs text-muted-foreground">{etiqueta}</p>
      <div className="mt-0.5 break-words text-sm text-foreground">{children}</div>
    </div>
  );
}

export function Cargando({ texto = "Cargando…" }: { texto?: string }) {
  return (
    <p className="flex items-center gap-2 px-1 py-6 text-sm text-muted-foreground">
      <Loader2 className="h-4 w-4 animate-spin" /> {texto}
    </p>
  );
}

export function Aviso({ children, tono = "info", className }: { children: ReactNode; tono?: "info" | "alerta" | "error"; className?: string }) {
  return (
    <div
      className={clsx(
        "flex items-start gap-2 rounded-lg border px-3 py-2.5 text-sm",
        tono === "info" && "border-border bg-muted/50 text-foreground",
        tono === "alerta" && "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200",
        tono === "error" && "border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-200",
        className,
      )}
    >
      <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** Abre un archivo del backend con la sesión (los enlaces directos llegan sin token). */
export async function abrirArchivo(url: string | null | undefined, nombre?: string) {
  const r = await abrirArchivoEnPestana(url, nombre);
  if (!r.ok) toast.error(r.motivo || "No se pudo abrir el archivo");
}

export function BotonArchivo({ url, nombre, children, className }: { url: string | null | undefined; nombre?: string; children: ReactNode; className?: string }) {
  if (!url) return null;
  return (
    <button
      type="button"
      onClick={() => void abrirArchivo(url, nombre)}
      className={clsx("inline-flex items-center gap-1.5 text-sm font-medium text-primary underline-offset-2 hover:underline dark:text-accent", className)}
    >
      <FileText className="h-4 w-4 flex-shrink-0" />
      <span className="truncate">{children}</span>
    </button>
  );
}

/** Enlace de WhatsApp: los celulares colombianos de 10 dígitos llevan el 57 delante. */
export function enlaceWhatsapp(numero: string | null | undefined): string | null {
  if (!numero) return null;
  let digitos = numero.replace(/\D/g, "");
  if (!digitos) return null;
  if (digitos.length === 10 && digitos.startsWith("3")) digitos = `57${digitos}`;
  return `https://wa.me/${digitos}`;
}

/** «hace 5 min», «hace 3 h», «hace 2 d». Fechas del backend en UTC sin zona. */
export function haceCuanto(iso: string | null | undefined, ahora = Date.now()): string {
  const d = aFecha(iso);
  if (!d) return "";
  const min = Math.max(Math.floor((ahora - d.getTime()) / 60000), 0);
  if (min < 1) return "hace un momento";
  if (min < 60) return `hace ${min} min`;
  const h = Math.floor(min / 60);
  if (h < 24) return `hace ${h} h`;
  const dias = Math.floor(h / 24);
  return `hace ${dias} ${dias === 1 ? "día" : "días"}`;
}

/** El error de la API va tal cual (el backend lo escribe en español). */
export function avisarError(error: unknown, porDefecto?: string) {
  toast.error(mensajeError(error, porDefecto));
}

/** Estado 403/404 de una consulta. */
export function estadoHttp(error: unknown): number | null {
  const s = (error as { status?: unknown } | null)?.status;
  return typeof s === "number" ? s : null;
}
