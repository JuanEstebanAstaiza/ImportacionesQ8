import { apiRequest } from "@/services/api-client";

/**
 * Juntar operaciones (bloque 1, punto 7): la importadora propone juntar operaciones
 * aceptadas del mismo comprador antes del anticipo y el comprador confirma.
 * Ver backend/services/juntar_operaciones.py.
 */

export interface OperacionResumida {
  id: string;
  codigo: string;
  cotizacion_id: string;
  cotizacion_codigo: string;
  producto: string | null;
  total_cop: number | null;
  fecha: string | null;
}

export interface OperacionCandidata extends OperacionResumida {
  se_puede: boolean;
  /** Por qué no se puede juntar («ORD-X ya tiene el anticipo pagado…»). */
  motivo: string | null;
}

export interface GrupoCandidatas {
  solicitante_id: string;
  comprador: string | null;
  ordenes: OperacionCandidata[];
}

export interface VistaPreviaUnion {
  lineas: Array<{ nombre: string; cantidad: number; total_cop: number }>;
  total_cop: number;
  anticipo_pct: number | null;
  anticipo_cop: number | null;
  tiempo: string;
  cajas: number | null;
  m3_total: number | null;
}

export type EstadoUnion = "pendiente" | "confirmada" | "rechazada" | "retirada";

export interface UnionOperacion {
  id: string;
  estado: EstadoUnion;
  orden_base_id: string;
  ordenes: OperacionResumida[];
  vista_previa: VistaPreviaUnion | null;
  empresa: string | null;
  comprador: string | null;
  motivo: string | null;
  fecha_creacion: string | null;
  respondida_en: string | null;
}

export const juntarService = {
  candidatas: () => apiRequest<{ grupos: GrupoCandidatas[]; uniones: UnionOperacion[] }>("/ordenes/juntar/candidatas"),
  proponer: (ordenIds: string[]) =>
    apiRequest<UnionOperacion>("/ordenes/juntar", { method: "POST", body: { orden_ids: ordenIds } }),
  retirar: (id: string) => apiRequest<UnionOperacion>(`/ordenes/juntar/${id}/retirar`, { method: "POST" }),
  pendientes: () => apiRequest<UnionOperacion[]>("/ordenes/juntar/pendientes"),
  confirmar: (id: string) =>
    apiRequest<UnionOperacion & { orden_id: string }>(`/ordenes/juntar/${id}/confirmar`, { method: "POST" }),
  rechazar: (id: string, motivo?: string) =>
    apiRequest<UnionOperacion>(`/ordenes/juntar/${id}/rechazar`, { method: "POST", body: { motivo: motivo || null } }),
  unidasA: (ordenId: string) => apiRequest<OperacionResumida[]>(`/ordenes/juntar/de/${ordenId}`),
};

export const ESTADO_UNION: Record<EstadoUnion, string> = {
  pendiente: "Esperando al comprador",
  confirmada: "Juntadas",
  rechazada: "El comprador dijo que no",
  retirada: "Retirada",
};
