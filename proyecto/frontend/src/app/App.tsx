import { lazy, Suspense, useState, useEffect, useMemo, useRef, useCallback } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";

import { Quote } from "../types/quote";
import type { QuoteResponse, ResponseFrom } from "../types/response";
import type { ChatConv, ChatMsg } from "@/types/chat";
import type { StoredRole, UserRole } from "@/types/roles";
import type { CompanyAdvisor, SidebarCtrl } from "../types/portal";
import { ProtectedRoute } from "@/components/guards/ProtectedRoute";

import { CoursesPortalScreen } from "@/features/courses/CoursesPortalScreen";
import { ChatsScreen } from "@shared/chat/ChatsScreen";
import { DocumentosScreen } from "@shared/documents/DocumentosScreen";
import { HelpSupportScreen } from "@shared/help/HelpSupportScreen";
import { SoporteModal } from "@shared/help/SoporteModal";
import type { LegalPage } from "@shared/legal/types";
import { BuyerRouter } from "@/pages/buyer/BuyerRouter";
import { ImporterRouter } from "@/pages/importer/ImporterRouter";
import { BuyerPortalProvider } from "@/app/contexts/BuyerPortalContext";
import { ImporterPortalProvider } from "@/app/contexts/ImporterPortalContext";
import { isAdminScreen } from "@/pages/admin/adminSections";
import type { QuoteFormState, OrigenSolicitud } from "@/features/buyer/components/tabs/NewQuoteScreen";
import { ResetPasswordScreen } from "@shared/auth/ResetPasswordScreen";
import { TendenciasFeed } from "@apps/importaciones/features/tendencias/Feed";
import { TendenciasConDemanda } from "@apps/importaciones/features/tendencias/Demanda";
import { TendenciaFicha } from "@apps/importaciones/features/tendencias/Ficha";
import { EnviarEnlace } from "@apps/importaciones/features/tendencias/EnviarEnlace";
import { ListaEsperaApertura } from "@shared/planes/ListaEspera";
import { InscripcionPlan } from "@shared/planes/InscripcionPlan";
import { CargueDescarguePagos } from "@/features/pagos/CargueDescarguePagos";
import { fijarRegistro, registroAbierto } from "@/app/registro";
import { RetoPagina } from "@apps/importaciones/features/reto/RetoPagina";
import { PerfilUsuario } from "@shared/perfil/PerfilUsuario";
import type { PrefillSolicitud } from "@apps/importaciones/features/tendencias/prefill";
import { CatalogosEmpresa } from "@apps/importaciones/features/catalogos/CatalogosEmpresa";
import { CatalogosComprador } from "@apps/importaciones/features/catalogos/CatalogosComprador";
import { LandingScreen, PantallaPublica } from "@/pages/public/LandingScreen";
import { ParaImportadoras } from "@/pages/public/ParaImportadoras";
import { VideosZarpi } from "@/features/admin/VideosZarpi";
import { useAuth } from "@/hooks/useAuth";
import { useAutoRefresh, type AutoRefreshReason } from "@/hooks/useAutoRefresh";
import { useChatSocket } from "@/hooks/useChatSocket";
import { usePlatformConfig } from "@/hooks/usePlatformConfig";
import { resolveHeaderSubtitle } from "@/utils/header-profile-subtitle";
import { useBrandTheme } from "@/hooks/useBrandTheme";
import { businessService as domainService } from "@/services/business.service";
import { useSupportActions } from "@/hooks/useSupportActions";
import { useChatActions } from "@/hooks/useChatActions";
import { useQuoteActions } from "@/hooks/useQuoteActions";
import { useAdvisorActions } from "@/hooks/useAdvisorActions";
import { CuentasPorVerificar } from "@/features/admin/CuentasPorVerificar";
import { DetenerCambioCuenta } from "@/pages/public/DetenerCambioCuenta";
import { useOrderActions } from "@/hooks/useOrderActions";
import { useDocumentActions } from "@/hooks/useDocumentActions";
import { mapBackendChatMessage } from "@shared/chat/mappers";
import { mapBackendImporterToUi } from "@apps/importaciones/features/importador/mappers";
import { pedirAbrirSolicitud } from "@apps/importaciones/features/importador/abrirSolicitud";
import { MaquilasCerrado } from "@shared/auth/components/MaquilasCerrado";
import { mapBackendQuoteToUi, parseTargetPriceCurrency } from "@apps/importaciones/features/quotes/mappers";
import { mapBackendAdvisorToUi } from "@/features/advisors/mappers";
import { ACCIONES_EMPRESA, nombreRol, pantallaPermitida, PermisosContext } from "@shared/permisos/permisos";
import { SinPermiso } from "@shared/permisos/SinPermiso";
import { mapBackendProposalToUiResponse } from "@apps/importaciones/features/propuestas/mappers";
import { mapBackendOrderToUiOrder } from "@apps/importaciones/features/ordenes/mappers";
export type { Order, OrderHistoryItem, OrderDocumentItem, LifecycleDocItem } from "@apps/importaciones/features/ordenes/types";
export { orderDocumentTypeLabel, orderStateLabel, nextOrderState, inferLifecycleStageIndex, buildLifecycleTimeline } from "@apps/importaciones/features/ordenes/constants";

import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER, USER_IMPORTADORA } from "@shared/layout/AppHeader";
import { PantallaPortal } from "@shared/layout/PantallaPortal";
import { JuntarOperaciones } from "@apps/importaciones/features/ordenes/JuntarOperaciones";
import { Modal } from "@shared/ui/kit/Modal";
import { PaginaNoEncontrada } from "@/pages/public/PaginaNoEncontrada";
import { fijarSellosTierVisibles } from "@apps/importaciones/features/cotizante/TierBadge";
import { ImporterProfileScreen } from "@apps/importaciones/features/importador/components/ImporterProfileScreen";
import { NotificationsScreen } from "@shared/notifications/components/NotificationsScreen";
import { PuertaEntrada } from "@shared/auth/PuertaEntrada";
import { PuertaEmpresas } from "@shared/auth/PuertaEmpresas";
import { RegistroEmpresa } from "@shared/auth/RegistroEmpresa";
import { abrirPerfil, ElegirPerfil } from "@shared/auth/ElegirPerfil";
import type { LoginResponse } from "@/types/auth";
import { AcceptInvitationScreen } from "@shared/auth/components/AcceptInvitationScreen";
import { RegistroCerrado } from "@shared/auth/components/RegistroCerrado";
import { CreateResponseScreen } from "@apps/importaciones/features/propuestas/components/CreateResponseScreen";
import type { AppNotification } from "@shared/notifications/types";
import { INIT_NOTIFICATIONS } from "@shared/notifications/constants.tsx";
import { mapBackendNotificationToUi, productoDeNotificacion } from "@shared/notifications/mappers";
import {
  Avatar, Button, Card, Logo,
} from "@shared/ui/design-system";
// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.
import type {
  BackendChatAttachmentItem,
  BackendChatConversation,
  BackendMiembroEquipo,
  BackendCotizacion,
  BackendExplorerResponse,
  BackendImporter,
  BackendPropuesta,
  UnidadCantidad,
  BackendUserProfile,
  CreateCotizacionPayload,
  CreatePropuestaPayload,
} from "@/services/business.service";
import { AVISO_SESION_KEY, getStoredRole, getStoredToken, resolveApiUrl, toApiPath } from "@/services/api-client";
import { safeHttpUrl } from "@/utils/safe-url";
import { TarjetaReferidos } from "@shared/referidos/TarjetaReferidos";
import { destinoDe, esPantalla, rutaDe, type DestinoRuta, type ParamRuta, type Screen } from "@/app/rutas";
import type { UrgenciaSoporte } from "@/services/business.service";
import { CLAVE_PREFILL_PENDIENTE, RESET_PASSWORD_PATH } from "@/utils/paths";
import { normalizeFolderName } from "@/utils/folders";
import { formatShortDate } from "@/utils/format";
import { initialsFromName, importerColorFromId } from "@/utils/profile";
import {
  applyQuoteStatusOverride,
  loadQuoteStatusOverrides,
} from "@apps/importaciones/features/quotes/storage";
import { MAX_FOTOS_PRODUCTO, SYSTEM_ROOT_FOLDER_NAMES } from "@/config/business";
import {
  NAV_ITEMS,
  NAV_IMPORTADORA,
  NAV_ADMIN,
  NAV_SOPORTE,
  NAV_DISENO,
  PANTALLAS_DESIGNER,
  PANTALLAS_MAQUILADORA,
} from "@/config/navigation";
import type { NavItem } from "@/types/navigation";
import {
  APPS_SUITE, LIQUIDACIONES, MAQUILAS, PANTALLAS_COMUNES, moduloDe, modulosActivos, navAdminDeModulos, productoDe, type Producto,
} from "@shared/suite/suite";
import { reproducirOndaSuite } from "@shared/suite/ondaSuite";
import { crearDestinosSuite } from "@shared/suite/destinos";
import { LandingMarketplace } from "@/features/marketplace/pantallas/LandingMarketplace";
const LegalPolicyScreen = lazy(() => import("@shared/legal/components/LegalPolicyScreen").then(m => ({ default: m.LegalPolicyScreen })));
const AdminRouter = lazy(() => import("@/pages/admin/AdminRouter").then(m => ({ default: m.AdminRouter })));
const SolicitudesRevision = lazy(() => import("@/pages/admin/SolicitudesRevision").then(m => ({ default: m.SolicitudesRevision })));
const PanelAprobacion = lazy(() => import("@apps/importaciones/features/tendencias/PanelAprobacion").then(m => ({ default: m.PanelAprobacion })));
const PanelDiseno = lazy(() => import("@apps/importaciones/features/tendencias/PanelDiseno").then(m => ({ default: m.PanelDiseno })));
const ModulosPlataforma = lazy(() => import("@/features/admin/ModulosPlataforma").then(m => ({ default: m.ModulosPlataforma })));
const ParametrosImportacion = lazy(() => import("@/features/admin/ParametrosImportacion").then(m => ({ default: m.ParametrosImportacion })));
const RevisionPagos = lazy(() => import("@/features/admin/RevisionPagos").then(m => ({ default: m.RevisionPagos })));
const AccesosCursos = lazy(() => import("@/features/admin/AccesosCursos").then(m => ({ default: m.AccesosCursos })));
const RevisionPresentaciones = lazy(() => import("@/features/admin/RevisionPresentaciones").then(m => ({ default: m.RevisionPresentaciones })));
const PlanesAdmin = lazy(() => import("@/features/admin/PlanesAdmin").then(m => ({ default: m.PlanesAdmin })));
const RetoAdmin = lazy(() => import("@apps/importaciones/features/reto/RetoAdmin").then(m => ({ default: m.RetoAdmin })));
const TipografiaPlataforma = lazy(() => import("@/features/admin/TipografiaPlataforma").then(m => ({ default: m.TipografiaPlataforma })));
const LiquidacionesRouter = lazy(() => import("@apps/liquidaciones/pages/LiquidacionesRouter").then(m => ({ default: m.LiquidacionesRouter })));
const LandingLiquidaciones = lazy(() => import("@apps/liquidaciones/features/pantallas/LandingLiquidaciones").then(m => ({ default: m.LandingLiquidaciones })));
const MaquilasRouter = lazy(() => import("@apps/maquilas/pages/MaquilasRouter").then(m => ({ default: m.MaquilasRouter })));
const LandingMaquilas = lazy(() => import("@apps/maquilas/features/pantallas/LandingMaquilas").then(m => ({ default: m.LandingMaquilas })));
const RegistroMaquila = lazy(() => import("@apps/maquilas/features/pantallas/RegistroMaquila").then(m => ({ default: m.RegistroMaquila })));

// Compatibilidad para las vistas de dominio que todavía consumen los contratos
// públicos históricos de App.tsx; la implementación vive en sus módulos.
export { Sidebar, AppHeader, PantallaPortal, Modal, USER, USER_IMPORTADORA };

/** Pantalla (y por tanto URL) de cada documento legal. */
const PANTALLA_LEGAL: Record<LegalPage, Screen> = {
  data: "policy-data",
  terms: "policy-terms",
  payments: "policy-payments",
  cookies: "policy-cookies",
  planes: "policy-planes",
};

// ----------------------------------------------------------------------------------------------------
// DATA
// ----------------------------------------------------------------------------------------------------
// ------ Portal data ----------------------------------------------------------------------------------------------------------------------------
// "soporte" es el equipo de atención al cliente de la plataforma: atiende los
// tickets y resuelve incidentes, pero no administra (ni empresas, ni cuentas,
// ni certificaciones, ni copias de seguridad).
// "designer" es el equipo de Diseño: pone portada e imágenes con la identidad de
// Zarpi a lo aprobado en Tendencias y lo publica. Está en el canal del equipo,
// pero no ve soporte ni clientes.

/** Pantallas de los módulos de la suite que llevan un identificador propio en la URL (`idModulo`). */
const esPantallaDeModulo = (s: Screen) => s.startsWith("liq-") || s.startsWith("maq-");

function normalizeStoredRole(role: string | null): UserRole | "admin" | null {
  if (!role) {
    return null;
  }

  const normalizedRole = role
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");

  if (normalizedRole === "importador" || normalizedRole === "importadora" || normalizedRole === "asesor") {
    // El equipo usa las pantallas de la importadora; lo que ve cada quien sale de sus permisos.
    return "importadora";
  }

  if (
    normalizedRole === "admin"
    || normalizedRole === "administrador"
    || normalizedRole === "superadmin"
    || normalizedRole === "admin_role"
  ) {
    return "admin";
  }

  if (normalizedRole === "solicitante" || normalizedRole === "soporte" || normalizedRole === "designer" || normalizedRole === "maquiladora") {
    return normalizedRole;
  }

  return null;
}

function getHomeScreenForRole(role: UserRole | "admin"): Screen {
  if (role === "importadora") {
    return "imp-dashboard";
  }
  if (role === "admin") {
    return "admin-dashboard";
  }
  if (role === "soporte") {
    // Su trabajo empieza en la bandeja de incidentes y tickets.
    return "admin-soporte";
  }
  if (role === "designer") {
    return "diseno";
  }
  if (role === "maquiladora") {
    return "maq-panel";
  }
  // C0: el comprador entra a sus solicitudes; el directorio de importadoras queda en segundo lugar.
  return "quotes";
}


