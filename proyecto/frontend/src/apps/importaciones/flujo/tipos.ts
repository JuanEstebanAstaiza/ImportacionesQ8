/**
 * Tipos del flujo de Importación (`/importacion/*` en el backend, archivo
 * `backend/importacion/router.py`). Las fechas llegan como ISO en UTC sin zona
 * (el backend las calcula en días hábiles de Colombia): usar `fechaLimite()` de
 * `formato.ts` para mostrarlas.
 */

/** Un solo juego de estados para el comprador (models/cotizacion.ESTADO_PUBLICO). */
export type EstadoPublico =
  | "en_revision"
  | "devuelta"
  | "rechazada"
  | "publicada"
  | "con_propuestas"
  | "elegida_por_confirmar"
  | "conectada"
  | "cerrada_sin_eleccion"
  | "vencida_sin_propuestas";

/** Cómo ve una solicitud la importadora que la recibió. */
export type EstadoParaEmpresa =
  | "por_cotizar"
  | "borrador"
  | "enviada"
  | "te_eligieron"
  | "conectada"
  | "no_elegida"
  | "declinada"
  | "vencida";

export type Modalidad = "abierta" | "dirigida";

export interface Cupos {
  /** Propuestas que se piden (2 en abierta, 1 en dirigida). null en solicitudes antiguas sin tope. */
  pedidas: number | null;
  recibidas: number;
  /** Fecha de llegada de cada propuesta recibida, en orden. */
  llegadas: string[];
  limite: string | null;
  libres: number | null;
}

export interface Pregunta {
  id: string;
  tipo: "aclaracion" | "propuesta";
  propuesta_id: string | null;
  pregunta: string;
  respuesta: string | null;
  limite_respuesta_en: string | null;
  respondida_en: string | null;
  fecha: string;
  /** La hizo (o la recibió) la importadora que mira. */
  propia: boolean;
}

export interface CompradorAnonimo {
  tipo_negocio: string | null;
  ciudad: string | null;
  ha_importado: boolean;
}

export interface Solicitud {
  id: string;
  codigo: string;
  estado: string;
  estado_publico: EstadoPublico;
  modalidad: Modalidad;
  nombre_producto: string;
  descripcion: string;
  categoria: string | null;
  cantidad: number;
  unidad: string | null;
  fotos: string[];
  link_referencia: string | null;
  medidas: string | null;
  color: string | null;
  fecha_requerida: string | null;
  precio_objetivo_cop: number | null;
  ciudad_entrega: string | null;
  lugar_recepcion: string | null;
  proveedor_exterior: boolean | null;
  notas: string | null;
  fecha_creacion: string;
  publicada_en: string | null;
  limite_propuestas_en: string | null;
  plazo_pausado: boolean;
  cupos: Cupos;
  elegida: { propuesta_id: string; version: number; elegida_en: string; limite_confirmacion_en: string } | null;
  conexion_en: string | null;
  cerrada_en: string | null;
  motivo_cierre: string | null;
  preguntas: Pregunta[];
  operacion_id?: string | null;
  cotizacion_proveedor_url?: string | null;
  // Solo comprador / equipo
  importador_id?: string | null;
  importadora?: string | null;
  mensaje_revision?: string | null;
  // Solo equipo
  contacto_detectado?: Hallazgo[];
  limite_revision_en?: string | null;
  // Solo importadora
  comprador?: CompradorAnonimo;
  estado_para_mi?: EstadoParaEmpresa;
}

export interface Hallazgo {
  tipo: string;
  valor?: string;
  campo?: string;
}

export interface SolicitudResumen {
  id: string;
  codigo: string;
  nombre_producto: string;
  modalidad: Modalidad;
  estado: string;
  estado_publico: EstadoPublico;
  foto: string | null;
  fecha_creacion: string;
  publicada_en: string | null;
  limite_propuestas_en: string | null;
  limite_confirmacion_en: string | null;
  cupos: Cupos;
}

export interface MisSolicitudes {
  en_curso: number;
  max_en_curso: number;
  solicitudes: SolicitudResumen[];
}

export interface Parametros {
  lugares_recepcion: string[];
  propuestas_abierta: number;
  max_solicitudes_en_curso: number;
  dias_propuestas: number;
  dias_revision: number;
  dias_confirmar: number;
  revision_activa: boolean;
  /** Si está encendido el cobro por cotizar (tokens). Apagado: «Cotizar es gratis» y nada de saldo. */
  cobro_activo: boolean;
  incluye_opciones: Record<string, string>;
  momentos_pago: Record<MomentoPago, string>;
  topes_cancelacion: { antes_compra: number; en_produccion: number; embarcado: number };
}

