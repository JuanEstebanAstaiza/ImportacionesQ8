import type { ReactNode } from "react";
import { clsx } from "clsx";

import {
  anticipoDe, conceptosFuera, conIva, leerPropuesta, llegaATuBodega, mejoresDe, numeroCorto, puestoEn, textoDias,
  formaPago, incluyeYNo, pagosDe, pesos, textoTiempo, fechaCorta, resumenEmpaque,
  resumenEntrega, textoRegistros, estaVencida, DOCUMENTOS_AL_CLIENTE,
} from "./calculo";
import { sinCotizar } from "./LineasReferencias";
import { NotaPrecio } from "./PrecioBodega";
import { valoracionDe } from "./TarjetaPropuesta";
import type { DatosPropuesta } from "./calculo";
import type { BackendPropuesta } from "@/services/business.service";
import { entregaDePropuesta } from "./presentacion";

type Aspecto =
  | "Versión"
  | "Precio por unidad sin IVA"
  | "Precio por unidad con IVA"
  | "Subtotal"
  | "IVA"
  | "Total"
  | "Empaque"
  | "Entrega"
  | "Tiempo"
  | "Pago"
  | "Incluye"
  | "No incluye"
  | "Permisos"
  | "Supuestos"
  | "Tolerancia"
  | "Seguro"
  | "Cancelación"
  | "Faltantes o daños"
  | "Documentos"
  | "Descargue"
  | "Vigencia"
  | "Responsable operativo"
  | "Agencia"
  | "Verificación"
  | "Calificación"
  | "Operaciones entregadas";

const ASPECTOS: Aspecto[] = [
  "Versión",
  "Precio por unidad sin IVA",
  "Precio por unidad con IVA",
  "Subtotal",
  "IVA",
  "Total",
  "Empaque",
  "Entrega",
  "Tiempo",
  "Pago",
  "Incluye",
  "No incluye",
  "Permisos",
  "Supuestos",
  "Tolerancia",
  "Seguro",
  "Cancelación",
  "Faltantes o daños",
  "Documentos",
  "Descargue",
  "Vigencia",
  "Responsable operativo",
  "Agencia",
  "Verificación",
  "Calificación",
  "Operaciones entregadas",
];

const NO_REGISTRADO = "No registrado en esta propuesta";

function montoHistorico(propuesta: BackendPropuesta): string {
  return `USD ${propuesta.precio_ofrecido_usd.toLocaleString("es-CO")} (formato histórico; sin conversión exacta)`;
}