/** Pantallas que se ven sin sesión. */
const PANTALLAS_PUBLICAS: Screen[] = ["landing", "login", "entrar-codigo", "crear-cuenta", "puerta-empresas", "register", "register-lotes", "accept-invitation", "reset-password", "detener-cuenta", "policy-data", "policy-terms", "policy-payments", "policy-cookies", "policy-planes", "planes-inscripcion", "lista-espera", "tendencias", "tendencia-detalle", "reto", "para-importadoras", "liq-landing", "mkt-landing", "maq-landing", "maq-registro"];
/** Las de entrada: con sesión no se quedan ahí, van al inicio de la cuenta (o a `volver`). */
const PANTALLAS_ENTRADA: Screen[] = ["landing", "login", "entrar-codigo", "crear-cuenta", "puerta-empresas", "register", "register-lotes", "reset-password"];

/** `?volver=`: a dónde ir después de entrar. Solo direcciones de la propia app que no sean de entrada. */
function leerVolver(): string {
  const ruta = new URLSearchParams(window.location.search).get("volver") ?? "";
  const destino = ruta.startsWith("/") && !ruta.startsWith("//") ? destinoDe(ruta) : null;
  return destino && !PANTALLAS_ENTRADA.includes(destino.screen) ? ruta : "";
}

/** Lee una clave de `perfil_publico` sin asumir su forma (es JSON libre). */




/**
 * Convierte lo que la empresa escribió en «Sitio web» en un href navegable.
 *
 * Casi nadie escribe el esquema: el campo llega como "miempresa.com" y un
 * `<a href="miempresa.com">` navega a una ruta relativa de la propia
 * plataforma. Se antepone `https://` y se descarta cualquier cosa que no acabe
 * siendo http(s) (defensa en profundidad: el texto lo escribe la empresa).
 */
function enlaceSitioWeb(valor: string | null | undefined): string {
  const limpio = String(valor ?? "").trim();
  if (!limpio) {
    return "";
  }
  const conEsquema = /^[a-z][a-z0-9+.-]*:\/\//i.test(limpio) ? limpio : `https://${limpio}`;
  return safeHttpUrl(conEsquema);
}

