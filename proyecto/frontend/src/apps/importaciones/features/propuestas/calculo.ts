/**
 * Propuesta rápida: dos precios, empaque, entrega, tiempo y permisos.
 *
 * Mismo cálculo que `backend/services/formulario_propuesta.py`. El navegador lo
 * hace para mostrar el total mientras se escribe; al enviar, el servidor lo
 * rehace y guarda el suyo.
 */

export type ModoEntrega = "incluida" | "fijo" | "cliente";
export type Via = "maritimo" | "aereo";
export type IvaPct = 0 | 5 | 19;
export type EstadoHitoPago =
  | "cotizacion_aceptada"
  | "en_produccion"
  | "transito_internacional"
  | "aduana_nacionalizacion"
  | "bodega_local"
  | "entregado";

export interface HitoPagoPropuesta {
  nombre: string;
  porcentaje: number;
  estado_condicion: EstadoHitoPago;
  condicion: string;
}

export const ESTADOS_HITO_PAGO: Array<{ value: EstadoHitoPago; label: string }> = [
  { value: "cotizacion_aceptada", label: "Al aceptar la operación" },
  { value: "en_produccion", label: "En producción" },
  { value: "transito_internacional", label: "En tránsito internacional" },
  { value: "aduana_nacionalizacion", label: "En aduana / nacionalización" },
  { value: "bodega_local", label: "Al llegar a bodega local" },
  { value: "entregado", label: "Al entregar" },
];

export interface RangoDias { minimo: number; maximo: number; }

/** «Mi empresa › Condiciones de tus propuestas». */
export interface CondicionesPropuesta {
  bodega_ciudad: string;
  bodega_direccion: string;
  ciudades_entrega_incluida: string[];
  entrega_otras_ciudades: ModoEntrega;
  tiempo_maritimo: RangoDias;
  tiempo_aereo: RangoDias;
  vigencia_dias: number;
  iva_pct: IvaPct;
  forma_pago: string;
  seguro_incluido: boolean;
  tolerancia_pct: number;
  dias_reclamo: number;
  cancelacion: { antes_orden: string; en_fabricacion: string; despachada: string };
  supuestos: string;
}

/** Sección «Empaque y volumen». Las propuestas de antes del 15 dic 2026 no la traen. */
export interface CamposEmpaque {
  pide_minimo?: boolean | null;
  cantidad_minima?: number | null;
  unidades_por_caja?: number | null;
  caja_largo_cm?: number | null;
  caja_ancho_cm?: number | null;
  caja_alto_cm?: number | null;
  caja_peso_kg?: number | null;
}

/** La cuenta del empaque para la cantidad cotizada. */
export interface Empaque {
  cajas: number;
  m3_por_caja: number;
  m3_total: number;
  peso_total_kg: number | null;
}

export interface FormularioPropuesta extends CamposEmpaque {
  precio_unitario_usd: number;
  cantidad: number;
  logistica_valor: number;
  logistica_moneda: "USD" | "COP";
  trm: number;
  iva_pct: IvaPct;
  bodega_ciudad: string;
  bodega_direccion: string | null;
  ciudad_destino: string;
  descargue: string;
  responsable_operativo: string | null;
  agencia: string | null;
  entrega_modo: ModoEntrega;
  entrega_valor_cop: number | null;
  flete_aprox_cop: number | null;
  via: Via;
  dias_min: number;
  dias_max: number;
  requiere_permisos: boolean;
  permiso_cual: string | null;
  permiso_gestiona: "importadora" | "cliente";
  nota: string | null;
  compartir_desglose_zarpi: boolean;
  hitos_pago?: HitoPagoPropuesta[];
}

type CamposPrivadosFormulario =
  | "precio_unitario_usd"
  | "logistica_valor"
  | "logistica_moneda"
  | "trm"
  | "entrega_valor_cop"
  | "compartir_desglose_zarpi";

export type FormularioPropuestaLeido =
  Omit<FormularioPropuesta, CamposPrivadosFormulario> &
  Partial<Pick<FormularioPropuesta, CamposPrivadosFormulario>>;

export interface TotalesPropuesta {
  producto_usd: number;
  producto_cop: number;
  logistica_cop: number;
  entrega_cop: number;
  subtotal_cop: number;
  iva_cop: number;
  total_cop: number;
  unitario_sin_iva_cop?: number;
  unitario_cop: number;
  unitario_usd: number;
  total_usd: number;
}

