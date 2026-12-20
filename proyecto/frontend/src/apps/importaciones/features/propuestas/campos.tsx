import type { ReactNode } from "react";
import { clsx } from "clsx";

/** Piezas del formulario de la propuesta, compartidas entre sus secciones. */

export const CLASE_INPUT =
  "h-10 w-full rounded-lg border border-border bg-background px-3 text-sm outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20 dark:focus:border-accent dark:focus:ring-accent/20";

export function Seccion({ numero, titulo, children }: { numero: number; titulo: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-border bg-card p-5">
      <h2 className="mb-4 flex items-center gap-2.5 text-sm font-semibold">
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary dark:bg-accent/15 dark:text-accent">
          {numero}
        </span>
        {titulo}
      </h2>
      <div className="space-y-4">{children}</div>
    </section>
  );
}

export function Opcion({ activa, onClick, titulo, detalle }: { activa: boolean; onClick: () => void; titulo: string; detalle?: string }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={activa}
      onClick={onClick}
      className={clsx(
        "flex-1 rounded-lg border px-3 py-2.5 text-left transition-colors",
        activa
          ? "border-primary bg-primary/5 ring-1 ring-primary/30 dark:border-accent dark:bg-accent/10 dark:ring-accent/30"
          : "border-border hover:bg-muted/50",
      )}
    >
      <span className={clsx("block text-sm font-medium", activa && "text-primary dark:text-accent")}>{titulo}</span>
      {detalle && <span className="mt-0.5 block text-xs text-muted-foreground">{detalle}</span>}
    </button>
  );
}

export function Etiqueta({ texto, children, ayuda }: { texto: string; children: ReactNode; ayuda?: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-muted-foreground">{texto}</span>
      {children}
      {ayuda && <span className="mt-1 block text-xs text-muted-foreground">{ayuda}</span>}
    </label>
  );
}

export function ConPrefijo({ prefijo, children }: { prefijo: string; children: ReactNode }) {
  return (
    <div className="relative">
      <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">{prefijo}</span>
      <div className="[&_input]:pl-11">{children}</div>
    </div>
  );
}

export function Aviso({ children }: { children: ReactNode }) {
  return <p role="alert" className="mt-1 text-xs text-destructive">{children}</p>;
}
