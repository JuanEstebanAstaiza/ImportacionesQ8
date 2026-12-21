import { Building2, ChevronRight, Tag } from "lucide-react";

import type { LegalPage } from "@shared/legal/types";
import { CLASE_ENLACE, MarcoEntrada, TituloEntrada } from "./MarcoEntrada";

/** «Zarpi para empresas»: lleva al registro ya elegido. Maquila no sale mientras su módulo esté apagado. */
export function PuertaEmpresas({ onImportadora, onLotes, onMaquila, onEntrar, onInicio, onPolicy }: {
  onImportadora: () => void;
  /** Sin él, Liquidaciones está apagado y no se ofrece. */
  onLotes?: () => void;
  onMaquila?: () => void;
  onEntrar: () => void;
  onInicio: () => void;
  onPolicy: (page: LegalPage) => void;
}) {
  const opciones = [
    { titulo: "Soy importadora", texto: "Recibe solicitudes y envía propuestas. Verificamos tu empresa antes.", icono: Building2, ir: onImportadora },
    { titulo: "Tengo inventario para liquidar", texto: "Publica lotes con descuento en Liquidaciones.", icono: Tag, ir: onLotes },
    { titulo: "Tengo una maquila", texto: "Fabrica marcas de otros en tu taller o planta.", icono: Building2, ir: onMaquila },
  ].filter((o) => o.ir);
  return (
    <MarcoEntrada onInicio={onInicio} onPolicy={onPolicy}>
      <TituloEntrada titulo="Zarpi para empresas">Elige qué quieres hacer.</TituloEntrada>
      <div className="space-y-3">
        {opciones.map(({ titulo, texto, icono: Icono, ir }) => (
          <button key={titulo} type="button" onClick={ir}
            className="flex w-full items-start gap-3 rounded-xl border border-border p-4 text-left transition-colors hover:border-primary/50 hover:bg-primary/5 dark:hover:border-accent/50 dark:hover:bg-accent/10">
            <Icono className="mt-0.5 h-5 w-5 shrink-0 text-primary dark:text-accent" />
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold">{titulo}</span>
              <span className="mt-0.5 block text-sm text-muted-foreground">{texto}</span>
            </span>
            <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
          </button>
        ))}
      </div>
      <p className="mt-6 text-center text-sm text-muted-foreground">
        ¿Ya tienes cuenta? <button type="button" onClick={onEntrar} className={CLASE_ENLACE}>Entra aquí</button>
      </p>
    </MarcoEntrada>
  );
}