type ComponentesPrivadosTotales =
  | "producto_usd"
  | "producto_cop"
  | "logistica_cop"
  | "entrega_cop";

export type TotalesPropuestaLeidos =
  Omit<TotalesPropuesta, ComponentesPrivadosTotales> &
  Partial<Pick<TotalesPropuesta, ComponentesPrivadosTotales>>;

/** Lo que el backend guarda en `condiciones_adicionales` (schema "propuesta-v2"). */
export interface DatosPropuesta {
  schema: "propuesta-v2";
  formulario: FormularioPropuestaLeido;
  totales: TotalesPropuestaLeidos;
  empaque?: Empaque | null;
  condiciones: CondicionesPropuesta;
  vigencia_hasta: string;
  variacion_maxima_pct: number;
}

export const FORMAS_PAGO: Record<string, string> = {
  "50-50": "50 % de anticipo y 50 % al llegar a bodega",
  "30-70": "30 % de anticipo y 70 % antes del despacho",
  "100": "100 % anticipado",
};

export function formaPago(valor: string | null | undefined): string {
  const texto = valor?.trim() ?? "";
  return (FORMAS_PAGO[texto] ?? texto) || "No definida";
}

export const VIAS: Record<Via, string> = { maritimo: "marítimo", aereo: "aéreo" };

/** Lo que el diseño fija para todas las importadoras. */
export const VARIACION_MAXIMA_PCT = 10;
export const igualParaTodas = (diasPropuestas = 3) => [
  `Precio cerrado en pesos, con IVA. Variación máxima de ${VARIACION_MAXIMA_PCT} % por supuestos declarados y con aprobación del cliente.`,
  "Punto de entrega exacto en cada propuesta.",
  `Propuesta completa en máximo ${diasPropuestas} día${diasPropuestas === 1 ? "" : "s"} hábil${diasPropuestas === 1 ? "" : "es"}.`,
  "Documentos de la operación y constancia de entrega; los documentos fiscales o de importación dependen de lo aplicable y de la validación legal.",
  "Pagos solo a tu cuenta registrada en Zarpi.",
  "Métricas de cumplimiento calculadas con la misma fórmula para todas.",
];
export const DOCUMENTOS_AL_CLIENTE =
  "Se compartirán los soportes y la constancia de entrega; los documentos fiscales o de importación dependen de lo aplicable y de la validación legal";

/**
 * Número escrito a la colombiana o a la inglesa: «1.700», «4,80», «3.920»,
 * «4.80». Un solo punto con uno o dos decimales es separador decimal; si no,
 * es de miles.
 */
export function leerNumero(x: string | number | null | undefined): number {
  let t = String(x ?? "").replace(/[^0-9.,]/g, "");
  if (!t) return NaN;
  const comas = t.split(",").length - 1;
  if (comas > 1) {
    t = t.replace(/,/g, "");
  } else if (comas === 1) {
    t = t.replace(/\./g, "").replace(",", ".");
  } else {
    const partes = t.split(".");
    if (!(partes.length === 2 && partes[1].length > 0 && partes[1].length <= 2)) t = t.replace(/\./g, "");
  }
  const n = parseFloat(t);
  return Number.isFinite(n) ? n : NaN;
}

function miles(n: number, decimales: number): string {
  const s = decimales > 0 ? Math.abs(n).toFixed(decimales) : String(Math.round(Math.abs(n)));
  const [entera, frac] = s.split(".");
  let salida = entera.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  if (decimales > 0 && frac) salida += "," + frac;
  return (n < 0 ? "-" : "") + salida;
}

export function pesos(n: number | null | undefined): string {
  return n !== null && n !== undefined && Number.isFinite(n) ? "$" + miles(n, 0) : "—";
}

export function dolares(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "—";
  return "USD " + miles(n, Math.abs(n - Math.round(n)) < 0.005 ? 0 : 2);
}

/** Para mostrar un número en un campo: «4,8», «1.700». */
export function numeroEnCampo(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "";
  return miles(n, Math.abs(n - Math.round(n)) < 0.005 ? 0 : 2);
}

/** «1.080», «1,08», «60,5»: sin ceros de relleno. */
export function numeroCorto(n: number, decimales = 0): string {
  const [entera, frac = ""] = miles(n, decimales).split(",");
  const resto = frac.replace(/0+$/, "");
  return resto ? `${entera},${resto}` : entera;
}

/** Un entero mayor que cero escrito en un campo, o null. */
export function enteroDeCampo(texto: string): number | null {
  const n = leerNumero(texto);
  return Number.isInteger(n) && n > 0 ? n : null;
}