function datosDe(propuesta: BackendPropuesta): Record<Aspecto, string> {
  const d: DatosPropuesta | null = leerPropuesta(propuesta.condiciones_adicionales);
  if (!d) {
    return {
      "Versión": `Versión ${(propuesta.revisiones ?? 0) + 1}${propuesta.version_elegida ? ` · elegida: ${propuesta.version_elegida}` : ""}`,
      "Precio por unidad sin IVA": NO_REGISTRADO,
      "Precio por unidad con IVA": NO_REGISTRADO,
      "Subtotal": NO_REGISTRADO,
      "IVA": NO_REGISTRADO,
      "Total": montoHistorico(propuesta),
      "Empaque": NO_REGISTRADO,
      "Entrega": entregaDePropuesta(propuesta).larga,
      "Tiempo": propuesta.tiempo_estimado_entrega || NO_REGISTRADO,
      "Pago": NO_REGISTRADO,
      "Incluye": NO_REGISTRADO,
      "No incluye": NO_REGISTRADO,
      "Permisos": NO_REGISTRADO,
      "Supuestos": NO_REGISTRADO,
      "Tolerancia": NO_REGISTRADO,
      "Seguro": NO_REGISTRADO,
      "Cancelación": NO_REGISTRADO,
      "Faltantes o daños": NO_REGISTRADO,
      "Documentos": NO_REGISTRADO,
      "Descargue": NO_REGISTRADO,
      "Vigencia": NO_REGISTRADO,
      "Responsable operativo": NO_REGISTRADO,
      "Agencia": NO_REGISTRADO,
      "Verificación": propuesta.empresa ? (propuesta.empresa.verificado ? "Verificada" : "Sin verificar") : NO_REGISTRADO,
      "Calificación": propuesta.empresa
        ? (propuesta.empresa.total_resenas > 0 ? `${propuesta.empresa.calificacion_promedio.toFixed(1)} (${propuesta.empresa.total_resenas} reseñas)` : "Sin reseñas todavía")
        : NO_REGISTRADO,
      "Operaciones entregadas": propuesta.empresa ? (propuesta.empresa.pedidos_entregados > 0 ? String(propuesta.empresa.pedidos_entregados) : "Sin operaciones todavía") : NO_REGISTRADO,
    };
  }

  const f = d.formulario;
  const t = d.totales;
  const { incluye, noIncluye } = incluyeYNo(d);
  const empaque = resumenEmpaque(d);
  const pago = pagosDe(d).map((x) => `${x.nombre}: ${x.porcentaje} (${pesos(x.monto)}) · ${x.detalle}`).join("; ")
    || formaPago(d.condiciones.forma_pago);
  return {
    "Versión": `Versión ${(propuesta.revisiones ?? 0) + 1}${propuesta.version_elegida ? ` · elegida: ${propuesta.version_elegida}` : ""}`,
    "Precio por unidad sin IVA": t.unitario_sin_iva_cop == null ? NO_REGISTRADO : `${pesos(t.unitario_sin_iva_cop)} COP`,
    "Precio por unidad con IVA": `${pesos(t.unitario_cop)} COP`,
    "Subtotal": `${pesos(t.subtotal_cop)} COP`,
    // Propuestas anteriores al desglose: sin IVA registrado no se muestra «$0».
    "IVA": t.iva_cop == null || (t.iva_cop === 0 && t.unitario_sin_iva_cop == null) ? NO_REGISTRADO : `${pesos(t.iva_cop)} COP`,
    "Total": `${pesos(t.total_cop)} COP`,
    "Empaque": empaque
      ? `${empaque.total} (${empaque.caja})${empaque.minimo ? `. El proveedor vende desde ${empaque.minimo}` : ""}`
      : NO_REGISTRADO,
    "Entrega": resumenEntrega(f),
    "Tiempo": textoTiempo(f),
    "Pago": pago,
    "Incluye": incluye.join(", ") || NO_REGISTRADO,
    "No incluye": noIncluye.join(", ") || "No declara exclusiones",
    "Permisos": textoRegistros(f),
    "Supuestos": d.condiciones.supuestos || NO_REGISTRADO,
    "Tolerancia": `±${d.condiciones.tolerancia_pct} %`,
    "Seguro": d.condiciones.seguro_incluido ? "Incluido" : "No incluido",
    "Cancelación": `Antes de la orden: ${d.condiciones.cancelacion.antes_orden} En fabricación: ${d.condiciones.cancelacion.en_fabricacion} Despachada: ${d.condiciones.cancelacion.despachada}`,
    "Faltantes o daños": `${d.condiciones.dias_reclamo} días hábiles`,
    "Documentos": DOCUMENTOS_AL_CLIENTE,
    "Descargue": f.descargue || NO_REGISTRADO,
    "Vigencia": d.vigencia_hasta ? `${estaVencida(d) ? "Venció el" : "Hasta el"} ${fechaCorta(d.vigencia_hasta)}` : NO_REGISTRADO,
    "Responsable operativo": f.responsable_operativo || NO_REGISTRADO,
    "Agencia": f.agencia || NO_REGISTRADO,
    "Verificación": propuesta.empresa ? (propuesta.empresa.verificado ? "Verificada" : "Sin verificar") : NO_REGISTRADO,
    "Calificación": propuesta.empresa
      ? (propuesta.empresa.total_resenas > 0 ? `${propuesta.empresa.calificacion_promedio.toFixed(1)} (${propuesta.empresa.total_resenas} reseñas)` : "Sin reseñas todavía")
      : NO_REGISTRADO,
    "Operaciones entregadas": propuesta.empresa ? (propuesta.empresa.pedidos_entregados > 0 ? String(propuesta.empresa.pedidos_entregados) : "Sin operaciones todavía") : NO_REGISTRADO,
  };
}

