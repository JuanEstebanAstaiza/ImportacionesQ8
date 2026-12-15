export type HeaderSubtitleRole = "solicitante" | "importadora" | "admin" | "soporte" | "designer" | "maquiladora";

export interface ResolveHeaderSubtitleInput {
  role: HeaderSubtitleRole;
  importerCompanyName?: string | null;
  importerFallbackCompany: string;
  /** Roles del equipo («Cotizador, Operaciones»); sin ellos, «Empresa importadora». */
  rolesEquipo?: string;
}

export function resolveHeaderSubtitle(input: ResolveHeaderSubtitleInput): string {
  const {
    role,
    importerCompanyName,
    importerFallbackCompany,
    rolesEquipo,
  } = input;

  if (role === "importadora") {
    return `${importerCompanyName || importerFallbackCompany} · ${rolesEquipo || "Empresa importadora"}`;
  }

  if (role === "admin") {
    return "Administrador del sistema";
  }

  // Sin esta rama, un agente de soporte se veía rotulado como "Solicitante" en
  // su propia cabecera: el tipo ya contemplaba el rol, pero no había caso y
  // caía en el valor por defecto.
  if (role === "soporte") {
    return "Equipo de soporte de la plataforma";
  }

  if (role === "designer") {
    return "Equipo de diseño";
  }

  if (role === "maquiladora") {
    return "Maquila · Zarpi Maquilas";
  }

  return "Comprador";
}
