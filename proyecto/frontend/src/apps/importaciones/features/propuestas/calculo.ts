/**
 * Formato único de propuesta: cinco líneas en pesos por unidad, el IVA calculado
 * y la suma, que es el precio puesto en la bodega del comprador. Las propuestas
 * anteriores al 20 dic 2026 (sin `lineas`) se siguen leyendo con sus totales.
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
  /** Con varias referencias: el empaque de cada referencia extra (el total ya las suma). */
  referencias?: Array<Omit<Empaque, "referencias"> & { ref_id: string }>;
}

/**
 * Una referencia extra de la solicitud en la propuesta (bloque 1, punto 7): su
 * cantidad, su precio por unidad sin IVA puesto en la bodega y su empaque, o
 * «No la trabajo» con el motivo. La primera referencia es la de `lineas`.
 */
export interface ReferenciaPropuesta extends Omit<CamposEmpaque, "pide_minimo" | "cantidad_minima"> {
  ref_id: string;
  nombre?: string | null;
  no_la_trabajo?: boolean;
  motivo?: string | null;
  cantidad?: number | null;
  /** La que cotizó la importadora, si el comprador cambió `cantidad`. */
  cantidad_cotizada?: number | null;
  precio_unidad?: number | null;
}

export interface TotalReferencia {
  ref_id: string;
  cantidad: number;
  unitario_sin_iva_cop: number;
  unitario_cop: number;
  subtotal_cop: number;
  iva_cop: number;
  total_cop: number;
}

export type LineaPrecio = "producto" | "flete_internacional" | "aranceles" | "transporte_bodega" | "servicio";
export type ConceptoIncluido = "producto" | "flete" | "nacionalizacion" | "iva" | "entrega";
/** Pesos por unidad, sin IVA. En un borrador puede faltar alguna. */
export type LineasPrecio = Record<LineaPrecio, number | null>;

/** Las mismas líneas para todas las importadoras, en el orden en que se leen. */
export const LINEAS_PRECIO: Array<{ clave: LineaPrecio; etiqueta: string; comprador: string; concepto?: ConceptoIncluido }> = [
  { clave: "producto", etiqueta: "Producto en China", comprador: "Producto en China" },
  { clave: "flete_internacional", etiqueta: "Flete internacional", comprador: "Flete internacional", concepto: "flete" },
  { clave: "aranceles", etiqueta: "Aranceles y nacionalización", comprador: "Aranceles y nacionalización", concepto: "nacionalizacion" },
  { clave: "transporte_bodega", etiqueta: "Transporte a la bodega del comprador", comprador: "Transporte a tu bodega", concepto: "entrega" },
  { clave: "servicio", etiqueta: "Servicio de la importadora", comprador: "Servicio de la importadora" },
];

export const CONCEPTOS_INCLUIDOS: Array<{ clave: ConceptoIncluido; etiqueta: string; texto: string }> = [
  { clave: "producto", etiqueta: "Producto", texto: "producto" },
  { clave: "flete", etiqueta: "Flete", texto: "flete internacional" },
  { clave: "nacionalizacion", etiqueta: "Nacionalización", texto: "nacionalización" },
  { clave: "iva", etiqueta: "IVA", texto: "IVA" },
  { clave: "entrega", etiqueta: "Entrega en bodega", texto: "entrega en la bodega" },
];

export const FOTOS_MINIMAS = 3;
export const FOTOS_MAXIMAS = 10;
export const ANTICIPO_MAXIMO_PCT = 50;

export interface EspecificacionProducto { nombre: string; valor: string; }

/**
 * Un escalón de cantidad (cotizar por presupuesto): la cantidad y su precio por
 * unidad sin IVA. El primero lleva las cinco líneas; las de los demás las reparte
 * el servidor en la misma proporción.
 */
export interface EscalonPropuesta {
  cantidad: number;
  precio_unidad?: number | null;
  lineas?: LineasPrecio | null;
}

export const ESCALONES_MAXIMOS = 3;
/** Más del doble del último escalón ya no sale de la tabla: se pide el precio. */
export const FACTOR_ULTIMO_ESCALON = 2;