/** Las filas que deciden, con lo mejor de cada una en verde. */
interface FilaComparada {
  titulo: string;
  valor: (p: BackendPropuesta, d: DatosPropuesta | null) => ReactNode;
  mejor?: Set<string>;
  etiqueta?: string;
  /** Lo que el comprador tiene que notar antes de elegir. */
  alerta?: (d: DatosPropuesta | null) => boolean;
}

const RAYA = "—";

function filasPrincipales(mejores: ReturnType<typeof mejoresDe>, cantidad: number | null): FilaComparada[] {
  return [
    {
      titulo: "Puesto en tu bodega, c/u", mejor: mejores.precio, etiqueta: "Menor",
      valor: (p, d) => (d ? <>{pesos(d.totales.unitario_cop)}{!llegaATuBodega(d) && <small className="block font-medium">{puestoEn(d)}</small>}</> : `USD ${p.precio_ofrecido_usd.toLocaleString("es-CO")} en total`),
      alerta: (d) => d !== null && !llegaATuBodega(d),
    },
    {
      titulo: cantidad ? `Total ${numeroCorto(cantidad, 2)} u (IVA incl.)` : "Total (IVA incl.)", mejor: mejores.total,
      valor: (_p, d) => (d ? <>{pesos(d.totales.total_cop)}{!conIva(d) && <small className="block">sin IVA</small>}{!cantidad && <small className="block">{numeroCorto(d.formulario.cantidad, 2)} u</small>}</> : RAYA),
      alerta: (d) => d !== null && !conIva(d),
    },
    {
      titulo: "Referencias",
      valor: (_p, d) => {
        const refs = d?.formulario.referencias;
        if (!refs?.length) return RAYA;
        const fuera = sinCotizar(d);
        return fuera ? `${refs.length + 1 - refs.filter((r) => r.no_la_trabajo).length} de ${refs.length + 1} · sin ${fuera}` : `Las ${refs.length + 1}`;
      },
      alerta: (d) => Boolean(sinCotizar(d)),
    },
    {
      titulo: "Llega a tu bodega", mejor: mejores.dias, etiqueta: "Primero",
      valor: (p, d) => (d ? <>{textoDias(d.formulario)}{!llegaATuBodega(d) && <small className="block">a {d.formulario.bodega_ciudad}</small>}</> : p.tiempo_estimado_entrega || RAYA),
    },
    {
      titulo: "Anticipo", mejor: mejores.anticipo,
      valor: (_p, d) => { const a = d && anticipoDe(d); return a ? (a.pct ? `${numeroCorto(a.pct, 2)} % · ${pesos(a.monto)}` : "Sin anticipo") : RAYA; },
    },
    {
      titulo: "Incluye todo hasta tu bodega",
      valor: (_p, d) => { if (!d) return RAYA; const fuera = conceptosFuera(d); return fuera.length ? `No: ${!llegaATuBodega(d) && fuera.length === 1 ? `entrega en ${d.formulario.bodega_ciudad}` : `falta ${fuera.join(", ")}`}` : "Sí"; },
      alerta: (d) => d !== null && conceptosFuera(d).length > 0,
    },
    {
      titulo: "Producto",
      valor: (_p, d) => (d?.formulario.es_alternativa == null ? RAYA : d.formulario.es_alternativa ? "Alternativa similar" : "El mismo de tu referencia"),
      alerta: (d) => d?.formulario.es_alternativa === true,
    },
    { titulo: "Empaque", valor: (_p, d) => (d && resumenEmpaque(d)?.total) || RAYA },
  ];
}

