import { apiRequest, getStoredToken, resolveApiUrl } from "@/services/api-client";
import type { CondicionesPropuesta, FormularioPropuesta } from "@apps/importaciones/features/propuestas/calculo";
import type { ReferenciaExtra } from "@/types/quote";

/** Sello otorgado por la plataforma, tal como llega en el catálogo. */
export interface BackendCertificacionOtorgada {
  id: string;
  certificacion_id: string;
  nombre: string;
  descripcion: string;
  logo_url: string | null;
  peso_publicidad: number;
  fecha_otorgada: string | null;
}

export interface BackendImporter {
  id: string;
  nombre_empresa: string;
  /** Solo llega al equipo de Zarpi y a la propia empresa. */
  nit?: string | null;
  logo_url?: string | null;
  certificaciones?: BackendCertificacionOtorgada[];
  /** Suma de los pesos de sus sellos, disponible para uso administrativo. */
  puntaje_publicidad?: number;
  /** Órdenes que la empresa llevó hasta "entregado" (trayectoria pública). */
  proyectos_completados?: number;
  /**
   * Quién atiende en la empresa: sus asesores activos o, si no tiene, la
   * cuenta responsable ("importador"). Solo el nombre: la ficha es pública.
   */
  asesores?: Array<{ id: string; nombre: string; rol: "asesor" | "importador" | string }>;
  especialidad_producto: string[];
  paises_origen: string[];
  calificacion_promedio?: number | null;
  tiempo_respuesta_promedio?: string | null;
  capacidad_volumen?: number | null;
  perfil_publico?: Record<string, unknown> | null;
  solo_cotizaciones_directas?: boolean;
  estado?: string;
  verificado: boolean;
  /** Empresa de prueba: solo la ven otras cuentas de prueba y el equipo de Zarpi. */
  es_prueba?: boolean;
  /** Prefijo de la empresa en el shipping mark (ej. "ctl"). */
  shipping_mark_prefijo?: string | null;
  fecha_registro: string;
  tier_minimo_requerido?: string;
  /** Máximo de cotizaciones que la empresa acepta recibir por día; null = sin límite. */
  limite_cotizaciones_diarias?: number | null;
  /** Pedido mínimo que acepta la empresa y su unidad (criterio de asignación). */
  pedido_minimo?: number | null;
  pedido_minimo_unidad?: UnidadCantidad | null;
  /** Lo que el comprador ve para confiar: directorio, perfil y cabecera de cada propuesta. */
  confianza?: ConfianzaImportadora | null;
}

/** Ver `backend/services/perfil_confianza.py`. */
export interface ConfianzaImportadora {
  verificada: boolean;
  verificada_en?: string | null;
  verificaciones: Array<{ tipo: string; nombre: string; fecha?: string | null }>;
  solicitudes_recibidas: number;
  /** null con menos de 3 solicitudes recibidas en 90 días. */
  tasa_respuesta_pct: number | null;
  operaciones_entregadas: number;
  n_calificaciones: number;
  /** null con menos de 3 calificaciones: «Sin valoraciones aún». */
  calificacion_promedio: number | null;
  video?: { url: string; titulo: string; duracion_segundos?: number | null } | null;
  fotos_bodega: Array<{ url: string; titulo: string }>;
  tarifa_m3_ref?: number | null;
  miembro_desde?: string | null;
}

/** "unidades" o "m3" (metros cúbicos). */
export type UnidadCantidad = "unidades" | "m3";

/** Uso del cupo diario de cotizaciones de la empresa (`GET /importadores/cupo-diario`). */
export interface BackendCupoDiario {
  importador_id: string;
  limite_cotizaciones_diarias: number | null;
  recibidas_hoy: number;
  disponibles_hoy: number | null;
  cupo_agotado: boolean;
  /** Momento (UTC) en que el contador vuelve a cero. */
  reinicia_en: string;
}

export interface BackendCotizacion {
  /** Solo en las vistas del admin: la pidió (o la recibe) una cuenta de prueba. */
  es_prueba?: boolean;
  id: string;
  /** Si la empresa a la que iba dirigida la rechazó: su motivo. */
  motivo_rechazo?: string | null;
  solicitante_id?: string | null;
  importador_id: string | null;
  modalidad: "dirigida" | "abierta";
  tier_minimo_requerido?: string;
  desbloqueada_por_puntos?: boolean;
  solicitante_tier?: string;
  solicitante_puntos_cotizacion?: number;
  bloqueada?: boolean;
  foto_producto?: string | null;
  fotos_producto?: string[];
  pais_importacion: string;
  nivel_personalizacion?: string | null;
  nombre_producto: string;
  descripcion_cliente: string;
  link_referencia?: string | null;
  no_puede_cambiar?: string | null;
  linea_producto: string;
  tipo_calidad: string;
  modalidad_importacion?: string | null;
  cantidad_minima: number | null;
  unidad_cantidad?: UnidadCantidad;
  modo_cantidad?: "exacta" | "aprox" | "presupuesto";
  presupuesto_min_cop?: number | null;
  presupuesto_max_cop?: number | null;
  referencias_extra?: ReferenciaExtra[];
  precio_objetivo_usd: number | null;
  precio_objetivo_moneda?: string | null;
  moneda_precio_objetivo?: string | null;
  incoterm: string;
  notas_adicionales?: string | null;
  /** Parte del shipping mark que escribe el cliente (ej. "prendas control"). */
  shipping_mark_sufijo?: string | null;
  /** Marca ya compuesta ("ctl-prendascontrol"); null mientras no se sepa la empresa. */
  shipping_mark?: string | null;
  campos_personalizados_valores?: Record<string, unknown> | null;
  /** Ciudad a la que el comprador quiere el producto. */
  ciudad_entrega?: string | null;
  /** «¿Dónde lo recibes?» (bodega, oficina, domicilio…). */
  lugar_recepcion?: string | null;
  medidas?: string | null;
  color?: string | null;
  /** AAAA-MM-DD en que el comprador lo necesita. */
  fecha_requerida?: string | null;
  tiene_proveedor?: boolean | null;
  cotizacion_proveedor_archivo_id?: string | null;
  asesor_asignado_id?: string | null;
  conversacion_id?: string | null;
  estado: string;
  fecha_creacion: string;
  fecha_actualizacion: string;
  fecha_publicacion?: string | null;
  fecha_limite_propuestas?: string | null;
  /** Abiertas: propuestas ya enviadas y el tope (parámetro `propuestas_por_abierta`). */
  propuestas_enviadas?: number | null;
  cupo_propuestas?: number | null;
  /** Para el comprador: cuántas la tienen y aún no responden. */
  importadoras_cotizando?: number | null;
  /** Solo en la vista de una importadora: quién pide, sin decir quién es. */
  resumen_comprador?: ResumenComprador | null;
  /** Solo en la cola de revisión del equipo (Z1). */
  solicitante_nombre?: string | null;
  /** Cola de revisión del admin: importadora destino de una dirigida. */
  importador_destino_nombre?: string | null;
  /** Estado para el comprador (C0/C2); la vista de la importadora no lo trae. */
  estado_publico?: EstadoPublicoSolicitud | null;
  /** Decisión E: cuándo se cierra sola si el comprador no elige. */
  cierre_sin_eleccion_en?: string | null;
  motivo_cierre?: string | null;
  motivo_cierre_detalle?: string | null;
  cerrada_en?: string | null;
  plazo_suspendido_en?: string | null;
  aclaraciones_previas_habilitadas?: boolean;
}

export interface PendienteVencimiento {
  tipo: "recepcion" | "eleccion" | "pregunta";
  id: string;
  cotizacion_id: string;
  producto: string;
  fecha_limite: string;
}