/** Lo que manda el formulario. Los totales, la TRM y las fechas los pone el servidor. */
export interface FormularioPropuesta extends CamposEmpaque {
  /** La cantidad que se muestra; con escalones, la de uno de ellos (o la que eligió el comprador). */
  cantidad: number;
  /** Vacío: un solo precio. Con escalones, el primero es el de `lineas`. */
  escalones?: EscalonPropuesta[];
  /** Las referencias extra de la solicitud. */
  referencias?: ReferenciaPropuesta[];
  /** El nombre de la primera referencia; lo pone el servidor cuando hay varias. */
  nombre_principal?: string | null;
  iva_pct: IvaPct;
  lineas: LineasPrecio;
  incluye: ConceptoIncluido[];
  anticipo_pct: number | null;
  /** Rutas `/documentos/archivos/{id}/descargar`. */
  fotos: string[];
  video: string | null;
  es_alternativa: boolean | null;
  que_cambia: string | null;
  especificaciones: EspecificacionProducto[];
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
  /** En el formato único son iguales: los días calendario hasta la bodega. */
  dias_min: number | null;
  dias_max: number | null;
  /** null en un borrador sin responder. */
  requiere_permisos: boolean | null;
  permiso_cual: string | null;
  permiso_gestiona: "importadora" | "cliente";
  nota: string | null;
  compartir_desglose_zarpi: boolean;
  hitos_pago?: HitoPagoPropuesta[];
}

/** Los que no traen las propuestas anteriores, o que la API no le manda al comprador. */
type CamposQuePuedenFaltar =
  | "lineas" | "incluye" | "anticipo_pct" | "fotos" | "video" | "es_alternativa" | "que_cambia" | "especificaciones"
  | "entrega_valor_cop"
  | "compartir_desglose_zarpi";

export type FormularioPropuestaLeido =
  Omit<FormularioPropuesta, CamposQuePuedenFaltar> &
  Partial<Pick<FormularioPropuesta, CamposQuePuedenFaltar>>;

export interface TotalesPropuestaLeidos {
  subtotal_cop: number;
  iva_cop: number;
  total_cop: number;
  unitario_sin_iva_cop?: number;
  iva_unitario_cop?: number;
  unitario_cop: number;
  /** Solo para referencia: los calcula el servidor con la TRM del día. */
  unitario_usd?: number | null;
  total_usd?: number | null;
  /** Con varias referencias: el total de la primera y el de cada referencia cotizada. */
  principal_total_cop?: number;
  referencias?: TotalReferencia[];
}

/** Lo que el backend guarda en `condiciones_adicionales` (schema "propuesta-v2"). */
export interface DatosPropuesta {
  schema: "propuesta-v2";
  formulario: FormularioPropuestaLeido;
  totales: TotalesPropuestaLeidos;
  empaque?: Empaque | null;
  condiciones: CondicionesPropuesta;
  vigencia_hasta: string;
  variacion_maxima_pct: number;
  /** La cantidad que eligió el comprador, si la cambió (la importadora la confirma). */
  cantidad_del_comprador?: number | null;
  /** Lo que cambió el comprador en las referencias extra ({ref_id: cantidad}). */
  cantidades_del_comprador?: Record<string, number> | null;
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
  `Las mismas cinco líneas de precio, en pesos por unidad, hasta la bodega del comprador.`,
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
    // Con varias referencias cada una trae su caja: la descripción de una sola confundiría.
    caja: d.empaque.referencias?.length ? "Suma de las cajas de cada referencia cotizada" : textoCaja(f, d.empaque),
    minimo: f.pide_minimo && f.cantidad_minima ? `${numeroCorto(f.cantidad_minima)} unidades` : null,
  };
}

/** Una referencia extra entra en el total: la trabaja y tiene cantidad y precio. */
export function referenciaCotizada(r: ReferenciaPropuesta): r is ReferenciaPropuesta & { cantidad: number; precio_unidad: number } {
  return !r.no_la_trabajo && Boolean(r.cantidad) && Boolean(r.precio_unidad);
}

/** El precio se cierra por unidad y el total es ese precio por la cantidad; con
 *  varias referencias, la suma de todas. Igual que `_calcular_lineas` del backend. */
