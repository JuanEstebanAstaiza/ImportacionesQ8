import type { BackendOrder, CuentaRegistrada } from "@/services/business.service";
import { apiRequest } from "@/services/api-client";

/**
 * Pago del cliente a la empresa importadora por cada orden. La orden nace como
 * «Anticipo pendiente»: el cliente sube el comprobante a la carpeta
 * de pagos de la operación y la empresa lo confirma; hasta entonces no pasa a
 * producción. Ver backend/services/pagos_orden.py.
 */

export type EstadoComprobanteOrden = "pendiente" | "confirmado" | "rechazado";

export interface ComprobanteOrden {
  id: string;
  hito_pago_id: string | null;
  estado: EstadoComprobanteOrden;
  archivo: { id: string; nombre: string | null; tipo_recurso: string | null; url: string };
  monto_cop: number | null;
  nota: string | null;
  motivo_rechazo: string | null;
  fecha: string | null;
  revisado_en: string | null;
  /** Lo registró la importadora, no el comprador. */
  registrado_por_empresa?: boolean;
}

export interface HitoPagoOrden {
  id: string | null;
  numero: number;
  nombre: string;
  porcentaje: number;
  monto_cop: number | null;
  estado_condicion: string;
  condicion: string;
  estado: "por_pagar" | "en_revision" | "confirmado" | "rechazado";
  disponible: boolean;
}

export interface SoporteEtapaOrden {
  id: string;
  estado: string;
  nombre: string | null;
  archivo: { id: string; url: string };
  fecha: string | null;
  /** Quién del equipo lo subió; solo lo ve la empresa. */
  por?: string | null;
}

export interface PagosOrden {
  orden_id: string;
  /** La importadora a la que se le paga. */
  empresa?: string | null;
  /** «ORD-…» hasta el anticipo; «OP-…» (mismo número) después. */
  codigo: string;
  estado_orden: string;
  /** Etapa del documento: «Anticipo pendiente», «Anticipo pagado», «Entregado · por facturar»… */
  etapa?: string;
  /** Entregado: falta cerrar con la factura (tarjeta «Factura de la operación»). */
  requiere_factura?: boolean;
  /** El comprador confirmó el recibido: un administrador ya puede facturar y cerrar. */
  recibido_confirmado?: boolean;
  pago_confirmado: boolean;
  /** Un solo estado de pagos: Anticipo pendiente · Comprobante en revisión · Anticipo pagado · Saldo pendiente · Pago completo. */
  estado_pago?: { clave: "pendiente" | "en_revision" | "parcial" | "saldo" | "completo" | "opcional"; texto: string };
  comprobante_por_revisar: boolean;
  /** Total del formulario de la propuesta aceptada: «$… (COP, IVA incluido)». */
  monto_acordado: string | null;
  /** O1: subtotal, IVA, total y precio por unidad «+ IVA» y «con IVA» (propuestas en pesos). */
  valor?: {
    subtotal_cop: number | null;
    iva_cop: number | null;
    total_cop: number;
    unitario_sin_iva_cop: number | null;
    unitario_con_iva_cop: number | null;
  } | null;
  total_acordado_cop: number | null;
  total_pagado_cop: number | null;
  saldo_pendiente_cop: number | null;
  hitos_pago: HitoPagoOrden[];
  hito_pago_disponible_id: string | null;
  monto_hito_disponible_cop: number | null;
  soportes: SoporteEtapaOrden[];
  estado_siguiente: string | null;
  puede_avanzar_estado: boolean;
  /** Módulo «Pagos en Importaciones»: apagado, el pago es opcional y no frena las etapas. */
  pagos_obligatorios?: boolean;
  flujo_operativo_v2: boolean;
  puede_subir_soporte: boolean;
  precio_acordado_usd: number | null;
  /** Solo para el cliente: su carpeta «Pagos/Operaciones/ORD-…» (luego «OP-…») en gestión documental. */
  carpeta_id: string | null;
  puede_subir: boolean;
  /** La empresa puede registrar un pago que ya recibió, con su comprobante. */
  puede_registrar?: boolean;
  puede_revisar: boolean;
  comprobantes: ComprobanteOrden[];
  /** «Paga solo a esta cuenta»: la Cuenta Registrada de la importadora (null si no la ha registrado). */
  cuenta_registrada?: CuentaRegistrada | null;
  /** La empresa sí tiene cuenta, aunque no se le muestre a quien mira. */
  tiene_cuenta_registrada?: boolean;
}