/**
 * Cajas, volumen y peso del pedido; null si faltan datos. Mismo cálculo que
 * `calcular_empaque` del backend: las medidas tienen un decimal, así que el
 * volumen se calcula con enteros.
 */
export function calcularEmpaque(f: CamposEmpaque & { cantidad: number }): Empaque | null {
  if (!(f.cantidad > 0) || !f.unidades_por_caja || !f.caja_largo_cm || !f.caja_ancho_cm || !f.caja_alto_cm) return null;
  const cajas = Math.ceil(f.cantidad / f.unidades_por_caja);
  const volumen = [f.caja_largo_cm, f.caja_ancho_cm, f.caja_alto_cm].reduce((v, lado) => v * Math.round(lado * 10), 1);
  return {
    cajas,
    m3_por_caja: Math.round(volumen / 1e6) / 1e3,
    m3_total: Math.round((cajas * volumen) / 1e7) / 1e2,
    peso_total_kg: f.caja_peso_kg ? Math.round(cajas * Math.round(f.caja_peso_kg * 10)) / 10 : null,
  };
}

function metrosCubicos(m3: number, decimales: number): string {
  // Una caja muy pequeña no ocupa «0 m³».
  return m3 > 0 ? `${numeroCorto(m3, decimales)} m³` : `menos de ${numeroCorto(1 / 10 ** decimales, decimales)} m³`;
}

/** «10 cajas · 1,08 m³ · 180 kg». */
export function textoEmpaque(e: Empaque): string {
  return [
    `${numeroCorto(e.cajas)} ${e.cajas === 1 ? "caja" : "cajas"}`,
    metrosCubicos(e.m3_total, 2),
    e.peso_total_kg ? `${numeroCorto(e.peso_total_kg, 1)} kg` : "",
  ].filter(Boolean).join(" · ");
}

/** «50 unidades por caja · 60 × 40 × 45 cm · 0,108 m³ · 18 kg cada una». */
export function textoCaja(f: CamposEmpaque, e: Empaque): string {
  const medidas = [f.caja_largo_cm, f.caja_ancho_cm, f.caja_alto_cm].map((lado) => numeroCorto(lado ?? 0, 1)).join(" × ");
  return [
    `${numeroCorto(f.unidades_por_caja ?? 0)} ${f.unidades_por_caja === 1 ? "unidad" : "unidades"} por caja`,
    `${medidas} cm`,
    metrosCubicos(e.m3_por_caja, 3),
    f.caja_peso_kg ? `${numeroCorto(f.caja_peso_kg, 1)} kg` : "",
  ].filter(Boolean).join(" · ") + " cada una";
}

/** Lo que se le muestra al comprador, o null en las propuestas que no lo traen. */
export function resumenEmpaque(d: DatosPropuesta): { total: string; caja: string; minimo: string | null } | null {
  if (!d.empaque) return null;
  const f = d.formulario;
  return {
    total: textoEmpaque(d.empaque),
    caja: textoCaja(f, d.empaque),
    minimo: f.pide_minimo && f.cantidad_minima ? `${numeroCorto(f.cantidad_minima)} unidades` : null,
  };
}

export function calcular(f: FormularioPropuesta): TotalesPropuesta {
  const productoUsd = f.precio_unitario_usd * f.cantidad;
  const productoCop = productoUsd * f.trm;
  const logisticaCop = f.logistica_moneda === "USD" ? f.logistica_valor * f.trm : f.logistica_valor;
  const entregaCop = f.entrega_modo === "fijo" ? f.entrega_valor_cop || 0 : 0;
  const subtotal = productoCop + logisticaCop + entregaCop;
  const iva = (subtotal * f.iva_pct) / 100;
  const total = subtotal + iva;
  return {
    producto_usd: Math.round(productoUsd * 100) / 100,
    producto_cop: Math.round(productoCop),
    logistica_cop: Math.round(logisticaCop),
    entrega_cop: Math.round(entregaCop),
    subtotal_cop: Math.round(subtotal),
    iva_cop: Math.round(iva),
    total_cop: Math.round(total),
    unitario_sin_iva_cop: Math.round(subtotal / f.cantidad),
    unitario_cop: Math.round(total / f.cantidad),
    unitario_usd: Math.round((total / f.cantidad / f.trm) * 100) / 100,
    total_usd: Math.round((total / f.trm) * 100) / 100,
  };
}

