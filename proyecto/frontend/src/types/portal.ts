import { ComponentPropsWithoutRef } from "react";

export type { UserRole } from "@/types/roles";

export interface PortalUser {
  name: string;
  company: string;
  initials: string;
}

export interface CompanyAdvisor {
  id: string;
  name: string;
  role: string;
  email: string;
  phone: string;
  initials: string;
  color: string;
  status: "activo" | "inactivo" | "ausente";
  availability: "alta" | "media" | "baja";
  activeQuotes: number;
  avgResponse: string;
  joinDate: string;
}

export interface AppNotification {
  id: string;
  type: "response" | "message" | "status" | "order" | "document" | "advisor" | "update";
  title: string;
  body: string;
  date: string;
  read: boolean;
}

export interface AvailableQuote {
  id: string;
  code: string;
  product: string;
  category: string;
  country: string;
  createdAgo: string;
  priority: "alta" | "media" | "baja";
  claimedBy?: string;
}

export type NavItem = {
  icon: React.FC<{ className?: string }>;
  label: string;
  key: string;
};

export interface SidebarCtrl {
  active: string;
  onNav: (key: string) => void;
  pinned: boolean;
  onToggle: () => void;
  navItems: NavItem[];
  onNotif?: () => void;
  notifCount?: number;
  suiteNotificationCounts?: Record<string, number>;
  onChat?: () => void;
  chatCount?: number;
  onHelp?: () => void;
  showHelp?: boolean;
  /** Abre el formulario para pedir soporte técnico al equipo de la plataforma. */
  onSoporte?: () => void;
  showSoporte?: boolean;
  /**
   * Canal interno del equipo de la plataforma (administración ↔ soporte).
   * Sustituye al botón de soporte para esas cuentas: un agente no se abre un
   * ticket a sí mismo, pero sí necesita coordinarse con el resto del equipo.
   */
  onCanalEquipo?: () => void;
  showCanalEquipo?: boolean;
  profileSubtitle?: string;
  profilePhotoUrl?: string | null;
  /**
   * Productos de la suite a los que entra esta cuenta (ver shared/suite/suite.ts) y el
   * que se está usando. Con más de uno, el logo del sidebar es el selector.
   */
  productos?: { clave: string; nombre: string; descripcion: string; /** Vista pública apagada: en gris, no abre. */ bloqueado?: boolean }[];
  producto?: string;
  onProducto?: (clave: string) => void;
  onLogout?: () => void;
  onLogoutAll?: () => void;
  onProfile?: () => void;
  cotizacionesGratisLanzamiento?: boolean;
}