import type { DatosPropuesta } from "@apps/importaciones/features/propuestas/calculo";
export interface OrderHistoryItem {estado:string;fecha:string;nota:string|null;/** Solo del lado de la empresa. */por?:string|null;}
export interface OrderDocumentItem {name:string;date:string;status:string;url:string;type:string;por?:string|null;}
export interface LifecycleDocItem {label:string;name:string;status:string;url:string|null;source:string;}
import type { BackendClienteOrden, BackendFacturaOperacion, BackendFotosOperacion, BackendRecepcionOrden } from "@/services/business.service";

export interface Order {
  id:string; code:string; quoteCode:string; product:string; importerId:string; advisorName?:string; created:string; estimated:string; quantity:string; unitPrice:string; totalValue:string; incoterm:string; originPort:string; destPort:string; shippingMark?:string|null; status:string; /** Etapa del documento que manda la API («Anticipo pagado», «Entregado · por facturar»…). */ stage?:string; history:OrderHistoryItem[]; documents:OrderDocumentItem[]; conversationId?:string;
  /** «¿Lo recibiste bien?» desde «Entregado». */
  recepcion?:BackendRecepcionOrden|null;
  /** El comprador, solo en la vista de la importadora. */
  cliente?:BackendClienteOrden|null;
  /** «Factura de la operación»: la empresa desde el recibido; el comprador, al cerrar. */
  factura?:BackendFacturaOperacion|null;
  /** Fotos de la propuesta, del lote y de lo recibido; null en las operaciones anteriores. */
  fotos?:BackendFotosOperacion|null;
  cerradaEn?:string|null;
  cerradaPor?:string|null;
  /** Se juntó con otra operación (bloque 1, punto 7). */
  unidaAOrdenId?:string|null;
  /** Cajas, volumen y mínimo del proveedor; null en las operaciones anteriores al 15 dic 2026. */
  empaque?:{total:string;caja:string;minimo:string|null}|null;
  /** Con varias referencias (bloque 1, punto 7): la propuesta, para pintar una línea por referencia. */
  conReferencias?:DatosPropuesta|null;
}
