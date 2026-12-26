import type { AppNotification } from "@shared/notifications/types";
import { productoDe, type Producto } from "@shared/suite/suite";

function productoDeDatos(tipo: string, data: Record<string, unknown>, destino: AppNotification["destino"]): Producto {
  if (tipo.startsWith("maquila_")) return "maquilas";
  if (tipo.startsWith("liquidacion_")) return "liquidaciones";
  const producto = data.producto ?? data.modulo;
  if (producto === "importaciones" || producto === "liquidaciones" || producto === "maquilas") return producto;
  return destino ? productoDe(destino) : "importaciones";
}

export function productoDeNotificacion(notification: Pick<AppNotification, "producto" | "destino">): Producto {
  if (notification.producto) return notification.producto;
  return notification.destino ? productoDe(notification.destino) : "importaciones";
}

/** A qué pantalla lleva un aviso de Zarpi Liquidaciones (tipos `liquidacion_*`). */
function destinoLiquidaciones(tipo: string, data: Record<string, unknown>): Pick<AppNotification, "destino" | "destinoId"> {
  const operacionId = typeof data.operacion_id === "string" ? data.operacion_id : undefined;
  const loteId = typeof data.lote_id === "string" ? data.lote_id : undefined;
  if (tipo === "liquidacion_por_revisar") return { destino: "liq-revision" };
  if (operacionId) return { destino: data.lado === "vendedor" ? "liq-operaciones" : "liq-reservas", destinoId: operacionId };
  if (tipo === "liquidacion_cuenta") return { destino: "liq-catalogo" };
  return { destino: loteId ? "liq-mis-lotes" : "liq-catalogo" };
}

/** A qué pantalla lleva un aviso de Zarpi Maquilas (tipos `maquila_*`). */
function destinoMaquilas(tipo: string, data: Record<string, unknown>): Pick<AppNotification, "destino" | "destinoId"> {
  const texto = (clave: string) => (typeof data[clave] === "string" ? (data[clave] as string) : undefined);
  const maquiladoraId = texto("maquiladora_id");
  const solicitudId = texto("solicitud_id");
  const pedidoId = texto("pedido_id");
  const encargoId = texto("encargo_id");
  // Encargos de diseño: el cliente y Diseño abren el mismo detalle.
  if (encargoId) return { destino: "maq-encargo", destinoId: encargoId };
  // Al equipo: el expediente que hay que revisar.
  if (tipo === "maquila_en_revision" || tipo === "maquila_registrada") return { destino: "maq-admin-verificacion", destinoId: maquiladoraId };
  // Pedido: cada lado lo ve en su sección.
  if (pedidoId) return { destino: texto("lado_destino") === "cliente" ? "maq-pedidos" : "maq-produccion", destinoId: pedidoId };
  // Mensajes de la negociación: al cliente, su solicitud; a la maquila, la recibida.
  if (tipo === "maquila_mensaje" && solicitudId) {
    return { destino: texto("lado_destino") === "cliente" ? "maq-solicitudes" : "maq-recibidas", destinoId: solicitudId };
  }
  if (tipo === "maquila_solicitud" || tipo === "maquila_solicitud_cancelada" || tipo === "maquila_propuesta_descartada") {
    return { destino: "maq-recibidas", destinoId: solicitudId };
  }
  if (tipo === "maquila_propuesta" || tipo === "maquila_solicitud_rechazada") return { destino: "maq-solicitudes", destinoId: solicitudId };
  if (tipo === "maquila_resena") return { destino: "maq-resenas" };
  if (tipo === "maquila_producto_oculto") return { destino: "maq-catalogo" };
  // Verificación: la maquila va a su perfil.
  return { destino: "maq-perfil" };
}

function formatShortDate(value: string): string {
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("es-CO", { day: "2-digit", month: "short" });
}

function mapBackendNotificationTypeToUi(type: string): AppNotification["type"] {
  if (type === "chat") return "message";
  if (type === "orden") return "order";
  if (type === "cotizacion" || type === "propuesta" || type === "negociacion") return "response";
  if (type === "curso") return "document";
  if (type === "sistema") return "update";
  return "status";
}

export function mapBackendNotificationToUi(notification: { id: string; tipo: string; titulo: string; mensaje: string; fecha_creacion: string; leida: boolean; data?: Record<string, unknown> | null; }, companyName?: string): AppNotification {
  const data = notification.data || {};
  const cotizacionId = typeof data.cotizacion_id === "string" ? data.cotizacion_id : undefined;
  const conversationId = typeof data.conversacion_id === "string" ? data.conversacion_id : undefined;
  const approval = notification.tipo === "negociacion" || /cotizaci[oó]n aprobada/i.test(notification.titulo);
  const company = companyName || (typeof data.nombre_empresa === "string" ? data.nombre_empresa : "la empresa importadora");
  const title = approval ? "Cotización Aprobada" : notification.titulo;
  const body = approval && cotizacionId
     ? `Tu cotización con ID ${cotizacionId} para la empresa ${company} ha sido aprobada. Se ha abierto un chat directo donde encontrarás las instrucciones y siguientes pasos para continuar.`
    : notification.mensaje;
  if (notification.tipo.startsWith("maquila_")) {
    const destino = destinoMaquilas(notification.tipo, data);
    return {
      id: notification.id,
      type: "status",
      title: notification.titulo,
      body: notification.mensaje,
      date: formatShortDate(notification.fecha_creacion),
      read: notification.leida,
      producto: "maquilas",
      ...destino,
    };
  }
  if (notification.tipo.startsWith("liquidacion_")) {
    const destino = destinoLiquidaciones(notification.tipo, data);
    return {
      id: notification.id,
      type: "status",
      title: notification.titulo,
      body: notification.mensaje,
      date: formatShortDate(notification.fecha_creacion),
      read: notification.leida,
      producto: "liquidaciones",
      ...destino,
    };
  }
  const destino = notification.tipo === "tendencias" ? (notification.data?.evento === "para_disenar" ? "diseno" : "tendencias-enviar")
    : notification.tipo === "reto" ? "reto"
    : notification.tipo === "pagos" ? (notification.data?.evento === "comprobante_nuevo" ? "admin-pagos" : "pagos")
    : notification.tipo === "catalogo" ? "catalogos" : undefined;
  return {
    id: notification.id,
    type: mapBackendNotificationTypeToUi(notification.tipo),
    title,
    body,
    date: formatShortDate(notification.fecha_creacion),
    read: notification.leida,
    producto: productoDeDatos(notification.tipo, data, destino),
    cotizacionId,
    conversationId,
    approval,
    destino,
    ordenId: typeof data.orden_id === "string" ? data.orden_id : undefined,
    enlace: typeof data.enlace === "string" && data.enlace.startsWith("/") ? data.enlace : undefined,
  };
}
