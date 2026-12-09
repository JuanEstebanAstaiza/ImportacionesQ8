import { apiRequest } from "@/services/api-client";

/**
 * Plazos, cupos y opciones del flujo de Importación que el admin edita sin
 * desplegar. Ver backend/services/parametros_importacion.py: allí están los
 * valores por defecto y los rangos; el servidor valida todo antes de guardar.
 */

export interface ParametroNumero {
  clave: string;
  etiqueta: string;
  ayuda: string;
  grupo: string;
  sufijo: string;
  min: number;
  max: number;
  defecto: number;
}

export interface ParametroLista {
  clave: string;
  etiqueta: string;
  ayuda: string;
  max_items: number;
  max_largo: number;
  defecto: string[];
}

/** Interruptor sí/no (p. ej. `cerrar_cupo_al_elegir`, la decisión J). */
export interface ParametroSiNo {
  clave: string;
  etiqueta: string;
  ayuda: string;
  grupo: string;
  defecto: boolean;
}

export interface CambioParametro {
  clave: string;
  anterior: string;
  nuevo: string;
  autor: string | null;
  fecha: string | null;
}

export type ValoresParametros = Record<string, number | string[] | boolean>;

export interface ParametrosImportacion {
  valores: ValoresParametros;
  numeros: ParametroNumero[];
  listas: ParametroLista[];
  sino: ParametroSiNo[];
  cambios: CambioParametro[];
}

export const parametrosImportacionService = {
  ver: () => apiRequest<ParametrosImportacion>("/admin/parametros-importacion"),
  /** Solo los campos que cambiaron. */
  guardar: (cambios: ValoresParametros) =>
    apiRequest<ParametrosImportacion>("/admin/parametros-importacion", { method: "PUT", body: cambios }),
};
