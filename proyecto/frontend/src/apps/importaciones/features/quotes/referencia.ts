import type { Quote } from "@/types/quote";
import type { ReferenciaSolicitud } from "@apps/importaciones/features/propuestas/ProductoOfrecido";

/** Lo que el comprador mostró al pedir, para ponerlo al lado de las fotos de la propuesta. */
export function referenciaDe(quote: Quote): ReferenciaSolicitud {
  return { fotos: quote.productPhotoUrls ?? [], enlace: quote.referenceLink || null, noPuedeCambiar: quote.noPuedeCambiar || null };
}

/** La solicitud lleva al menos una referencia: foto o enlace. Las de Tendencias y catálogo ya traen el producto. */
export function errorReferencia(fotos: string[], enlace: string, traeProducto = false): string {
  const texto = enlace.trim();
  if (texto && !/^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}([/?#:]\S*)?$/i.test(texto)) {
    return "Pega el enlace completo del producto: un reel, TikTok, Alibaba o la tienda.";
  }
  return fotos.length || texto || traeProducto ? "" : "Muéstranos el producto: agrega una foto, una captura o un enlace.";
}