/** Una versión de una propuesta (`GET /propuestas/{id}/versiones`). */
export type EstadoPublicoSolicitud =
  | "en_revision" | "devuelta" | "publicada" | "con_propuestas" | "elegida_por_confirmar"
  | "conectada" | "operacion_cerrada" | "cerrada_sin_eleccion" | "vencida_sin_propuestas"
  | "rechazada" | "rechazada_por_importadora" | "cancelada";

export type MotivoCierre = "precio" | "tiempo" | "condiciones" | "ya_no_lo_necesito" | "otro";

/** La única cuenta a la que el comprador le paga a la importadora. */
export interface CuentaRegistrada {
  banco: string;
  tipo_cuenta: string;
  titular: string;
  ultimos_digitos: string;
  numero_cuenta: string | null;
  verificada: boolean;
  verificada_en: string | null;
  actualizada_en: string | null;
}

export interface ContextoRevision {
  comprador: { nombre: string | null; email: string | null; tipo_negocio: string | null; ciudad: string | null };
  llego_en: string;
  contactos_detectados: Array<{ campo: string; tipo: string | null; valor: string | null }>;
  historial: Array<{ tipo: string; fecha: string; quien: string | null; rol: string | null; estado_nuevo: string | null; motivo: string | null; detalle: string | null }>;
}

export interface ResumenComprador {
  tipo_negocio: string | null;
  ciudad: string | null;
  ha_importado: boolean;
}

export interface PropuestaVersion {
  version: number;
  actual: boolean;
  /** La que eligió el comprador: la que vale para la orden. */
  elegida: boolean;
  precio_ofrecido_usd: number | null;
  tiempo_estimado_entrega: string | null;
  /** Ya proyectadas por rol: el comprador no recibe el desglose privado. */
  condiciones_adicionales: string | null;
  cantidad: number | null;
  moq_unit: string | null;
  vigente_desde: string | null;
  vigente_hasta: string | null;
}

export interface CreateCotizacionPayload {
  modalidad: "dirigida" | "abierta";
  importador_id?: string;
  /** Fotos del producto en orden; la primera es la portada. Máximo 10. */
  fotos_producto?: string[];
  /** De dónde sale la solicitud; el backend valida que el comprador tenga acceso. */
  origen?: "directa" | "tendencias" | "catalogo";
  tendencia_edicion_id?: string | null;
  tendencia_producto_id?: string;
  catalogo_producto_id?: string;
  pais_importacion: string;
  nombre_producto: string;
  descripcion_cliente: string;
  link_referencia?: string;
  no_puede_cambiar?: string;
  linea_producto: string;
  tipo_calidad: "economica" | "estandar" | "premium";
  nivel_personalizacion?: string;
  modalidad_importacion?: string;
  cantidad_minima?: number | null;
  unidad_cantidad?: UnidadCantidad;
  modo_cantidad?: "exacta" | "aprox" | "presupuesto";
  presupuesto_min_cop?: number | null;
  presupuesto_max_cop?: number | null;
  referencias_extra?: ReferenciaExtra[];
  precio_objetivo_usd?: number;
  precio_objetivo_moneda?: string;
  moneda_precio_objetivo?: string;
  incoterm?: string;
  notas_adicionales?: string;
  shipping_mark_sufijo?: string;
  campos_personalizados_valores?: Record<string, unknown>;
  ciudad_entrega?: string;
  /** «¿Dónde lo recibes?»: una de `parametros_importacion.lugares_recepcion`. */
  lugar_recepcion?: string;
  medidas?: string;
  color?: string;
  /** AAAA-MM-DD, hoy o después. */
  fecha_requerida?: string;
  tiene_proveedor?: boolean;
  cotizacion_proveedor_archivo_id?: string;
  tier_minimo_requerido?: string;
}

export interface BackendAsesor {
  id: string;
  email: string;
  nombre: string | null;
  telefono: string | null;
  activo: boolean;
  fecha_creacion: string;
  roles_equipo: string[];
  ultimo_login_at: string | null;
  desactivado_en: string | null;
}

/** Pantalla Equipo. */
export interface EquipoEmpresa {
  empresa: string;
  personas: BackendAsesor[];
  invitaciones: BackendInvitacionEquipo[];
  actividad: { id: string; persona: string; texto: string; fecha: string }[];
}

/** Qué se movió al reasignar trabajo entre cuentas de la empresa. */
export interface BackendReasignacion {
  cotizaciones_reasignadas: number;
  ordenes_reasignadas: number;
  conversaciones_reasignadas: number;
}

export interface BackendAsesorEstadoResponse extends BackendAsesor, BackendReasignacion {}

export interface UpdateAsesorEstadoPayload {
  activo: boolean;
}

export interface InvitarEquipoPayload {
  email: string;
  nombre: string;
  roles: string[];
}

export interface BackendInvitacionEquipo {
  id: string;
  email: string;
  nombre: string | null;
  roles: string[];
  estado: "pendiente" | "vencida" | "error_envio";
  fecha_creacion: string;
  expira_en: string;
  correo_enviado?: boolean | null;
}

export interface BackendExpedienteDocumento {
  tipo: string;
  titulo: string;
  estado: "faltante" | "cargado" | "en_revision" | "aprobado" | "devuelto" | "vencido";
  obligatorio: boolean;
  por_confirmar: boolean;
  archivo_id: string | null;
  fecha_emision: string | null;
  vence_en: string | null;
  nota_revision: string | null;
}

export interface BackendExpedienteImportador {
  importador_id: string;
  nombre_empresa: string;
  estado: string;
  enviado_a_revision_en: string | null;
  plazo_revision_hasta: string | null;
  proxima_verificacion_en: string | null;
  motivo_devolucion: string | null;
  faltantes: string[];
  documentos: BackendExpedienteDocumento[];
}

export interface BackendContactoAsesor {
  usuario_id: string;
  nombre: string | null;
  foto_url: string | null;
}

export interface BackendPropuesta {
  id: string;
  /** Quién del equipo la envió; solo lo ve la empresa. */
  enviada_por?: string | null;
  cotizacion_id: string;
  importador_id: string;
  precio_ofrecido_usd: number;
  tiempo_estimado_entrega: string;
  /** null para el comprador en las propuestas del formulario nuevo. */
  incoterm: string | null;
  condiciones_adicionales: string | null;
  estado: string;
  creado_por_usuario_id: string | null;
  preaceptada_por_solicitante: boolean;
  preaceptada_por_empresa: boolean;
  elegida_en?: string | null;
  confirmar_hasta?: string | null;
  version_elegida?: number | null;
  /** Cantidad que cubre el precio (null = la pedida en la cotización). */
  cantidad?: number | null;
  moq_unit?: "unidades" | "USD" | null;
  fecha_envio?: string | null;
  /**
   * Veces que la empresa reescribió la propuesta DESPUÉS de enviarla, y cuándo
   * fue el último cambio. El comprador tiene que verlo: lo que compara ya no
   * es la oferta que llegó. La versión que se muestra es `revisiones + 1`.
   */
  revisiones?: number;
  fecha_modificacion?: string | null;
  /** Venció y el comprador pidió el precio nuevo; se borra al enviar otra versión. */
  actualizacion_pedida_en?: string | null;
  /** El comprador pidió precio para esta cantidad, fuera de los escalones. */
  cantidad_pedida?: number | null;
  /** Si el cliente eligió otra propuesta: por qué (precio, tiempo, condiciones, otro). */
  motivo_descarte?: string | null;
  motivo_descarte_detalle?: string | null;
  /** Solo para el comprador: la empresa y cómo cumple. */
  empresa?: BackendEmpresaPropuesta | null;
  contacto_asesor: BackendContactoAsesor | null;
}