export const pagosOrdenService = {
  ver: (ordenId: string) => apiRequest<PagosOrden>(`/ordenes/${ordenId}/pagos`),
  /** El archivo ya debe estar subido a la carpeta de pagos de la operación. */
  enviar: (ordenId: string, datos: {
    archivo_id: string; hito_pago_id?: string | null; monto_cop?: number; nota?: string;
  }) =>
    apiRequest<ComprobanteOrden>(`/ordenes/${ordenId}/pagos`, { method: "POST", body: datos }),
  /** La empresa registra un pago recibido: queda confirmado de una vez. */
  registrarRecibido: (ordenId: string, datos: {
    archivo_id: string; hito_pago_id?: string | null; monto_cop?: number; nota?: string;
  }) =>
    apiRequest<ComprobanteOrden>(`/ordenes/${ordenId}/pagos/recibidos`, { method: "POST", body: datos }),
  subirSoporte: (ordenId: string, datos: { archivo_id: string; estado: string }) =>
    apiRequest<SoporteEtapaOrden>(`/ordenes/${ordenId}/soportes`, { method: "POST", body: datos }),
  /** Solo guarda el archivo: no cierra ni le avisa al comprador. */
  adjuntarFactura: (ordenId: string, archivoId: string) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/factura`, { method: "POST", body: { archivo_id: archivoId } }),
  quitarFactura: (ordenId: string) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/factura`, { method: "DELETE" }),
  /** Cierra la operación con la factura adjunta. Repetirlo no cierra dos veces. */
  cerrar: (ordenId: string, datos: { numero: string; valor_cop: number; fecha_emision: string }) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/cerrar`, { method: "POST", body: datos }),
  /** El comprador confirma que recibió el pedido completo. */
  confirmarRecibido: (ordenId: string, fotos: string[] = []) =>
    apiRequest<{ success: boolean }>(`/ordenes/${ordenId}/recibido`, { method: "POST", body: { fotos } }),
  /** El comprador reporta qué llegó distinto, incompleto o dañado. */
  reportarNovedad: (ordenId: string, datos: { motivo: string; fotos?: string[]; video?: string | null; no_coincide?: boolean }) =>
    apiRequest<{ success: boolean; disputa_id: string }>(`/ordenes/${ordenId}/novedad`, { method: "POST", body: datos }),
  /** «Fotos antes del despacho»: ids de archivos ya subidos por quien las envía. */
  subirFotosLote: (ordenId: string, datos: { fotos: string[]; tomada_el: string | null }) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/fotos-lote`, { method: "POST", body: datos }),
  objetarFotos: (ordenId: string, texto: string) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/fotos-lote/duda`, { method: "POST", body: { texto } }),
  responderFotos: (ordenId: string, texto: string) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/fotos-lote/respuesta`, { method: "POST", body: { texto } }),
  aceptarFotos: (ordenId: string) =>
    apiRequest<BackendOrder>(`/ordenes/${ordenId}/fotos-lote/aceptar`, { method: "POST", body: {} }),
  confirmar: (ordenId: string, comprobanteId: string) =>
    apiRequest<ComprobanteOrden>(`/ordenes/${ordenId}/pagos/${comprobanteId}/confirmar`, { method: "POST", body: {} }),
  rechazar: (ordenId: string, comprobanteId: string, motivo: string) =>
    apiRequest<ComprobanteOrden>(`/ordenes/${ordenId}/pagos/${comprobanteId}/rechazar`, {
      method: "POST", body: { motivo },
    }),
};