export function textoTiempo(f: Pick<FormularioPropuesta, "dias_min" | "dias_max" | "via">): string {
  return `De ${f.dias_min} a ${f.dias_max} días desde el anticipo, ${VIAS[f.via]}`;
}

/** Datos de una propuesta del formato nuevo, o null si es de las anteriores. */
/**
 * Texto que se puede mostrar como observación libre. Un JSON de un formulario
 * que esta versión no conoce (p. ej. datos de una rama retirada) no se enseña
 * crudo: se trata como si no hubiera observaciones.
 */
export function textoLibre(texto: string | null | undefined): string {
  const limpio = String(texto ?? "").trim();
  if (!limpio.startsWith("{")) return limpio;
  try {
    const datos: unknown = JSON.parse(limpio);
    return datos && typeof datos === "object" ? "" : limpio;
  } catch {
    return limpio;
  }
}

export function leerPropuesta(texto: string | null | undefined): DatosPropuesta | null {
  if (!texto) return null;
  try {
    const datos = JSON.parse(texto) as Partial<DatosPropuesta> | null;
    if (datos && datos.schema === "propuesta-v2" && datos.totales && datos.formulario && datos.condiciones) {
      const formulario = { ...datos.formulario } as FormularioPropuestaLeido & { mostrar_desglose?: boolean };
      delete formulario.mostrar_desglose;
      formulario.compartir_desglose_zarpi = formulario.compartir_desglose_zarpi === true;
      return { ...datos, formulario } as DatosPropuesta;
    }
  } catch {
    // Texto libre de las propuestas anteriores.
  }
  return null;
}

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

/** «28 oct 2026» a partir de «2026-10-28». */
export function fechaCorta(iso: string | null | undefined, conAnio = true): string {
  if (!iso) return "";
  const [a, m, d] = iso.slice(0, 10).split("-").map(Number);
  if (!a || !m || !d) return "";
  return `${d} ${MESES[m - 1]}${conAnio ? ` ${a}` : ""}`;
}

