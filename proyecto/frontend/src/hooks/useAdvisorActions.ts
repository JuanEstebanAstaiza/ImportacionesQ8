import { useCallback } from "react";
import { businessService } from "@/services/business.service";
import type { CompanyAdvisor } from "@/types/portal";
import type { DomainActionOptions } from "./useDomainActionTypes";

type AdvisorOptions = Pick<DomainActionOptions, "currentUserProfile" | "chatConversations" | "companyAdvisors" | "reloadCompanyAdvisors" | "reloadChatData" | "reloadImporterQuotes" | "reloadImporterOrders" | "reloadCurrentUserProfile" | "reloadImporters">;

export function useAdvisorActions(options: AdvisorOptions) {
  const { currentUserProfile, chatConversations, companyAdvisors, reloadCompanyAdvisors, reloadChatData, reloadImporterQuotes, reloadImporterOrders, reloadCurrentUserProfile, reloadImporters } = options;
  const handleSaveCompanyProfile = useCallback(async (payload: { nombre_empresa: string; logo_url?: string; especialidad_producto: string[]; paises_origen: string[]; tiempo_respuesta_promedio: string; perfil_publico?: Record<string, unknown>; solo_cotizaciones_directas?: boolean; shipping_mark_prefijo?: string; limite_cotizaciones_diarias?: number | null; pedido_minimo?: number | null; pedido_minimo_unidad?: import("@/services/business.service").UnidadCantidad }) => {
    if (!currentUserProfile?.importador_id) throw new Error("Tu usuario no tiene importador asociado.");
    await businessService.updateImporterById(currentUserProfile.importador_id, payload);
    await reloadCurrentUserProfile();
    await reloadImporters();
  }, [currentUserProfile, reloadCurrentUserProfile, reloadImporters]);
  const handleTransferConversation = useCallback(async (conversationId: string, email: string) => {
    const conversation = chatConversations.find((item) => item.id === conversationId);
    if (!conversation?.quoteId) throw new Error("No se encontró la cotización asociada a esta conversación.");
    const advisor = companyAdvisors.find((item) => item.email.trim().toLowerCase() === email.trim().toLowerCase());
    if (!advisor) throw new Error(`${email} no es una persona activa de tu equipo.`);
    await businessService.assignAdvisorToQuote(conversation.quoteId, advisor.id);
    await Promise.all([reloadChatData(), reloadCompanyAdvisors(currentUserProfile?.importador_id ?? undefined), reloadImporterQuotes(currentUserProfile?.importador_id ?? undefined)]);
  }, [chatConversations, companyAdvisors, currentUserProfile, reloadChatData, reloadCompanyAdvisors, reloadImporterQuotes]);
  const handleAssignAdvisorToQuote = useCallback(async (quoteId: string, advisorId: string | null) => {
    await businessService.assignAdvisorToQuote(quoteId, advisorId);
    await Promise.all([reloadImporterQuotes(currentUserProfile?.importador_id ?? undefined), reloadChatData()]);
  }, [currentUserProfile, reloadChatData, reloadImporterQuotes]);
  const handleConfirmProposalAsCompany = useCallback(async (proposalId: string, cuentaId?: string) => {
    await businessService.preAcceptProposal(proposalId, true, cuentaId ? { cuenta_id: cuentaId } : undefined);
    await Promise.all([reloadImporterQuotes(currentUserProfile?.importador_id ?? undefined), reloadImporterOrders(), reloadChatData()]);
  }, [currentUserProfile, reloadChatData, reloadImporterOrders, reloadImporterQuotes]);
  return { handleSaveCompanyProfile, handleTransferConversation, handleAssignAdvisorToQuote, handleConfirmProposalAsCompany };
}
