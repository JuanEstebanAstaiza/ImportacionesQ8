import { useState } from "react";
import { Columns3 } from "lucide-react";

import { Button } from "@shared/ui/design-system";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@shared/ui/kit/dialog";
import { fechaHora } from "@apps/importaciones/flujo/formato";
import { Etiqueta } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import type { Parametros, Propuesta } from "@apps/importaciones/flujo/tipos";
import { CabeceraEmpresa, SelloVerificada, filasPropuesta, textoOperaciones } from "./comun";

/**
 * C3 · Propuestas de una solicitud, en orden de llegada (el backend las manda
 * así y aquí nunca se reordenan). La comparación usa las mismas filas para todas.
 */

export function TarjetaPropuesta({
  propuesta,
  orden,
  parametros,
  marca,
  puedeElegir,
  onVer,
  onElegir,
}: {
  propuesta: Propuesta;
  orden: number;
  parametros?: Parametros;
  /** «Elegida» o «En espera» cuando ya hay una elección. */
  marca?: "elegida" | "en_espera" | null;
  puedeElegir: boolean;
  onVer: () => void;
  onElegir: () => void;
}) {
  const filas = filasPropuesta(propuesta, parametros);
  return (
    <article className="flex flex-col rounded-lg border border-border bg-card p-4">
      <div className="flex items-start justify-between gap-2">
        <CabeceraEmpresa empresa={propuesta.empresa} />
        {marca === "elegida" && <Etiqueta texto="Elegida" tono="espera" />}
        {marca === "en_espera" && <Etiqueta texto="En espera" tono="cerrado" />}
      </div>
      <p className="mt-2 text-xs text-muted-foreground">
        Propuesta {orden} · llegó el {fechaHora(propuesta.enviada_en)}
        {propuesta.version > 1 && ` · versión ${propuesta.version}`}
      </p>
      <dl className="mt-3 divide-y divide-border border-t border-border">
        {filas.filter((f) => f.clave !== "unitario" && f.clave !== "cantidad").map((f) => (
          <div key={f.clave} className="flex justify-between gap-4 py-1.5 text-sm">
            <dt className="text-muted-foreground">{f.etiqueta}</dt>
            <dd className="text-right">{f.valor}</dd>
          </div>
        ))}
      </dl>
      {!propuesta.datos && (
        <p className="mt-2 text-xs text-muted-foreground">Propuesta enviada con el formato anterior: ábrela para ver sus condiciones.</p>
      )}
      <div className="mt-auto flex gap-2 pt-4">
        <Button variant="secondary" size="sm" className="flex-1" onClick={onVer}>Ver completa</Button>
        {puedeElegir && (
          <Button variant="ghost" size="sm" className="flex-1 border border-foreground/60 text-foreground" onClick={onElegir}>
            Elegir esta
          </Button>
        )}
      </div>
    </article>
  );
}

export function BotonComparar({ propuestas, parametros }: { propuestas: Propuesta[]; parametros?: Parametros }) {
  const [abierto, setAbierto] = useState(false);
  if (propuestas.length < 2) return null;
  const columnas = propuestas.map((p) => ({ p, filas: filasPropuesta(p, parametros) }));
  const etiquetas = columnas[0].filas.map((f) => ({ clave: f.clave, etiqueta: f.etiqueta }));

  return (
    <>
      <Button variant="secondary" size="sm" icon={<Columns3 className="h-4 w-4" />} onClick={() => setAbierto(true)}>
        Comparar
      </Button>
      <Dialog open={abierto} onOpenChange={setAbierto}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>Comparar propuestas</DialogTitle>
            <DialogDescription>Las mismas filas para todas, en el orden en que llegaron. Todo en pesos.</DialogDescription>
          </DialogHeader>
          <div className="-mx-2 overflow-x-auto px-2">
            <table className="w-full min-w-[520px] border-collapse text-sm">
              <thead>
                <tr>
                  <th className="w-40 border-b border-border p-2 text-left text-xs font-medium text-muted-foreground" />
                  {columnas.map(({ p }, i) => (
                    <th key={p.id} className="border-b border-border p-2 text-left align-top font-semibold">
                      <span className="block text-xs font-normal text-muted-foreground">Propuesta {i + 1}</span>
                      {p.empresa.nombre}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="border-b border-border p-2 text-xs text-muted-foreground">Ciudad</td>
                  {columnas.map(({ p }) => <td key={p.id} className="border-b border-border p-2">{p.empresa.ciudad || "—"}</td>)}
                </tr>
                <tr>
                  <td className="border-b border-border p-2 text-xs text-muted-foreground">En Zarpi</td>
                  {columnas.map(({ p }) => (
                    <td key={p.id} className="border-b border-border p-2">
                      <div className="flex flex-col items-start gap-1">
                        {p.empresa.verificada && <SelloVerificada />}
                        <span className="text-xs text-muted-foreground">{textoOperaciones(p.empresa.operaciones_entregadas)}</span>
                      </div>
                    </td>
                  ))}
                </tr>
                {etiquetas.map(({ clave, etiqueta }) => (
                  <tr key={clave}>
                    <td className="border-b border-border p-2 align-top text-xs text-muted-foreground">{etiqueta}</td>
                    {columnas.map(({ p, filas }) => (
                      <td key={p.id} className="border-b border-border p-2 align-top">{filas.find((f) => f.clave === clave)?.valor ?? "—"}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
