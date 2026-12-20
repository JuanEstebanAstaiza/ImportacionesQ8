/**
 * Direcciones de la aplicación.
 *
 * Hasta ahora toda la aplicación vivía en una sola URL (`/`): la pantalla era
 * únicamente estado de React, así que no se podía compartir el enlace de una
 * cotización, recargar sin volver al inicio, ni usar atrás/adelante del
 * navegador. Aquí vive la correspondencia entre cada pantalla y su dirección,
 * en un único sitio para que no se desincronicen.
 *
 * Las pantallas de detalle llevan el identificador en la ruta
 * (`/cotizaciones/<id>`), que es lo que permite abrirlas directamente.
 */

// Import directo del archivo de rutas (no del index) para no arrastrar componentes ni ciclos.
import { RUTAS_LIQUIDACIONES, type ScreenLiquidaciones } from "@apps/liquidaciones/rutas";
import { RUTAS_MAQUILAS, type ScreenMaquilas } from "@apps/maquilas/rutas";

export type Screen =
  | "landing"
  | "login"
  | "entrar-codigo"
  | "crear-cuenta"
  | "elegir-perfil"
  | "puerta-empresas"
  | "para-importadoras"
  | "register"
  | "register-lotes"
  | "accept-invitation"
  | "reset-password"
  | "policy-data"
  | "policy-terms"
  | "policy-payments"
  | "policy-cookies"
  | "policy-planes"
  | "planes-inscripcion"
  | "lista-espera"
  | "admin-planes"
  | "dashboard"
  | "importer-profile"
  | "quotes"
  | "new-quote"
  | "quote-detail"
  | "responses"
  | "response-detail"
  | "chats"
  | "team-channel"
  | "orders"
  | "order-detail"
  | "juntar-operaciones"
  | "documentos"
  | "pagos"
  | "courses"
  | "imp-dashboard"
  | "imp-profile"
  | "imp-expediente"
  | "imp-cuentas"
  | "imp-cuenta-nueva"
  | "detener-cuenta"
  | "admin-cuentas-empresas"
  | "imp-advisors"
  | "imp-quotes"
  | "admin-dashboard"
  | "admin-comisiones"
  | "admin-empresas"
  | "admin-usuarios"
  | "admin-cotizantes"
  | "admin-soporte"
  | "admin-certificaciones"
  | "admin-respaldos"
  | "admin-asignacion"
  | "admin-solicitudes"
  | "admin-landing"
  | "admin-videos"
  | "admin-correos"
  | "create-response"
  | "notifications"
  | "user-profile"
  | "help-support"
  | "tendencias"
  | "catalogos"
  | "imp-catalogos"
  | "imp-zarpi-account"
  | "tendencia-detalle"
  | "tendencias-enviar"
  | "tendencias-aprobacion"
  | "diseno"
  | "reto"
  | "admin-reto"
  | "admin-tendencias"
  | "admin-tendencias-aprobacion"
  | "admin-modulos"
  | "admin-parametros-importacion"
  | "admin-pagos"
  | "admin-cursos-accesos"
  | "admin-presentaciones"
  | "admin-cursos"
  | "admin-tipografia"
  // Landing prototipo de Marketplace
  | "mkt-landing"
  // Zarpi Liquidaciones: sus pantallas se declaran en apps/liquidaciones/rutas.ts
  | ScreenLiquidaciones
  // Zarpi Maquilas: apps/maquilas/rutas.ts
  | ScreenMaquilas;

export type AdminTab =
  | "metricas"
  | "comisiones"
  | "empresas"
  | "asignacion"
  | "usuarios"
  | "cotizantes"
  | "soporte"
  | "certificaciones"
  | "respaldos"
  | "landing"
  | "correos"
  | "tendencias"
  | "tendencias-aprobacion";

