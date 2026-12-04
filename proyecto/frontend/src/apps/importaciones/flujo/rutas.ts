import type { Ruta } from "@/app/rutas";

/**
 * Pantallas del flujo de Importación (documento «Flujos en pantallas», sección 1).
 * Prefijo `imf-`: App.tsx las delega todas a `FlujoRouter`.
 *
 *  Comprador:   C0 imf-solicitudes · C1 imf-nueva · C2/C3/C5 imf-solicitud · C4 imf-propuesta
 *  Importadora: I1 imf-por-cotizar · I2 imf-cotizar-detalle · I3 imf-cotizar · I4 imf-te-eligieron · I5 imf-mi-cuenta
 *  Ambos:       C6 imf-conexion (id de la solicitud) · O1 imf-operacion (id de la operación)
 *  Equipo:      Z1 imf-admin-revision · imf-admin-comision · imf-admin-parametros
 */
export type ScreenFlujo =
  | "imf-solicitudes"
  | "imf-nueva"
  | "imf-solicitud"
  | "imf-propuesta"
  | "imf-por-cotizar"
  | "imf-cotizar-detalle"
  | "imf-cotizar"
  | "imf-te-eligieron"
  | "imf-mi-cuenta"
  | "imf-conexion"
  | "imf-operacion"
  | "imf-admin-revision"
  | "imf-admin-comision"
  | "imf-admin-parametros";

/** Las rutas fijas van antes que las de parámetro. */
export const RUTAS_FLUJO: Ruta[] = [
  { screen: "imf-solicitudes", path: "/solicitudes" },
  { screen: "imf-nueva", path: "/solicitudes/nueva" },
  { screen: "imf-solicitud", path: "/solicitudes", param: "solicitud" },
  { screen: "imf-propuesta", path: "/propuestas", param: "propuesta" },
  { screen: "imf-por-cotizar", path: "/empresa/solicitudes" },
  { screen: "imf-te-eligieron", path: "/empresa/te-eligieron" },
  { screen: "imf-mi-cuenta", path: "/empresa/mi-cuenta" },
  { screen: "imf-cotizar-detalle", path: "/empresa/solicitudes", param: "solicitud" },
  { screen: "imf-cotizar", path: "/empresa/propuesta", param: "solicitud" },
  { screen: "imf-conexion", path: "/conexion", param: "solicitud" },
  { screen: "imf-operacion", path: "/operaciones", param: "operacion" },
  { screen: "imf-admin-revision", path: "/admin/importacion/revision" },
  { screen: "imf-admin-revision", path: "/admin/importacion/revision", param: "solicitud" },
  { screen: "imf-admin-comision", path: "/admin/importacion/comision" },
  { screen: "imf-admin-parametros", path: "/admin/importacion/parametros" },
];
