import type { ReactNode } from "react";

import type { Screen } from "@/app/rutas";
import { PantallaPortal } from "@shared/layout/PantallaPortal";
import type { SidebarCtrl } from "@/types/portal";
import type { UserRole } from "@/types/roles";
import type { PrefillSolicitud } from "@apps/importaciones/features/tendencias/prefill";
import { MisSolicitudes } from "@apps/importaciones/flujo/pantallas/comprador/MisSolicitudes";
import { NuevaSolicitud } from "@apps/importaciones/flujo/pantallas/comprador/NuevaSolicitud";
import { DetalleSolicitud } from "@apps/importaciones/flujo/pantallas/comprador/DetalleSolicitud";
import { PropuestaCompleta } from "@apps/importaciones/flujo/pantallas/comprador/PropuestaCompleta";
import { PorCotizar } from "@apps/importaciones/flujo/pantallas/importadora/PorCotizar";
import { DetalleParaCotizar } from "@apps/importaciones/flujo/pantallas/importadora/DetalleParaCotizar";
import { NuevaPropuesta } from "@apps/importaciones/flujo/pantallas/importadora/NuevaPropuesta";
import { TeEligieron } from "@apps/importaciones/flujo/pantallas/importadora/TeEligieron";
import { MiCuentaZarpi } from "@apps/importaciones/flujo/pantallas/importadora/MiCuentaZarpi";
import { ConexionPantalla } from "@apps/importaciones/flujo/pantallas/comun/ConexionPantalla";
import { OperacionPantalla } from "@apps/importaciones/flujo/pantallas/comun/OperacionPantalla";
import { RevisionSolicitudes } from "@apps/importaciones/flujo/pantallas/admin/RevisionSolicitudes";
import { ComisionAdmin } from "@apps/importaciones/flujo/pantallas/admin/ComisionAdmin";
import { ParametrosImportacion } from "@apps/importaciones/flujo/pantallas/admin/ParametrosImportacion";

const TITULOS: Partial<Record<Screen, string>> = {
  "imf-solicitudes": "Mis solicitudes",
  "imf-nueva": "Nueva solicitud",
  "imf-solicitud": "Solicitud",
  "imf-propuesta": "Propuesta",
  "imf-por-cotizar": "Por cotizar",
  "imf-cotizar-detalle": "Solicitud",
  "imf-cotizar": "Nueva propuesta",
  "imf-te-eligieron": "Te eligieron",
  "imf-mi-cuenta": "Mi cuenta con Zarpi",
  "imf-conexion": "Conexión",
  "imf-operacion": "Operación",
  "imf-admin-revision": "Importación · Solicitudes por revisar",
  "imf-admin-comision": "Importación · Comisión",
  "imf-admin-parametros": "Importación · Parámetros",
};

export interface FlujoRouterProps {
  screen: Screen;
  sb: SidebarCtrl;
  /** Identificador de la URL: solicitud, propuesta u operación según la pantalla. */
  idRuta: string;
  navegar: (screen: Screen, id?: string) => void;
  rol: UserRole | "admin";
  /** Producto que viene de Tendencias o de un catálogo para precargar la solicitud nueva. */
  prefill?: PrefillSolicitud;
  /** Perfil público de una importadora (pantalla de siempre). */
  onVerEmpresa: (importadorId: string) => void;
  /** Abre la bandeja de chats (el chat existe solo desde la Conexión). */
  onChat: () => void;
  /** Calificar a la importadora al recibir (reseñas de siempre). */
  onCalificar?: () => void;
}

/**
 * Pantallas del flujo de Importación de punta a punta. App.tsx solo delega
 * aquí; el estado vive en react-query (`useFlujo.ts`).
 */