export const ADMIN_TAB_BY_PATH: Record<string, AdminTab> = {
  "/admin": "metricas",
  "/admin/comisiones": "comisiones",
  "/admin/empresas": "empresas",
  "/admin/asignacion": "asignacion",
  "/admin/usuarios": "usuarios",
  "/admin/cotizantes": "cotizantes",
  "/admin/soporte": "soporte",
  "/admin/certificaciones": "certificaciones",
  "/admin/respaldos": "respaldos",
  "/admin/landing": "landing",
  "/admin/correos": "correos",
  "/admin/tendencias": "tendencias",
  "/admin/tendencias/aprobacion": "tendencias-aprobacion",
};

export function adminTabFromPath(pathname: string): AdminTab | null {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return ADMIN_TAB_BY_PATH[normalized] ?? null;
}

/** Qué identificador viaja en la ruta de una pantalla de detalle. */
export type ParamRuta = "quote" | "response" | "order" | "importer" | "conversation" | "tendencia" | "lote" | "operacion" | "maquiladora" | "solicitud" | "pedido" | "producto" | "marca" | "encargo";

export interface Ruta {
  screen: Screen;
  /** Segmentos fijos. El identificador, si lo hay, va detrás de ellos. */
  path: string;
  param?: ParamRuta;
}

/**
 * El orden importa: se busca coincidencia exacta antes que con parámetro, para
 * que `/cotizaciones/nueva` no se interprete como la cotización «nueva».
 */