export interface PreguntaPropuesta {
  id: string;
  propuesta_id: string;
  pregunta: string;
  fecha_pregunta: string;
  responder_hasta: string;
  respuesta: string | null;
  fecha_respuesta: string | null;
  estado: "pendiente" | "respondida" | "vencida";
}

export interface AclaracionCotizacion {
  id: string;
  cotizacion_id: string;
  pregunta: string;
  fecha_pregunta: string;
  respuesta: string | null;
  fecha_respuesta: string | null;
  estado: "pendiente" | "respondida";
}

export interface BackendEmpresaPropuesta {
  importador_id: string;
  nombre_empresa: string;
  logo_url: string | null;
  verificado: boolean;
  calificacion_promedio: number;
  total_resenas: number;
  pedidos_entregados: number;
  pedidos_en_curso: number;
  confianza?: ConfianzaImportadora | null;
}

export type MotivoEleccion = "precio" | "tiempo" | "condiciones" | "otro";

/** Una solicitud que la empresa todavía no responde, con su tiempo de espera. */
export interface BackendPendienteResponder {
  cotizacion_id: string;
  nombre_producto: string;
  linea_producto: string;
  modalidad: string;
  cantidad: number;
  unidad: UnidadCantidad;
  recibida: string;
  horas_esperando: number;
  /** a_tiempo (< 24 h) · atencion (24–48 h) · urgente (> 48 h) */
  nivel: "a_tiempo" | "atencion" | "urgente";
  con_borrador: boolean;
}

export type EtapaPedido = "compra" | "embarque" | "transito" | "nacionalizacion" | "entrega";
export type MotivoPerdida = MotivoEleccion | "sin_motivo";

/** Desglose visible después de confirmar la operación y su primer abono. */
export interface BackendResumenFinancieroConfirmado {
  monto_total_operacion_cop: number;
  monto_pagado_cop: number;
  monto_pendiente_confirmado_cop: number;
}

/** Panel comercial de la empresa (`GET /importadores/panel`), montos en COP. */
export interface BackendPanelEmpresa {
  importador_id: string;
  desde: string | null;
  moneda: "COP";
  trm: number;
  trm_fuente: string;
  solicitudes_recibidas: number;
  propuestas_enviadas: number;
  propuestas_aceptadas: number;
  propuestas_descartadas: number;
  propuestas_esperando: number;
  conversion_pct: number | null;
  cierre_uno_de_cada: number | null;
  tasa_respuesta_pct: number | null;
  tiempo_promedio_respuesta_horas: number | null;
  valor_cerrado_cop: number;
  /** Dato histórico del API; no se muestra en el dashboard hasta confirmar pago. */
  valor_promedio_cerrado_cop: number | null;
  valor_esperando_cop: number;
  resumen_financiero_confirmado: BackendResumenFinancieroConfirmado | null;
  pedidos_por_etapa: Record<EtapaPedido, number>;
  pedidos_entregados: number;
  /** De las entregadas, las ya cerradas con su factura. */
  operaciones_cerradas?: number;
  /** Las etapas y nombres de la operación (revisión 9 dic, 56). */
  operaciones_por_etapa?: { estado: string; etiqueta: string; cantidad: number }[];
  /** El comprador la eligió y falta que la empresa confirme (revisión 9 dic, 44). */
  propuestas_elegidas_por_confirmar?: number;
  elegidas_por_confirmar?: { cotizacion_id: string; propuesta_id: string; nombre_producto: string | null; confirmar_hasta: string | null; total_cop: number | null }[];
  motivos_perdida: Record<MotivoPerdida, number>;
  pendientes_responder: BackendPendienteResponder[];
  total_pendientes_responder: number;
}

/** TRM que usa la plataforma hoy (`GET /trm`). */
export interface BackendTrm {
  valor: number;
  fuente: string;
  vigencia: string | null;
  fecha_consulta: string | null;
}

export interface CreatePropuestaPayload {
  cotizacion_id: string;
  /**
   * Propuesta rápida (features/propuestas). Con ella el backend calcula precio,
   * tiempo, incoterm y condiciones, y los cuatro campos de abajo sobran.
   */
  formulario?: FormularioPropuesta;
  precio_ofrecido_usd?: number;
  tiempo_estimado_entrega?: string;
  incoterm?: string;
  condiciones_adicionales?: string;
  cantidad?: number;
  moqUnit?: "unidades" | "USD";
}

export interface PreAceptarPropuestaPayload {
  aceptar: boolean;
  motivo_eleccion?: MotivoEleccion;
  motivo_detalle?: string;
  cuenta_id?: string;
  /** Solo el comprador: cuántas unidades quiere. */
  cantidad?: number;
  /** Solo el comprador, con varias referencias: la cantidad de cada referencia extra. */
  cantidades?: Record<string, number>;
}

export interface StartNegotiationPayload {
  importador_id: string;
}

export interface BackendUserProfile {
  id: string;
  email: string;
  rol: "solicitante" | "importador" | "asesor" | "admin";
  importador_id: string | null;
  nombre: string | null;
  telefono: string | null;
  foto_url: string | null;
  activo: boolean;
  perfil_completo: boolean;
  fecha_creacion: string;
  tier?: string;
  puntos_cotizacion?: number;
  /** Curador de Tendencias (capacidad aparte del rol). */
  es_curador?: boolean;
  /** Equipo de una importadora: sus roles y lo que puede hacer (shared/permisos). */
  roles_equipo?: string[];
  permisos?: string[];
  /** Cotizaciones gratis ganadas en el reto: se gastan antes que los tokens. */
  cotizaciones_gratis?: number;
  /** Plan de acceso vigente y las solicitudes que le quedan (se gastan antes que los tokens). */
  plan_vigente?: boolean;
  solicitudes_plan_vigentes?: number;
  /** Registro público apagado: entra y navega, pero no publica hasta la apertura. */
  en_lista_espera?: boolean;
}

export interface BackendCotizantePerfilPublico {
  solicitante_id: string;
  nombre: string;
  volumen_total_importaciones: {
    peso_total_kg: number;
    volumen_total_m3: number;
    contenedores_total: number;
  };
  cantidad_importaciones: {
    total: number;
    dentro_plataforma: number;
    fuera_plataforma: number;
  };
  valor_promedio_importacion_usd: number;
  actividad_plataforma: {
    cotizaciones_solicitadas: number;
    ordenes_generadas: number;
    valor_promedio_operaciones_usd: number;
  };
}

export interface UpdateUserProfilePayload {
  nombre?: string;
  telefono?: string;
  foto_url?: string;
}

export interface UpdateImporterPayload {
  nombre_empresa?: string;
  nit?: string;
  logo_url?: string;
  especialidad_producto?: string[];
  paises_origen?: string[];
  tiempo_respuesta_promedio?: string;
  capacidad_volumen?: number;
  perfil_publico?: Record<string, unknown>;
  solo_cotizaciones_directas?: boolean;
  shipping_mark_prefijo?: string;
  /** null quita el límite; omitirlo lo deja como está. */
  limite_cotizaciones_diarias?: number | null;
  /** null quita el pedido mínimo; omitirlo lo deja como está. */
  pedido_minimo?: number | null;
  pedido_minimo_unidad?: UnidadCantidad | null;
}

/**
 * Una entrada del historial tal y como la devuelve `EstadoOrdenItem` del
 * backend. Antes se declaraba `{estado, fecha, nota}`, campos que el backend
 * nunca ha enviado: el historial llegaba entero como `undefined` y el
 * seguimiento salía vacío en pantalla.
 */
export interface BackendEstadoOrdenItem {
  id: string;
  orden_id: string;
  estado_anterior: string | null;
  estado_nuevo: string;
  fecha_cambio: string;
  /** Quién del equipo lo hizo; solo lo ve la empresa. */
  por?: string | null;
}

