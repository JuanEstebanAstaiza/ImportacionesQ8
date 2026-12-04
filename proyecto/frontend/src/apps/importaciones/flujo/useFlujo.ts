import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { flujoService } from "@apps/importaciones/flujo/servicio";

/**
 * Datos del flujo de Importación con react-query: cada pantalla pide lo suyo y
 * tras cada acción se invalida todo el módulo (`claves.todo`), sin pasar estado
 * por App.tsx. Las mutaciones se crean en cada pantalla con `useAccion`.
 */

export const claves = {
  todo: ["importacion"] as const,
  parametros: ["importacion", "parametros"] as const,
  misSolicitudes: ["importacion", "mis-solicitudes"] as const,
  solicitud: (id: string) => ["importacion", "solicitud", id] as const,
  propuestas: (id: string) => ["importacion", "propuestas", id] as const,
  propuesta: (id: string) => ["importacion", "propuesta", id] as const,
  versiones: (id: string) => ["importacion", "versiones", id] as const,
  porCotizar: ["importacion", "por-cotizar"] as const,
  formulario: (id: string) => ["importacion", "formulario", id] as const,
  teEligieron: ["importacion", "te-eligieron"] as const,
  conexion: (id: string) => ["importacion", "conexion", id] as const,
  cuenta: ["importacion", "cuenta-registrada"] as const,
  operacion: (id: string) => ["importacion", "operacion", id] as const,
  miCuenta: ["importacion", "mi-cuenta"] as const,
  cola: ["importacion", "admin", "cola"] as const,
  historial: (id: string) => ["importacion", "admin", "historial", id] as const,
  parametrosAdmin: ["importacion", "admin", "parametros"] as const,
  configComision: ["importacion", "admin", "comision"] as const,
  comisionesAdmin: ["importacion", "admin", "comisiones"] as const,
};

export const useParametros = () =>
  useQuery({ queryKey: claves.parametros, queryFn: flujoService.parametros, staleTime: 5 * 60_000 });

export const useMisSolicitudes = () =>
  useQuery({ queryKey: claves.misSolicitudes, queryFn: flujoService.misSolicitudes, refetchInterval: 60_000 });

export const useSolicitud = (id: string) =>
  useQuery({ queryKey: claves.solicitud(id), queryFn: () => flujoService.solicitud(id), enabled: Boolean(id), refetchInterval: 60_000 });

export const usePropuestas = (cotizacionId: string, habilitado = true) =>
  useQuery({
    queryKey: claves.propuestas(cotizacionId),
    queryFn: () => flujoService.propuestas(cotizacionId),
    enabled: Boolean(cotizacionId) && habilitado,
  });

export const usePropuesta = (propuestaId: string) =>
  useQuery({ queryKey: claves.propuesta(propuestaId), queryFn: () => flujoService.propuesta(propuestaId), enabled: Boolean(propuestaId) });

export const useVersiones = (propuestaId: string, habilitado = true) =>
  useQuery({
    queryKey: claves.versiones(propuestaId),
    queryFn: () => flujoService.versiones(propuestaId),
    enabled: Boolean(propuestaId) && habilitado,
  });

export const usePorCotizar = () =>
  useQuery({ queryKey: claves.porCotizar, queryFn: flujoService.porCotizar, refetchInterval: 60_000 });

export const useFormularioPropuesta = (cotizacionId: string) =>
  useQuery({
    queryKey: claves.formulario(cotizacionId),
    queryFn: () => flujoService.formularioPropuesta(cotizacionId),
    enabled: Boolean(cotizacionId),
    // No refrescar mientras se escribe: pisaría lo que lleva el formulario.
    refetchOnWindowFocus: false,
  });

export const useTeEligieron = () =>
  useQuery({ queryKey: claves.teEligieron, queryFn: flujoService.teEligieron, refetchInterval: 60_000 });

export const useConexion = (cotizacionId: string) =>
  useQuery({ queryKey: claves.conexion(cotizacionId), queryFn: () => flujoService.conexion(cotizacionId), enabled: Boolean(cotizacionId), retry: false });

export const useCuentaRegistrada = (habilitado = true) =>
  useQuery({ queryKey: claves.cuenta, queryFn: flujoService.cuentaRegistrada, enabled: habilitado });

export const useOperacion = (ordenId: string) =>
  useQuery({ queryKey: claves.operacion(ordenId), queryFn: () => flujoService.operacion(ordenId), enabled: Boolean(ordenId), refetchInterval: 30_000 });

export const useMiCuenta = () => useQuery({ queryKey: claves.miCuenta, queryFn: flujoService.miCuenta });

export const useColaRevision = () =>
  useQuery({ queryKey: claves.cola, queryFn: flujoService.colaRevision, refetchInterval: 60_000 });

export const useHistorial = (cotizacionId: string) =>
  useQuery({ queryKey: claves.historial(cotizacionId), queryFn: () => flujoService.historial(cotizacionId), enabled: Boolean(cotizacionId) });

export const useParametrosAdmin = () => useQuery({ queryKey: claves.parametrosAdmin, queryFn: flujoService.parametrosAdmin });

export const useConfigComision = () => useQuery({ queryKey: claves.configComision, queryFn: flujoService.configComision });

export const useComisionesAdmin = () => useQuery({ queryKey: claves.comisionesAdmin, queryFn: flujoService.comisionesAdmin });

/**
 * Mutación que, al terminar bien, invalida todo el flujo (listas, detalle,
 * contadores). El error llega como `ApiError` con el `detail` del backend en
 * `message`, listo para mostrarse tal cual.
 */
export function useAccion<A, R>(fn: (args: A) => Promise<R>, alTerminar?: (resultado: R, args: A) => void) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: async (resultado, args) => {
      await cliente.invalidateQueries({ queryKey: claves.todo });
      alTerminar?.(resultado, args);
    },
  });
}