/** Lo que manda el formulario C1 (POST /cotizaciones, que ya existía, con campos nuevos). */
export interface NuevaSolicitudEntrada {
  modalidad: Modalidad;
  importador_id?: string;
  pais_importacion: string;
  nombre_producto: string;
  descripcion_cliente: string;
  linea_producto: string;
  tipo_calidad: "estandar";
  cantidad_minima: number;
  unidad_cantidad?: string;
  fotos_producto: string[];
  ciudad_entrega: string;
  lugar_recepcion: string;
  proveedor_exterior: boolean;
  cotizacion_proveedor_url?: string;
  link_referencia?: string;
  medidas?: string;
  color?: string;
  fecha_requerida?: string;
  precio_objetivo_usd?: number;
  moneda_precio_objetivo?: "COP";
  notas_adicionales?: string;
  /** Si nace de Tendencias o de un catálogo (queda atribuida). */
  tendencia_item_id?: string;
  catalogo_producto_id?: string;
}

export interface EdicionSolicitud {
  nombre_producto?: string;
  descripcion_cliente?: string;
  cantidad_minima?: number;
  fotos_producto?: string[];
  ciudad_entrega?: string;
  lugar_recepcion?: string;
  proveedor_exterior?: boolean;
  cotizacion_proveedor_url?: string;
  link_referencia?: string;
  medidas?: string;
  color?: string;
  fecha_requerida?: string;
  precio_objetivo_cop?: number;
  notas_adicionales?: string;
}

// ---------- Propuesta ----------

export type MomentoPago = "conexion" | "embarque" | "entrega";

export interface HitoPago {
  nombre: string;
  porcentaje: number;
  momento: MomentoPago;
}

export interface FormularioPropuesta {
  precio_unitario_cop: number;
  cantidad: number;
  cantidad_minima: number;
  iva_pct: 0 | 5 | 19;
  lugar_entrega: string;
  dias_entrega: number;
  hitos_pago: HitoPago[];
  incluye: string[];
  no_incluye_otros?: string | null;
  permisos: string;
  supuestos: string;
  tolerancia_pct: number;
  seguro_transporte: string;
  dias_reporte_faltantes: number;
  cancelacion: { antes_compra: number; en_produccion: number; embarcado: number };
  documentos: string;
  descargue: string;
  responsable_operativo?: string | null;
  agencia_aduanas?: string | null;
  vigencia_dias: number;
  nota?: string | null;
}

export interface Desglose {
  producto_cop?: number | null;
  flete_cop?: number | null;
  seguro_cop?: number | null;
  nacionalizacion_cop?: number | null;
  transporte_cop?: number | null;
  otros_cop?: number | null;
  nota?: string | null;
}

/** Lo que guarda el backend en `condiciones_adicionales` (schema propuesta-v3). */
export interface DatosPropuesta {
  schema: "propuesta-v3";
  formulario: FormularioPropuesta;
  /** Calculado por el backend (`importacion/propuesta.calcular`). */
  totales: {
    precio_unitario_cop: number;
    unitario_con_iva_cop: number;
    subtotal_cop: number;
    iva_cop: number;
    total_cop: number;
    hitos: (HitoPago & { monto_cop: number })[];
  };
  /** Etiquetas listas para mostrar. */
  incluye?: string[];
  no_incluye?: string[];
  [clave: string]: unknown;
}

export interface FichaEmpresa {
  id: string;
  nombre: string;
  logo_url: string | null;
  ciudad: string | null;
  en_zarpi_desde: string | null;
  verificada: boolean;
  /** 0 → mostrar «Sin operaciones todavía». */
  operaciones_entregadas: number;
  calificacion: number | null;
}

export interface Propuesta {
  id: string;
  cotizacion_id: string;
  estado: "borrador" | "pendiente" | "aceptada" | "rechazada" | string;
  version: number;
  enviada_en: string | null;
  modificada_en: string | null;
  vigencia_hasta: string | null;
  subtotal_cop: number | null;
  iva_cop: number | null;
  total_cop: number | null;
  precio_unitario_cop: number | null;
  cantidad: number | null;
  empresa: FichaEmpresa;
  /** null en propuestas antiguas (v2): usar `condiciones_adicionales`. */
  datos: DatosPropuesta | null;
  condiciones_adicionales: string | null;
  /** Número de versiones guardadas. */
  versiones: number;
  // Solo la importadora dueña
  desglose_privado?: Desglose | null;
  compartir_desglose_con_zarpi?: boolean;
}

