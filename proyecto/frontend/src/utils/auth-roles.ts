export type AppUserRole = "solicitante" | "importadora" | "admin" | "soporte" | "designer" | "maquiladora";

function normalizeRole(role: string): string {
  return role
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

export function mapBackendRoleToAppRole(role: string | null | undefined): AppUserRole | null {
  if (!role) {
    return null;
  }

  const normalizedRole = normalizeRole(role);

  if (normalizedRole === "importador" || normalizedRole === "importadora" || normalizedRole === "asesor") {
    // El equipo de la importadora usa sus mismas pantallas, filtradas por permisos (shared/permisos).
    return "importadora";
  }

  if (
    normalizedRole === "admin"
    || normalizedRole === "administrador"
    || normalizedRole === "superadmin"
    || normalizedRole === "admin_role"
  ) {
    return "admin";
  }

  if (
    normalizedRole === "solicitante"
    // Equipo de atención al cliente: personal de la plataforma, pero sin las
    // facultades de administración.
    || normalizedRole === "soporte"
    // Diseño: pone portadas e imágenes a Tendencias. Interno, sin administración.
    || normalizedRole === "designer"
    // Maquiladora de Zarpi Maquilas (dueño o colaborador).
    || normalizedRole === "maquiladora"
  ) {
    return normalizedRole;
  }

  return null;
}