export function sumarDias(dias: number): string {
  const d = new Date();
  d.setDate(d.getDate() + dias);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/**
 * Hasta dónde llega el precio, en las palabras que lee el comprador. Mismas
 * frases que `texto_entrega` del backend.
 */
export function resumenEntrega(f: FormularioPropuestaLeido): string {
  if (f.entrega_modo === "cliente" && mismaCiudad(f.bodega_ciudad, f.ciudad_destino)) {
    return `Entrega en la bodega de la importadora en ${f.bodega_ciudad}.`;
  }
  if (f.entrega_modo === "cliente") {
    const flete = f.flete_aprox_cop && f.flete_aprox_cop > 0
      ? `el flete, aprox. ${pesos(f.flete_aprox_cop)}, lo pagas al recibir`
      : "el flete lo pagas al recibir";
    return `Puesto en la bodega de la importadora en ${f.bodega_ciudad}. Hasta ${f.ciudad_destino} va por transportadora; ${flete}.`;
  }
  if (f.entrega_modo === "fijo") {
    return `Entrega en tu dirección en ${f.ciudad_destino}${f.entrega_valor_cop ? ` por ${pesos(f.entrega_valor_cop)}` : ""}, que va en la factura.`;
  }
  return `Entrega en tu dirección en ${f.ciudad_destino}, todo incluido.`;
}

/** «Bogotá» y «bogota » son la misma: ahí no hay flete nacional. Igual que `misma_ciudad` del backend. */
export function mismaCiudad(una: string | null | undefined, otra: string | null | undefined): boolean {
  const limpia = (x: string | null | undefined) =>
    (x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim().replace(/\s+/g, " ");
  return limpia(una) !== "" && limpia(una) === limpia(otra);
}

/** La entrega en dos palabras, para listas. */
export function entregaCorta(f: FormularioPropuestaLeido): string {
  return f.entrega_modo === "cliente" ? `Bodega ${f.bodega_ciudad}` : "Tu dirección";
}

/** Si pasó el último día para elegirla (hora de Colombia). */
export function estaVencida(d: DatosPropuesta): boolean {
  const hoy = new Date().toLocaleDateString("en-CA", { timeZone: "America/Bogota" });
  return Boolean(d.vigencia_hasta) && d.vigencia_hasta.slice(0, 10) < hoy;
}

/** Los pagos acordados con su valor; el último ajusta el redondeo, como en la operación. */
export function pagosDe(d: DatosPropuesta): Array<{ nombre: string; porcentaje: string; cuando: string; condicion: string; monto: number }> {
  const hitos = d.formulario.hitos_pago ?? [];
  let resto = d.totales.total_cop;
  return hitos.map((hito, i) => {
    const monto = i === hitos.length - 1 ? resto : Math.round((d.totales.total_cop * hito.porcentaje) / 100);
    resto -= monto;
    return {
      nombre: hito.nombre,
      porcentaje: `${numeroCorto(hito.porcentaje, 2)} %`,
      cuando: ESTADOS_HITO_PAGO.find((e) => e.value === hito.estado_condicion)?.label ?? hito.estado_condicion,
      condicion: hito.condicion,
      monto,
    };
  });
}

/** «2 etapas», o la forma de pago de la empresa si la propuesta no define etapas. */
export function etapasDePago(d: DatosPropuesta): string {
  const n = d.formulario.hitos_pago?.length ?? 0;
  return n ? `${n} ${n === 1 ? "etapa" : "etapas"}` : formaPago(d.condiciones.forma_pago);
}

export function textoRegistros(f: FormularioPropuestaLeido): string {
  if (!f.requiere_permisos) return "No necesita.";
  return `Necesita ${f.permiso_cual || "un permiso"}. ${f.permiso_gestiona === "importadora"
    ? "Lo gestiona la importadora y está incluido."
    : "Lo gestionas tú, por tu cuenta."}`;
}

/** Qué incluye y qué no, para la tarjeta del cliente. */
export function incluyeYNo(d: DatosPropuesta): { incluye: string[]; noIncluye: string[] } {
  const f = d.formulario;
  const incluye = ["compra en China", "flete internacional"];
  const noIncluye: string[] = [];
  if (d.condiciones.seguro_incluido) incluye.push("seguro");
  else noIncluye.push("seguro");
  incluye.push("nacionalización");
  if (f.requiere_permisos && f.permiso_cual) {
    (f.permiso_gestiona === "importadora" ? incluye : noIncluye).push(f.permiso_cual);
  }
  if (f.entrega_modo === "cliente") {
    if (mismaCiudad(f.bodega_ciudad, f.ciudad_destino)) incluye.push(`entrega en la bodega de ${f.bodega_ciudad}`);
    else noIncluye.push(`el flete de ${f.bodega_ciudad} a ${f.ciudad_destino}`);
  }
  else incluye.push(`entrega en ${f.ciudad_destino}`);
  return { incluye, noIncluye };
}

export const CONDICIONES_POR_DEFECTO: CondicionesPropuesta = {
  bodega_ciudad: "",
  bodega_direccion: "",
  ciudades_entrega_incluida: [],
  entrega_otras_ciudades: "cliente",
  tiempo_maritimo: { minimo: 40, maximo: 50 },
  tiempo_aereo: { minimo: 15, maximo: 20 },
  vigencia_dias: 15,
  iva_pct: 19,
  forma_pago: "",
  seguro_incluido: true,
  tolerancia_pct: 3,
  dias_reclamo: 3,
  cancelacion: {
    antes_orden: "Reintegro total.",
    en_fabricacion: "Se retienen los costos no recuperables acreditados.",
    despachada: "No se cancela.",
  },
  supuestos: "Cambio de peso o volumen frente a lo informado por el proveedor.",
};

/** Las condiciones completas, en líneas, para «Ver todas» y la tarjeta del cliente. */
export function lineasCondiciones(c: CondicionesPropuesta, empresa: string): string[] {
  return [
    `Pago: ${formaPago(c.forma_pago)}, solo a la cuenta de ${empresa} registrada en Zarpi.`,
    c.seguro_incluido ? "Seguro de transporte incluido." : "Seguro de transporte no incluido.",
    `Tolerancia de cantidad: ±${numeroEnCampo(c.tolerancia_pct)} %.`,
    `Faltantes o daños: el cliente los reporta hasta ${c.dias_reclamo} días hábiles después de la entrega.`,
    `Cancelación: antes de la orden al proveedor, ${minuscula(c.cancelacion.antes_orden)} En fabricación, ${minuscula(c.cancelacion.en_fabricacion)} Despachada, ${minuscula(c.cancelacion.despachada)}`,
    `Supuestos de precio: ${c.supuestos}`,
    `Documentos: ${DOCUMENTOS_AL_CLIENTE}.`,
  ];
}

function minuscula(texto: string): string {
  const t = texto.trim();
  return t ? t.charAt(0).toLowerCase() + t.slice(1) : t;
}
