import { X } from "lucide-react";

import { toApiPath } from "@/services/api-client";
import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { FOTOS_MAXIMAS, FOTOS_MINIMAS, type EspecificacionProducto } from "./calculo";
import { Aviso, CLASE_INPUT, Etiqueta, Opcion, Seccion } from "./campos";
import { Referencia, VideoArchivo, type ReferenciaSolicitud } from "./ProductoOfrecido";

/**
 * «Producto que ofreces»: lo que pidió el comprador al lado de las fotos reales,
 * si es el mismo o una alternativa y sus especificaciones.
 */

export interface ProductoEscrito {
  fotos: string[];
  video: string | null;
  esAlternativa: boolean | null;
  queCambia: string;
  especificaciones: EspecificacionProducto[];
}

const ESPECIFICACIONES_SUGERIDAS = ["Material", "Medidas", "Peso", "Empaque"];
const EJEMPLOS: Record<string, string> = {
  Material: "Vidrio borosilicato 4 mm", Medidas: "8 × 26 cm", Peso: "420 g", Empaque: "Caja individual",
};
const ESPECIFICACIONES_MAXIMAS = 12;

export function productoInicial(f?: Partial<{
  fotos: string[]; video: string | null; es_alternativa: boolean | null; que_cambia: string | null; especificaciones: EspecificacionProducto[];
}> | null): ProductoEscrito {
  const guardadas = f?.especificaciones ?? [];
  return {
    fotos: f?.fotos ?? [],
    video: f?.video ?? null,
    esAlternativa: f?.es_alternativa ?? null,
    queCambia: f?.que_cambia ?? "",
    especificaciones: guardadas.length ? guardadas : ESPECIFICACIONES_SUGERIDAS.map((nombre) => ({ nombre, valor: "" })),
  };
}

export const especificacionesLlenas = (e: EspecificacionProducto[]) =>
  e.map((x) => ({ nombre: x.nombre.trim(), valor: x.valor.trim() })).filter((x) => x.nombre && x.valor);

/** Lo que falta, por campo, con los mensajes del formulario. */
export function faltaDelProducto(p: ProductoEscrito): { fotos?: string; mismo?: string; queCambia?: string; especificaciones?: string } {
  return {
    ...(p.fotos.length === 0 ? { fotos: "Sube una foto del producto." }
      : p.fotos.length < FOTOS_MINIMAS ? { fotos: `Sube al menos ${FOTOS_MINIMAS} fotos reales del producto.` } : {}),
    ...(p.esAlternativa === null ? { mismo: "Indica si es el mismo producto de la referencia o una alternativa similar." } : {}),
    ...(p.esAlternativa && p.queCambia.trim().length < 10 ? { queCambia: "Explica qué cambia frente a la referencia y por qué." } : {}),
    ...(especificacionesLlenas(p.especificaciones).length === 0 ? { especificaciones: "Escribe al menos una especificación del producto." } : {}),
  };
}

type Props = {
  valor: ProductoEscrito;
  onCambio: (cambio: (actual: ProductoEscrito) => ProductoEscrito) => void;
  referencia: ReferenciaSolicitud;
  revisar: boolean;
  errorArchivo: string;
  onError: (mensaje: string) => void;
};

