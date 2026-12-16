import type { AuthErrorResponse } from "@/types/auth";

const ENV = (import.meta as ImportMeta & { env?: Record<string, string | undefined> }).env ?? {};

const RAW_API_URL = String(ENV.VITE_API_URL ?? "").trim();

/**
 * Prefijo del proxy same-origin hacia el backend (ver `server.proxy` en vite.config.ts).
 * El backend NO monta sus routers bajo `/api`: ese prefijo lo agrega y lo quita el proxy.
 * Por eso hay que poder retirarlo de todo lo que venga guardado en base de datos.
 */
const API_PROXY_PREFIX = normalizePathPrefix(ENV.VITE_API_PROXY_PREFIX ?? "/api");

const FALLBACK_API_URL = "http://localhost:8000";

const TOKEN_STORAGE_KEY = "auth_token";
const ROLE_STORAGE_KEY = "auth_role";
export const SESSION_EXPIRED_EVENT = "auth:session-expired";
/** Aviso que el login muestra después de que la sesión venció (sessionStorage). */
export const AVISO_SESION_KEY = "auth:aviso";

const LOOPBACK_HOSTNAMES = new Set(["localhost", "127.0.0.1", "0.0.0.0", "::1", "[::1]"]);

function normalizePathPrefix(value: string | null | undefined): string {
  const trimmed = String(value ?? "").trim().replace(/\/+$/, "");
  if (!trimmed || trimmed === "/") {
    return "";
  }
  return trimmed.startsWith("/") ? trimmed : `/${trimmed}`;
}

function isLoopbackHostname(hostname: string): boolean {
  return LOOPBACK_HOSTNAMES.has(hostname.toLowerCase());
}

function getWindowLocation(): Location | null {
  return typeof window !== "undefined" && window.location ? window.location : null;
}

function computeApiBaseUrl(): string {
  const location = getWindowLocation();
  const sameOriginBase = location ? `${location.origin}${API_PROXY_PREFIX}` : "";

  if (!RAW_API_URL) {
    return sameOriginBase || FALLBACK_API_URL;
  }

  let configured: URL;
  try {
    configured = new URL(RAW_API_URL, location?.origin);
  } catch {
    return sameOriginBase || FALLBACK_API_URL;
  }

  if (location && sameOriginBase) {
    const servedFromLoopback = isLoopbackHostname(location.hostname);

    // La app se sirve desde un host remoto (Dev Tunnel, LAN, staging) pero la
    // config apunta a loopback: el browser del usuario no puede alcanzar esa
    // máquina, así que se usa el proxy same-origin, que sí viaja por el túnel.
    if (isLoopbackHostname(configured.hostname) && !servedFromLoopback) {
      return sameOriginBase;
    }

    // Página https + backend http en otro host: el browser bloquea el contenido
    // mixto. El proxy same-origin conserva el esquema y evita el bloqueo.
    if (location.protocol === "https:" && configured.protocol === "http:" && configured.host !== location.host) {
      return sameOriginBase;
    }
  }

  return `${configured.origin}${normalizePathPrefix(configured.pathname)}`;
}

let cachedApiBaseUrl: string | null = null;

export function getApiBaseUrl(): string {
  if (cachedApiBaseUrl === null) {
    cachedApiBaseUrl = computeApiBaseUrl();
  }
  return cachedApiBaseUrl;
}

function getApiBasePathPrefix(): string {
  try {
    return normalizePathPrefix(new URL(getApiBaseUrl()).pathname);
  } catch {
    return "";
  }
}

/** Quita `prefix` del inicio de `pathname` tantas veces como aparezca (`/api/api/...`). */
function stripPathPrefix(pathname: string, prefix: string): string {
  if (!prefix) {
    return pathname;
  }

  const lowerPrefix = prefix.toLowerCase();
  let result = pathname;
  while (result.toLowerCase() === lowerPrefix || result.toLowerCase().startsWith(`${lowerPrefix}/`)) {
    result = result.slice(prefix.length) || "/";
  }

  return result.startsWith("/") ? result : `/${result}`;
}

/**
 * Un host es "interno" si el recurso realmente vive en nuestro backend: el host
 * del base actual, el origen desde el que se sirve la app, cualquier loopback
 * (queda `http://localhost:5173/api/...` guardado por entornos viejos) o el host
 * configurado en VITE_API_URL.
 */
