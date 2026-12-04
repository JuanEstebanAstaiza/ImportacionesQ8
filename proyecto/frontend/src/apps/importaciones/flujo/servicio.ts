import { apiRequest } from "@/services/api-client";
import type {
  ColaRevision, Comision, ConfigComision, Conexion, CuentaRegistrada, CuentaRegistradaEntrada, EdicionSolicitud,
  EventoHistorial, FormularioPropuestaInicial, GuardarPropuestaEntrada, MiCuenta, MisSolicitudes, MotivoEleccion,
  NuevaSolicitudEntrada, Operacion, Parametros, ParametrosAdmin, PorCotizar, Propuesta, SimulacionComision, Solicitud,
  TeEligieron, Tramo, VersionPropuesta,
} from "@apps/importaciones/flujo/tipos";

/**
 * API del flujo de Importación. Todo vive en `/importacion/*`, salvo crear la
 * solicitud (`POST /cotizaciones`, que ya existía y ahora la deja «En revisión»)
 * y marcar etapas de la Operación (`PUT /ordenes/{id}/estado`, que ahora exige
 * los soportes de cada etapa).
 */

const P = "/importacion";

function post<T>(path: string, body?: unknown): Promise<T> {
  return apiRequest<T>(path, { method: "POST", body: body ?? {} });
}

function put<T>(path: string, body: unknown): Promise<T> {
  return apiRequest<T>(path, { method: "PUT", body });
}

/** Sube un archivo a Documentos y devuelve la URL de descarga para guardarla en la solicitud u operación. */
async function subirArchivo(archivo: File, origen = "importacion"): Promise<{ id: string; url: string; nombre: string }> {
  const datos = new FormData();
  datos.append("archivo", archivo);
  datos.append("origen", origen);
  const fila = await apiRequest<{ id: string; nombre: string; storage_url: string | null }>("/documentos/archivos/upload", {
    method: "POST",
    body: datos,
  });
  return { id: fila.id, nombre: fila.nombre, url: fila.storage_url || `/documentos/archivos/${fila.id}/descargar` };
}