export interface BackendDocumentoOrdenItem {
  id: string;
  orden_id: string;
  nombre: string;
  url: string;
  tipo: string;
  fecha?: string | null;
  por?: string | null;
}

/* ------------------------------------------------------------------
 * Resenas de empresas importadoras
 * ---------------------------------------------------------------- */

export interface BackendResena {
  id: string;
  importador_id: string;
  orden_id: string;
  calificacion: number;
  comentario?: string | null;
  puntualidad?: number | null;
  calidad_producto?: number | null;
  comunicacion?: number | null;
  respuesta_empresa?: string | null;
  fecha_respuesta?: string | null;
  visible: boolean;
  /** Nombre de pila de quien la escribio; el backend no expone su correo ni su id. */
  autor_nombre?: string | null;
  fecha_creacion: string;
}

export interface BackendResumenResenas {
  promedio: number;
  total: number;
  /** Reparto por estrellas: {"5": 12, "4": 3, ...} */
  reparto: Record<string, number>;
  puntualidad?: number | null;
  calidad_producto?: number | null;
  comunicacion?: number | null;
  /** Operaciones en las que lo recibido no era lo de la foto de la propuesta. */
  no_coincidieron?: number;
}

/** Orden ya entregada que todavia no tiene resena. */
export interface BackendOrdenResenable {
  orden_id: string;
  importador_id: string;
  nombre_empresa: string;
  producto: string;
  fecha_creacion: string;
}

export interface CrearResenaPayload {
  orden_id: string;
  calificacion: number;
  comentario?: string;
  puntualidad?: number;
  calidad_producto?: number;
  comunicacion?: number;
}

/* ------------------------------------------------------------------
 * Presentacion de la empresa (video breve y fotos)
 * ---------------------------------------------------------------- */

export type TipoEvidenciaImportador =
  | "certificado"
  | "foto_fabrica"
  | "foto_bodega"
  | "catalogo"
  | "moq_doc"
  | "video_presentacion"
  | "foto_producto"
  | "otro";

export interface BackendEvidenciaImportador {
  id: string;
  importador_id: string;
  tipo: TipoEvidenciaImportador;
  titulo: string;
  descripcion?: string | null;
  url: string;
  duracion_segundos?: number | null;
  /** "pendiente" | "aprobada" | "rechazada": solo las aprobadas salen en la ficha publica. */
  estado: string;
  nota_revision?: string | null;
  fecha_creacion?: string | null;
  fecha_revision?: string | null;
}

export interface CrearEvidenciaPayload {
  tipo: TipoEvidenciaImportador;
  titulo: string;
  descripcion?: string;
  url: string;
  /** Duración del video medida en el navegador (obligatoria para el video). */
  duracion_segundos?: number;
}

/* ------------------------------------------------------------------
 * Referidos
 * ---------------------------------------------------------------- */

export interface BackendCodigoReferido {
  codigo: string;
  activo?: boolean;
}

export interface BackendEstadisticasReferido {
  total_referidos: number;
  creditos_ganados: number;
}

export interface BackendOrder {
  id: string;
  cotizacion_id: string;
  importador_id: string;
  solicitante_id: string;
  asesor_asignado_id: string | null;
  asesor_nombre: string | null;
  estado: string;
  precio_acordado_usd: number;
  tiempo_estimado_entrega: string | null;
  condiciones_adicionales: string | null;
  /** Marca de embarque congelada al crear la orden ("ctl-prendascontrol"). */
  shipping_mark: string | null;
  /** «ORD-…» desde la aceptación mutua; «OP-…» (mismo número) desde el anticipo. */
  codigo?: string | null;
  /** Etapa del documento: «Anticipo pendiente», «Entregado · por facturar», «Cerrada»… */
  etapa?: string | null;
  en_disputa: boolean;
  motivo_disputa: string | null;
  conversacion_id: string | null;
  /** «¿Lo recibiste bien?»: plazo, confirmación y novedad (desde «Entregado»). */
  recepcion?: BackendRecepcionOrden | null;
  /** El comprador, solo para la importadora (ya hubo Conexión). */
  cliente?: BackendClienteOrden | null;
  /** Solo en el detalle; el comprador la recibe con la operación cerrada. */
  factura?: BackendFacturaOperacion | null;
  /** Solo en el detalle de las operaciones con el formato único de propuesta. */
  fotos?: BackendFotosOperacion | null;
  cerrada_en?: string | null;
  /** Quién la cerró; solo del lado de la empresa. */
  cerrada_por?: string | null;
  /** Juntar operaciones: esta pasó a otra y quedó cancelada. */
  unida_a_orden_id?: string | null;
  historial_estados: BackendEstadoOrdenItem[];
  documentos_adjuntos: BackendDocumentoOrdenItem[];
}

/** Tarjeta «Factura de la operación»: ver backend/services/factura_orden.py. */
export interface BackendFacturaOperacion {
  archivo: { id: string; nombre: string; extension: string | null; url: string } | null;
  numero: string | null;
  valor_cop: number | null;
  /** AAAA-MM-DD. */
  fecha_emision: string | null;
  subida_en: string | null;
  subida_por: string | null;
  /** null en las operaciones anteriores en USD: el valor no se compara. */
  total_operacion_cop: number | null;
  /** Lo que falta por confirmar de los pagos; null si no consta o si mira el comprador. */
  saldo_pendiente_cop?: number | null;
  /** La emisión va entre este día y hoy. */
  fecha_minima: string;
  puede_cerrar: boolean;
}

export interface BackendFotoOperacion {
  id: string;
  url: string;
  /** AAAA-MM-DD. */
  tomada_el: string | null;
  fecha: string;
}

/** Propuesta, lote antes del despacho y lo recibido: ver backend/services/fotos_operacion.py. */
export interface BackendFotosOperacion {
  de_la_propuesta: string[];
  del_lote: BackendFotoOperacion[];
  recibidas: BackendFotoOperacion[];
  enviadas_en: string | null;
  objetar_hasta: string | null;
  aceptadas_en: string | null;
  duda: string | null;
  duda_en: string | null;
  respuesta: string | null;
  respondida_en: string | null;
  puede_subir: boolean;
  puede_responder: boolean;
  puede_objetar: boolean;
  puede_aceptar: boolean;
  /** Por qué todavía no se puede marcar el despacho. */
  bloqueo: string | null;
}

export interface BackendRecepcionOrden {
  entregado_en: string | null;
  confirmar_hasta: string | null;
  recibido_confirmado_en: string | null;
  recibido_automatico: boolean;
  novedad: string | null;
  novedad_reportada_en: string | null;
  novedad_abierta: boolean;
  puede_confirmar: boolean;
  puede_reportar: boolean;
  /** Qué sigue para cerrarla (el recibido o la factura), si está entregada. */
  falta_para_cerrar: string | null;
}

export interface BackendClienteOrden {
  nombre: string;
  negocio: string | null;
  ciudad: string | null;
  email: string | null;
  telefono: string | null;
  whatsapp: string | null;
}

export interface UpdateOrderStatusPayload {
  estado: string;
}

export interface AddOrderDocumentPayload {
  nombre: string;
  url: string;
  tipo: string;
}

export interface BackendChatMessage {
  id: string;
  conversacion_id: string;
  remitente_id: string;
  contenido: string;
  tipo: string;
  fecha_envio: string;
  metadata: Record<string, unknown> | null;
  /** Quién lo escribió (nombre resuelto por el backend). */
  remitente_nombre?: string | null;
  /**
   * Si va del lado de quien mira: en una negociación, todo lo de la empresa
   * (asesor y dueña) va del mismo lado aunque lo haya escrito otra persona.
   */
  de_mi_lado?: boolean | null;
}

