import { clsx } from "clsx";
import type { BackendPropuesta } from "@/services/business.service";
import { INCOTERM_INCLUYE } from "@/config/business";
import {
  conIva, entregaCorta, estaVencida, fechaCorta, leerPropuesta, pesos as pesosCop, resumenEmpaque, resumenEntrega, textoLibre, textoRegistros,
} from "@apps/importaciones/features/propuestas/calculo";
import type { MotivoEleccion } from "@/services/business.service";

export function leerCondicionesPropuesta(texto: string | null | undefined): { descripcion: string; ventajas: string; detalles: string[] } {
  const vacio = { descripcion: "", ventajas: "", detalles: [] as string[] };
  if (!texto) return vacio;
  const nueva = leerPropuesta(texto);
  if (nueva) {
    const f = nueva.formulario;
    const detalles = [
      resumenEntrega(f),
      resumenEmpaque(nueva) ? `Empaque: ${resumenEmpaque(nueva)!.total}.` : "",
      f.requiere_permisos ? textoRegistros(f) : "",
      `${estaVencida(nueva) ? "Venció el" : "Válida hasta el"} ${fechaCorta(nueva.vigencia_hasta)}.`,
    ].filter(Boolean);
    return { descripcion: f.nota || "", ventajas: "", detalles };
  }
  try {
    const datos = JSON.parse(texto) as Record<string, unknown>;
    if (datos && datos.schema === "create-response-v1") {
      const campo = (clave: string) => typeof datos[clave] === "string" ? String(datos[clave]).trim() : "";
      return {
        descripcion: campo("description"),
        ventajas: campo("advantages"),
        detalles: [campo("moq") && `MOQ ${campo("moq")}`, campo("port") && `Puerto ${campo("port")}`, campo("productionTime") && `Producción ${campo("productionTime")}`, campo("shippingTime") && `Envío ${campo("shippingTime")}`].filter(Boolean) as string[],
      };
    }
  } catch {
    // El texto puede ser una observación libre.
  }
  return { ...vacio, descripcion: textoLibre(texto) };
}

/**
 * Dónde recibe el comprador, sin siglas. Las propuestas anteriores solo traen
 * el incoterm: se muestra lo que significa.
 */
export function entregaDePropuesta(p: Pick<BackendPropuesta, "condiciones_adicionales" | "incoterm">): { corta: string; larga: string } {
  const nueva = leerPropuesta(p.condiciones_adicionales);
  if (nueva) return { corta: entregaCorta(nueva.formulario), larga: resumenEntrega(nueva.formulario) };
  const texto = INCOTERM_INCLUYE[(p.incoterm || "").toUpperCase()] ?? "Según lo acordado";
  return { corta: texto, larga: `${texto}.` };
}

export function PrecioPropuesta({ propuesta, tamano = "sm" }: { propuesta: BackendPropuesta; tamano?: "sm" | "base" }) {
  const nueva = leerPropuesta(propuesta.condiciones_adicionales);
  const clase = clsx("font-semibold", tamano === "base" ? "text-base" : "text-sm");
  if (nueva) return <><p className={clase}>{pesosCop(nueva.totales.unitario_cop)} c/u</p><p className="text-[11px] text-muted-foreground">{conIva(nueva) ? "con IVA" : "sin IVA"} · total {pesosCop(nueva.totales.total_cop)}</p></>;
  return (
    <>
      <p className={clase}>USD {propuesta.precio_ofrecido_usd.toLocaleString("es-CO")}</p>
      <p className="text-[11px] text-muted-foreground">Moneda original; sin conversión exacta a COP.</p>
    </>
  );
}

export type { MotivoEleccion };