function isInternalHost(url: URL): boolean {
  const candidates = new Set<string>();

  try {
    candidates.add(new URL(getApiBaseUrl()).host);
  } catch {
    /* base inválida: se ignora */
  }

  const location = getWindowLocation();
  if (location?.host) {
    candidates.add(location.host);
  }

  if (RAW_API_URL) {
    try {
      candidates.add(new URL(RAW_API_URL, location?.origin).host);
    } catch {
      /* configuración inválida: se ignora */
    }
  }

  return candidates.has(url.host) || isLoopbackHostname(url.hostname);
}

function canonicalizePathname(value: string): string {
  const normalized = value.startsWith("/") ? value : `/${value}`;

  const hashIndex = normalized.indexOf("#");
  const hash = hashIndex >= 0 ? normalized.slice(hashIndex) : "";
  const withoutHash = hashIndex >= 0 ? normalized.slice(0, hashIndex) : normalized;

  const queryIndex = withoutHash.indexOf("?");
  const search = queryIndex >= 0 ? withoutHash.slice(queryIndex) : "";

  let pathname = (queryIndex >= 0 ? withoutHash.slice(0, queryIndex) : withoutHash).replace(/\/{2,}/g, "/");

  // Retira prefijos de proxy acumulados en cualquier orden hasta estabilizar.
  const basePrefix = getApiBasePathPrefix();
  let previous = "";
  while (previous !== pathname) {
    previous = pathname;
    pathname = stripPathPrefix(pathname, API_PROXY_PREFIX);
    pathname = stripPathPrefix(pathname, basePrefix);
  }

  return `${pathname}${search}${hash}`;
}

/**
 * Reduce cualquier forma almacenada a la ruta canónica del backend
 * (`/documentos/archivos/<id>/descargar`), sin host y sin prefijo de proxy.
 * Devuelve la URL intacta cuando apunta a un host externo real (CDN, S3, video).
 * Devuelve "" para esquemas no http(s) (`javascript:`, `data:`).
 */
export function toApiPath(pathOrUrl: string | null | undefined): string {
  const raw = String(pathOrUrl ?? "").trim();
  if (!raw) {
    return "";
  }

  const isProtocolRelative = raw.startsWith("//");
  const hasScheme = /^[a-z][a-z0-9+.-]*:/i.test(raw);

  if (hasScheme || isProtocolRelative) {
    const location = getWindowLocation();
    const absolute = isProtocolRelative ? `${location?.protocol ?? "https:"}${raw}` : raw;

    let parsed: URL;
    try {
      parsed = new URL(absolute);
    } catch {
      return "";
    }

    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return "";
    }

    if (!isInternalHost(parsed)) {
      return parsed.toString();
    }

    return canonicalizePathname(`${parsed.pathname}${parsed.search}${parsed.hash}`);
  }

  return canonicalizePathname(raw);
}

/** Ruta canónica resuelta contra el backend alcanzable desde este browser. */
export function resolveApiUrl(pathOrUrl: string | null | undefined): string {
  const canonical = toApiPath(pathOrUrl);
  if (!canonical) {
    return "";
  }

  if (/^https?:\/\//i.test(canonical)) {
    return canonical;
  }

  let base: URL;
  try {
    base = new URL(getApiBaseUrl());
  } catch {
    return canonical;
  }

  return `${base.origin}${normalizePathPrefix(base.pathname)}${canonical}`;
}

type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