export const RUTAS: Ruta[] = [
  { screen: "landing", path: "/" },
  // Una sola puerta: el correo decide si se entra o se crea la cuenta. `?volver=` es a dónde va después.
  { screen: "login", path: "/entrar" },
  { screen: "entrar-codigo", path: "/entrar/codigo" },
  { screen: "crear-cuenta", path: "/crear-cuenta" },
  // Enlaces viejos: abren la misma puerta y la dirección pasa a /entrar.
  { screen: "login", path: "/login" },
  { screen: "login", path: "/registro" },
  { screen: "elegir-perfil", path: "/elegir-perfil" },
  // La puerta de empresas. `/empresas/<id>` es el perfil de una importadora.
  { screen: "puerta-empresas", path: "/empresas" },
  // Página pública para importadoras, con el video de cómo registrarse.
  { screen: "para-importadoras", path: "/importadoras" },
  { screen: "register", path: "/empresas/registro" },
  { screen: "register-lotes", path: "/empresas/vender-lotes" },
  { screen: "accept-invitation", path: "/aceptar-invitacion" },
  { screen: "reset-password", path: "/restablecer-password" },
  // «No fui yo» del aviso de cambio de cuenta: /cuenta/detener?token=… (pública)
  { screen: "detener-cuenta", path: "/cuenta/detener" },
  { screen: "policy-data", path: "/politica-de-datos" },
  { screen: "policy-terms", path: "/terminos" },
  { screen: "policy-payments", path: "/politica-de-pagos" },
  { screen: "policy-cookies", path: "/politica-de-cookies" },
  { screen: "policy-planes", path: "/condiciones-de-los-planes" },
  // Inscripción a un plan (pública): /planes/inscripcion?plan=importador
  { screen: "planes-inscripcion", path: "/planes/inscripcion" },
  // «Avísame cuando abra»: lista de espera de la apertura al público (pública).
  { screen: "lista-espera", path: "/lista-espera" },
  { screen: "mkt-landing", path: "/marketplace" },

  // Solicitante
  { screen: "dashboard", path: "/inicio" },
  { screen: "quotes", path: "/cotizaciones" },
  { screen: "new-quote", path: "/cotizaciones/nueva" },
  { screen: "quote-detail", path: "/cotizaciones", param: "quote" },
  { screen: "responses", path: "/respuestas" },
  { screen: "response-detail", path: "/respuestas", param: "response" },
  { screen: "orders", path: "/ordenes" },
  // Juntar operaciones del mismo comprador antes del anticipo (importadora; bloque 1, punto 7).
  { screen: "juntar-operaciones", path: "/operaciones/juntar" },
  { screen: "order-detail", path: "/ordenes", param: "order" },
  { screen: "importer-profile", path: "/empresas", param: "importer" },
  // Tendencias: feed y ficha públicos. Las rutas fijas van antes que la ficha
  // (/tendencias/<id>) para que "enviar" no se lea como un identificador.
  { screen: "tendencias", path: "/tendencias" },
  { screen: "tendencias-enviar", path: "/tendencias/enviar" },
  { screen: "tendencias-aprobacion", path: "/tendencias/aprobacion" },
  { screen: "tendencia-detalle", path: "/tendencias", param: "tendencia" },
  { screen: "reto", path: "/reto" },
  // Espacio del designer: portadas e imágenes de lo aprobado en Tendencias.
  { screen: "diseno", path: "/diseno" },
  // Admin: catálogo del equipo, muro de pago y precio de Tendencias; y los módulos.
  { screen: "admin-tendencias", path: "/admin/tendencias" },
  { screen: "admin-tendencias-aprobacion", path: "/admin/tendencias/aprobacion" },
  { screen: "admin-modulos", path: "/admin/modulos" },
  // Plazos, cupos y opciones del flujo de Importación.
  { screen: "admin-parametros-importacion", path: "/admin/parametros-importacion" },
  // Revisión de comprobantes de pago (tokens y suscripción) mientras llega la pasarela.
  { screen: "admin-pagos", path: "/admin/pagos" },
  // Dar o quitar el acceso a un curso a mano (pago manual de cursos).
  { screen: "admin-cursos-accesos", path: "/admin/accesos-cursos" },
  // Planes de acceso: precios, cupos e inscripciones por activar.
  { screen: "admin-planes", path: "/admin/planes" },
  // Video y fotos que suben las empresas desde «Mi empresa»: se aprueban aquí.
  { screen: "admin-presentaciones", path: "/admin/presentaciones" },
  // Cursos propios de Zarpi: los crea y edita el admin.
  { screen: "admin-cursos", path: "/admin/cursos" },
  { screen: "catalogos", path: "/catalogos" },

  // Comunes
  { screen: "chats", path: "/chats" },
  { screen: "chats", path: "/chats", param: "conversation" },
  // Canal interno de administración y soporte. Va aparte de `/chats` para que
  // no se mezcle con los tickets de clientes y empresas.
  { screen: "team-channel", path: "/equipo" },
  { screen: "documentos", path: "/documentos" },
  { screen: "pagos", path: "/pagos" },
  { screen: "courses", path: "/cursos" },
  { screen: "notifications", path: "/notificaciones" },
  { screen: "user-profile", path: "/perfil" },
  { screen: "help-support", path: "/ayuda" },

  // Empresa importadora
  { screen: "imp-dashboard", path: "/empresa" },
  { screen: "imp-quotes", path: "/empresa/cotizaciones" },
  { screen: "imp-advisors", path: "/empresa/equipo" },
  { screen: "imp-profile", path: "/empresa/perfil" },
  { screen: "imp-expediente", path: "/empresa/expediente" },
  { screen: "imp-cuentas", path: "/empresa/expediente/cuentas" },
  { screen: "imp-cuenta-nueva", path: "/empresa/expediente/cuentas/nueva" },
  { screen: "imp-catalogos", path: "/empresa/catalogos" },
  { screen: "imp-zarpi-account", path: "/empresa/cuenta-zarpi" },

  { screen: "create-response", path: "/empresa/responder", param: "quote" },

  // Direcciones de antes de los roles (correos y enlaces guardados): abren la pantalla de hoy.
  { screen: "imp-advisors", path: "/empresa/asesores" },
  { screen: "imp-dashboard", path: "/asesor" },
  { screen: "imp-quotes", path: "/asesor/disponibles" },
  { screen: "imp-quotes", path: "/asesor/cotizaciones" },
  { screen: "create-response", path: "/asesor/responder", param: "quote" },

  // Administración de la plataforma
  { screen: "admin-dashboard", path: "/admin" },
  { screen: "admin-comisiones", path: "/admin/comisiones" },
  { screen: "admin-empresas", path: "/admin/empresas" },
  { screen: "admin-cuentas-empresas", path: "/admin/empresas/cuentas" },
  { screen: "admin-usuarios", path: "/admin/usuarios" },
  { screen: "admin-cotizantes", path: "/admin/cotizantes" },
  { screen: "admin-soporte", path: "/admin/soporte" },
  { screen: "admin-certificaciones", path: "/admin/certificaciones" },
  { screen: "admin-respaldos", path: "/admin/respaldos" },
  { screen: "admin-asignacion", path: "/admin/asignacion" },
  { screen: "admin-solicitudes", path: "/admin/solicitudes" },
  { screen: "admin-landing", path: "/admin/landing" },
  { screen: "admin-videos", path: "/admin/contenido/inicio" },
  { screen: "admin-correos", path: "/admin/correos" },
  { screen: "admin-tipografia", path: "/admin/tipografia" },
  { screen: "admin-reto", path: "/admin/reto" },

  // Zarpi Liquidaciones
  ...RUTAS_LIQUIDACIONES,
  // Zarpi Maquilas
  ...RUTAS_MAQUILAS,
];