export function calcular(f: Pick<FormularioPropuesta, "lineas" | "incluye" | "iva_pct" | "cantidad"> & { referencias?: ReferenciaPropuesta[] }): TotalesPropuestaLeidos {
  const base = LINEAS_PRECIO.reduce((suma, { clave, concepto }) =>
    suma + (concepto && !f.incluye.includes(concepto) ? 0 : f.lineas[clave] ?? 0), 0);
  const ivaDe = (precio: number) => (f.incluye.includes("iva") ? Math.round((precio * f.iva_pct) / 100) : 0);
  const ivaUnidad = ivaDe(base);
  const subtotal = Math.round(base * f.cantidad);
  const iva = Math.round(ivaUnidad * f.cantidad);
  const referencias: TotalReferencia[] = (f.referencias ?? []).filter(referenciaCotizada).map((r) => {
    const sub = Math.round(r.precio_unidad * r.cantidad);
    const ivaR = Math.round(ivaDe(r.precio_unidad) * r.cantidad);
    return { ref_id: r.ref_id, cantidad: r.cantidad, unitario_sin_iva_cop: r.precio_unidad,
      unitario_cop: r.precio_unidad + ivaDe(r.precio_unidad), subtotal_cop: sub, iva_cop: ivaR, total_cop: sub + ivaR };
  });
  const subtotalTodo = subtotal + referencias.reduce((s, r) => s + r.subtotal_cop, 0);
  const ivaTodo = iva + referencias.reduce((s, r) => s + r.iva_cop, 0);
  return {
    subtotal_cop: subtotalTodo,
    iva_cop: ivaTodo,
    total_cop: subtotalTodo + ivaTodo,
    unitario_sin_iva_cop: base,
    iva_unitario_cop: ivaUnidad,
    unitario_cop: base + ivaUnidad,
    ...(referencias.length ? { principal_total_cop: subtotal + iva, referencias } : {}),
  };
}

/** El empaque de todo el pedido: el de la primera referencia más el de cada
 *  referencia cotizada. Igual que `calcular_empaque` del backend. */
export function empaqueDelPedido(f: CamposEmpaque & { cantidad: number; referencias?: ReferenciaPropuesta[] }): Empaque | null {
  const principal = calcularEmpaque(f);
  const cotizadas = (f.referencias ?? []).filter(referenciaCotizada);
  if (!principal || !cotizadas.length) return principal;
  const total: Empaque = { ...principal, referencias: [] };
  for (const r of cotizadas) {
    const e = calcularEmpaque({ ...r, cantidad: r.cantidad });
    if (!e) return null;
    total.referencias!.push({ ref_id: r.ref_id, ...e });
    total.cajas += e.cajas;
    total.m3_total = Math.round((total.m3_total + e.m3_total) * 100) / 100;
    total.peso_total_kg = total.peso_total_kg != null && e.peso_total_kg != null
      ? Math.round((total.peso_total_kg + e.peso_total_kg) * 10) / 10 : null;
  }
  return total;
}

/** Lo que el comprador puede pedir de una referencia extra sin preguntar. Igual que `rango_de_referencia`. */
export function rangoDeReferencia(r: ReferenciaPropuesta): { desde: number; hasta: number } | null {
  const base = r.cantidad_cotizada ?? r.cantidad;
  return base ? { desde: base, hasta: base * FACTOR_ULTIMO_ESCALON } : null;
}

// ── Escalones de cantidad ─────────────────────────────────────────────────────

const sumaLineas = (l: LineasPrecio) => LINEAS_PRECIO.reduce((s, { clave }) => s + (l[clave] ?? 0), 0);

/** Las líneas del primer escalón llevadas a otro precio. Igual que `_escalar` del backend. */
export function escalarLineas(base: LineasPrecio, precio: number): LineasPrecio {
  const total = sumaLineas(base);
  const otras = Object.fromEntries(LINEAS_PRECIO.filter(({ clave }) => clave !== "producto")
    .map(({ clave }) => [clave, total ? Math.floor(((base[clave] ?? 0) * precio) / total) : 0])) as Record<LineaPrecio, number>;
  const resto = Object.values(otras).reduce((s, v) => s + v, 0);
  return { ...otras, producto: precio - resto } as LineasPrecio;
}

export interface EscalonLeido { cantidad: number; precio_unidad: number; lineas: LineasPrecio }

/** Los escalones de una propuesta; sin escalones, uno solo con la cantidad cotizada. */
export function escalonesDe(f: Pick<FormularioPropuestaLeido, "cantidad" | "lineas" | "escalones">): EscalonLeido[] {
  const base = f.escalones?.[0]?.lineas ?? f.lineas;
  if (!base) return [];
  if (!f.escalones?.length) return [{ cantidad: f.cantidad, precio_unidad: sumaLineas(base), lineas: base }];
  return [...f.escalones].sort((a, b) => a.cantidad - b.cantidad).map((e, i) => {
    const precio = i === 0 ? sumaLineas(base) : e.precio_unidad ?? 0;
    return { cantidad: e.cantidad, precio_unidad: precio, lineas: i === 0 ? base : e.lineas ?? escalarLineas(base, precio) };
  });
}