/** Alguien del equipo de la plataforma, para el canal interno. */
export interface BackendMiembroEquipo {
  id: string;
  nombre: string | null;
  email: string;
  rol: string;
  nivel_soporte: number | null;
  activo: boolean;
}

export interface BackendChatConversation {
  id: string;
  /**
   * "negociacion" es el hilo solicitante ↔ empresa; "interna" es el canal de
   * coordinación de la empresa con uno de sus asesores, que el cliente no ve.
   * En las internas no hay cotización ni solicitante. "soporte" es el ticket
   * de un usuario con el equipo de la plataforma; "equipo", el canal propio
   * de ese equipo (sala común o hilo entre dos de sus miembros).
   */
  tipo: "negociacion" | "interna" | "soporte" | "equipo" | "reserva";
  cotizacion_id: string | null;
  orden_id: string | null;
  /** «ORD-…» u «OP-…» de la orden del hilo. */
  orden_codigo?: string | null;
  solicitante_id: string | null;
  importador_usuario_id: string | null;
  importador_id: string | null;
  /** Nombre de la otra parte, ya resuelto por el backend. */
  contraparte_nombre: string | null;
  /**
   * Quién está al otro lado, resuelto por el backend según quién consulta.
   * Sin el rol y la empresa, la cabecera del chat rotulaba todas las
   * conversaciones igual y no se distinguía un cliente de un asesor.
   */
  contraparte_id?: string | null;
  contraparte_rol?: string | null;
  contraparte_empresa?: string | null;
  contraparte_foto_url?: string | null;
  /** Solo en tickets de soporte. */
  asunto: string | null;
  urgencia: UrgenciaSoporte | null;
  /** Producto de la suite del ticket; null en los que no son de soporte. */
  modulo?: string | null;
  referencia?: string | null;
  lado_reserva?: "comprador" | "vendedor" | null;
  solicitante_rol: string | null;
  /** Mensajes ajenos posteriores a la última lectura de quien consulta. */
  no_leidos: number;
  archivada: boolean;
  /** Cierre del ticket: qué se hizo, quién lo cerró y cuándo. */
  cerrada: boolean;
  resolucion: string | null;
  cerrada_por_nombre: string | null;
  fecha_cierre: string | null;
  /** Mesa de soporte: nivel del caso y agente que lo atiende. */
  nivel: number | null;
  agente_asignado_id: string | null;
  agente_nombre: string | null;
  /**
   * Solo cuando la cuenta dueña de la empresa mira el chat de uno de sus
   * asesores: quién lo atiende.
   */
  asesor_id?: string | null;
  asesor_nombre?: string | null;
  agente_nivel: number | null;
  calificacion: number | null;
  comentario_calificacion: string | null;
  fecha_creacion: string;
  ultimo_mensaje: BackendChatMessage | null;
}

export type UrgenciaSoporte = "critica" | "alta" | "media" | "baja";

export interface BackendEtiquetaItem {
  id: string;
  owner_user_id: string;
  nombre: string;
  color: string | null;
  created_at: string;
}

export interface BackendCarpetaItem {
  id: string;
  owner_user_id: string;
  parent_id: string | null;
  nombre: string;
  is_system?: boolean;
  is_protected?: boolean;
  created_at: string;
  updated_at: string;
}

export interface BackendArchivoItem {
  id: string;
  owner_user_id: string;
  carpeta_id: string | null;
  nombre: string;
  extension: string;
  mime_type: string;
  tipo_recurso: string;
  size_bytes: number | null;
  storage_url: string | null;
  origen: string;
  created_at: string;
  updated_at: string;
  favorito: boolean;
  etiquetas: BackendEtiquetaItem[];
}

export interface BackendExplorerResponse {
  carpetas: BackendCarpetaItem[];
  archivos: BackendArchivoItem[];
}

export interface CreateDocumentFolderPayload {
  nombre: string;
  parent_id?: string | null;
}

export interface UpdateDocumentFolderPayload {
  nombre?: string;
  parent_id?: string | null;
}

export interface CreateDocumentFilePayload {
  nombre: string;
  carpeta_id?: string | null;
  mime_type?: string;
  extension?: string;
  size_bytes?: number;
  storage_url?: string;
  origen?: string;
}

export interface UpdateDocumentFilePayload {
  nombre?: string;
  carpeta_id?: string | null;
  favorito?: boolean;
}

export interface ShareDocumentsToChatPayload {
  conversacion_ids: string[];
  archivo_ids: string[];
  mensaje?: string;
}

export interface BackendChatAttachmentItem {
  archivo_id: string;
  mensaje_id: string;
  conversacion_id: string;
  nombre: string;
  mime_type: string;
  extension: string;
  tipo_recurso: string;
  size_bytes: number | null;
  storage_url: string | null;
  created_at: string;
}

export interface BackendNotification {
  id: string;
  usuario_id: string;
  tipo: string;
  titulo: string;
  mensaje: string;
  data: Record<string, unknown> | null;
  leida: boolean;
  fecha_creacion: string;
  fecha_lectura: string | null;
}

export interface BackendNotificationsListResponse {
  items: BackendNotification[];
  total: number;
  no_leidas: number;
}

export interface BackendMarkAllNotificationsReadResponse {
  actualizadas: number;
  mensaje: string;
}

