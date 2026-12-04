import { clsx } from "clsx";

import { CLASE_TONO, ESTADO_EMPRESA, ESTADO_PUBLICO, type Tono } from "@apps/importaciones/flujo/formato";
import type { EstadoParaEmpresa, EstadoPublico } from "@apps/importaciones/flujo/tipos";

/** Etiqueta de estado con el mismo aspecto en todo el flujo. */
export function Etiqueta({ texto, tono, className }: { texto: string; tono: Tono; className?: string }) {
  return (
    <span className={clsx("inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium", CLASE_TONO[tono], className)}>
      {texto}
    </span>
  );
}

export function EstadoSolicitud({ estado, className }: { estado: EstadoPublico; className?: string }) {
  const e = ESTADO_PUBLICO[estado] ?? { texto: estado, tono: "cerrado" as Tono };
  return <Etiqueta texto={e.texto} tono={e.tono} className={className} />;
}

export function EstadoParaMi({ estado, className }: { estado: EstadoParaEmpresa; className?: string }) {
  const e = ESTADO_EMPRESA[estado] ?? { texto: estado, tono: "cerrado" as Tono };
  return <Etiqueta texto={e.texto} tono={e.tono} className={className} />;
}
