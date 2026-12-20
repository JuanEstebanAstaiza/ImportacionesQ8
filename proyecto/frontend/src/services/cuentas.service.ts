import { apiRequest } from "@/services/api-client";
import type { CuentaPagoZarpi } from "@/services/comisiones.service";

export type EstadoCuenta = "por_verificar" | "verificada" | "rechazada" | "reemplazada" | "detenida";

/** Cuenta bancaria inscrita por una importadora. `numero_cuenta` solo llega completo al admin. */
export interface CuentaInscrita {
  id: string;
  banco: string;
  tipo_cuenta: string;
  titular: string;
  nit_titular: string | null;
  ultimos_digitos: string;
  numero_cuenta: string | null;
  estado: EstadoCuenta;
  principal: boolean;
  motivo_rechazo: string | null;
  certificacion_archivo_id: string | null;
  certificacion_fecha: string | null;
  verificada: boolean;
  verificada_en: string | null;
  creada_en: string | null;
  creada_por?: string | null;
}

export interface CambioDeCuenta {
  id: string;
  accion: string;
  quien: string | null;
  antes: string | null;
  despues: string | null;
  nota: string | null;
  ip: string | null;
  dispositivo: string | null;
  fecha: string;
}

export interface PanelCuentas {
  cuentas: CuentaInscrita[];
  historial: CambioDeCuenta[];
  bancos: string[];
  nit: string | null;
  titular: string;
}

export interface CuentaPorRevisar extends CuentaInscrita {
  empresa: { id: string; nombre: string; nit: string | null; es_prueba: boolean };
  nit_coincide: boolean;
  reemplaza: string | null;
}

export interface DatosCuenta {
  banco: string;
  otro_banco?: string | null;
  tipo_cuenta: string;
  titular: string;
  nit_titular: string;
  numero_cuenta: string;
  numero_cuenta_repetido: string;
  certificacion_archivo_id: string;
  certificacion_fecha: string;
  reemplaza: boolean;
}

/** A dónde salió el código, ya enmascarado. */
export interface CodigoEnviado {
  correo: string;
  whatsapp: string | null;
  vence_en: string;
  reenviar_en_segundos: number;
}

export interface CambioPorDetener {
  cuenta: string;
  detenida: boolean;
  se_puede_detener: boolean;
}

export interface PanelCuentaZarpi {
  cuenta: CuentaPagoZarpi | null;
  pendiente: (CuentaPagoZarpi & { activa_desde: string }) | null;
  historial: CambioDeCuenta[];
  bancos: string[];
}

export interface DatosCuentaZarpi extends CuentaPagoZarpi {
  otro_banco?: string | null;
  numero_cuenta_repetido: string;
  password: string;
}

const ADMIN_ZARPI = "/comisiones/admin/cuenta-pago";

export const cuentasService = {
  panel: () => apiRequest<PanelCuentas>("/importadores/cuentas"),
  pedirCodigo: (datos: DatosCuenta) => apiRequest<CodigoEnviado>("/importadores/cuentas/codigo", { method: "POST", body: datos }),
  inscribir: (datos: DatosCuenta, codigo: string) =>
    apiRequest<CuentaInscrita>("/importadores/cuentas", { method: "POST", body: { ...datos, codigo } }),
  usarComoPrincipal: (id: string) => apiRequest<unknown>(`/importadores/cuentas/${encodeURIComponent(id)}/principal`, { method: "PUT" }),
  consultarCambio: (token: string) =>
    apiRequest<CambioPorDetener>("/importadores/cuentas/detener/consultar", { method: "POST", body: { token } }),
  detenerCambio: (token: string) => apiRequest<CambioPorDetener>("/importadores/cuentas/detener", { method: "POST", body: { token } }),

  // Admin
  porRevisar: (estado: EstadoCuenta) => apiRequest<CuentaPorRevisar[]>(`/admin/cuentas-bancarias?estado=${estado}`),
  aprobar: (id: string) => apiRequest<CuentaInscrita>(`/admin/cuentas-bancarias/${encodeURIComponent(id)}/aprobar`, { method: "POST" }),
  rechazar: (id: string, motivo: string) =>
    apiRequest<CuentaInscrita>(`/admin/cuentas-bancarias/${encodeURIComponent(id)}/rechazar`, { method: "POST", body: { motivo } }),
  historialDe: (importadorId: string) => apiRequest<CambioDeCuenta[]>(`/admin/importadores/${encodeURIComponent(importadorId)}/historial-cuentas`),

  panelZarpi: () => apiRequest<PanelCuentaZarpi>(ADMIN_ZARPI),
  codigoZarpi: (datos: DatosCuentaZarpi) => apiRequest<CodigoEnviado>(`${ADMIN_ZARPI}/codigo`, { method: "POST", body: datos }),
  cambiarZarpi: (datos: DatosCuentaZarpi, codigo: string, nota: string) =>
    apiRequest<PanelCuentaZarpi>(ADMIN_ZARPI, { method: "PUT", body: { ...datos, codigo, nota } }),
  cancelarZarpi: () => apiRequest<PanelCuentaZarpi>(`${ADMIN_ZARPI}/pendiente`, { method: "DELETE" }),
};