interface RequestOptions {
  method?: HttpMethod;
  body?: unknown;
  token?: string | null;
  headers?: Record<string, string>;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function sanitizePath(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  const [pathname, search] = normalized.split("?");

  // El backend registra todas sus rutas sin slash final, incluidas las raíces de
  // colección (`/importadores`, `/cotizaciones`...). Se colapsa el que llegue.
  const canonicalPathname = pathname.length > 1 ? pathname.replace(/\/+$/, "") || "/" : pathname;

  return search ? `${canonicalPathname}?${search}` : canonicalPathname;
}

function isProtectedPath(pathname: string): boolean {
  const normalized = pathname.startsWith("/") ? pathname : `/${pathname}`;
  const protectedPrefixes = [
    "/usuarios",
    "/notificaciones",
    "/chat",
    "/cotizaciones",
    "/propuestas",
    "/asesores",
    "/ordenes",
    "/pagos",
    "/creditos",
    "/organizaciones",
    "/disputas",
    "/referidos",
    "/admin",
    "/tendencias",
    "/catalogos",
    "/reto",
    "/liquidaciones",
    "/maquilas",
  ];
  // Excepciones públicas dentro de prefijos protegidos: el feed y la ficha de
  // Tendencias y la página del reto se ven sin sesión.
  // También la vista previa de Liquidaciones en su landing y sus archivos, que
  // el backend sirve sin sesión cuando el lote está publicado.
  const publicPrefixes = [
    "/tendencias/feed", "/tendencias/items/", "/reto/rondas/abierta", "/reto/lista-espera",
    "/liquidaciones/publico/", "/liquidaciones/archivos/",
    // Maquilas: el formulario de registro (sin sesión), la vitrina de la landing y la galería pública de las verificadas.
    "/maquilas/registro", "/maquilas/parametros", "/maquilas/vitrina", "/maquilas/archivos/",
  ];
  if (publicPrefixes.some((prefix) => normalized === prefix || normalized.startsWith(prefix))) {
    return false;
  }

  return protectedPrefixes.some((prefix) => normalized === prefix || normalized.startsWith(`${prefix}/`));
}

/** Un error de validación de la API. Los de Zarpi ya vienen en español; los del validador, en inglés. */
function mensajeDeValidacion(error: Record<string, unknown>): string {
  const msg = String(error.msg);
  if (error.type === "value_error" || msg.startsWith("Value error, ")) return msg.replace(/^Value error, /, "");
  if (typeof error.type !== "string" || !Array.isArray(error.loc)) return msg;
  const campo = error.loc.filter((parte) => typeof parte === "string" && parte !== "body").pop();
  return campo ? `Revisa el dato «${String(campo).replace(/_/g, " ")}»` : "Revisa los datos del formulario";
}

const ERROR_SERVIDOR = "Algo falló de nuestro lado y no se guardó. Inténtalo otra vez; si sigue, escríbele a soporte.";
const ERROR_SIN_CONEXION = "No pudimos conectar con Zarpi. Revisa tu internet e inténtalo otra vez.";

function formatErrorDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;

  if (Array.isArray(detail)) {
    return detail
      .map((item) => formatErrorDetail(item))
      .filter(Boolean)
      .join(". ");
  }

  if (isObject(detail)) {
    if (typeof detail.msg === "string") return mensajeDeValidacion(detail);
    if (typeof detail.message === "string") return detail.message;

    return Object.values(detail)
      .map((value) => formatErrorDetail(value))
      .filter(Boolean)
      .join(". ");
  }

  return "";
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string): void {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  localStorage.removeItem(ROLE_STORAGE_KEY);
}

export function setStoredRole(role: string): void {
  localStorage.setItem(ROLE_STORAGE_KEY, role);
}

export function getStoredRole(): string | null {
  return localStorage.getItem(ROLE_STORAGE_KEY);
}

// --- Vigencia de la sesión -------------------------------------------------
// El token dura `ACCESS_TOKEN_EXPIRE_MINUTES` (60 por defecto). Mientras la
// persona usa la app se renueva solo con `POST /auth/refresh`, que conserva la
// hora de inicio de sesión (el backend limita las del equipo de Zarpi). Si aun
// así vence (inactividad, sesión revocada), se cierra y el login lo explica: antes
// la pantalla seguía como si hubiera sesión y cada acción fallaba en silencio.
const MARGEN_RENOVACION_MS = 10 * 60 * 1000;
let renovacionEnCurso: Promise<void> | null = null;

