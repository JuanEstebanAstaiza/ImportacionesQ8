import { useCallback, useEffect, useState } from "react";

import { apiRequest } from "@/services/api-client";

/**
 * Flags de plataforma servidos por `GET /configuracion-publica`.
 *
 * El backend es la única fuente de verdad: si el módulo educativo se apaga allí,
 * su API responde 404, así que duplicar el flag en el `.env` del frontend solo
 * abriría la puerta a que ambos quedaran desincronizados.
 */
export interface PlatformConfig {
  modulo_educativo_habilitado: boolean;
  /** Registro público abierto; cerrado, las cuentas las crea el equipo. */
  registro_abierto: boolean;
  /** Id de cliente de «Continuar con Google»; vacío, el botón no aparece. */
  google_client_id: string;
  /** Cobro por cotización según el control de gratuidad del administrador. */
  cobro_cotizaciones: boolean;
  cotizaciones_gratis_lanzamiento: boolean;
  cursos_gratis: boolean;
  planes_gratis: boolean;
  tendencias_gratis: boolean;
  comisiones_gratis: boolean;
  /** Solo publican solicitudes los cotizantes con plan vigente (lista cerrada). */
  solo_con_plan: boolean;
  /** Apagadas, el formulario de cotización solo ofrece la dirigida. */
  cotizaciones_abiertas: boolean;
  /** Zarpi Liquidaciones: apagado, desaparece del selector de producto y del panel. */
  modulo_liquidaciones_habilitado: boolean;
  /** Zarpi Maquilas: apagado, desaparece del selector, del registro de maquilas y del panel. */
  modulo_maquilas_habilitado: boolean;
  /** Vista pública de Maquilas: apagada, sale en gris en el selector y su página no abre. */
  vista_maquilas: boolean;
  /** Vista pública de Marketplace: apagada, sale en gris en el selector y su página no abre. */
  vista_marketplace: boolean;
  /** Planes en pausa: el sitio público no muestra planes ni recibe inscripciones. */
  venta_planes: boolean;
  /** Sellos de nivel del comprador y «nivel mínimo» visibles (revisión 9 dic, 30). */
  sellos_tier: boolean;
  /** Plazos y cupos editables en Admin › Parámetros de Importación. */
  parametros_importacion: ParametrosImportacionPublicos;
  /** Hay proveedor de WhatsApp: solo entonces se promete avisar por ahí. */
  avisos_whatsapp: boolean;
  correo_contacto: string;
  notificaciones_email: boolean;
  /** Tamaño máximo por archivo subido, en bytes. Ver `lib/limite-subida.ts`. */
  max_subida_bytes: number;
}

export interface ParametrosImportacionPublicos {
  dias_revision_solicitud: number;
  dias_propuestas: number;
  dias_confirmar_eleccion: number;
  abiertas_por_comprador: number;
  propuestas_por_abierta: number;
  /** Opciones de «¿Dónde lo recibes?» en la nueva solicitud. */
  lugares_recepcion: string[];
}

/** Los mismos valores por defecto del backend, mientras carga o con un backend viejo. */
export const PARAMETROS_IMPORTACION_DEFECTO: ParametrosImportacionPublicos = {
  dias_revision_solicitud: 1,
  dias_propuestas: 3,
  dias_confirmar_eleccion: 2,
  abiertas_por_comprador: 2,
  propuestas_por_abierta: 2,
  lugares_recepcion: ["Bodega o local comercial", "Oficina", "Domicilio", "Lo recojo en la bodega de la importadora"],
};

/** «1 día hábil» / «3 días hábiles». */
export function diasHabiles(n: number): string {
  return `${n} día${n === 1 ? "" : "s"} hábil${n === 1 ? "" : "es"}`;
}

const DEFAULT_CONFIG: PlatformConfig = {
  // Optimista mientras carga: evita que la navegación parpadee ocultando
  // "Cursos" durante el primer render y volviéndolo a mostrar al responder.
  modulo_educativo_habilitado: true,
  registro_abierto: true,
  google_client_id: "",
  cobro_cotizaciones: false,
  cotizaciones_gratis_lanzamiento: true,
  cursos_gratis: false,
  planes_gratis: false,
  tendencias_gratis: true,
  comisiones_gratis: false,
  solo_con_plan: false,
  cotizaciones_abiertas: true,
  modulo_liquidaciones_habilitado: true,
  modulo_maquilas_habilitado: true,
  // Las vistas públicas esperan la respuesta: así /maquilas o /marketplace no se ven un instante si están apagadas.
  vista_maquilas: false,
  vista_marketplace: false,
  venta_planes: false,
  sellos_tier: true,
  parametros_importacion: PARAMETROS_IMPORTACION_DEFECTO,
  avisos_whatsapp: false,
  correo_contacto: "contacto@zarpi.co",
  notificaciones_email: false,
  max_subida_bytes: 300 * 1024 * 1024,
};

export function usePlatformConfig(): { config: PlatformConfig; isLoading: boolean; recargar: () => void } {
  const [config, setConfig] = useState<PlatformConfig>(DEFAULT_CONFIG);
  const [isLoading, setIsLoading] = useState(true);
  // El admin enciende o apaga módulos en caliente: tras cambiarlos se vuelve a pedir.
  const [version, setVersion] = useState(0);
  const recargar = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    let cancelled = false;

    apiRequest<PlatformConfig>("/configuracion-publica")
      .then((respuesta) => {
        if (!cancelled) {
          setConfig({
            ...DEFAULT_CONFIG,
            ...respuesta,
            parametros_importacion: { ...PARAMETROS_IMPORTACION_DEFECTO, ...(respuesta.parametros_importacion ?? {}) },
          });
        }
      })
      .catch(() => {
        // Backend viejo o sin conexión: se conservan los valores por defecto.
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [version]);

  return { config, isLoading, recargar };
}
