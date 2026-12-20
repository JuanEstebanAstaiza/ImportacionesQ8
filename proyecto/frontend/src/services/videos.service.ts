import { apiRequest } from "@/services/api-client";

export type LugarVideo = "inicio" | "importadoras" | "panel_comprador" | "dashboard_importadora" | "operar_importadora";

export interface Encuadre {
  proveedor: "youtube" | "vimeo" | "bunny";
  embed_url: string;
  portada: string | null;
}

export interface VideoPublico {
  titulo: string;
  pie: string | null;
  boton_texto: string | null;
  /** 9:16, para celular. */
  vertical: Encuadre | null;
  /** 16:9, para computador. */
  horizontal: Encuadre | null;
}

export interface VideoGuardar {
  url_vertical: string | null;
  url_horizontal: string | null;
  portada_vertical: string | null;
  portada_horizontal: string | null;
  titulo: string;
  pie: string | null;
  boton_texto: string | null;
  activo: boolean;
}

export interface VideoAdmin extends VideoGuardar {
  lugar: LugarVideo;
  nombre: string;
  donde: string;
  con_boton: boolean;
  actualizado_por: string | null;
  fecha_actualizacion: string | null;
  vista: VideoPublico;
}

export type VideosPublicos = Partial<Record<LugarVideo, VideoPublico>>;

let cargados: Promise<VideosPublicos> | null = null;

export const videosService = {
  /** Una sola consulta por visita: varios lugares de la misma pantalla la comparten. */
  publicos: () => (cargados ??= apiRequest<VideosPublicos>("/videos").catch((e) => { cargados = null; throw e; })),
  admin: () => apiRequest<VideoAdmin[]>("/videos/admin"),
  guardar: async (lugar: LugarVideo, datos: VideoGuardar) => {
    const lista = await apiRequest<VideoAdmin[]>(`/videos/admin/${lugar}`, { method: "PUT", body: datos });
    cargados = null;
    return lista;
  },
};
