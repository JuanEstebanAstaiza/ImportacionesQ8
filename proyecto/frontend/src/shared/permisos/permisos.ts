import { createContext, useContext } from "react";

import type { Screen } from "@/app/rutas";

/**
 * Qué puede hacer cada persona del equipo de una importadora.
 *
 * El backend decide en cada petición (`services/permisos_empresa.py`); aquí solo
 * se esconde lo que esa persona no puede usar. `/usuarios/me` trae la lista.
 */
export type AccionEmpresa =
  | "ver_solicitudes" | "propuestas" | "confirmar_eleccion" | "operar" | "chat"
  | "ver_pagos" | "aceptar_cambios" | "cerrar" | "empresa";

export const ACCIONES_EMPRESA: AccionEmpresa[] = [
  "ver_solicitudes", "propuestas", "confirmar_eleccion", "operar", "chat", "ver_pagos", "aceptar_cambios", "cerrar", "empresa",
];

export type RolEquipo = "administrador" | "cotizador" | "operaciones" | "lectura";

export const ROLES_EQUIPO: { clave: RolEquipo; nombre: string; detalle: string }[] = [
  { clave: "cotizador", nombre: "Cotizador", detalle: "Ve solicitudes y envía propuestas" },
  { clave: "operaciones", nombre: "Operaciones", detalle: "Sube etapas, fotos y documentos" },
  { clave: "lectura", nombre: "Solo lectura", detalle: "Ve todo, no cambia nada" },
  { clave: "administrador", nombre: "Administrador", detalle: "Todo, incluidos la cuenta y el equipo" },
];

export const nombreRol = (rol: string) => ROLES_EQUIPO.find((r) => r.clave === rol)?.nombre ?? rol;

/** Lo que pide cada pantalla a una cuenta de importadora. Sin entrada, la ve cualquiera del equipo. */
const PERMISO_DE_PANTALLA: Partial<Record<Screen, AccionEmpresa>> = {
  "imp-profile": "empresa",
  "imp-expediente": "empresa",
  "imp-cuentas": "empresa",
  "imp-cuenta-nueva": "empresa",
  "imp-advisors": "empresa",
  "imp-zarpi-account": "empresa",
  "courses": "empresa",
  "imp-quotes": "ver_solicitudes",
  // Todos leen la propuesta enviada; la pantalla solo deja cotizar a quien tiene «propuestas».
  "create-response": "ver_solicitudes",
  "chats": "chat",
  "liq-publicar": "operar",
  "liq-activar": "operar",
  "maq-solicitar": "operar",
};

export function pantallaPermitida(pantalla: Screen, permisos: readonly string[]): boolean {
  const accion = PERMISO_DE_PANTALLA[pantalla];
  return !accion || permisos.includes(accion);
}

/**
 * Permisos de quien tiene la sesión: los de su rol en la importadora, o `null`
 * si la cuenta no es de una importadora (comprador, admin…).
 */
export const PermisosContext = createContext<readonly string[] | null>(null);

/** ¿Esta persona del equipo puede hacer `accion`? Siempre `false` fuera de una importadora. */
export function usePuede(): (accion: AccionEmpresa) => boolean {
  const permisos = useContext(PermisosContext);
  return (accion) => Boolean(permisos?.includes(accion));
}
