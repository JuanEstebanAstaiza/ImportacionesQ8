import { apiRequest } from "@/services/api-client";

export interface ComisionTramo {
  tramo: string;
  base_cop: number;
  tasa_pct: number;
  comision_cop: number;
}

export interface ObjecionComision {
  id: string;
  motivo: string;
  estado: string;
  creada_en: string;
  resolucion: string | null;
  resuelta_en: string | null;
  soporte: { id: string; nombre: string | null; url: string };
  creada_por?: string;
  resuelta_por?: string | null;
}

export interface FraccionComision {
  id: string;
  comprobante_id: string;
  monto_recaudado_cop: number;
  base_comision_cop: number;
  iva_cop: number;
  total_cop: number;
  vence_en: string;
  estado: string;
  factura_estado: string;
  pagada_en: string | null;
  referencia_pago: string | null;
  objeciones: ObjecionComision[];
}

export interface ComisionOrden {
  id: string;
  orden_id: string;
  subtotal_cop: number;
  base_comision_cop: number;
  tramos: ComisionTramo[];
  iva_porcentaje: number;
  iva_total_cop: number;
  total_cop: number;
  factura_estado: string;
  fecha_causacion: string;
  fracciones: FraccionComision[];
  eventos: Array<{
    tipo: string;
    fecha: string;
    datos: Record<string, unknown>;
    actor_user_id?: string;
  }>;
  importador?: { id: string; nombre: string };
  estado_orden?: string;
}

export const comisionesService = {
  miCuenta: () => apiRequest<ComisionOrden[]>("/comisiones/mi-cuenta"),
  paraAdmin: () => apiRequest<ComisionOrden[]>("/comisiones/admin"),
  objetar: (fraccionId: string, datos: { motivo: string; archivo_id: string }) =>
    apiRequest<{ id: string; estado: string }>(`/comisiones/fracciones/${fraccionId}/objeciones`, {
      method: "POST",
      body: datos,
    }),
  registrarPago: (fraccionId: string, referencia?: string) =>
    apiRequest<{ id: string; estado: string; pagada_en: string }>(`/comisiones/admin/fracciones/${fraccionId}/pago`, {
      method: "POST",
      body: { referencia },
    }),
  resolverObjecion: (objecionId: string, resolucion: string) =>
    apiRequest<{ id: string; estado: string; resuelta_en: string }>(`/comisiones/admin/objeciones/${objecionId}/resolver`, {
      method: "POST",
      body: { resolucion },
    }),
};