/** El escalón que le toca a una cantidad: el más alto que alcanza. */
export function escalonPara<T extends { cantidad: number }>(escalones: T[], cantidad: number): T | null {
  return [...escalones].reverse().find((e) => e.cantidad <= cantidad) ?? null;
}

/** De cuánto a cuánto puede pedir el comprador sin preguntar. Igual que `rango_de_cantidad`. */
export function rangoDeCantidad(f: FormularioPropuestaLeido): { desde: number; hasta: number } | null {
  const escalones = escalonesDe(f);
  if (!escalones.length) return null;
  const minimo = f.pide_minimo && f.cantidad_minima ? f.cantidad_minima : 0;
  return { desde: Math.max(escalones[0].cantidad, minimo), hasta: escalones[escalones.length - 1].cantidad * FACTOR_ULTIMO_ESCALON };
}

/** La propuesta con otra cantidad (y otras cantidades de las referencias extra),
 *  como la recalcula el servidor (`con_cantidad`). */
export function conCantidad(d: DatosPropuesta, cantidad: number, cantidades?: Record<string, number>): DatosPropuesta {
  const f = d.formulario;
  const escalon = escalonPara(escalonesDe(f), cantidad);
  if (!escalon || !f.incluye) return d;
  const referencias = f.referencias?.map((r) => (cantidades?.[r.ref_id] != null && !r.no_la_trabajo
    ? { ...r, cantidad_cotizada: r.cantidad_cotizada ?? r.cantidad, cantidad: cantidades[r.ref_id] } : r));
  const formulario = { ...f, cantidad, lineas: escalon.lineas, referencias };
  return {
    ...d,
    formulario,
    totales: calcular({ lineas: escalon.lineas, incluye: f.incluye, iva_pct: f.iva_pct, cantidad, referencias }),
    empaque: empaqueDelPedido(formulario),
  };
}

/** El escalón que se le muestra primero a quien cotiza por presupuesto: el más
 *  grande que cabe en el tope; si ninguno cabe, el más pequeño. */
export function escalonParaPresupuesto<T extends { total: number }>(escalones: T[], hasta: number): T | null {
  const caben = escalones.filter((e) => e.total <= hasta);
  return caben.length ? caben[caben.length - 1] : escalones[0] ?? null;
}

/** «45 días», o «40 a 50 días» en las propuestas anteriores. */
export function textoDias(f: Pick<FormularioPropuestaLeido, "dias_min" | "dias_max">): string {
  if (!f.dias_max) return "Por definir";
  return f.dias_min && f.dias_min !== f.dias_max ? `${f.dias_min} a ${f.dias_max} días` : `${f.dias_max} ${f.dias_max === 1 ? "día" : "días"}`;
}

export function textoTiempo(f: Pick<FormularioPropuestaLeido, "dias_min" | "dias_max" | "via" | "anticipo_pct">): string {
  if (!f.dias_max) return "Por definir";
  if (f.dias_min === f.dias_max) return `${f.dias_max} días desde ${f.anticipo_pct === 0 ? "la confirmación" : "el anticipo"}, ${VIAS[f.via]}`;
  return `De ${f.dias_min} a ${f.dias_max} días desde el anticipo, ${VIAS[f.via]}`;
}

// ── El precio puesto en bodega, en las palabras que lee cada lado ─────────────

/** Si el precio llega hasta la bodega del comprador. */
export function llegaATuBodega(d: DatosPropuesta): boolean {
  return d.formulario.entrega_modo !== "cliente";
}

/** Si el precio trae IVA. Las propuestas anteriores siempre lo traen. */
export function conIva(d: DatosPropuesta): boolean {
  return d.formulario.incluye?.includes("iva") ?? true;
}

/** «Puesto en tu bodega en Medellín», o «Puesto en Cali» si la importadora no entrega allá. */
export function puestoEn(d: DatosPropuesta): string {
  const f = d.formulario;
  return llegaATuBodega(d) ? `Puesto en tu bodega en ${f.ciudad_destino}` : `Puesto en ${f.bodega_ciudad}`;
}