export const RUTA_RESTABLECER = "/restablecer-password";

/**
 * Lleva a una dirección de la app desde un componente que no recibe `goTo`
 * (p. ej. una tarjeta del panel admin que enlaza al panel de un módulo). App.tsx
 * escucha `popstate` y pinta la pantalla de esa dirección.
 */
export function irARuta(pathname: string): void {
  window.history.pushState({}, "", pathname);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** La puerta de entrada, para volver después a donde se está. */
export const rutaEntrar = (): string => `/entrar?volver=${encodeURIComponent(window.location.pathname)}`;

const PANTALLAS = new Set<string>(RUTAS.map((r) => r.screen));

/**
 * ¿Es `valor` una pantalla conocida?
 *
 * Lo usa la navegación del sidebar para no tener que mantener una segunda lista
 * de pantallas a mano: esa duplicación hacía que una entrada nueva del menú
 * quedara muerta —el botón no hacía nada— hasta acordarse de añadirla también
 * allí.
 */
export function esPantalla(valor: string): valor is Screen {
  return PANTALLAS.has(valor);
}

export interface DestinoRuta {
  screen: Screen;
  param?: ParamRuta;
  id?: string;
}

function limpiar(pathname: string): string {
  const sinBarra = pathname.replace(/\/+$/, "");
  return sinBarra || "/";
}

/**
 * Dirección de una pantalla. Si la pantalla espera un identificador y no se le
 * pasa ninguno, cae a su ruta sin parámetro (la del listado), que es lo que
 * corresponde: una pantalla de detalle sin nada seleccionado no tiene detalle.
 */
export function rutaDe(screen: Screen, id?: string): string {
  const conParam = RUTAS.find((r) => r.screen === screen && r.param);
  if (conParam && id) {
    return `${conParam.path}/${encodeURIComponent(id)}`;
  }

  const sinParam = RUTAS.find((r) => r.screen === screen && !r.param);
  if (sinParam) {
    return sinParam.path;
  }

  // Pantalla de solo detalle sin id: se queda en su ruta base.
  return conParam ? conParam.path : "/";
}

/** Pantalla e identificador que corresponden a una dirección. */
export function destinoDe(pathname: string): DestinoRuta | null {
  const ruta = limpiar(pathname);

  const exacta = RUTAS.find((r) => !r.param && limpiar(r.path) === ruta);
  if (exacta) {
    return { screen: exacta.screen };
  }

  for (const candidata of RUTAS) {
    if (!candidata.param) {
      continue;
    }
    const base = limpiar(candidata.path);
    const prefijo = base === "/" ? "/" : `${base}/`;
    if (!ruta.startsWith(prefijo)) {
      continue;
    }
    const resto = ruta.slice(prefijo.length);
    // Un solo segmento: `/cotizaciones/<id>` sí, `/cotizaciones/<id>/algo` no.
    if (!resto || resto.includes("/")) {
      continue;
    }
    return { screen: candidata.screen, param: candidata.param, id: decodeURIComponent(resto) };
  }

  return null;
}
