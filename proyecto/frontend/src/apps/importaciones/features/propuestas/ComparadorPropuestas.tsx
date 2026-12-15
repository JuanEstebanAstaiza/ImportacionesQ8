import {
  leerPropuesta, formaPago, incluyeYNo, pagosDe, pesos, textoTiempo, fechaCorta, resumenEmpaque,
  resumenEntrega, textoRegistros, estaVencida, DOCUMENTOS_AL_CLIENTE,
} from "./calculo";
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
  const pago = pagosDe(d).map((x) => `${x.nombre}: ${x.porcentaje} (${pesos(x.monto)}) · ${x.cuando} · ${x.condicion}`).join("; ")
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

export function ComparadorPropuestas({ propuestas }: { propuestas: BackendPropuesta[] }) {
  const detalles = propuestas.map((propuesta) => ({ propuesta, datos: datosDe(propuesta) }));

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-sm">
        <thead>
          <tr className="border-b border-border text-left">
            <th className="sticky left-0 z-10 bg-card py-2 pr-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">Condición</th>
            {detalles.map(({ propuesta }) => (
              <th key={propuesta.id} className="min-w-52 px-3 py-2 text-left align-top">
                <span className="block font-semibold">{propuesta.empresa?.nombre_empresa || "Importadora"}</span>
                <span className="text-xs font-normal text-muted-foreground">{propuesta.estado === "aceptada" ? "Conectada" : propuesta.estado === "rechazada" ? "Descartada" : propuesta.preaceptada_por_solicitante ? "Elegida, por confirmar" : "Recibida"}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border/60 align-top">
          {ASPECTOS.map((aspecto) => (
            <tr key={aspecto}>
              <th scope="row" className="sticky left-0 z-10 bg-card py-2 pr-3 text-left text-xs font-medium text-muted-foreground">{aspecto}</th>
              {detalles.map(({ propuesta, datos }) => (
                <td key={propuesta.id} className="px-3 py-2 text-xs leading-relaxed">{datos[aspecto]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
