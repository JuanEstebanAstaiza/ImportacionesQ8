import type { EstadoParaEmpresa, EstadoPublico } from "@apps/importaciones/flujo/tipos";

/**
 * Formatos del flujo de Importación. Todo en pesos colombianos y en hora de
 * Colombia. El backend manda las fechas en UTC **sin zona** («2026-12-09T04:59:59»):
 * `aFecha` les agrega la Z para que el navegador no las lea como hora local.
 */

export function aFecha(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const texto = iso.length === 10 ? `${iso}T12:00:00Z` : /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  const d = new Date(texto);
  return Number.isNaN(d.getTime()) ? null : d;
}

const ZONA = "America/Bogota";

export function pesos(valor: number | null | undefined): string {
  if (valor === null || valor === undefined) return "—";
  return new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(valor);
}

export function numero(valor: number | null | undefined): string {
  return valor === null || valor === undefined ? "—" : valor.toLocaleString("es-CO");
}

/** «9 dic 2026» */
export function fecha(iso: string | null | undefined): string {
  const d = aFecha(iso);
  return d ? d.toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric", timeZone: ZONA }) : "—";
}

/** «9 dic, 3:20 p. m.» */
export function fechaHora(iso: string | null | undefined): string {
  const d = aFecha(iso);
  return d ? d.toLocaleString("es-CO", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: ZONA }) : "—";
}

/** Fecha límite como la pide el documento: «hasta el miércoles 9 dic, fin del día». */
export function fechaLimite(iso: string | null | undefined): string {
  const d = aFecha(iso);
  if (!d) return "—";
  const dia = d.toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "short", timeZone: ZONA });
  return `${dia}, fin del día`;
}

/** «Vence hoy», «Vence mañana», «Faltan 3 días», «Venció». */
export function cuentaRegresiva(iso: string | null | undefined, ahora = new Date()): string {
  const d = aFecha(iso);
  if (!d) return "";
  const ms = d.getTime() - ahora.getTime();
  if (ms < 0) return "Venció";
  const dias = Math.floor(ms / 86_400_000);
  if (dias === 0) return "Vence hoy";
  if (dias === 1) return "Vence mañana";
  return `Faltan ${dias} días`;
}

/** Cómo se ve cada estado ante el comprador (y el equipo). Un solo juego de nombres. */
export const ESTADO_PUBLICO: Record<EstadoPublico, { texto: string; tono: Tono }> = {
  en_revision: { texto: "En revisión", tono: "espera" },
  devuelta: { texto: "Devuelta para completar", tono: "atencion" },
  rechazada: { texto: "No publicada", tono: "cerrado" },
  publicada: { texto: "Publicada", tono: "activo" },
  con_propuestas: { texto: "Con propuestas", tono: "activo" },
  elegida_por_confirmar: { texto: "Elegida, por confirmar", tono: "espera" },
  conectada: { texto: "Conectada", tono: "exito" },
  cerrada_sin_eleccion: { texto: "Cerrada sin elección", tono: "cerrado" },
  vencida_sin_propuestas: { texto: "Vencida sin propuestas", tono: "cerrado" },
};

/** Cómo ve la importadora una solicitud que recibió. */
export const ESTADO_EMPRESA: Record<EstadoParaEmpresa, { texto: string; tono: Tono }> = {
  por_cotizar: { texto: "Por cotizar", tono: "activo" },
  borrador: { texto: "Borrador guardado", tono: "espera" },
  enviada: { texto: "Propuesta enviada", tono: "espera" },
  te_eligieron: { texto: "Te eligieron", tono: "atencion" },
  conectada: { texto: "Conectada", tono: "exito" },
  no_elegida: { texto: "No elegida", tono: "cerrado" },
  declinada: { texto: "No vas a cotizar", tono: "cerrado" },
  vencida: { texto: "Vencida", tono: "cerrado" },
};

export type Tono = "activo" | "espera" | "atencion" | "exito" | "cerrado";

/** Clases de la etiqueta de estado (mismo aspecto en todas las pantallas del flujo). */
export const CLASE_TONO: Record<Tono, string> = {
  activo: "bg-primary/10 text-primary dark:bg-accent/15 dark:text-accent",
  espera: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300",
  atencion: "bg-orange-100 text-orange-800 dark:bg-orange-500/15 dark:text-orange-300",
  exito: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300",
  cerrado: "bg-muted text-muted-foreground",
};

export const MOTIVOS_ELECCION = [
  { valor: "precio", texto: "Mejor precio" },
  { valor: "tiempo", texto: "Menor tiempo de entrega" },
  { valor: "condiciones", texto: "Mejores condiciones" },
  { valor: "otro", texto: "Otro motivo" },
] as const;

/** Texto de un error de la API (el backend manda el motivo en español en `detail`). */
export function mensajeError(error: unknown, porDefecto = "No se pudo completar. Intenta de nuevo."): string {
  if (error instanceof Error && error.message) return error.message;
  return porDefecto;
}
