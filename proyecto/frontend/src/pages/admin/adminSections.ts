import type { Screen } from "@/app/rutas";

export const ADMIN_SECTION_BY_SCREEN = {
  "admin-dashboard": "metricas", "admin-comisiones": "comisiones", "admin-empresas": "empresas", "admin-usuarios": "usuarios",
  "admin-cotizantes": "cotizantes", "admin-soporte": "soporte", "admin-certificaciones": "certificaciones",
  "admin-respaldos": "respaldos", "admin-asignacion": "asignacion", "admin-landing": "landing",
  "admin-correos": "correos", "admin-tendencias": "tendencias", "admin-tendencias-aprobacion": "tendencias-aprobacion",
} as const;
export type AdminScreen = keyof typeof ADMIN_SECTION_BY_SCREEN;

export function isAdminScreen(screen: Screen) {
  return screen in ADMIN_SECTION_BY_SCREEN;
}
