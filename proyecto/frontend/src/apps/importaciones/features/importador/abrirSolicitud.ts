/**
 * Abrir una solicitud concreta desde otra pantalla (el panel, un aviso).
 * La pantalla de solicitudes de la importadora la abre al montarse.
 */
const CLAVE = "zarpi.abrirSolicitud";

export function pedirAbrirSolicitud(cotizacionId: string): void {
  try { sessionStorage.setItem(CLAVE, cotizacionId); } catch { /* sin almacenamiento: abre la lista */ }
}

/** Devuelve la solicitud pedida (una sola vez). */
export function tomarSolicitudPorAbrir(): string | null {
  try {
    const id = sessionStorage.getItem(CLAVE);
    if (id) sessionStorage.removeItem(CLAVE);
    return id;
  } catch {
    return null;
  }
}