export interface VersionPropuesta {
  version: number;
  total_cop: number | null;
  datos: Record<string, unknown>;
  fecha: string;
}

export interface FormularioPropuestaInicial {
  iniciales: FormularioPropuesta;
  desglose: Desglose | null;
  compartir_desglose_con_zarpi: boolean;
  propuesta: Propuesta | null;
  puede_enviar: boolean;
  motivo: string | null;
  cupos: Cupos;
  limite_propuestas_en: string | null;
  incluye_opciones: Record<string, string>;
  momentos_pago: Record<MomentoPago, string>;
  topes_cancelacion: { antes_compra: number; en_produccion: number; embarcado: number };
}

export interface GuardarPropuestaEntrada {
  formulario: FormularioPropuesta;
  /** false = guardar borrador (lo único que puede un asesor). */
  enviar: boolean;
  desglose?: Desglose | null;
  compartir_desglose_con_zarpi?: boolean;
}

export type MotivoEleccion = "precio" | "tiempo" | "condiciones" | "otro";

// ---------- Importadora ----------

export interface SolicitudPorCotizar {
  id: string;
  codigo: string;
  nombre_producto: string;
  modalidad: Modalidad;
  categoria: string | null;
  cantidad: number;
  unidad: string | null;
  comprador: CompradorAnonimo;
  estado_para_mi: EstadoParaEmpresa;
  estado_publico: EstadoPublico;
  limite_propuestas_en: string | null;
  plazo_pausado: boolean;
  limite_confirmacion_en: string | null;
  cupos: { recibidas: number; pedidas: number | null; libres: number | null };
  publicada_en: string | null;
}

export interface PorCotizar {
  contadores: { por_cotizar: number; enviadas: number; vencidas: number; te_eligieron: number };
  solicitudes: SolicitudPorCotizar[];
}

export interface TeEligieron {
  cotizacion_id: string;
  propuesta_id: string;
  nombre_producto: string;
  version: number;
  elegida_en: string;
  limite_confirmacion_en: string;
  total_cop: number | null;
  /** Hay una fracción de comisión vencida: no puede confirmar hasta pagarla. */
  comision_bloquea: boolean;
}

// ---------- Conexión ----------

export interface CuentaRegistrada {
  banco: string;
  titular: string;
  tipo_cuenta: "ahorros" | "corriente";
  numero?: string;
  terminacion?: string;
  certificacion_url?: string;
  verificada: boolean;
  verificada_en?: string | null;
  actualizada_en?: string;
}

export interface Conexion {
  conexion_en: string;
  producto: string;
  operacion_id: string | null;
  importadora: {
    nombre: string | null;
    te_atiende: string | null;
    whatsapp: string | null;
    correo: string | null;
    cuenta_registrada: Partial<CuentaRegistrada> | null;
  };
  comprador: { nombre: string | null; whatsapp: string | null; correo: string | null };
}

export interface CuentaRegistradaEntrada {
  banco: string;
  titular: string;
  tipo_cuenta: "ahorros" | "corriente";
  numero: string;
  certificacion_url: string;
}

// ---------- Operación ----------

export type EstadoHito = "bloqueado" | "pendiente" | "registrado" | "confirmado" | "observado";

export interface HitoOperacion {
  id: string;
  numero: number;
  nombre: string;
  porcentaje: number;
  monto_cop: number;
  momento: MomentoPago;
  estado: EstadoHito;
  /** Texto listo para mostrar, p. ej. «Anticipo confirmado». */
  etiqueta: string;
  comprobante_url: string | null;
  nota: string | null;
  observacion: string | null;
  registrado_en: string | null;
  confirmado_en: string | null;
}

export interface SoporteOperacion {
  id: string;
  tipo: string;
  tipo_nombre: string;
  etapa: string | null;
  nombre: string;
  url: string;
  fecha: string | null;
}