/** Lo que no está en el precio, para marcarlo: «flete», «IVA»… */
export function conceptosFuera(d: DatosPropuesta): string[] {
  const incluye = d.formulario.incluye;
  if (!incluye) return llegaATuBodega(d) ? [] : [`entrega en ${d.formulario.ciudad_destino}`];
  return CONCEPTOS_INCLUIDOS.filter(({ clave }) => !incluye.includes(clave))
    .map(({ clave, texto }) => (clave === "entrega" ? `entrega en ${d.formulario.ciudad_destino}` : texto));
}

/** Una línea del desglose: `valor` null es «no incluido». */
export interface LineaDesglose { etiqueta: string; valor: number | null; }

/** «Cómo se arma el precio», por unidad; null en las propuestas anteriores, que no lo traen. */
export function desglose(d: DatosPropuesta): LineaDesglose[] | null {
  const { lineas, incluye = [] } = d.formulario;
  if (!lineas) return null;
  return [
    ...LINEAS_PRECIO.map(({ clave, comprador, concepto }) => ({
      etiqueta: comprador,
      valor: concepto && !incluye.includes(concepto) ? null : lineas[clave] ?? 0,
    })),
    { etiqueta: `IVA${d.formulario.iva_pct !== 19 ? ` (${d.formulario.iva_pct} %)` : ""}`, valor: conIva(d) ? d.totales.iva_unitario_cop ?? 0 : null },
  ];
}

/** Lo que se paga al aceptar; null si la propuesta anterior no definió etapas. */
export function anticipoDe(d: DatosPropuesta): { pct: number; monto: number } | null {
  const hitos = d.formulario.hitos_pago ?? [];
  if (d.formulario.anticipo_pct == null && !hitos.length) return null;
  const pct = d.formulario.anticipo_pct
    ?? hitos.filter((h) => h.estado_condicion === "cotizacion_aceptada").reduce((s, h) => s + Number(h.porcentaje), 0);
  return { pct, monto: Math.round((d.totales.total_cop * pct) / 100) };
}

/** Anticipo al aceptar y saldo al llegar a bodega. Igual que `hitos_del_anticipo` del backend. */
export function hitosDelAnticipo(pct: number): HitoPagoPropuesta[] {
  const saldo: HitoPagoPropuesta = {
    nombre: "Saldo", porcentaje: 100 - pct, estado_condicion: "bodega_local", condicion: "Al llegar a la bodega, antes de la entrega",
  };
  return pct
    ? [{ nombre: "Anticipo", porcentaje: pct, estado_condicion: "cotizacion_aceptada", condicion: "Al aceptar la operación" }, saldo]
    : [saldo];
}

/** Si los pagos son solo el anticipo y el saldo que salen del porcentaje. */
export function sonPagosDelAnticipo(hitos: HitoPagoPropuesta[] | undefined, pct: number | null | undefined): boolean {
  if (!hitos?.length || pct == null) return true;
  const esperados = hitosDelAnticipo(pct);
  return hitos.length === esperados.length && hitos.every((h, i) =>
    h.estado_condicion === esperados[i].estado_condicion && Number(h.porcentaje) === esperados[i].porcentaje
    && h.nombre === esperados[i].nombre && h.condicion === esperados[i].condicion);
}

/**
 * Lo mejor de cada fila entre las propuestas que se pueden comparar: las que
 * llegan a la bodega del comprador con todo incluido y no han vencido. Un
 * precio «puesto en Cali» no compite con uno puesto en Medellín.
 */
export function mejoresDe(propuestas: Array<{ id: string; datos: DatosPropuesta | null }>): {
  precio: Set<string>; total: Set<string>; dias: Set<string>; anticipo: Set<string>;
} {
  const comparables = propuestas.filter((p): p is { id: string; datos: DatosPropuesta } =>
    p.datos !== null && !estaVencida(p.datos) && conceptosFuera(p.datos).length === 0);
  const menores = (valor: (d: DatosPropuesta) => number | null | undefined) => {
    const conValor = comparables.map((p) => ({ id: p.id, v: valor(p.datos) })).filter((x): x is { id: string; v: number } => x.v != null);
    const minimo = Math.min(...conValor.map((x) => x.v));
    const ganadoras = conValor.filter((x) => x.v === minimo);
    return new Set(conValor.length > 1 && ganadoras.length < conValor.length ? ganadoras.map((x) => x.id) : []);
  };
  // El total solo se compara si cotizan lo mismo: la misma cantidad y las mismas referencias.
  const loQueCotiza = (d: DatosPropuesta) => [d.formulario.cantidad,
    ...(d.formulario.referencias ?? []).map((r) => (referenciaCotizada(r) ? `${r.ref_id}:${r.cantidad}` : `${r.ref_id}:no`))].join("|");
  const mismaCantidad = new Set(comparables.map((p) => loQueCotiza(p.datos))).size === 1;
  return {
    precio: menores((d) => d.totales.unitario_cop),
    total: mismaCantidad ? menores((d) => d.totales.total_cop) : new Set(),
    dias: menores((d) => d.formulario.dias_max),
    anticipo: menores((d) => anticipoDe(d)?.pct),
  };
}

