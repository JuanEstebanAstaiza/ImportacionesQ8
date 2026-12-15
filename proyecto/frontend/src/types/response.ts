import type { BackendPropuesta } from "@/services/business.service";
import { BadgeVariant } from "./design-system";

export type ResponseStatus = Extract<BadgeVariant, "resp-nueva" | "resp-vista" | "resp-aceptada" | "resp-rechazada">;

export interface QuoteResponse {
  id: string;
  importerId: string;
  quoteId: string;
  price: string;
  deliveryTime: string;
  /** «Tu dirección» o «Bodega Cali». */
  entrega: string;
  /** «30 dic 2026»; vacío en las propuestas anteriores, que no vencen. */
  validaHasta: string;
  vencida: boolean;
  /** La propuesta tal como llega de la API, para el detalle y la elección. */
  propuesta: BackendPropuesta;
  date: string;
  status: ResponseStatus;
  moq: string;
  origin: string;
  production: string;
  customization: string;
  observations: string;
}

// Tipo auxiliar usado en la navegación de pantallas
export type ResponseFrom = "quote-detail" | "responses-list";