function expiracionDelToken(token: string): number | null {
  try {
    const parte = token.split(".")[1];
    if (!parte) return null;
    const base64 = parte.replace(/-/g, "+").replace(/_/g, "/");
    const datos = JSON.parse(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="))) as { exp?: unknown };
    return typeof datos.exp === "number" ? datos.exp * 1000 : null;
  } catch {
    return null;
  }
}

function tokenVencido(token: string): boolean {
  const vence = expiracionDelToken(token);
  return vence !== null && vence <= Date.now();
}

/** Renueva el token si vence pronto; varias peticiones a la vez comparten una sola renovación. */
async function tokenVigente(token: string): Promise<string> {
  const vence = expiracionDelToken(token);
  if (vence === null) return token;
  const resta = vence - Date.now();
  if (resta > MARGEN_RENOVACION_MS || resta <= 5_000) return token;
  if (!renovacionEnCurso) {
    renovacionEnCurso = (async () => {
      try {
        const respuesta = await fetch(resolveApiUrl(sanitizePath("/auth/refresh")), {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!respuesta.ok) return;
        const datos = (await respuesta.json()) as { access_token?: string };
        // Solo si la sesión no cambió mientras tanto (otro login, logout).
        if (datos.access_token && getStoredToken() === token) setStoredToken(datos.access_token);
      } catch {
        // Sin red: la petición sigue con el token actual, que aún sirve unos minutos.
      } finally {
        renovacionEnCurso = null;
      }
    })();
  }
  await renovacionEnCurso;
  return getStoredToken() ?? token;
}

function avisarSesionVencida(): void {
  if (!getStoredToken()) return; // Otra petición ya avisó.
  clearStoredToken();
  try {
    sessionStorage.setItem(AVISO_SESION_KEY, "Tu sesión venció. Vuelve a iniciar sesión para continuar.");
  } catch {
    // Sin sessionStorage el login aparece igual, solo que sin el aviso.
  }
  window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT, { detail: { status: 401 } }));
}

/**
 * Error de una respuesta HTTP no exitosa. Sigue siendo un `Error` con el mensaje
 * legible de siempre; además conserva el código y el `detail` del backend, para
 * casos como el 402 del muro de pago de Tendencias.
 */
export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, token: providedToken, headers = {} } = options;

  const safePath = sanitizePath(path);
  const fullUrl = resolveApiUrl(safePath);

  // Lee el token justo antes de construir la petición para evitar carreras post-login.
  const [pathname] = safePath.split("?");
  // Login, OTP, logout y la propia renovación: un 401 ahí no es sesión vencida.
  const esRutaAuth = pathname.startsWith("/auth/");
  const tokenGuardado = getStoredToken() ?? providedToken;
  const activeToken = tokenGuardado && !esRutaAuth ? await tokenVigente(tokenGuardado) : tokenGuardado;
  const isPublicEndpoint = !isProtectedPath(pathname);

  if (isProtectedPath(pathname) && !activeToken) {
    throw new Error("No hay token de autenticación disponible para esta petición protegida");
  }

  const isFormDataBody = typeof FormData !== "undefined" && body instanceof FormData;

  const requestHeaders = {
    ...(!isFormDataBody && body ? { "Content-Type": "application/json" } : {}),
    ...(activeToken ? { Authorization: `Bearer ${activeToken}` } : {}),
    ...headers,
  };
  const requestInit: RequestInit = {
    method,
    headers: requestHeaders,
    ...(body ? { body: isFormDataBody ? body as FormData : JSON.stringify(body) } : {}),
  };
  let response: Response;
  try {
    response = await fetch(fullUrl, requestInit);
  } catch (fallo) {
    // Una petición cancelada a propósito no es un fallo de conexión.
    if (fallo instanceof DOMException && fallo.name === "AbortError") throw fallo;
    throw new ApiError(ERROR_SIN_CONEXION, 0, null);
  }

  if (response.status === 401 && activeToken && !esRutaAuth) {
    const actual = getStoredToken();
    if (actual && actual !== activeToken) {
      // Otra petición renovó la sesión mientras esta viajaba: se repite con el token nuevo.
      response = await fetch(fullUrl, { ...requestInit, headers: { ...requestHeaders, Authorization: `Bearer ${actual}` } });
    } else if (!isPublicEndpoint || tokenVencido(activeToken)) {
      avisarSesionVencida();
    }
  }

  // Una sesión revocada no debe bloquear las páginas públicas, que pueden
  // consultarse aunque el token persistido ya no sea válido.
  if (response.status === 401 && isPublicEndpoint && activeToken) {
    const publicHeaders = { ...requestHeaders };
    delete publicHeaders.Authorization;
    response = await fetch(fullUrl, { ...requestInit, headers: publicHeaders });
  }

  if (!response.ok) {
    const errorPayload = (await response.json().catch(() => ({}))) as AuthErrorResponse & {
      detail?: unknown;
      error?: unknown;
    };
    const mensaje = formatErrorDetail(errorPayload.detail)
      || (response.status === 429 ? "Hiciste muchos intentos seguidos. Espera un momento y vuelve a probar." : "")
      || (response.status >= 500 ? ERROR_SERVIDOR : "No pudimos completar la acción. Inténtalo otra vez.");
    throw new ApiError(mensaje, response.status, errorPayload.detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}