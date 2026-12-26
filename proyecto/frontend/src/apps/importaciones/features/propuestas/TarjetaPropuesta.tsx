import type { ReactNode } from "react";
import { BadgeCheck, Clock, TrendingDown } from "lucide-react";
import { clsx } from "clsx";

import { resolveApiUrl } from "@/services/api-client";
import type { BackendEmpresaPropuesta, BackendPropuesta } from "@/services/business.service";
import { Avatar, Card } from "@shared/ui/design-system";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { estaVencida, fechaCorta, leerPropuesta } from "./calculo";
import { PrecioEnBodega, QueIncluye } from "./PrecioBodega";
import { entregaDePropuesta, leerCondicionesPropuesta, PrecioPropuesta } from "./presentacion";

/**
 * Una propuesta en la lista del comprador: lo primero es el precio por unidad
 * puesto en su bodega. Las insignias salen de comparar las que llegan allá con
 * todo incluido. Vencida, se ve apagada.
 */

/** El promedio se muestra desde 3 valoraciones; antes, «Sin valoraciones aún» (punto 10). */
export function calificacionEmpresa(empresa: BackendEmpresaPropuesta | null | undefined): string {
  const { total_resenas = 0, calificacion_promedio = 0 } = empresa ?? {};
  return total_resenas >= 3 ? `★ ${calificacion_promedio.toFixed(1).replace(".", ",")} (${total_resenas})` : "Sin valoraciones aún";
}

export function valoracionDe(empresa: BackendEmpresaPropuesta | null | undefined): string {
  const { pedidos_entregados = 0 } = empresa ?? {};
  const respuesta = empresa?.confianza?.tasa_respuesta_pct;
  return [
    calificacionEmpresa(empresa),
    pedidos_entregados > 0 && `${pedidos_entregados} ${pedidos_entregados === 1 ? "operación" : "operaciones"}`,
    respuesta != null && `responde el ${respuesta} %`,
  ].filter(Boolean).join(" · ");
}

export function estadoDePropuesta(p: BackendPropuesta): { texto: string; clase: string } {
  if (p.estado === "aceptada") return { texto: "Conectada", clase: "bg-green-50 text-green-700 dark:bg-green-500/15 dark:text-green-300" };
  if (p.estado === "rechazada") return { texto: "No elegida", clase: "bg-muted text-muted-foreground" };
  if (p.preaceptada_por_solicitante) return { texto: "Elegida, por confirmar", clase: "bg-yellow-50 text-yellow-700 dark:bg-yellow-500/15 dark:text-yellow-300" };
  return { texto: "Recibida", clase: "bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300" };
}

function Insignia({ icono, children }: { icono: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-md bg-green-50 px-2 py-1 text-xs font-semibold text-green-700 dark:bg-green-500/15 dark:text-green-300 [&>svg]:h-3.5 [&>svg]:w-3.5">
      {icono}{children}
    </span>
  );
}

/** «Esta propuesta venció el 20 dic. El precio puede haber cambiado.» */
export function textoVencida(hasta: string): string {
  return `Esta propuesta venció el ${fechaCorta(hasta, false)}. El precio puede haber cambiado.`;
}

export function TarjetaPropuesta({ propuesta: p, empresa, menorPrecio, llegaPrimero, acciones, children }: {
  propuesta: BackendPropuesta; empresa: string; menorPrecio: boolean; llegaPrimero: boolean;
  acciones: ReactNode; children?: ReactNode;
}) {
  const datos = leerPropuesta(p.condiciones_adicionales);
  const vencida = datos !== null && estaVencida(datos) && p.estado === "pendiente" && !p.preaceptada_por_solicitante;
  const estado = estadoDePropuesta(p);
  const foto = datos?.formulario.fotos?.[0];
  const anterior = datos ? null : leerCondicionesPropuesta(p.condiciones_adicionales);
  return (
    <Card padding="md" className="flex flex-col gap-3">
      <div className="flex items-start gap-3">
        {foto
          ? <ImagenArchivo src={foto} alt="Foto del producto ofrecido" className="h-16 w-16 flex-shrink-0 rounded-lg" />
          : <Avatar initials={empresa.slice(0, 2).toUpperCase()} size="xl" color="bg-slate-600" src={p.empresa?.logo_url ? resolveApiUrl(p.empresa.logo_url) : undefined} variant="logo" />}
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1 font-semibold">
            <span className="truncate">{empresa}</span>
            {p.empresa?.verificado && <BadgeCheck className="h-4 w-4 flex-shrink-0 text-green-600" aria-label="Verificada" />}
          </p>
          <p className="text-xs text-muted-foreground">{valoracionDe(p.empresa)}</p>
          <div className="mt-1 flex flex-wrap gap-1">
            <span className={clsx("rounded px-2 py-0.5 text-xs font-medium", estado.clase)}>{estado.texto}</span>
            {(p.revisiones ?? 0) > 0 && <span className="rounded bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">Versión {(p.revisiones ?? 0) + 1}</span>}
          </div>
        </div>
      </div>

      <div className={clsx("space-y-3", vencida && "opacity-50")}>
        {datos ? <><PrecioEnBodega datos={datos} /><QueIncluye datos={datos} /></> : (
          <div className="space-y-1 text-sm">
            <PrecioPropuesta propuesta={p} tamano="base" />
            <p>{entregaDePropuesta(p).larga} {p.tiempo_estimado_entrega}</p>
            {[anterior?.descripcion, anterior?.ventajas, anterior?.detalles.join(" · ")].filter(Boolean).map((t) => <p key={t} className="text-xs text-muted-foreground">{t}</p>)}
          </div>
        )}
        {datos?.formulario.es_alternativa && (
          <p className="text-sm text-yellow-800 dark:text-yellow-200"><strong>Alternativa similar.</strong> {datos.formulario.que_cambia}</p>
        )}
      </div>
      {(menorPrecio || llegaPrimero) && !vencida && (
        <div className="flex flex-wrap gap-1.5">
          {menorPrecio && <Insignia icono={<TrendingDown />}>Menor precio en bodega</Insignia>}
          {llegaPrimero && <Insignia icono={<Clock />}>Llega primero</Insignia>}
        </div>
      )}
      {vencida && <p className="text-sm text-yellow-800 dark:text-yellow-200">{textoVencida(datos.vigencia_hasta)}</p>}
      {children}
      <div className="mt-auto flex flex-wrap gap-2 pt-1">{acciones}</div>
    </Card>
  );
}