export const flujoService = {
  subirArchivo,

  // --- Comprador ---
  parametros: () => apiRequest<Parametros>(`${P}/parametros`),
  misSolicitudes: () => apiRequest<MisSolicitudes>(`${P}/mis-solicitudes`),
  crearSolicitud: (datos: NuevaSolicitudEntrada) =>
    post<{ id: string; estado_publico: string }>("/cotizaciones", datos),
  solicitud: (id: string) => apiRequest<Solicitud>(`${P}/solicitudes/${id}`),
  completarSolicitud: (id: string, datos: EdicionSolicitud) => put<Solicitud>(`${P}/solicitudes/${id}`, datos),
  propuestas: (cotizacionId: string) => apiRequest<Propuesta[]>(`${P}/solicitudes/${cotizacionId}/propuestas`),
  propuesta: (propuestaId: string) => apiRequest<Propuesta>(`${P}/propuestas/${propuestaId}`),
  versiones: (propuestaId: string) => apiRequest<VersionPropuesta[]>(`${P}/propuestas/${propuestaId}/versiones`),
  elegir: (propuestaId: string, motivo?: MotivoEleccion, motivo_detalle?: string) =>
    post<Solicitud>(`${P}/propuestas/${propuestaId}/elegir`, { motivo, motivo_detalle }),
  retirarEleccion: (cotizacionId: string) => post<Solicitud>(`${P}/solicitudes/${cotizacionId}/retirar-eleccion`),
  preguntar: (propuestaId: string, texto: string) =>
    post<{ id: string; pregunta: string; limite_respuesta_en: string }>(`${P}/propuestas/${propuestaId}/preguntas`, { texto }),
  /** La usa el comprador (aclaración) y la importadora (pregunta sobre su propuesta). */
  responder: (preguntaId: string, texto: string) =>
    post<{ id: string; respuesta: string; respondida_en: string }>(`${P}/preguntas/${preguntaId}/responder`, { texto }),

  // --- Importadora ---
  porCotizar: () => apiRequest<PorCotizar>(`${P}/por-cotizar`),
  pedirAclaracion: (cotizacionId: string, texto: string) =>
    post<{ id: string; pregunta: string; plazo_pausado: boolean }>(`${P}/solicitudes/${cotizacionId}/aclaraciones`, { texto }),
  /** «No voy a cotizar»: el endpoint de siempre (`POST /cotizaciones/{id}/rechazar`), motivo de 10 caracteres o más. */
  noCotizar: (cotizacionId: string, motivo: string) => post<unknown>(`/cotizaciones/${cotizacionId}/rechazar`, { motivo }),
  formularioPropuesta: (cotizacionId: string) =>
    apiRequest<FormularioPropuestaInicial>(`${P}/solicitudes/${cotizacionId}/formulario-propuesta`),
  guardarPropuesta: (cotizacionId: string, datos: GuardarPropuestaEntrada) =>
    post<Propuesta>(`${P}/solicitudes/${cotizacionId}/propuesta`, datos),
  teEligieron: () => apiRequest<TeEligieron[]>(`${P}/te-eligieron`),
  confirmar: (propuestaId: string) =>
    post<{ operacion_id: string; cotizacion_id: string; conexion_en: string }>(`${P}/propuestas/${propuestaId}/confirmar`),
  declinar: (propuestaId: string, motivo: string) =>
    post<{ ok: boolean; estado_solicitud: string }>(`${P}/propuestas/${propuestaId}/declinar`, { motivo }),

  // --- Conexión ---
  conexion: (cotizacionId: string) => apiRequest<Conexion>(`${P}/conexion/${cotizacionId}`),
  cuentaRegistrada: () => apiRequest<CuentaRegistrada | null>(`${P}/mi-empresa/cuenta-registrada`),
  guardarCuentaRegistrada: (datos: CuentaRegistradaEntrada) =>
    put<CuentaRegistrada>(`${P}/mi-empresa/cuenta-registrada`, datos),

  // --- Operación ---
  operacion: (ordenId: string) => apiRequest<Operacion>(`${P}/operaciones/${ordenId}`),
  subirSoporte: (ordenId: string, datos: { tipo: string; nombre: string; url: string; etapa?: string }) =>
    post<Operacion>(`${P}/operaciones/${ordenId}/soportes`, datos),
  /** Marca la siguiente etapa. 409 con el detalle de lo que falta si no hay soporte. */
  marcarEtapa: (ordenId: string, estado: string) => put<unknown>(`/ordenes/${ordenId}/estado`, { estado }),
  registrarPago: (ordenId: string, hitoId: string, comprobante_url: string, nota?: string) =>
    post<Operacion>(`${P}/operaciones/${ordenId}/hitos/${hitoId}/registrar`, { comprobante_url, nota }),
  confirmarPago: (ordenId: string, hitoId: string, confirmar: boolean, observacion?: string) =>
    post<Operacion>(`${P}/operaciones/${ordenId}/hitos/${hitoId}/confirmar`, { confirmar, observacion }),

  // --- Mi cuenta con Zarpi (comisión) ---
  miCuenta: () => apiRequest<MiCuenta>(`${P}/mi-cuenta`),
  objetarComision: (comisionId: string, motivo: string, soporte_url?: string) =>
    post<Comision>(`${P}/comisiones/${comisionId}/objetar`, { motivo, soporte_url }),

  // --- Equipo de Zarpi ---
  colaRevision: () => apiRequest<ColaRevision>(`${P}/admin/revision`),
  publicar: (cotizacionId: string, categoria?: string) =>
    post<{ estado_publico: string; limite_propuestas_en: string }>(`${P}/admin/solicitudes/${cotizacionId}/publicar`, { categoria }),
  devolver: (cotizacionId: string, mensaje: string) =>
    post<{ estado_publico: string }>(`${P}/admin/solicitudes/${cotizacionId}/devolver`, { mensaje }),
  rechazar: (cotizacionId: string, mensaje: string) =>
    post<{ estado_publico: string }>(`${P}/admin/solicitudes/${cotizacionId}/rechazar`, { mensaje }),
  historial: (cotizacionId: string) => apiRequest<EventoHistorial[]>(`${P}/admin/solicitudes/${cotizacionId}/historial`),
  parametrosAdmin: () => apiRequest<ParametrosAdmin>(`${P}/admin/parametros`),
  guardarParametros: (cambios: Record<string, number | string[]>) => put<ParametrosAdmin>(`${P}/admin/parametros`, cambios),
  configComision: () => apiRequest<ConfigComision>(`${P}/admin/comision/configuracion`),
  guardarConfigComision: (tramos: Tramo[], iva_pct: number, nota?: string) =>
    put<ConfigComision>(`${P}/admin/comision/configuracion`, { tramos, iva_pct, nota }),
  simularComision: (valor_base_cop: number, tramos?: Tramo[]) =>
    post<SimulacionComision>(`${P}/admin/comision/simular`, { valor_base_cop, tramos }),
  comisionesAdmin: () => apiRequest<Comision[]>(`${P}/admin/comisiones`),
  fraccionPagada: (fraccionId: string) => post<Comision>(`${P}/admin/comisiones/fracciones/${fraccionId}/pagada`),
  resolverObjecion: (comisionId: string, nuevo_valor_cop?: number) =>
    post<Comision>(`${P}/admin/comisiones/${comisionId}/resolver`, { nuevo_valor_cop }),
  verificarCuenta: (importadorId: string) =>
    post<CuentaRegistrada>(`${P}/admin/empresas/${importadorId}/cuenta-registrada/verificar`),
};
