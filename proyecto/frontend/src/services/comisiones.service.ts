import { apiRequest } from "@/services/api-client";

export interface ComisionTramo {
  tramo: string;
  desde_cop?: number;
  hasta_cop?: number | null;
  base_cop: number;
  tasa_pct: number;
  comision_cop: number;
}

/** Un tramo de la configuración: tasa sobre la parte del subtotal hasta `hasta_cop` (null = sin tope). */
export interface TramoConfig {
  hasta_cop: number | null;
  tasa_pct: number;
}

export interface CambioConfigComision {
  id: string;
  fecha: string;
  usuario_id: string;
  usuario_nombre: string | null;
  tramos: TramoConfig[];
  iva_pct: number;
  tramos_anteriores: TramoConfig[] | null;
  iva_pct_anterior: number | null;
  nota: string | null;
}

export interface ConfiguracionComision {
  tramos: TramoConfig[];
  iva_pct: number;
  por_defecto: { tramos: TramoConfig[]; iva_pct: number };
  accesos_rapidos: Array<{ clave: string; nombre: string; tramos: TramoConfig[] }>;
  gratuidad_activa: boolean;
  historial: CambioConfigComision[];
}

export interface SimulacionComision {
  subtotal_cop: number;
  base_comision_cop: number;
  tramos: ComisionTramo[];
  iva_pct: number;
  iva_total_cop: number;
  total_cop: number;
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
  /** Null cuando se causó al pasar la etapa con los pagos apagados (sin comprobante). */
  comprobante_id: string | null;
  hito_pago_id?: string | null;
  /** Etapa que dejó la operación cuando se causó sin comprobante. */
  etapa?: string | null;
  monto_recaudado_cop: number;
  base_comision_cop: number;
  iva_cop: number;
  total_cop: number;
  vence_en: string;
  estado: string;
  factura_estado: string;
  pagada_en: string | null;
  referencia_pago: string | null;
  /** «COM-…»: la referencia que la importadora escribe al transferir a Zarpi. */
  referencia?: string;
  /** Último comprobante que la importadora envió por esta fracción. */
  comprobante_enviado?: { fecha: string; archivo: { id: string; nombre: string | null; url: string } } | null;
  objeciones: ObjecionComision[];
}

/** Cuenta de Zarpi a la que la importadora paga la comisión (la configura el admin). */
export interface CuentaPagoZarpi {
  banco: string;
  tipo_cuenta: "ahorros" | "corriente";
  titular: string;
  numero_cuenta: string;
  nit?: string | null;
  instrucciones?: string | null;
  /** Link de cobro de ePayco (https), para pagar sin transferencia. */
  link_epayco?: string | null;
}

/** Lo que el panel de la empresa avisa: comisión vencida o por vencer en los próximos días. */
export interface AvisoComision {
  vencida: boolean;
  cantidad: number;
  total_cop: number;
  vence_en: string;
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
  /** Solo en el panel admin: una de las partes es una cuenta de prueba. */
  es_prueba?: boolean;
}

export const comisionesService = {
  configuracion: () => apiRequest<ConfiguracionComision>("/comisiones/admin/configuracion"),
  guardarConfiguracion: (datos: { tramos: TramoConfig[]; iva_pct: number; nota?: string }) =>
    apiRequest<ConfiguracionComision>("/comisiones/admin/configuracion", { method: "PUT", body: datos }),
  simular: (datos: { subtotal_cop: number; tramos?: TramoConfig[]; iva_pct?: number }) =>
    apiRequest<SimulacionComision>("/comisiones/admin/simular", { method: "POST", body: datos }),
  miCuenta: () => apiRequest<ComisionOrden[]>("/comisiones/mi-cuenta"),
  aviso: () => apiRequest<{ aviso: AvisoComision | null }>("/comisiones/aviso"),
  cuentaPago: () => apiRequest<{ cuenta: CuentaPagoZarpi | null }>("/comisiones/cuenta-pago"),
  guardarCuentaPago: (cuenta: CuentaPagoZarpi) =>
    apiRequest<{ cuenta: CuentaPagoZarpi }>("/comisiones/admin/cuenta-pago", { method: "PUT", body: cuenta }),
  enviarComprobante: (fraccionId: string, archivoId: string) =>
    apiRequest<{ id: string; referencia: string }>(`/comisiones/fracciones/${fraccionId}/comprobante`, {
      method: "POST",
      body: { archivo_id: archivoId },
    }),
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