/** Texto del enlace: sin esquema ni "www.", que es como se lee una web. */
function etiquetaSitioWeb(valor: string | null | undefined): string {
  return String(valor ?? "")
    .trim()
    .replace(/^[a-z][a-z0-9+.-]*:\/\//i, "")
    .replace(/^www\./i, "")
    .replace(/\/+$/, "");
}

const ROL_ASESOR_PUBLICO: Record<string, string> = { asesor: "Equipo de la importadora", importador: "Responsable de la cuenta" };

/**
 * Contacto principal de la empresa. Manda lo que la empresa escribió en su
 * perfil; si no escribió nada, la primera persona real que atiende (antes
 * aparecía el texto de relleno «Asesor asignado»), y si no hay nadie, la propia
 * empresa.
 */








function normalizeText(value: unknown): string {
  return String(value ?? "").trim().toLowerCase();
}

export function getQuoteAttachmentLinks(quote: Quote): string[] {
  const links = new Set<string>();
  const maybePushLink = (value: unknown) => {
    const text = String(value ?? "").trim();
    if (!text) {
      return;
    }
    if (/^https?:\/\//i.test(text)) {
      links.add(text);
    }
  };

  (quote.productPhotoUrls ?? []).forEach(maybePushLink);
  maybePushLink(quote.referenceLink);

  const custom = quote.customFields;
  if (custom && typeof custom === "object") {
    Object.entries(custom).forEach(([key, value]) => {
      const normalizedKey = normalizeText(key);
      if (!/(archivo|adjunto|file|url|imagen|foto|link)/.test(normalizedKey)) {
        return;
      }

      if (typeof value === "string") {
        maybePushLink(value);
        return;
      }

      if (Array.isArray(value)) {
        value.forEach((item) => maybePushLink(item));
        return;
      }

      if (value && typeof value === "object") {
        const nested = value as Record<string, unknown>;
        maybePushLink(nested.url);
        maybePushLink(nested.link);
        maybePushLink(nested.archivo);
        maybePushLink(nested.adjunto);
        maybePushLink(nested.imagen);
        maybePushLink(nested.foto);
      }
    });
  }

  return Array.from(links);
}

// ----------------------------------------------------------------------------------------------------

// ----------------------------------------------------------------------------------------------------
const IMPORTER_ROUTES: Screen[] = ["imp-dashboard", "imp-profile", "imp-expediente", "imp-cuentas", "imp-cuenta-nueva", "imp-advisors", "imp-quotes", "imp-catalogos", "imp-zarpi-account"];
const BUYER_ROUTES: Screen[] = ["dashboard", "importer-profile", "quotes", "new-quote", "quote-detail", "responses", "response-detail", "orders", "order-detail", "catalogos"];

// ----------------------------------------------------------------------------------------------------
// ROOT
// ----------------------------------------------------------------------------------------------------
// `Screen` y la correspondencia con las URL viven en `@/app/rutas`.

export default function App() {
  useBrandTheme();
  const storedRole = normalizeStoredRole(getStoredRole() as StoredRole | null);
  const hasStoredSession = Boolean(getStoredToken() && storedRole);

  const { isAuthenticated, isInitializing, appRole, signOut, signOutEverywhere, iniciarSesionCon, token, refreshUser, user: authUser } = useAuth();

  // La dirección manda al entrar: es lo que hace que un enlace a una cotización
  // abra esa cotización, y que recargar no devuelva al inicio. Solo la raíz se
  // resuelve por sesión, porque "/" no identifica ninguna pantalla concreta.
  const destinoInicial = destinoDe(window.location.pathname);
  // Una dirección que no es de ninguna pantalla muestra «Esta página no existe».
  const [rutaDesconocida,setRutaDesconocida]=useState(()=>!destinoInicial&&window.location.pathname.replace(/\/+$/,"")!=="");
  const [screen,setScreen]=useState<Screen>(() => {
    if (new URLSearchParams(window.location.search).get("security") === "unknown") {
      return "login";
    }
    if (destinoInicial && destinoInicial.screen !== "landing") {
      return destinoInicial.screen;
    }
    // Con sesión, el inicio lo decide la cuenta en cuanto carga (ver PANTALLAS_ENTRADA).
    return "landing";
  });
  const [volver,setVolver]=useState(leerVolver);
  // Identificador que llevan en la URL las pantallas de los módulos de la suite
  // (lote, operación...). Uno solo para todos: cada módulo lo interpreta en su router.
  const [idModulo,setIdModulo]=useState<string>(() =>
    destinoInicial && esPantallaDeModulo(destinoInicial.screen) ? destinoInicial.id ?? "" : "");
  // Producto de la suite en uso (shared/suite/suite.ts). Lo marca la última pantalla de
  // un producto: abrir el perfil o las notificaciones no cambia el menú.
  const [productoActivo,setProductoActivo]=useState<Producto>(() => productoDe(destinoInicial?.screen ?? "landing"));
  useEffect(() => {
    if (!PANTALLAS_COMUNES.includes(screen)) setProductoActivo(productoDe(screen));
  }, [screen]);
  // La pestaña del navegador dice en qué producto de la suite se está.
  const tituloBase = useRef(document.title);
  useEffect(() => {
    document.title = moduloDe(productoActivo).tituloPestana ?? tituloBase.current;
  }, [productoActivo]);
  useEffect(() => { if (screen === "landing") setVolver(""); }, [screen]);
  const [loginPrefillEmail,setLoginPrefillEmail]=useState("");
  const [resetToken,setResetToken]=useState<string>(() =>
    new URLSearchParams(window.location.search).get("token") ?? "",
  );
  const [userRole, setUserRole] = useState<UserRole | "admin">(storedRole ?? "solicitante");
  /** Identificador que traía la dirección de entrada, si era de ese tipo. */
  const idInicialDe = (param: ParamRuta) => destinoInicial?.param === param ? (destinoInicial.id ?? "") : "";
  const [selectedQuoteId,setSelectedQuoteId]=useState(()=>idInicialDe("quote"));
  const [selectedResponseId,setSelectedResponseId]=useState(()=>idInicialDe("response"));
  const [responseFrom,setResponseFrom]=useState<ResponseFrom>("responses");
  const [responseFromQuoteId,setResponseFromQuoteId]=useState("");
  const [selectedOrderId,setSelectedOrderId]=useState(()=>idInicialDe("order"));
  const [selectedOrderDetail,setSelectedOrderDetail]=useState<Order|null>(null);
  const [selectedTendenciaId,setSelectedTendenciaId]=useState(()=>idInicialDe("tendencia"));
  // Plan elegido en el inicio («Inscribirme»): viaja en la URL como ?plan=.
  const [planElegido,setPlanElegido]=useState(()=>new URLSearchParams(window.location.search).get("plan") ?? "");
  /** «marketplace» cuando la lista de espera se abre desde Zarpi Marketplace (todavía no abre). */
  const [productoListaEspera,setProductoListaEspera]=useState<"marketplace"|undefined>(undefined);
  const [isOrderDetailLoading,setIsOrderDetailLoading]=useState(false);
  // Qué orden está en pantalla: si se vuelve a pedir la misma, se refresca sin
  // pasar por «Cargando...» (eso desmontaba el detalle y se perdía lo que el
  // usuario estaba haciendo, p. ej. el comprobante de pago recién elegido).
  const orderDetailIdRef=useRef<string|null>(null);
  orderDetailIdRef.current=selectedOrderDetail?.id ?? null;
  const [selectedImporterId,setSelectedImporterId]=useState(()=>idInicialDe("importer"));
  const [preselectedImporterId,setPreselectedImporterId]=useState<string|undefined>();
  const [quotePrefill,setQuotePrefill]=useState<Partial<QuoteFormState>|undefined>();
  // Producto de Tendencias o de un catálogo del que sale la solicitud en curso.
  const [origenSolicitud,setOrigenSolicitud]=useState<OrigenSolicitud|null>(null);
  // «Comprar acceso» en Cursos (pago manual): Pagos abre la ventana de ese curso.
  const [cursoAPagar,setCursoAPagar]=useState<string|null>(null);
  // Muro de pago de Tendencias: Pagos abre en la carpeta de la suscripción.
  const [carpetaPagos,setCarpetaPagos]=useState<"suscripcion"|null>(null);
  function pagarSuscripcionTendencias(){setCarpetaPagos("suscripcion");goTo("pagos");}
  const [initialChatConvId,setInitialChatConvId]=useState<string|undefined>(
    ()=>idInicialDe("conversation") || undefined,
  );
  const [sidebarPinned,setSidebarPinned]=useState(true);
  const [soporteAbierto,setSoporteAbierto]=useState(false);
  // La mesa de ayuda es una sola para la suite: el ticket dice de qué producto
  // viene y, si se pidió desde algo concreto, sobre qué.
  const [soporteContexto,setSoporteContexto]=useState<{modulo:string;referencia?:string}>({modulo:"importaciones"});
  const [notifications,setNotifications]=useState<AppNotification[]>(INIT_NOTIFICATIONS);
  const [quoteStatusOverrides,setQuoteStatusOverrides]=useState<Record<string, Quote["status"]>>(() => loadQuoteStatusOverrides());
  const [marketplaceImporters,setMarketplaceImporters]=useState<Importer[]>([]);
  const [requesterQuotes,setRequesterQuotes]=useState<Quote[]>([]);
  const [importerQuotes,setImporterQuotes]=useState<Quote[]>([]);
  const [companyAdvisors,setCompanyAdvisors]=useState<CompanyAdvisor[]>([]);
  // La propuesta de la empresa en cada solicitud (incluye borradores): de aquí salen
  // «Esperan tu confirmación», «Ver propuesta» y los borradores que dejó alguien del equipo.
  const [companyProposalsByQuoteId,setCompanyProposalsByQuoteId]=useState<Record<string, BackendPropuesta>>({});
  const [currentUserProfile,setCurrentUserProfile]=useState<BackendUserProfile|null>(null);
  const [companyProfile,setCompanyProfile]=useState<BackendImporter|null>(null);
  const [requesterResponses,setRequesterResponses]=useState<QuoteResponse[]>([]);
  const [requesterOrders,setRequesterOrders]=useState<Order[]>([]);
  const [importerOrders,setImporterOrders]=useState<Order[]>([]);
  // La solicitud no cambia al cerrar su operación: sin esto el panel decía «Operación activa».
  const importerQuotesConCierre=useMemo(()=>{
    const cerradas=new Set(importerOrders.filter((o)=>o.status==="cerrada").map((o)=>o.quoteCode));
    return importerQuotes.map((q)=>cerradas.has(q.code)?{...q,operacionCerrada:true}:q);
  },[importerQuotes,importerOrders]);
  const [chatConversations,setChatConversations]=useState<ChatConv[]>([]);
  // Con quién se puede abrir un hilo privado en el canal del equipo.
  const [miembrosEquipo,setMiembrosEquipo]=useState<BackendMiembroEquipo[]>([]);
  // Conversación abierta en pantalla: es la única que necesita canal en vivo.
  const [activeChatId,setActiveChatId]=useState<string|null>(null);
  const { config: platformConfig, isLoading: platformConfigLoading, recargar: recargarPlatformConfig } = usePlatformConfig();
  // Se fija al pintar (no en un efecto) para que los sellos de esta misma pasada ya lo vean.
  fijarSellosTierVisibles(platformConfig.sellos_tier);
  // Lo leen los botones de «Crear cuenta» de toda la app (ver app/registro.ts).
  fijarRegistro(platformConfig.registro_abierto, platformConfig.correo_contacto);
  const moduloEducativoHabilitado = platformConfig.modulo_educativo_habilitado;
  const [chatMessagesByConversation,setChatMessagesByConversation]=useState<Record<string, ChatMsg[]>>({});
  const [chatAttachmentsByConversation,setChatAttachmentsByConversation]=useState<Record<string, BackendChatAttachmentItem[]>>({});
  const [documentExplorer,setDocumentExplorer]=useState<BackendExplorerResponse>({ carpetas: [], archivos: [] });
  const [protectedRootFolders,setProtectedRootFolders]=useState<Array<{id:string;nombre:string}>>([]);
  const [documentCurrentFolderId,setDocumentCurrentFolderId]=useState<string|null>(null);
  const [isDocumentExplorerLoading,setIsDocumentExplorerLoading]=useState(false);
  const documentCurrentFolderRef = useRef<string|null>(null);
  const [prevScreen,setPrevScreen]=useState<Screen>(() =>
    window.location.pathname === RESET_PASSWORD_PATH ? "login" : "dashboard",
  );

  // ---- Dirección del navegador ------------------------------------------------------------------------------------------------
  // Identificador que la pantalla actual pone en su URL. Solo las de detalle
  // tienen uno; el resto se dirigen con la ruta a secas.
  const idEnLaRuta = screen === "quote-detail" || screen === "create-response"
    ? selectedQuoteId
    : screen === "response-detail"
    ? selectedResponseId
    : screen === "order-detail"
    ? selectedOrderId
    : screen === "importer-profile"
    ? selectedImporterId
    : screen === "tendencia-detalle"
    ? selectedTendenciaId
    : esPantallaDeModulo(screen)
    ? idModulo
    : screen === "chats"
    ? activeChatId || initialChatConvId || ""
    : "";

  const rutaActual = rutaDe(screen, idEnLaRuta || undefined);
  useEffect(() => {
    const canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (canonical) canonical.href = `https://zarpi.co${rutaActual}`;
  }, [rutaActual]);

  // Pantalla con la que se escribió la última vez, para decidir entre apilar una
  // entrada nueva o reemplazarla.
  const ultimaPantallaEscritaRef = useRef<Screen|null>(null);

  useEffect(() => {
    const actual = window.location.pathname.replace(/\/+$/, "") || "/";
    const destino = rutaActual.replace(/\/+$/, "") || "/";
    if (actual === destino) {
      ultimaPantallaEscritaRef.current = screen;
      return;
    }

    // El token de restablecimiento y el código de referido viajan en la query;
    // se conservan mientras se esté en las pantallas que los usan.
    const deEntrada = PANTALLAS_ENTRADA.includes(screen);
    const entrada = new URLSearchParams(window.location.search);
    if (screen !== "reset-password") entrada.delete("token");
    if (volver && screen !== "landing") entrada.set("volver", volver); else entrada.delete("volver");
    const query =
      screen === "planes-inscripcion"
        ? planElegido
          ? `?plan=${encodeURIComponent(planElegido)}`
          : ""
        : deEntrada && entrada.size > 0
        ? `?${entrada}`
        : "";
    const url = `${rutaActual}${query}`;

    // Moverse dentro de la misma pantalla (abrir otra conversación del chat) no
    // merece una entrada de historial propia: se reemplaza.
    // La primera escritura corrige la dirección con la que se llegó (/login → /entrar).
    if (ultimaPantallaEscritaRef.current === screen || (ultimaPantallaEscritaRef.current === null && deEntrada)) {
      window.history.replaceState({}, "", url);
    } else {
      window.history.pushState({}, "", url);
    }
    ultimaPantallaEscritaRef.current = screen;
  }, [rutaActual, screen]); // eslint-disable-line react-hooks/exhaustive-deps

  function abrirDestino(destino: DestinoRuta) {
    setScreen(destino.screen);
    const id = destino.id ?? "";
    if (destino.param === "quote") setSelectedQuoteId(id);
    if (destino.param === "response") setSelectedResponseId(id);
    if (destino.param === "order") { setSelectedOrderDetail(null); setSelectedOrderId(id); }
    if (destino.param === "importer") setSelectedImporterId(id);
    if (destino.param === "tendencia") setSelectedTendenciaId(id);
    if (destino.param === "conversation") setInitialChatConvId(id || undefined);
    if (esPantallaDeModulo(destino.screen)) setIdModulo(id);
  }

  useEffect(() => {
    function alNavegarAtrasOAdelante() {
      const destino = destinoDe(window.location.pathname);
      if (!destino) {
        return;
      }
      // Se marca antes de tocar el estado para que el efecto de arriba no
      // vuelva a apilar la entrada que el navegador acaba de consumir.
      ultimaPantallaEscritaRef.current = destino.screen;
      abrirDestino(destino);
    }

    window.addEventListener("popstate", alNavegarAtrasOAdelante);
    return () => window.removeEventListener("popstate", alNavegarAtrasOAdelante);
  }, []);

  const reloadImporters = useCallback(async () => {
    const rows = await domainService.listImporters();
    setMarketplaceImporters(rows.map(mapBackendImporterToUi));
  }, []);

  const reloadRequesterQuotes = useCallback(async () => {
    const rows = await domainService.listQuotes();
    setRequesterQuotes(
      rows
        .map((row: BackendCotizacion) => mapBackendQuoteToUi(row, marketplaceImporters))
        .map((quote) => applyQuoteStatusOverride(quote, quoteStatusOverrides)),
    );
  }, [marketplaceImporters, quoteStatusOverrides]);

  const reloadImporterQuotes = useCallback(async () => {
    const rows = await domainService.listQuotes();
    setImporterQuotes(
      rows
        .map((row: BackendCotizacion) => mapBackendQuoteToUi(row, marketplaceImporters))
        .map((quote) => applyQuoteStatusOverride(quote, quoteStatusOverrides)),
    );

    // Propuestas de esta empresa, para saber cuáles esperan la confirmación de
    // la cuenta dueña (el cliente ya aceptó y falta cerrar la orden).
    const companyId = currentUserProfile?.importador_id;
    if (!companyId) {
      setCompanyProposalsByQuoteId({});
      return;
    }
    const proposalRows = await Promise.all(
      rows.map(async (row) => {
        try {
          return await domainService.listQuoteProposals(row.id);
        } catch {
          return [] as BackendPropuesta[];
        }
      }),
    );
    const byQuote: Record<string, BackendPropuesta> = {};
    proposalRows.flat().forEach((proposal) => {
      if (proposal.importador_id === companyId) {
        byQuote[proposal.cotizacion_id] = proposal;
      }
    });
    setCompanyProposalsByQuoteId(byQuote);
  }, [marketplaceImporters, quoteStatusOverrides, currentUserProfile?.importador_id]);

  const administraEmpresa = Boolean(currentUserProfile?.permisos?.includes("empresa"));
  const reloadCompanyAdvisors = useCallback(async () => {
    // `/importadores/asesores` es solo para administradores de la empresa.
    if (!administraEmpresa) {
      setCompanyAdvisors([]);
      return;
    }
    const rows = await domainService.listCompanyAdvisors();
    setCompanyAdvisors(rows.map(mapBackendAdvisorToUi));
  }, [administraEmpresa]);

  const reloadCurrentUserProfile = useCallback(async () => {
    const profile = await domainService.getMyUserProfile();
    setCurrentUserProfile(profile);
    if (profile.importador_id) {
      const importer = await domainService.getImporterById(profile.importador_id);
      setCompanyProfile(importer);
    } else {
      setCompanyProfile(null);
    }
  }, []);

  const reloadRequesterResponses = useCallback(async () => {
    const quotes = await domainService.listQuotes();
    const proposalsByQuote = await Promise.all(
      quotes.map(async (quote) => {
        try {
          return await domainService.listQuoteProposals(quote.id);
        } catch {
          return [] as BackendPropuesta[];
        }
      }),
    );
    const all = proposalsByQuote.flat().map(mapBackendProposalToUiResponse);
    setRequesterResponses(all);
  }, []);

  const reloadRequesterOrders = useCallback(async () => {
    const [orders, quotes] = await Promise.all([
      domainService.listOrders(),
      domainService.listQuotes(),
    ]);
    const quoteMap = new Map(quotes.map((q) => [q.id, mapBackendQuoteToUi(q, marketplaceImporters)]));
    setRequesterOrders(orders.map((order) => mapBackendOrderToUiOrder(order, quoteMap.get(order.cotizacion_id))));
  }, [marketplaceImporters]);

  const reloadImporterOrders = useCallback(async () => {
    const [orders, quotes] = await Promise.all([
      domainService.listOrders(),
      domainService.listQuotes(),
    ]);
    const quoteMap = new Map(quotes.map((q) => [q.id, mapBackendQuoteToUi(q, marketplaceImporters)]));
    setImporterOrders(orders.map((order) => mapBackendOrderToUiOrder(order, quoteMap.get(order.cotizacion_id))));
  }, [marketplaceImporters]);

  // Las empresas se leen de una ref: si `loadOrderDetail` dependiera de la
  // lista, cada auto-refresco (que la vuelve a pedir, p. ej. al cerrar el
  // selector de archivos y recuperar el foco) recreaba la función y el efecto
  // de abajo recargaba el detalle con la pantalla de carga.
  const marketplaceImportersRef=useRef(marketplaceImporters);
  marketplaceImportersRef.current=marketplaceImporters;

  const loadOrderDetail = useCallback(async (orderId: string) => {
    if (!orderId) {
      setSelectedOrderDetail(null);
      return;
    }

    const silencioso = orderDetailIdRef.current === orderId;
    if (!silencioso) setIsOrderDetailLoading(true);
    try {
      const [orderRow, quotes] = await Promise.all([
        domainService.getOrderById(orderId),
        domainService.listQuotes().catch(() => [] as BackendCotizacion[]),
      ]);
      const quoteMap = new Map(quotes.map((quote) => [quote.id, mapBackendQuoteToUi(quote, marketplaceImportersRef.current)]));
      setSelectedOrderDetail(mapBackendOrderToUiOrder(orderRow, quoteMap.get(orderRow.cotizacion_id)));
    } finally {
      if (!silencioso) setIsOrderDetailLoading(false);
    }
  }, []);

  const reloadChatData = useCallback(async () => {
    const [rows, quotes] = await Promise.all([
      domainService.listChatConversations(),
      domainService.listQuotes().catch(() => [] as BackendCotizacion[]),
    ]);
    const importerByQuoteId = new Map(quotes.map((quote) => [quote.id, quote.importador_id]));
    const cotizanteTierByQuoteId = new Map(quotes.map((quote) => [quote.id, quote.solicitante_tier || "Bronze"]));
    const importerById = new Map(marketplaceImporters.map((importer) => [importer.id, importer]));
    const mappedConversations: ChatConv[] = rows.map((row) => {
      // Ni el hilo interno, ni el ticket de soporte, ni el canal del equipo de
      // la plataforma cuelgan de una cotización.
      const esInterno = row.tipo === "interna";
      const esSoporte = row.tipo === "soporte";
      const esEquipo = row.tipo === "equipo";
      const esReserva = row.tipo === "reserva";
      const importerId = esInterno || esReserva
        ? (row.importador_id || "")
        : esSoporte || esEquipo
          ? ""
          : (importerByQuoteId.get(row.cotizacion_id || "") || row.importador_usuario_id || "");
      const importer = importerById.get(importerId);
      return {
        id: row.id,
        type: esReserva
          ? "reserva"
          : esEquipo
          ? "equipo"
          : esSoporte
          ? "soporte"
          : esInterno
          ? "interno"
          : row.orden_id
          ? "orden"
          : "cotizacion",
        refCode: esReserva
          ? `RES-${row.id.slice(0, 8).toUpperCase()}`
          : esEquipo
          ? "Plataforma"
          : esSoporte
          ? "Soporte"
          : esInterno
          ? "Equipo"
          : row.orden_id
          ? row.orden_codigo || `ORD-${row.orden_id.slice(0, 8).toUpperCase()}`
          : `COT-${(row.cotizacion_id || "").slice(0, 8).toUpperCase()}`,
        refId: esReserva ? row.id : row.orden_id ?? row.cotizacion_id ?? "",
        quoteId: row.cotizacion_id ?? "",
        cotizanteTier: row.cotizacion_id ? cotizanteTierByQuoteId.get(row.cotizacion_id) : undefined,
        counterpartName: row.contraparte_nombre ?? undefined,
        counterpartId: row.contraparte_id ?? undefined,
        counterpartRole: row.contraparte_rol ?? undefined,
        counterpartCompany: row.contraparte_empresa ?? undefined,
        counterpartPhotoUrl: row.contraparte_foto_url ?? undefined,
        subject: row.asunto ?? undefined,
        urgency: row.urgencia ?? undefined,
        modulo: row.modulo ?? undefined,
        referencia: row.referencia ?? undefined,
        ladoReserva: row.lado_reserva ?? undefined,
        requesterRole: row.solicitante_rol ?? undefined,
        closed: row.cerrada ?? false,
        resolution: row.resolucion ?? undefined,
        closedBy: row.cerrada_por_nombre ?? undefined,
        level: row.nivel ?? undefined,
        agentId: row.agente_asignado_id ?? undefined,
        agentName: row.agente_nombre ?? undefined,
        agentLevel: row.agente_nivel ?? undefined,
        rating: row.calificacion ?? undefined,
        ratingComment: row.comentario_calificacion ?? undefined,
        importerId,
        importerName: importer?.name,
        advisorName: importer?.advisor.name,
        advisorRole: importer?.advisor.role,
        advisorEmail: importer?.advisor.email,
        advisorPhone: importer?.advisor.phone,
        advisorInitials: importer?.advisor.initials,
        advisorColor: importer?.advisor.color,
        atiendeNombre: row.asesor_nombre ?? undefined,
        status: row.archivada ? "archivada" : "activa",
        // Lo calcula el backend contra la marca de lectura del usuario; antes
        // estaba escrito a cero y el filtro de no leídas no filtraba nada.
        unread: row.no_leidos ?? 0,
        lastMsg: row.ultimo_mensaje?.contenido || "Sin mensajes",
        lastDate: row.ultimo_mensaje?.fecha_envio
          ? formatShortDate(row.ultimo_mensaje.fecha_envio)
          : formatShortDate(row.fecha_creacion),
      };
    });
    setChatConversations(mappedConversations);

    const messagePairs = await Promise.all(
      mappedConversations.map(async (conversation) => {
        const messages = await domainService.listChatMessages(conversation.id);
        const mappedMessages: ChatMsg[] = messages.map((message) => mapBackendChatMessage(message, currentUserProfile?.id));
        return [conversation.id, mappedMessages] as const;
      }),
    );
    setChatMessagesByConversation(Object.fromEntries(messagePairs));

    const attachmentPairs = await Promise.all(
      mappedConversations.map(async (conversation) => {
        try {
          const attachments = await domainService.listChatAttachments(conversation.id);
          return [conversation.id, attachments] as const;
        } catch {
          return [conversation.id, [] as BackendChatAttachmentItem[]] as const;
        }
      }),
    );
    setChatAttachmentsByConversation(Object.fromEntries(attachmentPairs));
  }, [currentUserProfile?.id, marketplaceImporters]);

  const ensureSystemRootFolders = useCallback(async () => {
    let rootExplorer = await domainService.listDocumentExplorer(null);
    const backendProtectedRoots = rootExplorer.carpetas.filter((folder) => folder.is_protected || folder.is_system);
    const existingRootNames = new Set(rootExplorer.carpetas.map((folder) => normalizeFolderName(folder.nombre)));
    const missingRootNames = backendProtectedRoots.length > 0
      ? []
      : SYSTEM_ROOT_FOLDER_NAMES.filter((name) => !existingRootNames.has(normalizeFolderName(name)));

    if (missingRootNames.length > 0) {
      await Promise.all(
        missingRootNames.map(async (name) => {
          try {
            await domainService.createDocumentFolder({ nombre: name, parent_id: null });
          } catch {
            // Folder may be created concurrently by another session.
          }
        }),
      );
      rootExplorer = await domainService.listDocumentExplorer(null);
    }

    const protectedSet = backendProtectedRoots.length > 0
      ? new Set(backendProtectedRoots.map((folder) => normalizeFolderName(folder.nombre)))
      : new Set(SYSTEM_ROOT_FOLDER_NAMES.map((name) => normalizeFolderName(name)));
    const bySystemFolderName = new Map<string, { id: string; nombre: string }>();
    rootExplorer.carpetas.forEach((folder) => {
      const normalized = normalizeFolderName(folder.nombre);
      if (!protectedSet.has(normalized)) {
        return;
      }
      if (!bySystemFolderName.has(normalized)) {
        bySystemFolderName.set(normalized, { id: folder.id, nombre: folder.nombre });
      }
    });

    setProtectedRootFolders(Array.from(bySystemFolderName.values()));

    rootExplorer = {
      ...rootExplorer,
      carpetas: rootExplorer.carpetas.filter((folder) => {
        const normalized = normalizeFolderName(folder.nombre);
        if (!protectedSet.has(normalized)) {
          return true;
        }
        return bySystemFolderName.get(normalized)?.id === folder.id;
      }),
    };

    return rootExplorer;
  }, []);

  const reloadDocumentExplorer = useCallback(async (parentId?: string | null) => {
    const resolvedParent = typeof parentId === "undefined" ? documentCurrentFolderRef.current : parentId;
    setIsDocumentExplorerLoading(true);
    try {
      const explorer = resolvedParent === null
        ? await ensureSystemRootFolders()
        : await domainService.listDocumentExplorer(resolvedParent);
      documentCurrentFolderRef.current = resolvedParent ?? null;
      setDocumentCurrentFolderId(resolvedParent ?? null);
      setDocumentExplorer(explorer);
      return explorer;
    } finally {
      setIsDocumentExplorerLoading(false);
    }
  }, [ensureSystemRootFolders]);

  // Al cerrar sesión (o al vencer) se vacían los avisos de la cuenta que salió.
  useEffect(() => {
    if (!isAuthenticated) setNotifications(INIT_NOTIFICATIONS);
  }, [isAuthenticated]);

  const reloadNotifications = useCallback(async () => {
    try {
      const pageSize = 200;
      const firstPage = await domainService.listNotifications(false, pageSize, 0);
      const items = [...firstPage.items];
      for (let offset = pageSize; offset < firstPage.total; offset += pageSize) {
        if (offset > 10000) throw new Error("El historial supera el límite de paginación de notificaciones.");
        const page = await domainService.listNotifications(false, pageSize, offset);
        items.push(...page.items);
      }
      const companies = new Map(marketplaceImporters.map((company) => [company.id, company.name]));
      setNotifications(items.map((notification) => {
        const importadorId = typeof notification.data?.importador_id === "string" ? notification.data.importador_id : "";
        return mapBackendNotificationToUi(notification, companies.get(importadorId));
      }));
    } catch (error) {
      console.error("No se pudieron cargar las notificaciones:", error);
    }
  }, [marketplaceImporters]);

  useEffect(() => {
    if (window.location.pathname !== RESET_PASSWORD_PATH) {
      return;
    }

    setScreen("reset-password");
    setResetToken(new URLSearchParams(window.location.search).get("token") ?? "");
  }, []);

  useEffect(() => {
    if (!appRole) {
      return;
    }
    setUserRole(appRole);
  }, [appRole]);

  useEffect(() => {
    if (isInitializing || isAuthenticated) {
      return;
    }
    if (!PANTALLAS_PUBLICAS.includes(screen)) {
      // El enlace a algo concreto (una operación, un lote) o la sesión recién vencida
      // pasan por la entrada y vuelven ahí. Un enlace general de un módulo, a su landing.
      const sesionVencida = Boolean(sessionStorage.getItem(AVISO_SESION_KEY));
      if (sesionVencida || idEnLaRuta) {
        setVolver(rutaActual);
        setScreen("login");
        return;
      }
      setScreen(screen.startsWith("liq-") ? "liq-landing" : screen.startsWith("maq-") ? "maq-landing" : "landing");
    }
  }, [isAuthenticated, isInitializing, screen]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (isInitializing || !isAuthenticated || !appRole) {
      return;
    }

    if (PANTALLAS_ENTRADA.includes(screen) || (screen === "elegir-perfil" && !dosPerfiles)) {
      irTrasEntrar(appRole, authUser?.vende_lotes);
    }
  }, [isInitializing, isAuthenticated, appRole, screen]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!isAuthenticated || !token || isInitializing) {
      return;
    }
    void reloadImporters();
  }, [isAuthenticated, token, isInitializing, reloadImporters]);

  useEffect(() => {
    if (isInitializing || isAuthenticated || marketplaceImporters.length > 0) {
      return;
    }

    const publicScreens: Screen[] = ["landing", "login", "register"];
    if (!publicScreens.includes(screen)) {
      return;
    }

    void reloadImporters().catch(() => {
      setMarketplaceImporters([]);
    });
  }, [isInitializing, isAuthenticated, marketplaceImporters.length, screen, reloadImporters]);

  useEffect(() => {
    if (!isAuthenticated || !token || isInitializing) {
      return;
    }
    void reloadCurrentUserProfile();
    void reloadChatData();
    void reloadDocumentExplorer();
  }, [isAuthenticated, token, isInitializing, reloadCurrentUserProfile, reloadChatData, reloadDocumentExplorer]);

  useEffect(() => {
    if (!isAuthenticated || !token || isInitializing || screen !== "chats") {
      return;
    }
    void reloadChatData();
  }, [isAuthenticated, token, isInitializing, screen, reloadChatData]);

  // El plan o el saldo pueden cambiar sin que el comprador haga nada (el admin le
  // da un plan, aprueba un comprobante): se releen al abrir una solicitud nueva o Pagos.
  useEffect(() => {
    if (!isAuthenticated || isInitializing || (screen !== "new-quote" && screen !== "pagos")) return;
    void reloadCurrentUserProfile().catch(() => undefined);
  }, [screen, isAuthenticated, isInitializing, reloadCurrentUserProfile]);

  useEffect(() => {
    if (!isAuthenticated || !token || isInitializing) {
      return;
    }

    if (userRole === "solicitante") {
      void reloadRequesterQuotes();
      void reloadRequesterResponses();
      void reloadRequesterOrders();
      return;
    }

    if (userRole === "importadora") {
      void reloadImporterQuotes();
      void reloadCompanyAdvisors();
      void reloadImporterOrders();
      return;
    }
  }, [
    isAuthenticated,
    token,
    isInitializing,
    userRole,
    reloadRequesterQuotes,
    reloadRequesterResponses,
    reloadRequesterOrders,
    reloadImporterQuotes,
    reloadCompanyAdvisors,
    reloadImporterOrders,
  ]);

  useEffect(() => {
    if (!isAuthenticated || !token || isInitializing || screen !== "order-detail" || !selectedOrderId) {
      return;
    }
    void loadOrderDetail(selectedOrderId);
  }, [isAuthenticated, token, isInitializing, screen, selectedOrderId, loadOrderDetail]);

  useEffect(() => {
    if (!isAuthenticated || !token || isInitializing) {
      return;
    }
    void reloadNotifications();
  }, [
    isAuthenticated,
    token,
    isInitializing,
    userRole,
    importerQuotes,
    requesterQuotes,
    requesterOrders,
    reloadNotifications,
  ]);

  /**
   * Recarga todo lo que le corresponde ver al rol actual. Es lo que dispara
   * `useAutoRefresh` al volver a la pestaña y cada pocos segundos, para que la
   * pantalla deje de depender de un F5 manual.
   */
  const refreshAllData = useCallback(async (reason: AutoRefreshReason = "focus") => {
    const tareas: Array<Promise<unknown>> = [
      reloadImporters(),
      reloadCurrentUserProfile(),
      reloadNotifications(),
    ];

    // El chat cuesta 2 peticiones por conversación, así­ que en el tick periódico
    // se omite: la conversación abierta ya llega en vivo por WebSocket y el
    // resto se refresca al volver a la pestaña.
    if (reason === "focus") {
      tareas.push(reloadChatData());
    } else {
      tareas.push(domainService.listChatConversations().then(rows => {
        const estados = new Map(rows.map(row => [row.id, row]));
        setChatConversations(previous => previous.map(conversation => {
          const row = estados.get(conversation.id);
          return row ? { ...conversation, status: row.archivada ? "archivada" : "activa", unread: row.no_leidos } : conversation;
        }));
      }));
    }

    // El detalle abierto se refresca en silencio (sin desmontar la pantalla).
    if (screen === "order-detail" && selectedOrderId) {
      tareas.push(loadOrderDetail(selectedOrderId));
    }

    if (userRole === "solicitante") {
      tareas.push(reloadRequesterQuotes(), reloadRequesterResponses(), reloadRequesterOrders());
    } else if (userRole === "importadora") {
      tareas.push(reloadImporterQuotes(), reloadCompanyAdvisors(), reloadImporterOrders());
    }

    // `allSettled`: que falle una lista no debe impedir refrescar las demás.
    await Promise.allSettled(tareas);
  }, [
    userRole,
    screen,
    selectedOrderId,
    loadOrderDetail,
    reloadImporters,
    reloadCurrentUserProfile,
    reloadChatData,
    reloadNotifications,
    reloadRequesterQuotes,
    reloadRequesterResponses,
    reloadRequesterOrders,
    reloadImporterQuotes,
    reloadCompanyAdvisors,
    reloadImporterOrders,
  ]);

  useAutoRefresh(refreshAllData, {
    enabled: Boolean(isAuthenticated && token && !isInitializing),
  });

  // Mensajes en vivo de la conversación abierta: el backend ya publicaba en
  // `/ws/chat/{id}`, pero nadie estaba escuchando.
  const handleIncomingChatMessage = useCallback(() => {
    void reloadChatData();
  }, [reloadChatData]);

  useChatSocket(
    activeChatId,
    handleIncomingChatMessage,
    Boolean(isAuthenticated && token && !isInitializing),
  );

  const importerHeaderUser = {
    name: currentUserProfile?.nombre?.trim() || currentUserProfile?.email || USER_IMPORTADORA.name,
    company: companyProfile?.nombre_empresa || USER_IMPORTADORA.company,
    initials: initialsFromName(currentUserProfile?.nombre?.trim() || currentUserProfile?.email || USER_IMPORTADORA.name),
    photoUrl: currentUserProfile?.foto_url || undefined,
  };

  // Sin sesión la rueda no muestra avisos: los de la cuenta anterior pueden seguir en memoria.
  const suiteNotificationCounts=notifications.reduce<Record<string,number>>((counts,notification)=>{
    if(isAuthenticated&&!notification.read){
      const producto=productoDeNotificacion(notification);
      counts[producto]=(counts[producto]??0)+1;
    }
    return counts;
  },{importaciones:0,liquidaciones:0,maquilas:0,marketplace:0});
  const chatUnreadCount=chatConversations
    .filter((conversation)=>conversation.type!=="equipo"&&!conversation.closed)
    .reduce((acc,conversation)=>acc+(conversation.unread||0),0);
  // Lo que puede hacer esta persona en su importadora; null si la cuenta no es de una.
  // Mientras carga el perfil, el administrador ya tiene su menú completo.
  const permisosEmpresa = useMemo<readonly string[] | null>(() => {
    if (userRole !== "importadora") return null;
    return currentUserProfile?.permisos ?? (String(authUser?.rol ?? getStoredRole()) === "asesor" ? [] : ACCIONES_EMPRESA);
  }, [userRole, currentUserProfile?.permisos, authUser?.rol]);
  const headerSubtitle = resolveHeaderSubtitle({
    role: userRole,
    importerCompanyName: companyProfile?.nombre_empresa,
    rolesEquipo: currentUserProfile?.roles_equipo?.map(nombreRol).join(", "),
  });

  const dosPerfiles=(authUser?.perfiles?.length??0)>1;
  /** Abre la puerta de entrada; al terminar se vuelve a `ruta`. */
  function entrarPara(ruta:string){setVolver(ruta);goTo("login");}
  function irTrasEntrar(rol:UserRole|"admin",vendeLotes?:boolean){
    // Sin pasar por `popstate`: React lo pintaría antes de enterarse de que ya hay sesión.
    const destino=volver?destinoDe(volver):null;
    if(destino){
      setVolver("");
      if(destino.screen==="maq-landing"&&(rol==="solicitante"||rol==="importadora"||rol==="maquiladora"))goTo(MAQUILAS.inicio(rol));else abrirDestino(destino);
      return;
    }
    goTo(rol==="importadora"&&vendeLotes&&platformConfig.modulo_liquidaciones_habilitado?"liq-mis-lotes":getHomeScreenForRole(rol));
  }
  function goTo(s:Screen){setPrevScreen(screen);setScreen(s);setRutaDesconocida(false);if(s!=="lista-espera")setProductoListaEspera(undefined);}
  /** Admin › Módulos › «Maquilas visible al público» apagado: en gris para el público; las maquiladoras y el equipo siguen entrando. */
  function moduloSinVistaPublica(clave:string):boolean{
    if(clave!=="maquilas")return false;
    if(userRole==="maquiladora"||userRole==="admin"||userRole==="soporte")return false;
    return !platformConfig.vista_maquilas;
  }
  function abrirDetalleDeChat(destino: Screen, abrir: () => void) {
    const producto = productoDe(destino);
    if (producto === productoActivo) {
      abrir();
      return;
    }
    const app = APPS_SUITE.find((item) => item.producto === producto);
    if (!app) {
      abrir();
      return;
    }
    reproducirOndaSuite({ x: window.innerWidth / 2, y: window.innerHeight / 2, color: app.accentColor, alCubrir: abrir });
  }
  function verCotizacionDeChat(id: string) {
    abrirDetalleDeChat("quote-detail", () => { setSelectedQuoteId(id); goTo("quote-detail"); });
  }
  function verOrdenDeChat(id: string) {
    abrirDetalleDeChat("order-detail", () => { setSelectedOrderDetail(null); setSelectedOrderId(id); goTo("order-detail"); });
  }
  /** Navegación de los módulos de la suite: pantalla más el identificador de su URL. */
  function navegarModulo(s:Screen,id?:string){setIdModulo(id??"");goTo(s);}
  /** Inicio de Liquidaciones según quién entra: el equipo va a su panel. */
  function inicioLiquidaciones(rol:UserRole|"admin"):Screen{
    return rol==="admin"?"liq-admin-resumen":rol==="soporte"?"liq-revision":LIQUIDACIONES.inicio(rol as UserRole);
  }
  function abrirSoporte(referencia?:string,modulo:string=productoActivo){
    setSoporteContexto({modulo,referencia});
    setSoporteAbierto(true);
  }
  /** «Solicitar acceso» fuera de la landing: lleva a la sección Planes del inicio (/#planes). */
  function irAPlanesDelInicio(){goTo("landing");window.setTimeout(()=>{window.location.hash="planes";},0);}

  /** «Nueva propuesta» desde el chat: abre el formulario de esa cotización. */
  function openProposalForm(quoteId:string){
    setSelectedQuoteId(quoteId);
    goTo("create-response");
  }

  function handleNav(key:string){
    // La clave de cada entrada del menú ES el nombre de la pantalla, así­ que se
    // valida contra la tabla de rutas. Antes había aquí una segunda lista
    // escrita a mano y cualquier entrada nueva del sidebar nacía muerta: el
    // botón existía pero no navegaba a ninguna parte.
    if(key==="courses"&&!moduloEducativoHabilitado)return;
    if(esPantalla(key))navegarModulo(key);
  }

  function getNavItems():NavItem[]{
    // Los módulos de la suite aportan su grupo al panel admin y sus entradas a la
    // bandeja de soporte; para los clientes, el menú es el del producto en uso.
    const productoUsado = modulosActivos(platformConfig).some(m=>m.clave===productoActivo) ? productoActivo : "importaciones";
    const menuProducto = productoUsado!=="importaciones" ? moduloDe(productoUsado).nav[userRole as UserRole] : undefined;
    const base = userRole==="admin" ? [...NAV_ADMIN, ...navAdminDeModulos(platformConfig,"admin")]
      : userRole==="soporte" ? [...NAV_SOPORTE, ...navAdminDeModulos(platformConfig,"soporte")]
      : userRole==="designer" ? NAV_DISENO
      // La maquiladora solo usa Maquilas: su menú no depende del producto en uso.
      : userRole==="maquiladora" ? (moduloDe("maquilas").nav.maquiladora ?? [])
      : menuProducto ? menuProducto
      : userRole==="importadora" ? NAV_IMPORTADORA
      : NAV_ITEMS;
    // Con el módulo educativo apagado en el backend, "Cursos" desaparece del
    // menú: dejarlo visible llevaría a una pantalla cuya API responde 404.
    let items = moduloEducativoHabilitado ? base : base.filter(item=>item.key!=="courses"&&item.key!=="admin-cursos"&&item.key!=="admin-cursos-accesos");
    // Los chats de Importaciones no sustituyen las conversaciones internas de otros módulos.
    if(productoUsado!=="importaciones")items=items.filter(item=>item.key!=="chats");
    // El curador de Tendencias es una capacidad, no un rol: se le suma la
    // entrada del panel a su menú, sea soporte, asesor o cualquier otro.
    if(currentUserProfile?.es_curador&&!items.some(item=>item.key==="tendencias-aprobacion")){
      items=[...items,{icon:Sparkles,label:"Aprobación",key:"tendencias-aprobacion"}];
    }
    if(permisosEmpresa)items=items.filter(item=>!esPantalla(item.key)||pantallaPermitida(item.key,permisosEmpresa));
    return items as NavItem[];
  }

  function handleProfileClick(){
    // El perfil personal es para todos; la empresa importadora llega desde ahí
    // (o desde «Mi empresa» en el menú) a los datos de su empresa.
    goTo("user-profile");
  }

  function handleHelpClick(){
    if(userRole==="admin"){
      return;
    }
    goTo("help-support");
  }

  /**
   * Abre (o reutiliza) la sala común del equipo y lleva a SU pantalla.
   *
   * Es la vía que sustituye al ticket para administración y soporte: el ticket
   * es el canal de los usuarios CON la plataforma, y un agente atendiéndose a
   * sí mismo no significa nada.
   *
   * Tiene pantalla propia (`/equipo`) y no la bandeja de `/chats`: ahí están
   * los tickets de clientes y empresas, y mezclar las dos cosas es justo lo que
   * no debe pasar en un canal interno.
   */
  const markConversationRead = useCallback((conversationId: string) => {
    setChatConversations((previous) => previous.some((conversation) => conversation.id === conversationId && conversation.unread > 0)
      ? previous.map((conversation) => conversation.id === conversationId ? { ...conversation, unread: 0 } : conversation) : previous);
  }, []);
  const actionOptions = {
    userRole, currentUserProfile, chatConversations, companyAdvisors, selectedOrderId,
    setInitialChatConvId, setSoporteAbierto, openChat, goTo, setChatMessagesByConversation,
    setActiveChatId, markConversationRead,
    setMiembrosEquipo, reloadChatData,
    reloadRequesterQuotes, reloadRequesterResponses, reloadRequesterOrders, reloadImporterQuotes,
    reloadImporterOrders, reloadCompanyAdvisors, reloadCurrentUserProfile, reloadImporters,
    loadOrderDetail, reloadDocumentExplorer, documentCurrentFolderRef, refreshUser,
  };
  const supportActions = useSupportActions(actionOptions);
  const chatActions = useChatActions(actionOptions);
  const quoteActions = useQuoteActions(actionOptions);
  const advisorActions = useAdvisorActions(actionOptions);
  const orderActions = useOrderActions(actionOptions);
  const documentActions = useDocumentActions(actionOptions);
  const {
    abrirCanalEquipo, abrirHiloEquipo, handleCloseTicket, handleReopenTicket, handleEscalateTicket,
    handleRateTicket, handleOpenSupportTicket,
  } = supportActions;
  const {
    handleActiveConversationChange, openInternalChat, handleSendChatMessage,
    handleShareLocalAttachment, handleShareExistingResource,
  } = chatActions;
  const { handleCreateQuote } = quoteActions;
  const {
    handleSaveCompanyProfile,
    handleTransferConversation, handleAssignAdvisorToQuote, handleConfirmProposalAsCompany,
  } = advisorActions;
  const { handleUpdateOrderStatus, handleAttachOrderDocument } = orderActions;
  const {
    handleCreateDocumentFolder, handleRegisterLocalDocument, handleMoveDocumentFile,
    handleMoveDocumentFolder, handleRenameDocumentFile, handleRenameDocumentFolder,
    handleDeleteDocumentFile, handleDeleteDocumentFolder, handleSearchDocuments,
  } = documentActions;

  const sb:SidebarCtrl={
    active:screen,
    onNav:handleNav,
    pinned:sidebarPinned,
    onToggle:()=>setSidebarPinned(p=>!p),
    navItems:getNavItems(),
    cotizacionesGratisLanzamiento:platformConfig.cotizaciones_gratis_lanzamiento,
    onNotif:()=>goTo("notifications"),
    notifCount:suiteNotificationCounts[productoActivo]??0,
    suiteNotificationCounts,
    onChat:productoActivo === "importaciones" && (!permisosEmpresa || pantallaPermitida("chats", permisosEmpresa)) ? ()=>goTo("chats") : undefined,
    chatCount:chatUnreadCount,
    onHelp:handleHelpClick,
    showHelp:userRole!=="admin",
    // El equipo de la plataforma no se pide soporte a sí mismo: el ticket es el
    // canal de los usuarios con la plataforma. Antes el botón seguía saliendo
    // para soporte, y al pulsarlo el backend respondía 403.
    onSoporte:()=>abrirSoporte(),
    showSoporte:userRole!=="admin"&&userRole!=="soporte"&&userRole!=="designer",
    onCanalEquipo:()=>{void abrirCanalEquipo();},
    showCanalEquipo:userRole==="admin"||userRole==="soporte"||userRole==="designer",
    profileSubtitle:headerSubtitle,
    profilePhotoUrl:currentUserProfile?.foto_url || null,
    onLogout:()=>{void handleLogout();},
    onLogoutAll:()=>{void handleLogoutAll();},
    onProfile:handleProfileClick,
    // Selector de producto de la suite: una sola cuenta entra a todos.
    productos:modulosActivos(platformConfig).filter(m=>m.roles.includes(userRole as UserRole)).map(({clave,nombre,descripcion})=>({clave,nombre,descripcion,bloqueado:moduloSinVistaPublica(clave)})),
    producto:productoActivo,
    onProducto:(clave)=>navegarModulo(moduloDe(clave as Producto).inicio(userRole as UserRole)),
  };

  function openResponse(id:string,from:ResponseFrom,fromQuoteId?:string){
    setSelectedResponseId(id);setResponseFrom(from);setResponseFromQuoteId(fromQuoteId||"");goTo("response-detail");
  }
  const conversacionesDelEquipo = chatConversations.filter((c)=>c.type==="equipo");
  const conversacionesDeChats = chatConversations.filter((c)=>c.type!=="equipo");
  function actualizarArchivoChat(id:string,archivada:boolean) {
    setChatConversations(previous=>previous.map(c=>c.id===id?{...c,status:archivada?"archivada":"activa"}:c));
  }

  function openChat(convId:string){setInitialChatConvId(convId);goTo("chats");}

  /**
   * Conversación abierta en pantalla. Abrirla es leerla: se marca en el backend
   * y se pone el contador a cero aquí mismo para que el badge no siga en rojo
   * hasta la siguiente recarga.
   */
  /**
   * Abre el canal interno con un asesor y lleva al chat ya posicionado en él.
   * El backend reutiliza el hilo si ya existía, así­ que llamarlo varias veces
   * no crea conversaciones nuevas.
   */
  function openNewQuote(importerId?:string){setQuotePrefill(undefined);setOrigenSolicitud(null);setPreselectedImporterId(importerId);goTo("new-quote");}

  /**
   * «Pedir propuestas» desde Tendencias o desde el catálogo de una empresa:
   * abre el asistente de solicitud con el producto ya cargado. Desde un
   * catálogo la solicitud va dirigida a la empresa dueña.
   */
  function pedirPropuestasDesde(p:PrefillSolicitud){
    if(!isAuthenticated){
      // Se guarda el producto y se retoma al iniciar sesión (efecto de abajo).
      try { sessionStorage.setItem(CLAVE_PREFILL_PENDIENTE, JSON.stringify(p)); } catch { /* sin almacenamiento: se pide de nuevo */ }
      toast.info("Crea tu cuenta gratis para pedir propuestas. Al terminar seguimos con este producto.");
      goTo("login");
      return;
    }
    if(userRole!=="solicitante"){
      toast.info("Las propuestas las piden las cuentas de comprador.");
      return;
    }
    setQuotePrefill({
      productName:p.nombre,
      description:p.descripcion,
      productPhotoUrls:p.fotos.slice(0,MAX_FOTOS_PRODUCTO),
      country:p.pais||"",
      productLine:p.lineaProducto||"",
      ...(p.cantidadMinima?{minQuantity:String(p.cantidadMinima)}:{}),
      ...(p.unidad?{unit:p.unidad}:{}),
    });
    setOrigenSolicitud({
      origen:p.origen,
      nombre:p.nombre,
      revisarRequisitos:Boolean(p.revisarRequisitos),
      tendenciaItemId:p.tendenciaItemId,
      importadorId:p.importadorId,
      nombreEmpresa:p.importadorId?marketplaceImporters.find(i=>i.id===p.importadorId)?.name:undefined,
      catalogoProductoId:p.catalogoProductoId,
    });
    setPreselectedImporterId(p.importadorId);
    goTo("new-quote");
  }

  // Al iniciar sesión como comprador, retoma el «Pedir propuestas» que quedó
  // pendiente antes del registro.
  const prefillRetomado=useRef(0);
  useEffect(()=>{
    if(!isAuthenticated||isInitializing||userRole!=="solicitante")return;
    let pendiente:string|null=null;
    try { pendiente=sessionStorage.getItem(CLAVE_PREFILL_PENDIENTE); sessionStorage.removeItem(CLAVE_PREFILL_PENDIENTE); } catch { pendiente=null; }
    if(!pendiente)return;
    try { pedirPropuestasDesde(JSON.parse(pendiente) as PrefillSolicitud); prefillRetomado.current=Date.now(); } catch { /* dato corrupto: se ignora */ }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[isAuthenticated,isInitializing,userRole]);

  const rolPortal:UserRole|null=isAuthenticated?(userRole as UserRole):null;
  function abrirTendencia(id:string){setSelectedTendenciaId(id);goTo("tendencia-detalle");}

  /**
   * Duplicar una cotización: se abre el formulario con sus datos copiados.
   * No hay endpoint de duplicado en el backend ni hace falta ? lo que se
   * envía después es una cotización nueva y corriente.
   */
  function duplicateQuote(quote:Quote){
    setOrigenSolicitud(null);
    const extractedCurrency = parseTargetPriceCurrency(quote.targetPriceCurrency || "USD");
    setQuotePrefill({
      productName:quote.product||"",
      description:quote.description||"",
      referenceLink:quote.referenceLink||"",
      noPuedeCambiar:quote.noPuedeCambiar||"",
      productPhotoUrls:quote.productPhotoUrls??[],
      country:quote.country||"",
      productLine:quote.productLine||"",
      quality:quote.quality||"",
      customization:quote.personalizationLevel||"",
      minQuantity:quote.minQuantity||"",
      unit:quote.unit??"unidades",
      targetPrice:quote.targetPrice ? quote.targetPrice.replace(new RegExp(`\\s*${extractedCurrency}$`, "i"), "").trim() : "",
      targetPriceCurrency: extractedCurrency,
      incoterm:quote.incoterm||"DDP",
      notes:quote.notes||"",
      shippingMarkSufijo:quote.shippingMarkSufijo||"",
      deliveryCity:quote.deliveryCity||"",
      receivePlace:quote.receivePlace||"",
      dimensions:quote.dimensions||"",
      color:quote.color||"",
      // Una fecha ya pasada no se copia: el backend la rechazaría.
      neededBy:quote.neededBy && quote.neededBy>=new Date().toISOString().slice(0,10) ? quote.neededBy : "",
    });
    setPreselectedImporterId(quote.importadorId||undefined);
    goTo("new-quote");
  }
  function markNotif(id:string){
    setNotifications(prev=>prev.map(n=>n.id===id?{...n,read:true}:n));
    void domainService.markNotificationAsRead(id).catch(() => undefined);
  }
  async function openNotification(notification: AppNotification){
    if (notification.destino) {
      if (esPantallaDeModulo(notification.destino)) setIdModulo(notification.destinoId ?? "");
      goTo(notification.destino);
      return;
    }
    // Cada aviso abre lo que menciona: la operación, la solicitud o la pantalla
    // de su enlace; los de mensajes siguen abriendo el chat.
    if (notification.ordenId) {
      setSelectedOrderDetail(null);
      setSelectedOrderId(notification.ordenId);
      goTo("order-detail");
      return;
    }
    if (notification.type !== "message" && !notification.approval && notification.cotizacionId) {
      if (userRole === "importadora") { pedirAbrirSolicitud(notification.cotizacionId); goTo("imp-quotes"); return; }
      if (userRole === "solicitante") { setSelectedQuoteId(notification.cotizacionId); goTo("quote-detail"); return; }
    }
    if (!notification.conversationId && notification.enlace) {
      const destino = destinoDe(notification.enlace);
      if (destino) { abrirDestino(destino); return; }
    }
    if (!notification.cotizacionId && !notification.conversationId) return;
    const conversations = await domainService.listChatConversations().catch(() => []);
    const conversation = notification.conversationId
      ? conversations.find((item) => item.id === notification.conversationId)
      : conversations.find((item) => item.cotizacion_id === notification.cotizacionId);
    if (conversation) {
      openChat(conversation.id);
      return;
    }
    goTo("chats");
  }
  function handleLogin(role:UserRole|"admin",sesion:LoginResponse){
    setUserRole(role);
    if(sesion.elegir_perfil){goTo("elegir-perfil");return;}
    // Si hay un producto de Tendencias por retomar, el efecto de arriba lleva al
    // formulario: no se pisa esa navegación con la pantalla de inicio. Según el
    // orden de los renders, el efecto corre antes (marca prefillRetomado hace un
    // instante) o después (el producto sigue guardado).
    if(role==="solicitante"){
      let pendiente:string|null=null;
      try { pendiente=sessionStorage.getItem(CLAVE_PREFILL_PENDIENTE); } catch { pendiente=null; }
      if(pendiente||Date.now()-prefillRetomado.current<3000){ prefillRetomado.current=0; return; }
    }
    irTrasEntrar(role,sesion.vende_lotes);
  }

  async function handleLogout(){
    await signOut();
    setUserRole("solicitante");
    goTo("landing");
  }

  async function handleLogoutAll(){
    if (!window.confirm("¿Cerrar la sesión de Zarpi en todos tus dispositivos?")) return;
    try {
      await signOutEverywhere();
      toast.success("Cerramos todas tus sesiones.");
    } catch {
      await signOut();
      toast.error("Cerramos esta sesión, pero no se pudo confirmar el cierre en los demás dispositivos. Inicia sesión e inténtalo de nuevo.");
    }
    setUserRole("solicitante");
    goTo("landing");
  }

  async function refrescarSaldoYTier(){
    await Promise.allSettled([reloadCurrentUserProfile(), refreshUser()]);
  }

  async function refreshQuoteLists(){
    // `allSettled`: recargar listas que no corresponden al rol actual no puede
    // hacer fracasar la accion que pidio el refresco (enviar una propuesta,
    // aceptar, etc.).
    await Promise.allSettled([
      reloadRequesterQuotes(),
      reloadRequesterResponses(),
      reloadRequesterOrders(),
      reloadImporterQuotes(),
      reloadImporterOrders(),
      reloadChatData(),
    ]);
  }

  const publicScreens = PANTALLAS_PUBLICAS;
  const screenAllowedByRole: Partial<Record<Screen, UserRole[]>> = {
    "courses": ["solicitante", "importadora"],
    "imp-dashboard": ["importadora"],
    "imp-profile": ["importadora"],
    "imp-expediente": ["importadora"],
    "imp-cuentas": ["importadora"],
    "imp-cuenta-nueva": ["importadora"],
    "imp-advisors": ["importadora"],
    "imp-quotes": ["importadora"],
    "imp-zarpi-account": ["importadora"],
    "juntar-operaciones": ["importadora"],
    // Perfil personal: cualquier cuenta con sesión.
    "user-profile": ["solicitante", "importadora", "admin", "soporte", "designer", "maquiladora"],
    "help-support": ["solicitante", "importadora"],
    "notifications": ["solicitante", "importadora", "admin", "soporte", "designer", "maquiladora"],
    "admin-reto": ["admin"],
    "admin-tendencias": ["admin"],
    "admin-tendencias-aprobacion": ["admin"],
    "admin-modulos": ["admin"],
    "admin-parametros-importacion": ["admin"],
    "admin-pagos": ["admin"],
    "admin-cursos-accesos": ["admin"],
    "admin-presentaciones": ["admin"],
    "admin-planes": ["admin"],
    "admin-cursos": ["admin"],
    "catalogos": ["solicitante"],
    "imp-catalogos": ["importadora"],
    // Canal interno de la plataforma. Sin esta entrada, un cliente o una
    // empresa que escribiera /equipo veía el armazón de la pantalla (título y
    // selector), aunque vacío y con el backend negándole los datos.
    "team-channel": ["admin", "soporte", "designer"],
    "diseno": ["designer", "admin"],
    "admin-dashboard": ["admin"],
    "admin-comisiones": ["admin"],
    "admin-empresas": ["admin"],
    "admin-cuentas-empresas": ["admin"],
    "admin-usuarios": ["admin"],
    "admin-cotizantes": ["admin"],
    // ?nica área del panel que comparte el equipo de atención al cliente.
    "admin-soporte": ["admin", "soporte"],
    "admin-certificaciones": ["admin"],
    "admin-respaldos": ["admin"],
    "admin-asignacion": ["admin"],
    "admin-solicitudes": ["admin"],
    "admin-landing": ["admin"],
    "admin-videos": ["admin"],
    "admin-correos": ["admin"],
    "admin-tipografia": ["admin"],
    // Zarpi Liquidaciones: la misma cuenta de cotizante o empresa entra al módulo.
    // Cada pantalla va explícita: sin entrada, una pantalla quedaría abierta a todos.
    "liq-catalogo": ["solicitante", "importadora", "admin", "soporte"],
    "liq-lote": ["solicitante", "importadora", "admin", "soporte"],
    "liq-activar": ["solicitante", "importadora"],
    "liq-reservas": ["solicitante", "importadora"],
    "liq-mis-lotes": ["importadora"],
    "liq-publicar": ["importadora"],
    "liq-operaciones": ["importadora"],
    "liq-revision": ["admin", "soporte"],
    "liq-admin-lotes": ["admin", "soporte"],
    "liq-admin-operaciones": ["admin", "soporte"],
    "liq-admin-resumen": ["admin"],
    "liq-admin-cuentas": ["admin"],
    "liq-admin-config": ["admin"],
    // Zarpi Maquilas: la maquiladora y, en el panel, el equipo que la verifica.
    "maq-panel": ["maquiladora"],
    "maq-perfil": ["maquiladora"],
    "maq-recibidas": ["maquiladora"],
    "maq-produccion": ["maquiladora"],
    "maq-catalogo": ["maquiladora"],
    "maq-resenas": ["maquiladora"],
    "maq-equipo": ["maquiladora"],
    "maq-directorio": ["solicitante", "importadora"],
    "maq-maquiladora": ["solicitante", "importadora"],
    "maq-solicitar": ["solicitante", "importadora"],
    "maq-solicitudes": ["solicitante", "importadora"],
    "maq-pedidos": ["solicitante", "importadora"],
    "maq-marca-blanca": ["solicitante", "importadora"],
    "maq-calculadora": ["solicitante", "importadora"],
    "maq-marca": ["solicitante", "importadora"],
    "maq-encargo": ["solicitante", "importadora", "designer", "admin", "soporte"],
    "maq-encargos": ["designer", "admin", "soporte"],
    "maq-admin-verificacion": ["admin", "soporte"],
    "maq-admin-moderacion": ["admin", "soporte"],
    "maq-admin-resumen": ["admin", "soporte"],
    "maq-admin-monitoreo": ["admin", "soporte"],
    "maq-admin-config": ["admin"],
  };

  const allowedRoles = screenAllowedByRole[screen];

  // Si alguien llega a "courses" con el módulo apagado (enlace guardado, botón
  // atrás), se le devuelve a su inicio en vez de dejarlo en una pantalla muerta.
  useEffect(() => {
    if (!platformConfigLoading && !moduloEducativoHabilitado && screen === "courses") {
      setScreen(getHomeScreenForRole(userRole));
    }
  }, [platformConfigLoading, moduloEducativoHabilitado, screen, userRole]);

  // Con Liquidaciones apagado, sus enlaces llevan al inicio de siempre.
  useEffect(() => {
    if (!platformConfigLoading && !platformConfig.modulo_liquidaciones_habilitado && screen.startsWith("liq-")) {
      setScreen(isAuthenticated ? getHomeScreenForRole(userRole) : "landing");
    }
  }, [platformConfigLoading, platformConfig.modulo_liquidaciones_habilitado, screen, isAuthenticated, userRole]);

  // Vista pública apagada (Admin › Módulos): Maquilas y Marketplace no abren para el
  // público; las maquiladoras y el equipo siguen entrando a lo suyo.
  useEffect(() => {
    if (platformConfigLoading) return;
    const sinMaquilas = screen.startsWith("maq-") && moduloSinVistaPublica("maquilas");
    const sinMarketplace = screen === "mkt-landing" && !platformConfig.vista_marketplace && userRole !== "admin";
    if (sinMaquilas || sinMarketplace) {
      setScreen(isAuthenticated ? getHomeScreenForRole(userRole) : "landing");
    }
  }, [platformConfigLoading, platformConfig.vista_maquilas, platformConfig.vista_marketplace, screen, isAuthenticated, userRole]);

  // Planes en pausa: la inscripción no abre; quien llega por un enlace va a la lista de espera.
  useEffect(() => {
    if (!platformConfigLoading && !platformConfig.venta_planes && screen === "planes-inscripcion") {
      setScreen("lista-espera");
    }
  }, [platformConfigLoading, platformConfig.venta_planes, screen]);

  // Con Maquilas apagado, igual: sus enlaces llevan al inicio de siempre.
  useEffect(() => {
    if (!platformConfigLoading && !platformConfig.modulo_maquilas_habilitado && screen.startsWith("maq-")) {
      setScreen(isAuthenticated ? getHomeScreenForRole(userRole) : "landing");
    }
  }, [platformConfigLoading, platformConfig.modulo_maquilas_habilitado, screen, isAuthenticated, userRole]);

  useEffect(() => {
    if (!isAuthenticated || isInitializing || !appRole) {
      return;
    }
    // El designer solo entra a lo suyo; para el resto de roles, una pantalla
    // sin entrada en la tabla es de libre acceso.
    const bloqueada = allowedRoles
      ? !allowedRoles.includes(userRole)
      : userRole==="designer" ? !PANTALLAS_DESIGNER.includes(screen)
      // La maquiladora tampoco entra a las pantallas de Importaciones.
      : userRole==="maquiladora" && !PANTALLAS_MAQUILADORA.includes(screen);

    if (bloqueada) {
      const home = getHomeScreenForRole(userRole);
      if (screen !== home) {
        setScreen(home);
      }
    }
  }, [isAuthenticated, isInitializing, appRole, allowedRoles, userRole, screen]);

  const loadingFallback = (
    <div className="min-h-screen flex items-center justify-center bg-background">
      <div className="flex items-center gap-2 text-muted-foreground text-sm">
        <Loader2 className="w-4 h-4 animate-spin" />
        Verificando sesion...
      </div>
    </div>
  );

  // Sin sesión, el efecto de arriba lleva enseguida a la entrada o a la landing.
  const unauthenticatedFallback = <div className="min-h-screen bg-background"/>;

  const unauthorizedFallback = (
    <div className="min-h-screen bg-background flex items-center justify-center px-4">
      <Card className="max-w-md w-full p-6">
        <h2 className="text-lg font-semibold">Acceso restringido</h2>
        <p className="text-sm text-muted-foreground mt-2">Tu rol no tiene permisos para esta vista.</p>
        <Button
          className="mt-4"
          onClick={() => {
            if (userRole === "importadora") {
              goTo("imp-dashboard");
              return;
            }
            if (userRole === "admin") {
              goTo("admin-dashboard");
              return;
            }
            goTo("quotes");
          }}
        >
          Ir a mi panel
        </Button>
      </Card>
    </div>
  );

  // Destinos del selector radial hacia las apps de la suite que estén abiertas.
  const destinosSuite=crearDestinosSuite({
    goTo,
    inicioImportaciones:isAuthenticated?getHomeScreenForRole(userRole):"landing",
    liquidacionesActiva:Boolean(platformConfig.modulo_liquidaciones_habilitado),
    maquilasActiva:Boolean(platformConfig.modulo_maquilas_habilitado),
    maquilasVisible:!moduloSinVistaPublica("maquilas"),
    marketplaceVisible:platformConfig.vista_marketplace||userRole==="admin",
  });
  // Mientras llega la configuración, Maquilas y Marketplace esperan: si su vista
  // pública está apagada no deben asomarse.
  if((screen==="mkt-landing"||screen.startsWith("maq-"))&&platformConfigLoading)return <div className="min-h-screen bg-background"/>;
  if(isInitializing&&(PANTALLAS_ENTRADA.includes(screen)||screen==="elegir-perfil"))return loadingFallback;
  if(isAuthenticated&&appRole&&PANTALLAS_ENTRADA.includes(screen))return loadingFallback;
  if(rutaDesconocida)return <PaginaNoEncontrada autenticado={isAuthenticated} onInicio={()=>goTo(isAuthenticated?getHomeScreenForRole(userRole):"landing")}/>;
  const propsLandingSuite={
    autenticado:isAuthenticated,
    destinos:destinosSuite,
    notificationCounts:suiteNotificationCounts,
    // Desde Maquilas se vuelve a Maquilas (`irTrasEntrar` elige el inicio de cada rol).
    onIniciarSesion:()=>entrarPara(screen==="maq-landing"?rutaDe(screen):""),
    onCrearCuenta:()=>entrarPara(screen==="maq-landing"?rutaDe(screen):""),
    onEntrar:()=>goTo(getHomeScreenForRole(userRole)),
    onPolicy:(page:LegalPage)=>goTo(PANTALLA_LEGAL[page]),
  };
  if(screen==="mkt-landing")return <LandingMarketplace {...propsLandingSuite} onCta={()=>{setProductoListaEspera("marketplace");goTo("lista-espera");}}/>;
  // Con sesión, «Fabrica tu marca» lleva al inicio de Maquilas según el rol (el equipo, a su panel).
  if(screen==="maq-landing")return <LandingMaquilas {...propsLandingSuite} onRegistrarMaquila={()=>goTo("maq-registro")}
    onEntrar={()=>navegarModulo(userRole==="admin"||userRole==="soporte"?"maq-admin-verificacion":MAQUILAS.inicio(userRole as UserRole))}/>;
  // Registro propio de las maquiladoras (las empresas importadoras las sigue creando el equipo).
  if(screen==="maq-registro"&&!registroAbierto())return <RegistroCerrado producto="maquilas" correoContacto={platformConfig.correo_contacto} onLogin={()=>goTo("login")} onLanding={()=>goTo("maq-landing")} onListaEspera={()=>goTo("lista-espera")} onPolicy={page=>goTo(PANTALLA_LEGAL[page])}/>;
  if(screen==="maq-registro")return <RegistroMaquila onVolver={()=>goTo("maq-landing")} onLogin={()=>entrarPara(rutaDe("maq-landing"))} onRegistrada={(email)=>{setLoginPrefillEmail(email);entrarPara(rutaDe("maq-landing"));}} onPolicy={page=>goTo(PANTALLA_LEGAL[page])}/>;
  if(screen==="liq-landing")return <LandingLiquidaciones
    destinosSuite={destinosSuite}
    notificationCounts={suiteNotificationCounts}
    autenticado={isAuthenticated}
    onIniciarSesion={()=>entrarPara(rutaDe("liq-catalogo"))}
    onCrearCuenta={(intencion)=>intencion==="publicar"?goTo("register-lotes"):entrarPara(rutaDe("liq-catalogo"))}
    onEntrar={(intencion)=>{
      if(intencion==="publicar"&&userRole==="importadora"){navegarModulo("liq-publicar");return;}
      if(intencion==="publicar"&&userRole==="solicitante")toast.info("Publicar lotes es para cuentas de empresa. Aquí puedes comprarlos.");
      navegarModulo(inicioLiquidaciones(userRole));
    }}
    onPolicy={page=>goTo(PANTALLA_LEGAL[page])}
    onIrAImportaciones={()=>goTo(isAuthenticated?getHomeScreenForRole(userRole):"landing")}
  />;
  // Las landings públicas enlazan las plataformas de la suite que estén encendidas.
  const irALiquidaciones=platformConfig.modulo_liquidaciones_habilitado?()=>goTo("liq-landing"):undefined;
  if(screen==="landing" || (screen==="planes-inscripcion" && platformConfigLoading))return <LandingScreen onImportadoras={()=>goTo("para-importadoras")} onVerImportadoras={()=>entrarPara(rutaDe("dashboard"))} ventaPlanes={platformConfig.venta_planes} destinosSuite={destinosSuite} notificationCounts={suiteNotificationCounts} cotizacionesGratisLanzamiento={platformConfig.cotizaciones_gratis_lanzamiento} onLiquidaciones={irALiquidaciones} onLogin={()=>goTo("login")} onRegister={()=>goTo("login")} onPolicy={page=>goTo(PANTALLA_LEGAL[page])} onTendencias={()=>goTo("tendencias")} onReto={()=>goTo("reto")} onInscribirse={clave=>{setPlanElegido(clave);goTo("planes-inscripcion");}} onListaEspera={()=>goTo("lista-espera")}/>;
  // «Avísame cuando abra» (sección Planes): lista de espera de la apertura al público.
  if(screen==="lista-espera")return <ListaEsperaApertura
    producto={productoListaEspera}
    onVolver={()=>goTo(isAuthenticated?getHomeScreenForRole(userRole):"landing")}
    onPoliticaDatos={()=>goTo("policy-data")}
    prefill={isAuthenticated&&currentUserProfile?{email:currentUserProfile.email,nombre:currentUserProfile.nombre??undefined,telefono:currentUserProfile.telefono??undefined}:undefined}
  />;
  // Inscripción a un plan: pública; con sesión de comprador se precargan sus datos.
  if(screen==="planes-inscripcion")return <InscripcionPlan
    key={planElegido}
    claveInicial={planElegido}
    onVolver={()=>goTo(isAuthenticated?getHomeScreenForRole(userRole):"landing")}
    onVerPlanes={irAPlanesDelInicio}
    onCondiciones={()=>goTo("policy-planes")}
    onPoliticaDatos={()=>goTo("policy-data")}
    prefill={isAuthenticated&&currentUserProfile?{email:currentUserProfile.email,nombre:currentUserProfile.nombre??undefined,telefono:currentUserProfile.telefono??undefined}:undefined}
  />;
  const propsEntrada={onInicio:()=>goTo("landing"),onPolicy:(page:LegalPage)=>goTo(PANTALLA_LEGAL[page])};
  if(screen==="puerta-empresas")return <PuertaEmpresas {...propsEntrada}
    onImportadora={()=>goTo("register")}
    onLotes={platformConfig.modulo_liquidaciones_habilitado?()=>goTo("register-lotes"):undefined}
    onMaquila={platformConfig.modulo_maquilas_habilitado&&!moduloSinVistaPublica("maquilas")?()=>goTo("maq-registro"):undefined}
    onEntrar={()=>goTo("login")}/>;
  if(screen==="register"||screen==="register-lotes"){
    const vendeLotes=screen==="register-lotes";
    const alEntrar=vendeLotes?"liq-publicar":"imp-expediente";
    return <RegistroEmpresa key={screen} {...propsEntrada} vendeLotes={vendeLotes}
      onEntrar={()=>{setUserRole("importadora");setVolver("");goTo(alEntrar);}}
      onYaTengoCuenta={correo=>{if(correo)setLoginPrefillEmail(correo);entrarPara(vendeLotes?rutaDe(alEntrar):"");}}/>;
  }
  if(screen==="accept-invitation")return <AcceptInvitationScreen token={new URLSearchParams(window.location.search).get("token")??""} onBack={()=>goTo("login")}
    onAccepted={(email)=>{
      setLoginPrefillEmail(email);
      // Si había otra cuenta abierta en este navegador, se cierra: se entra con la que se acaba de crear.
      void (isAuthenticated?signOut():Promise.resolve()).then(()=>entrarPara(""));
    }}/>;
  if(screen==="detener-cuenta")return <DetenerCambioCuenta token={new URLSearchParams(window.location.search).get("token")??""} onInicio={()=>goTo("login")}/>;
  if(screen==="reset-password")return <ResetPasswordScreen token={resetToken} onBackToLogin={()=>goTo("login")}/>;
  // Pasar de un documento legal a otro no toca `prevScreen`, para que «Volver»
  // regrese a donde estaba el usuario antes de abrir el primero.
  const legalPage=(Object.keys(PANTALLA_LEGAL) as LegalPage[]).find(page=>PANTALLA_LEGAL[page]===screen);
  if(legalPage)return <Suspense fallback={null}><LegalPolicyScreen page={legalPage} onBack={()=>goTo(prevScreen)} onOpen={page=>setScreen(PANTALLA_LEGAL[page])}/></Suspense>;
  if(screen==="login"||screen==="entrar-codigo"||screen==="crear-cuenta")return <PuertaEntrada {...propsEntrada} paso={screen} onPaso={goTo}
    onEntrar={handleLogin} onEmpresa={()=>goTo("register")} onLotes={platformConfig.modulo_liquidaciones_habilitado?()=>goTo("register-lotes"):undefined}
    googleClientId={platformConfig.google_client_id} correoInicial={loginPrefillEmail}/>;
  if(screen==="elegir-perfil"&&isAuthenticated&&dosPerfiles)return <ElegirPerfil {...propsEntrada} perfiles={authUser?.perfiles??[]}
    onElegido={sesion=>abrirPerfil(iniciarSesionCon,sesion,volver===rutaDe("maq-landing")?rutaDe(MAQUILAS.inicio(sesion.rol as UserRole)):volver)}/>;

  const renderPrivateScreen = () => {
    if (userRole === "maquiladora" && !platformConfigLoading && !platformConfig.modulo_maquilas_habilitado) {
      return <MaquilasCerrado onSoporte={() => abrirSoporte(undefined, "maquilas")} onCerrarSesion={() => { void handleLogout(); }} />;
    }
    if (permisosEmpresa && !pantallaPermitida(screen, permisosEmpresa)) {
      if (!currentUserProfile) return loadingFallback;
      return <PantallaPortal sb={sb} active={screen} titulo="Sin acceso"><SinPermiso onInicio={()=>goTo("imp-dashboard")}/></PantallaPortal>;
    }
    // Zarpi Liquidaciones resuelve sus pantallas (las del producto y las de su panel admin) en su propio router.
    // Zarpi Maquilas, igual: la maquiladora y su verificación en el panel admin.
    if (screen.startsWith("maq-")) return <MaquilasRouter screen={screen} sb={sb} idRuta={idModulo} navegar={navegarModulo} rol={userRole} onSoporte={(referencia) => abrirSoporte(referencia, "maquilas")} />;
    if (screen.startsWith("liq-")) return <LiquidacionesRouter screen={screen} sb={sb} idRuta={idModulo} navegar={navegarModulo} rol={userRole as UserRole} empresa={companyProfile?.nombre_empresa || ""} onSoporte={(referencia) => abrirSoporte(referencia, "liquidaciones")} />;
    if (IMPORTER_ROUTES.includes(screen)) return <ImporterPortalProvider value={{ quotes: importerQuotesConCierre, advisors: companyAdvisors, chats: chatConversations, companyProfile, companyName: companyProfile?.nombre_empresa || "", userRole, miId: currentUserProfile?.id ?? "", onSave: handleSaveCompanyProfile, onEquipoCambio: async () => { await Promise.allSettled([reloadCompanyAdvisors(), reloadCurrentUserProfile(), reloadChatData(), reloadImporterQuotes()]); }, openInternalChat, onRespond: id => { setSelectedQuoteId(id); goTo("create-response"); }, openChat, onAssignAdvisor: handleAssignAdvisorToQuote, proposalsByQuoteId: companyProposalsByQuoteId, onConfirmProposal: handleConfirmProposalAsCompany, onRechazada: refreshQuoteLists }}><ImporterRouter screen={screen} sb={sb} /></ImporterPortalProvider>;
    if (screen === "create-response") {
      return <CreateResponseScreen quoteId={selectedQuoteId} onBack={()=>goTo(prevScreen)} sb={sb} quotes={importerQuotes} onSubmitted={async()=>{await refreshQuoteLists();await reloadChatData().catch(()=>undefined);}} existingProposal={companyProposalsByQuoteId[selectedQuoteId] ?? null} headerUser={importerHeaderUser} companyName={companyProfile?.nombre_empresa || "Tu empresa"} clientName={chatConversations.find((conversation)=>conversation.type==="cotizacion"&&conversation.refId===selectedQuoteId)?.counterpartName} onEditConditions={()=>{goTo("imp-profile");window.setTimeout(()=>document.getElementById("condiciones-propuesta")?.scrollIntoView({behavior:"smooth"}),300);}}/>;
    }
    if (screen === "admin-solicitudes") return <SolicitudesRevision sb={sb} />;
    if (isAdminScreen(screen)) return <AdminRouter screen={screen} sb={sb} onRefreshGlobal={refreshQuoteLists} />;
    if (screen === "help-support" && (userRole === "solicitante" || userRole === "importadora")) {
      return <HelpSupportScreen sb={sb} role={userRole} onPedirSoporte={() => abrirSoporte()} />;
    }
    if (screen === "notifications") {
      return <NotificationsScreen notifications={notifications} onMark={markNotif} onOpen={openNotification} onBack={() => goTo(getHomeScreenForRole(userRole))} sb={sb} productoActivo={productoActivo} />;
    }
    if (screen === "courses" && (userRole === "solicitante" || userRole === "importadora")) {
      const headerUser = userRole === "importadora" ? importerHeaderUser : USER;
      return (
        <CoursesPortalScreen
          sb={sb}
          role={userRole}
          headerUser={headerUser}
          companyName={userRole === "importadora" ? (companyProfile?.nombre_empresa || "") : USER.company}
          onGoDashboard={() => goTo(getHomeScreenForRole(userRole))}
          onComprarAcceso={(courseId) => {
            setCursoAPagar(courseId);
            goTo("pagos");
          }}
          SidebarComponent={Sidebar}
          HeaderComponent={AppHeader}
        />
      );
    }
    if (BUYER_ROUTES.includes(screen)) return <BuyerPortalProvider value={{ importers: marketplaceImporters, quotes: requesterQuotes, responses: requesterResponses, orders: userRole === "importadora" ? importerOrders : requesterOrders, chats: chatConversations, selectedImporterId, selectedQuoteId, selectedResponseId, selectedOrder: selectedOrderDetail, isOrderDetailLoading, responseFrom, responseFromQuoteId, currentUserProfile, platformConfig, preselectedImporterId, quotePrefill, origenSolicitud, userRole, onGo: goTo, onViewProfile: id => { setSelectedImporterId(id); goTo("importer-profile"); }, onCreateQuote: openNewQuote, openNewQuote, onSubmitQuote: handleCreateQuote, openChat, refreshQuoteLists, refrescarSaldoYTier, duplicateQuote, openResponse, onSelectQuote: id => setSelectedQuoteId(id), onSelectOrder: id => { setSelectedOrderDetail(null); setSelectedOrderId(id); }, onRefreshOrder: async () => { if (selectedOrderId) await Promise.all([loadOrderDetail(selectedOrderId), userRole === "solicitante" ? reloadRequesterOrders() : reloadImporterOrders()]); }, advisorName: selectedOrderDetail ? chatConversations.find(conversation => conversation.refId === selectedOrderDetail.id)?.counterpartName : undefined, onUpdateOrderStatus: handleUpdateOrderStatus, pedirPropuestasDesde, abrirTendencia, irAPagos: () => goTo("pagos"), irAPlanesDelInicio }}><BuyerRouter screen={screen} sb={sb} /></BuyerPortalProvider>;    if(screen==="tendencias")return <PantallaPortal sb={sb} active="tendencias" titulo="Tendencias"><TendenciasConDemanda rol={rolPortal}><TendenciasFeed rol={rolPortal} onAbrir={abrirTendencia} onPedirPropuestas={pedirPropuestasDesde} onEnviarEnlace={()=>goTo("tendencias-enviar")} onIrAPagos={pagarSuscripcionTendencias}/></TendenciasConDemanda></PantallaPortal>;
    if(screen==="tendencia-detalle")return <PantallaPortal sb={sb} active="tendencias" titulo="Tendencias"><TendenciaFicha id={selectedTendenciaId} rol={rolPortal} onVolver={()=>goTo("tendencias")} onPedirPropuestas={pedirPropuestasDesde} onIrAPagos={pagarSuscripcionTendencias}/></PantallaPortal>;
    if(screen==="tendencias-enviar")return <PantallaPortal sb={sb} active="tendencias" titulo="Subir un producto viral"><EnviarEnlace rol={rolPortal ?? "solicitante"}/></PantallaPortal>;
    if(screen==="reto")return <PantallaPortal sb={sb} active="reto" titulo="Reto"><RetoPagina autenticado onIrARegistro={()=>goTo("login")} onEnviarEnlace={()=>goTo("tendencias-enviar")}/></PantallaPortal>;
    if(screen==="admin-reto")return <PantallaPortal sb={sb} active="admin-reto" titulo="Reto · Rondas y pagos"><RetoAdmin/></PantallaPortal>;
    if(screen==="admin-tipografia")return <PantallaPortal sb={sb} active="admin-tipografia" titulo="Tipografía"><TipografiaPlataforma/></PantallaPortal>;
    if(screen==="admin-pagos")return <PantallaPortal sb={sb} active="admin-pagos" titulo="Pagos"><RevisionPagos/></PantallaPortal>;
    // Cursos propios de Zarpi: el mismo tablero y editor que usan las importadoras.
    if(screen==="admin-cursos")return <CoursesPortalScreen sb={sb} active="admin-cursos" role="importadora" headerUser={USER} companyName="Zarpi" cursosDeZarpi onGoDashboard={()=>goTo("admin-dashboard")} SidebarComponent={Sidebar} HeaderComponent={AppHeader}/>;
    if(screen==="admin-planes")return <PantallaPortal sb={sb} active="admin-planes" titulo="Planes"><PlanesAdmin/></PantallaPortal>;
    if(screen==="admin-cuentas-empresas")return <PantallaPortal sb={sb} active="admin-cuentas-empresas" titulo="Cuentas por verificar"><CuentasPorVerificar/></PantallaPortal>;
    if(screen==="admin-videos")return <PantallaPortal sb={sb} active="admin-videos" titulo="Videos"><VideosZarpi/></PantallaPortal>;
    if(screen==="admin-presentaciones")return <PantallaPortal sb={sb} active="admin-presentaciones" titulo="Presentaciones de empresas"><RevisionPresentaciones/></PantallaPortal>;
    if(screen==="admin-cursos-accesos")return <PantallaPortal sb={sb} active="admin-cursos-accesos" titulo="Accesos a cursos"><AccesosCursos/></PantallaPortal>;
    if(screen==="admin-modulos")return <PantallaPortal sb={sb} active="admin-modulos" titulo="Módulos"><ModulosPlataforma onCambio={recargarPlatformConfig}/></PantallaPortal>;
    if(screen==="admin-parametros-importacion")return <PantallaPortal sb={sb} active="admin-parametros-importacion" titulo="Parámetros de Importación"><ParametrosImportacion onCambio={recargarPlatformConfig}/></PantallaPortal>;
    if(screen==="diseno")return <PantallaPortal sb={sb} active="diseno" titulo="Diseño"><PanelDiseno/></PantallaPortal>;
    if(screen==="tendencias-aprobacion"){
      if(userRole!=="admin"&&!currentUserProfile?.es_curador)return unauthorizedFallback;
      return <PantallaPortal sb={sb} active="tendencias-aprobacion" titulo="Tendencias · Aprobación"><PanelAprobacion esAdmin={userRole==="admin"}/></PantallaPortal>;
    }
    if(screen==="chats")return <ChatsScreen onArchiveChanged={actualizarArchivoChat} onViewQuote={verCotizacionDeChat} onViewOrder={verOrdenDeChat} maquilasEnabled={platformConfig.modulo_maquilas_habilitado} sb={sb} initialConvId={initialChatConvId} conversations={conversacionesDeChats} messagesByConversation={chatMessagesByConversation} onSendMessage={handleSendChatMessage} onOpenProposalForm={openProposalForm} proposalStateByQuoteId={Object.fromEntries(Object.entries(companyProposalsByQuoteId).map(([id,propuesta])=>[id,propuesta.estado]))} onShareLocalAttachment={handleShareLocalAttachment} onShareExistingResource={handleShareExistingResource} onTransferConversation={handleTransferConversation} onUpdateOrderStatus={handleUpdateOrderStatus} onAttachOrderDocument={handleAttachOrderDocument} onActiveConversationChange={handleActiveConversationChange} onCloseTicket={handleCloseTicket} onReopenTicket={handleReopenTicket} onEscalateTicket={handleEscalateTicket} onRateTicket={handleRateTicket} companyAdvisors={companyAdvisors} currentUserRole={userRole} chatAttachmentsByConversation={chatAttachmentsByConversation} orders={userRole==="importadora"?importerOrders:requesterOrders} quotes={userRole==="importadora"?importerQuotes:requesterQuotes} importers={marketplaceImporters} onLoadResourceFolder={reloadDocumentExplorer} userPhotoUrl={currentUserProfile?.foto_url || undefined}/>;
    if(screen==="team-channel")return <ChatsScreen onArchiveChanged={actualizarArchivoChat} modoEquipo miembrosEquipo={miembrosEquipo} onAbrirHiloEquipo={abrirHiloEquipo} onViewQuote={verCotizacionDeChat} onViewOrder={verOrdenDeChat} sb={sb} initialConvId={initialChatConvId} conversations={conversacionesDelEquipo} messagesByConversation={chatMessagesByConversation} onSendMessage={handleSendChatMessage} onOpenProposalForm={openProposalForm} proposalStateByQuoteId={Object.fromEntries(Object.entries(companyProposalsByQuoteId).map(([id,propuesta])=>[id,propuesta.estado]))} onShareLocalAttachment={handleShareLocalAttachment} onShareExistingResource={handleShareExistingResource} onTransferConversation={handleTransferConversation} onUpdateOrderStatus={handleUpdateOrderStatus} onAttachOrderDocument={handleAttachOrderDocument} onActiveConversationChange={handleActiveConversationChange} onCloseTicket={handleCloseTicket} onReopenTicket={handleReopenTicket} onEscalateTicket={handleEscalateTicket} onRateTicket={handleRateTicket} companyAdvisors={companyAdvisors} currentUserRole={userRole} chatAttachmentsByConversation={chatAttachmentsByConversation} orders={userRole==="importadora"?importerOrders:requesterOrders} quotes={userRole==="importadora"?importerQuotes:requesterQuotes} importers={marketplaceImporters} onLoadResourceFolder={reloadDocumentExplorer} userPhotoUrl={currentUserProfile?.foto_url || undefined}/>;
    if(screen==="documentos")return <DocumentosScreen sb={sb} explorer={documentExplorer} isLoading={isDocumentExplorerLoading} currentFolderId={documentCurrentFolderId} onLoadFolder={async(parentId)=>{await reloadDocumentExplorer(parentId);}} onCreateFolder={handleCreateDocumentFolder} onRegisterFile={handleRegisterLocalDocument} onSearch={handleSearchDocuments} onMoveFile={handleMoveDocumentFile} onMoveFolder={handleMoveDocumentFolder} onRenameFile={handleRenameDocumentFile} onRenameFolder={handleRenameDocumentFolder} onDeleteFile={handleDeleteDocumentFile} onDeleteFolder={handleDeleteDocumentFolder} protectedFolders={protectedRootFolders}/>;
    if(screen==="juntar-operaciones")return <PantallaPortal sb={sb} active="orders" titulo="Juntar operaciones" padre={{label:"Operaciones",onClick:()=>goTo("orders")}}><JuntarOperaciones onVerOperacion={id=>{setSelectedOrderDetail(null);setSelectedOrderId(id);goTo("order-detail");}}/></PantallaPortal>;
    if(screen==="pagos")return <PantallaPortal sb={sb} active="pagos" titulo="Pagos"><CargueDescarguePagos rol={userRole} cursoInicial={cursoAPagar} onCursoInicialUsado={()=>setCursoAPagar(null)} carpetaInicial={carpetaPagos} cotizacionesGratis={platformConfig.cotizaciones_gratis_lanzamiento}/></PantallaPortal>;
    if(screen==="user-profile")return (
      <PantallaPortal sb={sb} active="user-profile" titulo="Mi perfil">
        <PerfilUsuario
          onActualizado={async()=>{await Promise.allSettled([reloadCurrentUserProfile(),refreshUser()]);}}
          onIrAEmpresa={permisosEmpresa?.includes("empresa")?()=>goTo("imp-profile"):undefined}
          // Solo aparece para el cotizante: el componente se oculta si el backend no le devuelve código.
          extra={userRole==="solicitante"&&!platformConfig.cotizaciones_gratis_lanzamiento?<TarjetaReferidos/>:undefined}
        />
      </PantallaPortal>
    );
    return null;
  };

  // «Para importadoras» se ve igual con sesión o sin ella.
  if(screen==="para-importadoras"||(!isAuthenticated&&!isInitializing&&(screen==="tendencias"||screen==="tendencia-detalle"||screen==="reto"))){
    return (
      <PantallaPublica activa={screen==="reto"?"reto":screen==="para-importadoras"?"importadoras":"tendencias"} onImportadoras={()=>goTo("para-importadoras")} ventaPlanes={platformConfig.venta_planes} destinosSuite={destinosSuite} notificationCounts={suiteNotificationCounts} onLiquidaciones={irALiquidaciones} onLanding={()=>goTo("landing")} onPlanes={irAPlanesDelInicio} onLogin={()=>entrarPara(rutaActual)} onRegister={()=>entrarPara(rutaActual)} onTendencias={()=>goTo("tendencias")} onReto={()=>goTo("reto")} onPolicy={page=>goTo(PANTALLA_LEGAL[page])}>
        {screen==="tendencias"&&<TendenciasFeed rol={null} onAbrir={abrirTendencia} onPedirPropuestas={pedirPropuestasDesde} onEnviarEnlace={()=>entrarPara(rutaDe("tendencias-enviar"))} onRegistrarse={()=>entrarPara(rutaActual)} onIniciarSesion={()=>entrarPara(rutaActual)}/>}
        {screen==="tendencia-detalle"&&<TendenciaFicha id={selectedTendenciaId} rol={null} onVolver={()=>goTo("tendencias")} onPedirPropuestas={pedirPropuestasDesde} onRegistrarse={()=>entrarPara(rutaActual)} onIniciarSesion={()=>entrarPara(rutaActual)}/>}
        {screen==="reto"&&<RetoPagina autenticado={false} onIrARegistro={()=>entrarPara(rutaActual)} onEnviarEnlace={()=>entrarPara(rutaDe("tendencias-enviar"))}/>}
        {screen==="para-importadoras"&&<ParaImportadoras onRegistrar={()=>goTo("register")} onEntrar={()=>goTo("login")}/>}
      </PantallaPublica>
    );
  }

  return (
    <ProtectedRoute
      isInitializing={isInitializing}
      isAuthenticated={isAuthenticated}
      currentRole={userRole}
      allowedRoles={allowedRoles}
      loadingFallback={loadingFallback}
      unauthenticatedFallback={unauthenticatedFallback}
      unauthorizedFallback={unauthorizedFallback}
    >
      <PermisosContext.Provider value={permisosEmpresa}>{renderPrivateScreen()}</PermisosContext.Provider>
      {/* Fuera del conmutador de pantallas: se puede pedir soporte desde
          cualquiera de ellas sin perder dónde estabas. */}
      <SoporteModal
        open={soporteAbierto}
        onClose={()=>setSoporteAbierto(false)}
        onSubmit={handleOpenSupportTicket}
        modulo={soporteContexto.modulo}
        nombreModulo={moduloDe(soporteContexto.modulo as Producto).nombre}
        referencia={soporteContexto.referencia}
      />
    </ProtectedRoute>
  );
}