/**
 * Comparar lado a lado, una columna por importadora, en celular y escritorio.
 * Abajo, las demás condiciones para quien quiera revisarlas todas.
 */
export function ComparadorPropuestas({ propuestas, accion }: {
  propuestas: BackendPropuesta[];
  /** El botón de cada columna: elegir, pedir que la actualice… */
  accion?: (propuesta: BackendPropuesta) => ReactNode;
}) {
  const columnas = propuestas.map((propuesta) => ({ propuesta, datos: leerPropuesta(propuesta.condiciones_adicionales) }));
  const mejores = mejoresDe(columnas.map(({ propuesta, datos }) => ({ id: propuesta.id, datos })));
  const cantidades = new Set(columnas.map(({ datos }) => datos?.formulario.cantidad));
  const cantidad = cantidades.size === 1 ? columnas[0]?.datos?.formulario.cantidad ?? null : null;
  const detalles = propuestas.map((propuesta) => ({ propuesta, datos: datosDe(propuesta) }));
  const celdaTitulo = "sticky left-0 z-10 w-24 min-w-24 bg-card py-2.5 pr-2 text-left align-top text-xs font-medium text-muted-foreground sm:w-48 sm:min-w-48";

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">Lo verde es lo mejor de cada fila.</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className={celdaTitulo}><span className="sr-only">Condición</span></th>
              {columnas.map(({ propuesta, datos }) => (
                <th key={propuesta.id} scope="col" className="min-w-32 px-2 py-2.5 text-left align-top">
                  <span className="block font-semibold">{propuesta.empresa?.nombre_empresa || "Importadora"}</span>
                  <span className="block text-xs font-normal text-muted-foreground">{valoracionDe(propuesta.empresa)}</span>
                  {datos && estaVencida(datos) && propuesta.estado === "pendiente" && <span className="block text-xs font-medium text-yellow-800 dark:text-yellow-200">Venció el {fechaCorta(datos.vigencia_hasta, false)}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60">
            {filasPrincipales(mejores, cantidad).filter((fila) => fila.titulo !== "Referencias" || columnas.some(({ datos }) => datos?.formulario.referencias?.length)).map(({ titulo, valor, mejor, etiqueta, alerta }) => (
              <tr key={titulo}>
                <th scope="row" className={celdaTitulo}>{titulo}</th>
                {columnas.map(({ propuesta, datos }) => {
                  const gana = mejor?.has(propuesta.id);
                  return (
                    <td key={propuesta.id} className={clsx("px-2 py-2.5 align-top font-medium",
                      gana && "bg-green-50 text-green-800 dark:bg-green-500/15 dark:text-green-200",
                      alerta?.(datos) && "text-yellow-800 dark:text-yellow-200")}>
                      {valor(propuesta, datos)}
                      {gana && etiqueta && <span className="ml-1.5 whitespace-nowrap rounded bg-green-600 px-1.5 py-0.5 text-[11px] font-semibold text-white">{etiqueta}</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
            {accion && (
              <tr>
                <td className={celdaTitulo} />
                {columnas.map(({ propuesta }) => <td key={propuesta.id} className="px-2 py-3 align-top">{accion(propuesta)}</td>)}
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <details>
        <summary className="cursor-pointer text-sm font-semibold text-primary dark:text-accent">Ver todas las condiciones</summary>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <tbody className="divide-y divide-border/60 align-top">
              {ASPECTOS.map((aspecto) => (
                <tr key={aspecto}>
                  <th scope="row" className={celdaTitulo}>{aspecto}</th>
                  {detalles.map(({ propuesta, datos }) => <td key={propuesta.id} className="min-w-48 px-2 py-2 text-xs leading-relaxed">{datos[aspecto]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <NotaPrecio />
    </div>
  );
}