export function FlujoRouter({ screen, sb, idRuta, navegar, rol, prefill, onVerEmpresa, onChat, onCalificar }: FlujoRouterProps) {
  const esComprador = rol === "solicitante";
  const esDueño = rol === "importadora";
  const esEmpresa = rol === "importadora" || rol === "asesor";
  const inicio: Screen = esEmpresa ? "imf-por-cotizar" : rol === "admin" || rol === "soporte" ? "imf-admin-revision" : "imf-solicitudes";

  const abrirSolicitud = (id: string) => navegar(esEmpresa ? "imf-cotizar-detalle" : "imf-solicitud", id);

  const vistas: Partial<Record<Screen, ReactNode>> = {
    "imf-solicitudes": (
      <MisSolicitudes
        onNueva={() => navegar("imf-nueva")}
        onAbrir={(id) => navegar("imf-solicitud", id)}
        onVerEmpresa={onVerEmpresa}
        onSolicitarA={(id) => navegar("imf-nueva", id)}
      />
    ),
    "imf-nueva": (
      <NuevaSolicitud
        key={idRuta || "nueva"}
        importadorId={idRuta || undefined}
        prefill={prefill}
        onCreada={(id) => navegar("imf-solicitud", id)}
        onCancelar={() => navegar("imf-solicitudes")}
      />
    ),
    "imf-solicitud": (
      <DetalleSolicitud
        key={idRuta}
        cotizacionId={idRuta}
        onVerPropuesta={(id) => navegar("imf-propuesta", id)}
        onConexion={(id) => navegar("imf-conexion", id)}
        onOperacion={(id) => navegar("imf-operacion", id)}
        onNueva={() => navegar("imf-nueva")}
      />
    ),
    "imf-propuesta": <PropuestaCompleta key={idRuta} propuestaId={idRuta} onVolver={abrirSolicitud} />,
    "imf-por-cotizar": (
      <PorCotizar
        onAbrir={(id) => navegar("imf-cotizar-detalle", id)}
        onCotizar={(id) => navegar("imf-cotizar", id)}
        onTeEligieron={() => navegar("imf-te-eligieron")}
      />
    ),
    "imf-cotizar-detalle": (
      <DetalleParaCotizar
        key={idRuta}
        cotizacionId={idRuta}
        onCotizar={(id) => navegar("imf-cotizar", id)}
        onVolver={() => navegar("imf-por-cotizar")}
        onConexion={(id) => navegar("imf-conexion", id)}
        onOperacion={(id) => navegar("imf-operacion", id)}
      />
    ),
    "imf-cotizar": (
      <NuevaPropuesta
        key={idRuta}
        cotizacionId={idRuta}
        esDueño={esDueño}
        onListo={(id) => navegar("imf-cotizar-detalle", id)}
        onVolver={() => navegar("imf-cotizar-detalle", idRuta)}
      />
    ),
    "imf-te-eligieron": (
      <TeEligieron
        esDueño={esDueño}
        onConexion={(id) => navegar("imf-conexion", id)}
        onMiCuenta={() => navegar("imf-mi-cuenta")}
        onVerSolicitud={(id) => navegar("imf-cotizar-detalle", id)}
      />
    ),
    "imf-mi-cuenta": <MiCuentaZarpi onOperacion={(id) => navegar("imf-operacion", id)} />,
    "imf-conexion": (
      <ConexionPantalla
        key={idRuta}
        cotizacionId={idRuta}
        esComprador={esComprador}
        onOperacion={(id) => navegar("imf-operacion", id)}
        onChat={onChat}
      />
    ),
    "imf-operacion": (
      <OperacionPantalla
        key={idRuta}
        ordenId={idRuta}
        esComprador={esComprador}
        soloLectura={rol === "admin" || rol === "soporte"}
        onConexion={(id) => navegar("imf-conexion", id)}
        onCalificar={onCalificar}
      />
    ),
    "imf-admin-revision": (
      <RevisionSolicitudes cotizacionId={idRuta || undefined} onAbrir={(id) => navegar("imf-admin-revision", id)} />
    ),
    "imf-admin-comision": <ComisionAdmin />,
    "imf-admin-parametros": <ParametrosImportacion />,
  };

  const vista = vistas[screen];
  if (!vista) return null;

  // El menú marca la sección de la que cuelga cada detalle.
  const activo: Screen = (
    {
      "imf-nueva": "imf-solicitudes",
      "imf-solicitud": "imf-solicitudes",
      "imf-propuesta": "imf-solicitudes",
      "imf-cotizar-detalle": "imf-por-cotizar",
      "imf-cotizar": "imf-por-cotizar",
      "imf-conexion": inicio,
      "imf-operacion": "orders",
    } as Partial<Record<Screen, Screen>>
  )[screen] ?? screen;
  const padre = activo !== screen && TITULOS[activo]
    ? { label: TITULOS[activo] as string, onClick: () => navegar(activo) }
    : undefined;
  return (
    <PantallaPortal sb={sb} active={activo} titulo={TITULOS[screen] ?? "Importación"} padre={padre}>
      {vista}
    </PantallaPortal>
  );
}