export function SeccionProducto({ valor, onCambio, referencia, revisar, errorArchivo, onError }: Props) {
  const falta = revisar ? faltaDelProducto(valor) : {};
  const poner = (cambio: Partial<ProductoEscrito>) => onCambio((actual) => ({ ...actual, ...cambio }));
  const ponerEspecificacion = (i: number, cambio: Partial<EspecificacionProducto>) =>
    onCambio((a) => ({ ...a, especificaciones: a.especificaciones.map((e, j) => (j === i ? { ...e, ...cambio } : e)) }));
  const ruta = (archivo: { id: string; storage_url: string | null }) =>
    toApiPath(archivo.storage_url || `/documentos/archivos/${archivo.id}/descargar`);

  return (
    <Seccion numero={1} titulo="Producto que ofreces">
      <div className="grid gap-5 sm:grid-cols-[180px_minmax(0,1fr)]">
        <div className="max-w-[180px]">
          <p className="mb-1.5 text-xs font-medium text-muted-foreground">Lo que pidió el comprador</p>
          <Referencia referencia={referencia} />
        </div>
        <div className="min-w-0">
          <p className="mb-1.5 text-xs font-medium text-muted-foreground">Tus fotos reales del producto (mínimo {FOTOS_MINIMAS}) y video</p>
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
            {valor.fotos.map((foto, i) => (
              <div key={foto} className="relative aspect-square overflow-hidden rounded-lg border border-border">
                <ImagenArchivo src={foto} alt={`Tu foto ${i + 1}`} className="h-full w-full" />
                <button type="button" aria-label={`Quitar foto ${i + 1}`}
                  onClick={() => onCambio((a) => ({ ...a, fotos: a.fotos.filter((f) => f !== foto) }))}
                  className="absolute right-1 top-1 flex h-6 w-6 items-center justify-center rounded-full bg-black/60 text-white"><X className="h-3.5 w-3.5" /></button>
              </div>
            ))}
            {Array.from({ length: Math.max(0, FOTOS_MINIMAS - valor.fotos.length) }, (_, i) => (
              <div key={`hueco-${i}`} className="flex aspect-square items-center justify-center rounded-lg border border-dashed border-border text-xs text-muted-foreground">
                Foto {valor.fotos.length + i + 1}
              </div>
            ))}
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <DocumentUploadButton label={valor.fotos.length ? "Agregar fotos" : "Subir fotos"} origen="propuesta" multiple
              accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
              maxArchivos={FOTOS_MAXIMAS - valor.fotos.length} disabled={valor.fotos.length >= FOTOS_MAXIMAS}
              onUploaded={(archivo) => onCambio((a) => ({ ...a, fotos: [...a.fotos, ruta(archivo)] }))} onError={onError} />
            <DocumentUploadButton label={valor.video ? "Cambiar el video" : "Subir un video (opcional)"} origen="propuesta"
              accept=".mp4,.mov,.webm,.m4v,video/mp4,video/quicktime,video/webm"
              onUploaded={(archivo) => {
                if (archivo.tipo_recurso !== "video") { onError("El video tiene que ser MP4, MOV o WebM."); return; }
                poner({ video: ruta(archivo) });
              }} onError={onError} />
            <span className="text-xs text-muted-foreground">{valor.fotos.length}/{FOTOS_MAXIMAS}</span>
          </div>
          <p className="mt-1.5 text-xs text-muted-foreground">Fotos del proveedor o de muestra. No imágenes de internet.</p>
          {errorArchivo && <Aviso>{errorArchivo}</Aviso>}
          {falta.fotos && <Aviso>{falta.fotos}</Aviso>}
          {valor.video && (
            <div className="mt-2 space-y-1">
              <VideoArchivo key={valor.video} src={valor.video} />
              <button type="button" onClick={() => poner({ video: null })} className="text-xs font-medium text-destructive">Quitar el video</button>
            </div>
          )}
        </div>
      </div>

      {referencia.noPuedeCambiar && (
        <p className="rounded-lg border border-yellow-300 bg-yellow-50 px-3 py-2 text-sm text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
          <strong>Lo que no puede cambiar:</strong> {referencia.noPuedeCambiar}
        </p>
      )}

      <div>
        <p className="mb-2 text-sm">¿Es el mismo de la referencia?</p>
        <div className="flex gap-2" role="radiogroup" aria-label="¿Es el mismo de la referencia?">
          <Opcion activa={valor.esAlternativa === false} onClick={() => poner({ esAlternativa: false })} titulo="Es el mismo" />
          <Opcion activa={valor.esAlternativa === true} onClick={() => poner({ esAlternativa: true })} titulo="Alternativa similar" />
        </div>
        {falta.mismo && <Aviso>{falta.mismo}</Aviso>}
      </div>
      {valor.esAlternativa && (
        <div>
          <Etiqueta texto="Qué cambia y por qué">
            <textarea className={`${CLASE_INPUT} h-auto min-h-[72px] py-2`} value={valor.queCambia} maxLength={500}
              onChange={(e) => poner({ queCambia: e.target.value })}
              placeholder="La tapa es de plástico imitación bambú. Por eso cuesta $1.200 menos por unidad." />
          </Etiqueta>
          {falta.queCambia && <Aviso>{falta.queCambia}</Aviso>}
        </div>
      )}

      <div>
        <p className="mb-1.5 text-xs font-medium text-muted-foreground">Especificaciones</p>
        <div className="space-y-2">
          {valor.especificaciones.map((e, i) => (
            <div key={i} className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)_2rem] items-center gap-2">
              <input className={CLASE_INPUT} value={e.nombre} maxLength={40} aria-label={`Especificación ${i + 1}`} placeholder="Tapa"
                onChange={(ev) => ponerEspecificacion(i, { nombre: ev.target.value })} />
              <input className={CLASE_INPUT} value={e.valor} maxLength={120} aria-label={`Valor de ${e.nombre || `la especificación ${i + 1}`}`}
                placeholder={EJEMPLOS[e.nombre] ?? ""} onChange={(ev) => ponerEspecificacion(i, { valor: ev.target.value })} />
              <button type="button" aria-label={`Quitar ${e.nombre || "la especificación"}`} className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted"
                onClick={() => onCambio((a) => ({ ...a, especificaciones: a.especificaciones.filter((_, j) => j !== i) }))}><X className="h-4 w-4" /></button>
            </div>
          ))}
        </div>
        {falta.especificaciones && <Aviso>{falta.especificaciones}</Aviso>}
        {valor.especificaciones.length < ESPECIFICACIONES_MAXIMAS && (
          <button type="button" className="mt-2 text-sm font-semibold text-primary hover:underline dark:text-accent"
            onClick={() => onCambio((a) => ({ ...a, especificaciones: [...a.especificaciones, { nombre: "", valor: "" }] }))}>+ Agregar especificación</button>
        )}
      </div>
    </Seccion>
  );
}
