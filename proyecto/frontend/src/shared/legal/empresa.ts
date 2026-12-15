import type { LegalPage } from "@shared/legal/types";

/**
 * Identificación legal de quien opera Zarpi.
 *
 * La pasarela de pagos y el Estatuto del Consumidor (Ley 1480 de 2011, art. 50)
 * exigen que el sitio muestre razón social, NIT, dirección y teléfono del
 * prestador. Los documentos legales y los pies de página leen de aquí.
 *
 * Fuente: numeral 1 de los Términos y Condiciones (docs/).
 */
export const EMPRESA = {
  marca: "Zarpi",
  razonSocial: "ZARPI S.A.S.",
  nit: "902.106.417-6",
  matricula: "1296722-16",
  camaraComercio: "Cámara de Comercio de Cali",
  direccion: "Carrera 39 # 5B-100",
  ciudad: "Cali",
  domicilio: "Carrera 39 # 5B-100, Cali, Valle del Cauca, Colombia",
  /** También es el WhatsApp. */
  telefono: "+57 302 373 5025",
  correo: "contacto@zarpi.co",
  sitio: "https://zarpi.co",
} as const;

/**
 * Versión vigente de cada documento. Debe coincidir con `VERSIONES` de
 * backend/services/documentos_legales.py, que es lo que se guarda al aceptar;
 * scripts/textos_legales.py avisa si no.
 */
export const VERSIONES: Record<Exclude<LegalPage, "planes">, { version: string; desde: string }> = {
  terms: { version: "2.0", desde: "2026-12-15" },
  data: { version: "1.0", desde: "2026-12-10" },
  cookies: { version: "1.0", desde: "2026-12-10" },
  payments: { version: "2.0", desde: "2026-12-15" },
};