export interface Operacion {
  id: string;
  /** «OP-XXXXXXXX»: así se nombra en todas las pantallas (nunca «orden» ni «ORD»). */
  codigo: string;
  cotizacion_id: string;
  producto: string | null;
  estado: string;
  etapa: string;
  etapas: { estado: string; nombre: string; fecha: string | null }[];
  /** Siguiente etapa y lo que falta para marcarla (soportes o pagos). */
  siguiente: { estado: string; nombre: string; falta: string[] } | null;
  moneda: "COP";
  cantidad: number;
  subtotal_cop: number | null;
  iva_cop: number | null;
  total_cop: number | null;
  unitario_mas_iva_cop: number | null;
  unitario_con_iva_cop: number | null;
  propuesta_version: number | null;
  pagado_cop: number;
  avance_pago_pct: number;
  hitos: HitoOperacion[];
  soportes: SoporteOperacion[];
  tipos_soporte: Record<string, string>;
  soporte_requerido: Record<string, string[]>;
  cerrada_en: string | null;
  pide_calificacion: boolean;
}

// ---------- Comisión ----------

export interface Tramo {
  /** Límite superior del tramo en pesos; null = sin límite (último tramo). */
  hasta: number | null;
  porcentaje: number;
}

export type EstadoComision = "pendiente" | "vencida" | "en_revision" | "pagada";

export interface DetalleTramo {
  desde: number;
  hasta: number | null;
  porcentaje: number;
  base: number;
  valor: number;
}

export interface FraccionComision {
  id: string;
  numero: number;
  nombre: string;
  porcentaje: number;
  monto_cop: number;
  estado: "por_causar" | "por_pagar" | "pagada";
  vence_en: string | null;
  pagada_en: string | null;
  vencida: boolean;
}

export interface Comision {
  id: string;
  orden_id: string;
  codigo_operacion: string;
  producto: string | null;
  valor_base_cop: number;
  tramos: Tramo[];
  /** Cálculo por tramo (marginal): cada tramo cobra su % solo sobre la parte del valor que cae en él. */
  detalle: DetalleTramo[];
  comision_cop: number;
  iva_pct: number;
  iva_cop: number;
  estado: EstadoComision;
  objecion: string | null;
  limite_revision_en: string | null;
  fecha_creacion: string;
  fracciones: FraccionComision[];
  /** Solo en la lista del admin. */
  importadora?: string;
}

export interface MiCuenta {
  /** Módulo de comisión encendido en Admin › Módulos. */
  activa: boolean;
  configuracion: { tramos: Tramo[]; iva_pct: number };
  bloquea_conexiones: boolean;
  total_por_pagar_cop: number;
  comisiones: Comision[];
}

export interface ConfigComision {
  activa: boolean;
  tramos: Tramo[];
  iva_pct: number;
  accesos_rapidos: Record<string, { nombre: string; tramos: Tramo[] }>;
  historial: { tramos: Tramo[]; iva_pct: number; usuario: string | null; nota: string | null; fecha: string }[];
}

export interface SimulacionComision {
  comision_cop: number;
  detalle: DetalleTramo[];
}

// ---------- Equipo de Zarpi ----------

export interface SolicitudEnCola {
  id: string;
  codigo: string;
  nombre_producto: string;
  modalidad: Modalidad;
  categoria: string | null;
  comprador: string;
  importadora: string | null;
  llego_en: string;
  /** El comprador la corrigió tras una devolución. */
  reenviada: boolean;
  limite_revision_en: string | null;
  /** Cuántos datos de contacto se detectaron (se ocultan al publicar). */
  contacto_detectado: number;
}

export interface ColaRevision {
  contadores: { por_revisar: number; por_vencer: number };
  solicitudes: SolicitudEnCola[];
  por_vencer: {
    revisiones: { id: string; nombre_producto: string; limite: string | null }[];
    cupos: { id: string; nombre_producto: string; limite: string | null; libres: number | null }[];
    elecciones: { id: string; nombre_producto: string; limite: string | null }[];
    preguntas: { id: string; cotizacion_id: string; tipo: string; limite: string | null }[];
  };
}

export interface EventoHistorial {
  tipo: string;
  fecha: string;
  usuario: string | null;
  rol: string | null;
  estado_anterior: string | null;
  estado_nuevo: string | null;
  detalle: string | null;
  datos: Record<string, unknown> | null;
}

export interface ParametrosAdmin {
  numericos: Record<string, { valor: number; minimo: number; maximo: number; descripcion: string }>;
  lugares_recepcion: string[];
}