/** Los datos tal como los guardará el servidor, para la vista previa del formulario. */
export function vistaPrevia(f: FormularioPropuesta, condiciones: CondicionesPropuesta): DatosPropuesta {
  const hitos = f.hitos_pago?.length ? f.hitos_pago : f.anticipo_pct == null ? [] : hitosDelAnticipo(f.anticipo_pct);
  return {
    schema: "propuesta-v2",
    formulario: { ...f, entrega_modo: f.incluye.includes("entrega") ? "incluida" : "cliente", hitos_pago: hitos },
    totales: calcular(f),
    empaque: empaqueDelPedido(f),
    condiciones,
    vigencia_hasta: sumarDias(condiciones.vigencia_dias),
    variacion_maxima_pct: VARIACION_MAXIMA_PCT,
  };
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
  if (f.lineas && f.entrega_modo !== "cliente") return `Puesto en tu bodega en ${f.ciudad_destino}.`;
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
  return f.entrega_modo === "cliente" ? `Puesto en ${f.bodega_ciudad}` : `Tu bodega en ${f.ciudad_destino}`;
}

/** Si pasó el último día para elegirla (hora de Colombia). */
export function estaVencida(d: DatosPropuesta): boolean {
  const hoy = new Date().toLocaleDateString("en-CA", { timeZone: "America/Bogota" });
  return Boolean(d.vigencia_hasta) && d.vigencia_hasta.slice(0, 10) < hoy;
}

/** «Al llegar a la bodega, antes de la entrega», sin repetir la etapa si la condición ya la dice. */
function cuandoSePaga(hito: HitoPagoPropuesta): string {
  const etapa = ESTADOS_HITO_PAGO.find((e) => e.value === hito.estado_condicion)?.label ?? hito.estado_condicion;
  const inicio = (texto: string) => texto.trim().toLowerCase().split(/\s+/).slice(0, 2).join(" ");
  return inicio(hito.condicion) === inicio(etapa) ? hito.condicion : `${etapa} · ${hito.condicion}`;
}

/** Los pagos acordados con su valor; el último ajusta el redondeo, como en la operación. */
export function pagosDe(d: DatosPropuesta): Array<{ nombre: string; porcentaje: string; detalle: string; monto: number }> {
  const hitos = d.formulario.hitos_pago ?? [];
  let resto = d.totales.total_cop;
  return hitos.map((hito, i) => {
    const monto = i === hitos.length - 1 ? resto : Math.round((d.totales.total_cop * hito.porcentaje) / 100);
    resto -= monto;
    return {
      nombre: hito.nombre,
      porcentaje: `${numeroCorto(hito.porcentaje, 2)} %`,
      detalle: cuandoSePaga(hito),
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
  const incluye: string[] = [];
  const noIncluye: string[] = [];
  const poner = (concepto: ConceptoIncluido, texto: string) => {
    (f.incluye?.includes(concepto) ?? true ? incluye : noIncluye).push(texto);
  };
  poner("producto", "compra en China");
  poner("flete", "flete internacional");
  (d.condiciones.seguro_incluido ? incluye : noIncluye).push("seguro");
  poner("nacionalizacion", "nacionalización");
  if (f.incluye) poner("iva", "IVA");
  if (f.requiere_permisos && f.permiso_cual) {
    (f.permiso_gestiona === "importadora" ? incluye : noIncluye).push(f.permiso_cual);
  }
  if (f.entrega_modo === "cliente") {
    if (mismaCiudad(f.bodega_ciudad, f.ciudad_destino)) incluye.push(`entrega en la bodega de ${f.bodega_ciudad}`);
    else noIncluye.push(`el flete de ${f.bodega_ciudad} a ${f.ciudad_destino}`);
  }
  else incluye.push(f.lineas ? `entrega en tu bodega en ${f.ciudad_destino}` : `entrega en ${f.ciudad_destino}`);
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
