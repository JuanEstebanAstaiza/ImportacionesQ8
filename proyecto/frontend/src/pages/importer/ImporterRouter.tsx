import type { ReactNode } from "react";
import type { Screen } from "@/app/rutas";
import type { SidebarCtrl } from "@/types/portal";
import { ImporterDashboard } from "./ImporterDashboard";
import { ImporterCompanyProfileScreen } from "@apps/importaciones/features/importador/components/tabs/ImporterCompanyProfileScreen";
import { EquipoScreen } from "@apps/importaciones/features/equipo/EquipoScreen";
import { ImporterQuotesScreen } from "@apps/importaciones/features/importador/components/tabs/ImporterQuotesScreen";
import { PantallaPortal } from "@shared/layout/PantallaPortal";
import { CatalogosEmpresa } from "@apps/importaciones/features/catalogos/CatalogosEmpresa";
import { ComisionesImportadora } from "./ComisionesImportadora";
import { ImporterExpedienteScreen } from "./ImporterExpedienteScreen";
import { CuentasInscritasScreen, NuevaCuentaScreen } from "@apps/importaciones/features/importador/CuentasInscritas";
import { usePuede } from "@shared/permisos/permisos";
import { useImporterPortal } from "@/app/contexts/ImporterPortalContext";

export type ImporterRouterProps = { screen: Screen; sb: SidebarCtrl; quotes: any[]; advisors: any[]; chats: any[]; companyProfile: any; companyName: string; userRole: any; onSave: any; miId: string; onEquipoCambio: () => Promise<void>; openInternalChat: any; onRespond: any; openChat: any; onAssignAdvisor: any; proposalsByQuoteId: any; onConfirmProposal: any; onRechazada: any };

export function ImporterRouter({ screen, sb }: Pick<ImporterRouterProps, "screen" | "sb">) {
  const p = { ...useImporterPortal(), screen, sb };
  const puede = usePuede();
  const views: Record<string, ReactNode> = {
    "imp-profile": <ImporterCompanyProfileScreen sb={p.sb} company={p.companyProfile} onSave={p.onSave} />,
    "imp-expediente": <ImporterExpedienteScreen sb={p.sb} onEmpresaCambio={p.onEquipoCambio} />,
    "imp-cuentas": <CuentasInscritasScreen sb={p.sb} />,
    "imp-cuenta-nueva": <NuevaCuentaScreen sb={p.sb} />,
    "imp-advisors": <EquipoScreen sb={p.sb} miId={p.miId} onEquipoCambio={p.onEquipoCambio} onOpenInternalChat={p.openInternalChat} />,
    "imp-quotes": <ImporterQuotesScreen sb={p.sb} quotes={p.quotes} onRespond={p.onRespond} advisors={p.advisors} chats={p.chats} onOpenChat={p.openChat} onAssignAdvisor={p.onAssignAdvisor} proposalsByQuoteId={p.proposalsByQuoteId} onConfirmProposal={p.onConfirmProposal} onRechazada={p.onRechazada} />,
    "imp-catalogos": <PantallaPortal sb={p.sb} active="imp-catalogos" titulo="Catálogos"><CatalogosEmpresa esDueno={puede("empresa")} /></PantallaPortal>,
    "imp-zarpi-account": <ComisionesImportadora sb={p.sb} />,
  };
  return <ImporterDashboard screen={p.screen} sb={p.sb} quotes={p.quotes} advisors={p.advisors} chats={p.chats} companyName={p.companyName} views={views} />;
}