export const businessService = {
  listImporters(): Promise<BackendImporter[]> {
    return apiRequest<BackendImporter[]>("/importadores", { method: "GET" });
  },

  listQuotes(): Promise<BackendCotizacion[]> {
    return apiRequest<BackendCotizacion[]>("/cotizaciones", { method: "GET" });
  },

  listQuotesForReview(): Promise<BackendCotizacion[]> {
    return apiRequest<BackendCotizacion[]>("/cotizaciones/revision/pendientes", { method: "GET" });
  },

  /** Z1: comprador, contactos que se ocultan al publicar e historial de acciones. */
  getReviewContext(id: string): Promise<ContextoRevision> {
    return apiRequest<ContextoRevision>(`/cotizaciones/revision/${id}/contexto`, { method: "GET" });
  },

  listDeadlinesForReview(): Promise<PendienteVencimiento[]> {
    return apiRequest<PendienteVencimiento[]>("/cotizaciones/revision/por-vencer", { method: "GET" });
  },

  reviewQuote(id: string, accion: "publicar" | "devolver" | "rechazar", categoria?: string, mensaje?: string, proveedor_revisado = false): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${id}/revision`, { method: "POST", body: { accion, categoria, mensaje, proveedor_revisado } });
  },

  /** «Cerrar sin elegir» (decisión E). */
  closeWithoutChoosing(id: string, motivo: MotivoCierre, detalle?: string): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${id}/cerrar-sin-elegir`, { method: "POST", body: { motivo, detalle: detalle || null } });
  },

  resubmitQuote(id: string, payload: { nombre_producto: string; descripcion_cliente: string; cantidad_minima: number | null; modo_cantidad?: "exacta" | "aprox" | "presupuesto"; presupuesto_min_cop?: number | null; presupuesto_max_cop?: number | null; referencias_extra?: ReferenciaExtra[]; ciudad_entrega: string; fotos_producto: string[]; link_referencia?: string; no_puede_cambiar?: string; tiene_proveedor: boolean; cotizacion_proveedor_archivo_id?: string; lugar_recepcion: string; medidas?: string; color?: string; fecha_requerida?: string | null }): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${id}/reenviar`, { method: "PUT", body: payload });
  },

  /** La empresa abrió la solicitud (evento `solicitud_vista`; solo cuenta la primera vez). */
  markQuoteViewed(cotizacionId: string): Promise<void> {
    return apiRequest<void>(`/cotizaciones/${cotizacionId}/vista`, { method: "POST" });
  },

  getQuoteById(cotizacionId: string): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${cotizacionId}`, {
      method: "GET",
    });
  },

  unlockQuoteByPoint(cotizacionId: string): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${cotizacionId}/desbloquear`, {
      method: "POST",
    });
  },

  createQuote(payload: CreateCotizacionPayload): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>("/cotizaciones", {
      method: "POST",
      body: payload,
    });
  },

  listCompanyAdvisors(): Promise<BackendAsesor[]> {
    return apiRequest<BackendAsesor[]>("/importadores/asesores", { method: "GET" });
  },

  getTeam(): Promise<EquipoEmpresa> {
    return apiRequest<EquipoEmpresa>("/importadores/equipo", { method: "GET" });
  },

  inviteTeamMember(payload: InvitarEquipoPayload): Promise<BackendInvitacionEquipo> {
    return apiRequest<BackendInvitacionEquipo>("/importadores/invitaciones", { method: "POST", body: payload });
  },

  resendTeamInvitation(invitacionId: string): Promise<BackendInvitacionEquipo> {
    return apiRequest<BackendInvitacionEquipo>(`/importadores/invitaciones/${invitacionId}/reenviar`, { method: "POST" });
  },

  cancelTeamInvitation(invitacionId: string): Promise<void> {
    return apiRequest<void>(`/importadores/invitaciones/${invitacionId}`, { method: "DELETE" });
  },

  updateTeamMemberRoles(personaId: string, roles: string[]): Promise<BackendAsesor> {
    return apiRequest<BackendAsesor>(`/importadores/asesores/${personaId}/roles`, { method: "PUT", body: { roles } });
  },

  getImporterExpediente(): Promise<BackendExpedienteImportador> {
    return apiRequest<BackendExpedienteImportador>("/importadores/expediente", { method: "GET" });
  },

  saveImporterExpedienteDocument(payload: { tipo: string; archivo_id: string; fecha_emision?: string }): Promise<BackendExpedienteImportador> {
    return apiRequest<BackendExpedienteImportador>("/importadores/expediente/documentos", {
      method: "POST",
      body: payload,
    });
  },

  submitImporterExpediente(): Promise<BackendExpedienteImportador> {
    return apiRequest<BackendExpedienteImportador>("/importadores/expediente/enviar", { method: "POST" });
  },

  async downloadPrivateDocument(fileId: string): Promise<void> {
    const token = getStoredToken();
    const response = await fetch(resolveApiUrl(`/documentos/archivos/${encodeURIComponent(fileId)}/descargar`), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) {
      throw new Error(`No se pudo descargar el documento (${response.status}).`);
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = fileId;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },

  /**
   * Activa o desactiva un asesor. Al desactivarlo el backend traspasa su carga
   * (cotizaciones, órdenes y chats) a la cuenta dueña y devuelve cuánto movió,
   * para poder avisárselo al usuario.
   */
  updateCompanyAdvisorStatus(asesorId: string, activo: boolean): Promise<BackendAsesorEstadoResponse> {
    return apiRequest<BackendAsesorEstadoResponse>(`/importadores/asesores/${asesorId}/estado`, {
      method: "PUT",
      body: { activo } satisfies UpdateAsesorEstadoPayload,
    });
  },

  /** Reasigna el responsable de una cotización (o la devuelve al pool con null). */
  assignAdvisorToQuote(cotizacionId: string, asesorId: string | null): Promise<BackendReasignacion> {
    return apiRequest<BackendReasignacion>(`/importadores/cotizaciones/${cotizacionId}/asignar`, {
      method: "PUT",
      body: { asesor_id: asesorId },
    });
  },

  getMyUserProfile(): Promise<BackendUserProfile> {
    return apiRequest<BackendUserProfile>("/usuarios/me", { method: "GET" });
  },

  getCotizantePublicProfile(solicitanteId: string): Promise<BackendCotizantePerfilPublico> {
    return apiRequest<BackendCotizantePerfilPublico>(`/usuarios/${solicitanteId}/perfil-publico`, {
      method: "GET",
    });
  },

  updateMyUserProfile(payload: UpdateUserProfilePayload): Promise<BackendUserProfile> {
    return apiRequest<BackendUserProfile>("/usuarios/me", {
      method: "PUT",
      body: payload,
    });
  },

  getImporterById(importadorId: string): Promise<BackendImporter> {
    return apiRequest<BackendImporter>(`/importadores/${importadorId}`, {
      method: "GET",
    });
  },

  getDailyQuoteQuota(): Promise<BackendCupoDiario> {
    return apiRequest<BackendCupoDiario>("/importadores/cupo-diario", { method: "GET" });
  },

  updateImporterById(importadorId: string, payload: UpdateImporterPayload): Promise<BackendImporter> {
    return apiRequest<BackendImporter>(`/importadores/${importadorId}`, {
      method: "PUT",
      body: payload,
    });
  },

  listOrders(): Promise<BackendOrder[]> {
    return apiRequest<BackendOrder[]>("/ordenes", { method: "GET" });
  },

  getOrderById(orderId: string): Promise<BackendOrder> {
    return apiRequest<BackendOrder>(`/ordenes/${orderId}`, {
      method: "GET",
    });
  },

  updateOrderStatus(orderId: string, payload: UpdateOrderStatusPayload): Promise<Record<string, unknown>> {
    return apiRequest<Record<string, unknown>>(`/ordenes/${orderId}/estado`, {
      method: "PUT",
      body: payload,
    });
  },

  addOrderDocument(orderId: string, payload: AddOrderDocumentPayload): Promise<BackendDocumentoOrdenItem> {
    return apiRequest<BackendDocumentoOrdenItem>(`/ordenes/${orderId}/documentos`, {
      method: "POST",
      body: payload,
    });
  },

  listChatConversations(): Promise<BackendChatConversation[]> {
    return apiRequest<BackendChatConversation[]>("/chat/conversaciones", {
      method: "GET",
    });
  },

  /**
   * Abre (o reutiliza) el canal interno empresa ↔ asesor. La cuenta dueña indica
   * el asesor; el asesor lo llama sin argumentos y abre el suyo.
   */
  startInternalChat(asesorId?: string, mensajeInicial?: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>("/chat/interno", {
      method: "POST",
      body: { asesor_id: asesorId ?? null, mensaje_inicial: mensajeInicial ?? null },
    });
  },

  startNegotiationChat(cotizacionId: string, propuestaId?: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>("/chat/iniciar", {
      method: "POST",
      body: { cotizacion_id: cotizacionId, propuesta_id: propuestaId ?? null },
    });
  },

  /**
   * Canal interno del equipo de la plataforma (administración ↔ soporte).
   *
   * Sin `miembroId` entra en la sala común, donde está todo el equipo; con él,
   * abre el hilo privado con esa persona. Es lo que usa el equipo en vez de
   * abrirse un ticket, que el backend le niega.
   */
  openTeamChannel(miembroId?: string, mensajeInicial?: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>("/chat/equipo", {
      method: "POST",
      body: { miembro_id: miembroId ?? null, mensaje_inicial: mensajeInicial ?? null },
    });
  },

  /** El resto del equipo de la plataforma, para elegir con quién abrir un hilo. */
  listTeamMembers(): Promise<BackendMiembroEquipo[]> {
    return apiRequest<BackendMiembroEquipo[]>("/chat/equipo/miembros", { method: "GET" });
  },

  /** Pide ayuda al equipo de la plataforma. Cada llamada abre un ticket propio. */
  openSupportTicket(payload: { asunto: string; urgencia: UrgenciaSoporte; mensaje?: string; modulo?: string; referencia?: string }): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>("/chat/soporte", {
      method: "POST",
      body: payload,
    });
  },

  /** Cierra un ticket dejando escrito qué se hizo. Solo equipo de la plataforma. */
  closeSupportTicket(conversationId: string, resolucion: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>(`/chat/soporte/${conversationId}/cerrar`, {
      method: "POST",
      body: { resolucion },
    });
  },

  /** Reabre un ticket cerrado. Lo puede hacer el equipo o quien lo abrió. */
  reopenSupportTicket(conversationId: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>(`/chat/soporte/${conversationId}/reabrir`, {
      method: "POST",
    });
  },

  /** Sube el ticket de nivel y lo pasa a alguien que pueda con él. */
  escalateSupportTicket(conversationId: string, nivel: number, motivo?: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>(`/chat/soporte/${conversationId}/escalar`, {
      method: "POST",
      body: { nivel, motivo: motivo || null },
    });
  },

  /** Puntúa la atención recibida. Solo quien pidió ayuda y con el ticket cerrado. */
  rateSupportTicket(conversationId: string, calificacion: number, comentario?: string): Promise<BackendChatConversation> {
    return apiRequest<BackendChatConversation>(`/chat/soporte/${conversationId}/calificar`, {
      method: "POST",
      body: { calificacion, comentario: comentario || null },
    });
  },

  /** Alta de una cuenta del equipo de atención al cliente. Solo administración. */
  createSupportAgent(payload: { email: string; password: string; nombre: string; telefono?: string; nivel: number }): Promise<unknown> {
    return apiRequest<unknown>("/admin/equipo-soporte", { method: "POST", body: payload });
  },

  /** Marca el hilo como leído hasta ahora para el usuario en sesión. */
  markConversationRead(conversationId: string): Promise<void> {
    return apiRequest<void>(`/chat/conversaciones/${conversationId}/leida`, { method: "POST" });
  },

  setConversationArchived(conversationId: string, archivada: boolean): Promise<{ archivada: boolean }> {
    return apiRequest<{ archivada: boolean }>(`/chat/conversaciones/${conversationId}/archivado`, {
      method: "PUT",
      body: { archivada },
    });
  },

  listChatMessages(conversationId: string): Promise<BackendChatMessage[]> {
    return apiRequest<BackendChatMessage[]>(`/chat/conversaciones/${conversationId}/mensajes`, {
      method: "GET",
    });
  },

  sendChatMessage(conversationId: string, payload: { contenido: string; tipo?: string; metadata?: Record<string, unknown> | null }): Promise<BackendChatMessage> {
    return apiRequest<BackendChatMessage>(`/chat/conversaciones/${conversationId}/mensajes`, {
      method: "POST",
      body: payload,
    });
  },

  listDocumentExplorer(parentId?: string | null): Promise<BackendExplorerResponse> {
    const query = parentId ? `?parent_id=${encodeURIComponent(parentId)}` : "";
    return apiRequest<BackendExplorerResponse>(`/documentos/explorador${query}`, {
      method: "GET",
    });
  },

  createDocumentFolder(payload: CreateDocumentFolderPayload): Promise<BackendCarpetaItem> {
    return apiRequest<BackendCarpetaItem>("/documentos/carpetas", {
      method: "POST",
      body: payload,
    });
  },

  updateDocumentFolder(folderId: string, payload: UpdateDocumentFolderPayload): Promise<BackendCarpetaItem> {
    return apiRequest<BackendCarpetaItem>(`/documentos/carpetas/${folderId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  deleteDocumentFolder(folderId: string): Promise<{ success?: boolean }> {
    return apiRequest<{ success?: boolean }>(`/documentos/carpetas/${folderId}`, {
      method: "DELETE",
    });
  },

  createDocumentFile(payload: CreateDocumentFilePayload): Promise<BackendArchivoItem> {
    return apiRequest<BackendArchivoItem>("/documentos/archivos", {
      method: "POST",
      body: payload,
    });
  },

  uploadDocumentFile(file: File, carpetaId?: string | null, origen = "manual"): Promise<BackendArchivoItem> {
    const formData = new FormData();
    formData.append("archivo", file);
    formData.append("origen", origen);
    if (carpetaId) {
      formData.append("carpeta_id", carpetaId);
    }
    return apiRequest<BackendArchivoItem>("/documentos/archivos/upload", {
      method: "POST",
      body: formData,
    });
  },

  updateDocumentFile(fileId: string, payload: UpdateDocumentFilePayload): Promise<BackendArchivoItem> {
    return apiRequest<BackendArchivoItem>(`/documentos/archivos/${fileId}`, {
      method: "PATCH",
      body: payload,
    });
  },

  deleteDocumentFile(fileId: string): Promise<{ success?: boolean }> {
    return apiRequest<{ success?: boolean }>(`/documentos/archivos/${fileId}`, {
      method: "DELETE",
    });
  },

  searchDocumentFiles(query: string): Promise<BackendArchivoItem[]> {
    return apiRequest<BackendArchivoItem[]>(`/documentos/buscar?q=${encodeURIComponent(query)}`, {
      method: "GET",
    });
  },

  shareDocumentsToChat(payload: ShareDocumentsToChatPayload): Promise<{ success: boolean; mensajes_creados: number }> {
    return apiRequest<{ success: boolean; mensajes_creados: number }>("/documentos/compartir-chat", {
      method: "POST",
      body: payload,
    });
  },

  listChatAttachments(conversationId: string): Promise<BackendChatAttachmentItem[]> {
    return apiRequest<BackendChatAttachmentItem[]>(`/documentos/chats/${conversationId}/adjuntos`, {
      method: "GET",
    });
  },

  
  
  /** La empresa no toma la cotización; el motivo le llega al cotizante por correo. */
  rechazarCotizacion(cotizacionId: string, motivo: string): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${cotizacionId}/rechazar`, {
      method: "POST",
      body: { motivo },
    });
  },


  /** La actual y las anteriores a cada edición, de la más nueva a la más vieja. */
  listProposalVersions(propuestaId: string): Promise<PropuestaVersion[]> {
    return apiRequest<PropuestaVersion[]>(`/propuestas/${propuestaId}/versiones`);
  },

  listQuoteProposals(cotizacionId: string): Promise<BackendPropuesta[]> {
    return apiRequest<BackendPropuesta[]>(`/cotizaciones/${cotizacionId}/propuestas`, {
      method: "GET",
    });
  },

  createProposal(payload: CreatePropuestaPayload): Promise<BackendPropuesta> {
    return apiRequest<BackendPropuesta>("/propuestas", {
      method: "POST",
      body: payload,
    });
  },

  createProposalDraft(payload: CreatePropuestaPayload): Promise<BackendPropuesta> {
    return apiRequest<BackendPropuesta>("/propuestas/borrador", {
      method: "POST",
      body: payload,
    });
  },

  sendProposal(propuestaId: string): Promise<BackendPropuesta> {
    return apiRequest<BackendPropuesta>(`/propuestas/${propuestaId}/enviar`, {
      method: "POST",
    });
  },

  listProposalQuestions(propuestaId: string): Promise<PreguntaPropuesta[]> {
    return apiRequest<PreguntaPropuesta[]>(`/propuestas/${propuestaId}/preguntas`, { method: "GET" });
  },

  listQuoteClarifications(cotizacionId: string): Promise<AclaracionCotizacion[]> {
    return apiRequest<AclaracionCotizacion[]>(`/cotizaciones/${cotizacionId}/aclaraciones`, { method: "GET" });
  },

  askQuoteClarification(cotizacionId: string, texto: string): Promise<AclaracionCotizacion> {
    return apiRequest<AclaracionCotizacion>(`/cotizaciones/${cotizacionId}/aclaraciones`, { method: "POST", body: { texto } });
  },

  answerQuoteClarification(cotizacionId: string, aclaracionId: string, texto: string): Promise<AclaracionCotizacion> {
    return apiRequest<AclaracionCotizacion>(`/cotizaciones/${cotizacionId}/aclaraciones/${aclaracionId}/responder`, { method: "POST", body: { texto } });
  },

  askProposalQuestion(propuestaId: string, texto: string): Promise<PreguntaPropuesta> {
    return apiRequest<PreguntaPropuesta>(`/propuestas/${propuestaId}/preguntas`, { method: "POST", body: { texto } });
  },

  answerProposalQuestion(propuestaId: string, preguntaId: string, texto: string): Promise<PreguntaPropuesta> {
    return apiRequest<PreguntaPropuesta>(`/propuestas/${propuestaId}/preguntas/${preguntaId}/responder`, { method: "POST", body: { texto } });
  },

  updateProposal(propuestaId: string, payload: CreatePropuestaPayload): Promise<BackendPropuesta> {
    return apiRequest<BackendPropuesta>(`/propuestas/${propuestaId}`, {
      method: "PUT",
      body: payload,
    });
  },

  /** Venció, o quiere una cantidad fuera de los escalones: el comprador pide el
   *  precio nuevo. Repetirlo no avisa dos veces. */
  requestProposalUpdate(propuestaId: string, cantidad?: number): Promise<{
    success: boolean; actualizacion_pedida_en: string; cantidad_pedida?: number | null;
  }> {
    return apiRequest(`/propuestas/${propuestaId}/pedir-actualizacion`, {
      method: "POST", ...(cantidad ? { body: { cantidad } } : {}),
    });
  },

  preAcceptProposal(
    propuestaId: string,
    aceptar: boolean,
    extra?: { motivo_eleccion?: MotivoEleccion; motivo_detalle?: string; cuenta_id?: string; cantidad?: number; cantidades?: Record<string, number> },
  ): Promise<BackendPropuesta> {
    return apiRequest<BackendPropuesta>(`/propuestas/${propuestaId}/pre-aceptar`, {
      method: "POST",
      body: { aceptar, ...(extra ?? {}) } satisfies PreAceptarPropuestaPayload,
    });
  },

  /** `soloCantidad`: «No puedo con esa cantidad»; la propuesta sigue en pie. */
  declineSelectedProposal(propuestaId: string, motivo: string, soloCantidad = false): Promise<BackendPropuesta> {
    return apiRequest<BackendPropuesta>(`/propuestas/${propuestaId}/no-confirmar`, {
      method: "POST",
      body: { motivo, solo_cantidad: soloCantidad },
    });
  },

  getCompanyPanel(dias = 90): Promise<BackendPanelEmpresa> {
    return apiRequest<BackendPanelEmpresa>(`/importadores/panel?dias=${dias}`, { method: "GET" });
  },

  /** «Mi empresa › Condiciones de tus propuestas»: las de la empresa en sesión. */
  getProposalConditions(): Promise<CondicionesPropuesta & { configuradas: boolean }> {
    return apiRequest("/condiciones-propuesta", { method: "GET" });
  },

  saveProposalConditions(condiciones: CondicionesPropuesta): Promise<CondicionesPropuesta & { configuradas: boolean }> {
    return apiRequest("/condiciones-propuesta", { method: "PUT", body: condiciones });
  },

  getTrm(): Promise<BackendTrm> {
    return apiRequest<BackendTrm>("/trm", { method: "GET" });
  },

  startProposalNegotiation(cotizacionId: string, importadorId: string): Promise<BackendCotizacion> {
    return apiRequest<BackendCotizacion>(`/cotizaciones/${cotizacionId}/propuestas/aceptar`, {
      method: "PUT",
      body: { importador_id: importadorId } satisfies StartNegotiationPayload,
    });
  },

  /* ---------------- Resenas de empresas importadoras ---------------- */

  /** Resenas publicas de una empresa. No exige sesion: el catalogo es publico. */
  listImporterReviews(importadorId: string): Promise<BackendResena[]> {
    return apiRequest<BackendResena[]>(`/resenas/importador/${importadorId}`, { method: "GET" });
  },

  getImporterReviewsSummary(importadorId: string): Promise<BackendResumenResenas> {
    return apiRequest<BackendResumenResenas>(`/resenas/importador/${importadorId}/resumen`, { method: "GET" });
  },

  /** Ordenes entregadas del solicitante que todavia no ha valorado. */
  listPendingReviews(): Promise<BackendOrdenResenable[]> {
    return apiRequest<BackendOrdenResenable[]>("/resenas/pendientes", { method: "GET" });
  },

  listMyReviews(): Promise<BackendResena[]> {
    return apiRequest<BackendResena[]>("/resenas/mias", { method: "GET" });
  },

  createReview(payload: CrearResenaPayload): Promise<BackendResena> {
    return apiRequest<BackendResena>("/resenas", { method: "POST", body: payload });
  },

  updateReview(resenaId: string, payload: Partial<CrearResenaPayload>): Promise<BackendResena> {
    return apiRequest<BackendResena>(`/resenas/${resenaId}`, { method: "PUT", body: payload });
  },

  /** Derecho de replica de la empresa resenada. */
  replyToReview(resenaId: string, respuesta: string): Promise<BackendResena> {
    return apiRequest<BackendResena>(`/resenas/${resenaId}/responder`, {
      method: "POST",
      body: { respuesta },
    });
  },

  /* ---------------- Presentacion de la empresa ---------------- */

  listMyImporterEvidence(): Promise<BackendEvidenciaImportador[]> {
    return apiRequest<BackendEvidenciaImportador[]>("/importadores/evidencias", { method: "GET" });
  },

  /** Presentacion aprobada y visible en la ficha publica de una empresa. */
  listPublicImporterEvidence(importadorId: string): Promise<BackendEvidenciaImportador[]> {
    return apiRequest<BackendEvidenciaImportador[]>(`/importadores/${importadorId}/evidencias`, { method: "GET" });
  },

  createImporterEvidence(payload: CrearEvidenciaPayload): Promise<BackendEvidenciaImportador> {
    return apiRequest<BackendEvidenciaImportador>("/importadores/evidencias", { method: "POST", body: payload });
  },

  deleteImporterEvidence(evidenciaId: string): Promise<void> {
    return apiRequest<void>(`/importadores/evidencias/${evidenciaId}`, { method: "DELETE" });
  },

  /* ---------------- Referidos ---------------- */

  getMyReferralCode(): Promise<BackendCodigoReferido> {
    return apiRequest<BackendCodigoReferido>("/referidos/mi-codigo", { method: "GET" });
  },

  getReferralStats(): Promise<BackendEstadisticasReferido> {
    return apiRequest<BackendEstadisticasReferido>("/referidos/estadisticas", { method: "GET" });
  },

  listNotifications(soloNoLeidas = false, limit?: number, offset?: number): Promise<BackendNotificationsListResponse> {
    const params = new URLSearchParams();
    if (soloNoLeidas) params.set("solo_no_leidas", "true");
    if (limit !== undefined) params.set("limit", String(limit));
    if (offset !== undefined) params.set("offset", String(offset));
    const query = params.toString() ? `?${params.toString()}` : "";
    return apiRequest<BackendNotificationsListResponse>(`/notificaciones${query}`, {
      method: "GET",
    });
  },

  markNotificationAsRead(notificationId: string): Promise<BackendNotification> {
    return apiRequest<BackendNotification>(`/notificaciones/${notificationId}/leer`, {
      method: "PUT",
    });
  },

  markAllNotificationsAsRead(): Promise<BackendMarkAllNotificationsReadResponse> {
    return apiRequest<BackendMarkAllNotificationsReadResponse>("/notificaciones/leer-todas", {
      method: "PUT",
    });
  },
};
