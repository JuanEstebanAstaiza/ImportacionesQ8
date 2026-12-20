import { useState, type ReactNode } from "react";
import { CheckCircle2, ExternalLink, ImageOff, Info, Link2, Loader2, MessageCircle, Play } from "lucide-react";
import { toast } from "sonner";

import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { Card } from "@shared/ui/design-system";
import { abrirArchivoEnPestana, obtenerUrlLocalArchivo } from "@/utils/abrir-archivo";
import type { DatosPropuesta } from "./calculo";

/** Lo que el comprador mostró al pedir: fotos, enlace y lo que no puede cambiar. */
export interface ReferenciaSolicitud {
  fotos: string[];
  enlace: string | null;
  noPuedeCambiar: string | null;
}

const RED: Array<[RegExp, string]> = [
  [/(^|\.)instagram\.com$/, "Instagram"], [/(^|\.)tiktok\.com$/, "TikTok"], [/(^|\.)(youtube\.com|youtu\.be)$/, "YouTube"],
  [/(^|\.)(facebook\.com|fb\.watch)$/, "Facebook"], [/(^|\.)alibaba\.com$/, "Alibaba"], [/(^|\.)1688\.com$/, "1688"],
  [/(^|\.)aliexpress\.com$/, "AliExpress"], [/(^|\.)amazon\.[a-z.]+$/, "Amazon"], [/(^|\.)pinterest\.com$/, "Pinterest"],
];

/** «Instagram», «Alibaba» o el dominio; null si no es un enlace web. */
export function nombreEnlace(url: string | null | undefined): string | null {
  try {
    const { hostname, protocol } = new URL(url ?? "");
    if (protocol !== "https:" && protocol !== "http:") return null;
    return RED.find(([patron]) => patron.test(hostname))?.[1] ?? hostname.replace(/^www\./, "");
  } catch {
    return null;
  }
}

export function EnlaceReferencia({ url, texto }: { url: string | null | undefined; texto?: string }) {
  const nombre = nombreEnlace(url);
  if (!url || !nombre) return null;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer nofollow"
      className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline dark:text-accent">
      <ExternalLink className="h-3.5 w-3.5 flex-shrink-0" />{texto ?? "Ver la referencia original"} en {nombre}
    </a>
  );
}

function abrir(url: string) {
  void abrirArchivoEnPestana(url).then((r) => { if (!r.ok) toast.error(r.motivo || "No se pudo abrir la foto."); });
}

/** Una foto grande y las demás debajo; cada una se abre en grande. */
export function FotosDeArchivo({ fotos, alt }: { fotos: string[]; alt: string }) {
  if (!fotos.length) return null;
  const [principal, ...otras] = fotos;
  return (
    <div className="space-y-1.5">
      <button type="button" onClick={() => abrir(principal)} title="Ver en grande" className="block aspect-square w-full overflow-hidden rounded-lg border border-border">
        <ImagenArchivo src={principal} alt={`${alt} 1`} className="h-full w-full" />
      </button>
      {otras.length > 0 && (
        <div className="grid grid-cols-4 gap-1.5">
          {otras.map((foto, i) => (
            <button key={foto} type="button" onClick={() => abrir(foto)} title="Ver en grande" className="aspect-square overflow-hidden rounded-md border border-border">
              <ImagenArchivo src={foto} alt={`${alt} ${i + 2}`} className="h-full w-full" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** El video se baja con la sesión solo cuando alguien lo pide. */
export function VideoArchivo({ src }: { src: string }) {
  const [url, setUrl] = useState("");
  const [cargando, setCargando] = useState(false);
  if (url) return <video src={url} controls autoPlay className="max-h-80 w-full rounded-lg bg-black" />;
  return (
    <button type="button" disabled={cargando}
      onClick={() => {
        setCargando(true);
        obtenerUrlLocalArchivo(src).then(setUrl)
          .catch(() => toast.error("No se pudo abrir el video."))
          .finally(() => setCargando(false));
      }}
      className="flex h-11 w-full items-center justify-center gap-2 rounded-lg border border-border text-sm font-medium hover:bg-muted">
      {cargando ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />} Ver el video del producto
    </button>
  );
}

function Lado({ titulo, children }: { titulo: string; children: ReactNode }) {
  return <div className="min-w-0"><p className="mb-1.5 text-xs font-semibold text-muted-foreground">{titulo}</p>{children}</div>;
}

export function Referencia({ referencia }: { referencia: ReferenciaSolicitud }) {
  const nombre = nombreEnlace(referencia.enlace);
  return (
    <div className="space-y-2">
      {referencia.fotos.length > 0 ? <FotosDeArchivo fotos={referencia.fotos} alt="Referencia" /> : nombre && referencia.enlace ? (
        <a href={referencia.enlace} target="_blank" rel="noopener noreferrer nofollow"
          className="flex aspect-square w-full flex-col items-center justify-center gap-2 rounded-lg border border-border bg-muted/40 p-3 text-center text-sm font-medium hover:bg-muted">
          <Link2 className="h-6 w-6 text-muted-foreground" />Ver en {nombre}
        </a>
      ) : (
        <div className="flex aspect-square w-full flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-border p-3 text-center text-xs text-muted-foreground">
          <ImageOff className="h-5 w-5" />Sin foto de referencia
        </div>
      )}
      {referencia.fotos.length > 0 && <EnlaceReferencia url={referencia.enlace} texto="Ver el original" />}
    </div>
  );
}

/**
 * «Tu referencia» al lado de «Lo que te traemos»: las fotos reales de la
 * propuesta, si es el mismo producto o una alternativa y sus especificaciones.
 * Las propuestas anteriores no traen fotos y no muestran este bloque.
 */
export function ProductoOfrecido({ datos, referencia, lado = "comprador", onPreguntar }: {
  datos: DatosPropuesta; referencia: ReferenciaSolicitud; lado?: "comprador" | "empresa"; onPreguntar?: () => void;
}) {
  const f = datos.formulario;
  if (!f.lineas) return null;
  const fotos = f.fotos ?? [];
  const comprador = lado === "comprador";
  const cuenta = [
    fotos.length && `${fotos.length} ${fotos.length === 1 ? "foto real" : "fotos reales"}`,
    f.video && "1 video",
  ].filter(Boolean).join(" y ");
  return (
    <Card padding="md" className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:gap-5">
        <Lado titulo={comprador ? "Tu referencia" : "Referencia del comprador"}><Referencia referencia={referencia} /></Lado>
        <Lado titulo={comprador ? "Lo que te traemos" : "Lo que ofreces"}>
          {fotos.length > 0
            ? <FotosDeArchivo fotos={fotos} alt="Foto de la propuesta" />
            : <p className="text-sm text-muted-foreground">Sin fotos todavía.</p>}
        </Lado>
      </div>
      {f.video && <VideoArchivo key={f.video} src={f.video} />}
      {cuenta && <p className="text-xs text-muted-foreground">{cuenta} del producto ofrecido.</p>}
      {f.es_alternativa === false && (
        <p className="flex items-start gap-2 rounded-lg bg-green-50 px-3 py-2.5 text-sm font-medium text-green-800 dark:bg-green-500/10 dark:text-green-200">
          <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0" />Es el mismo de {comprador ? "tu referencia" : "la referencia"}
        </p>
      )}
      {f.es_alternativa && (
        <div className="space-y-2 rounded-lg border border-yellow-300 bg-yellow-50 px-3 py-2.5 text-sm text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
          <p className="flex items-start gap-2"><Info className="mt-0.5 h-4 w-4 flex-shrink-0" /><span><strong>Alternativa similar.</strong> {f.que_cambia}</span></p>
          {onPreguntar && (
            <button type="button" onClick={onPreguntar} className="inline-flex items-center gap-1.5 text-sm font-semibold underline">
              <MessageCircle className="h-4 w-4" />Preguntar a la importadora
            </button>
          )}
        </div>
      )}
      {referencia.noPuedeCambiar && (
        <p className="text-sm"><span className="text-muted-foreground">{comprador ? "Pediste que no cambie" : "No puede cambiar"}:</span> {referencia.noPuedeCambiar}</p>
      )}
      {(f.especificaciones ?? []).length > 0 && (
        <div>
          <p className="mb-1.5 text-sm font-semibold">Especificaciones</p>
          <dl className="divide-y divide-border/60 text-sm">
            {f.especificaciones!.map((e, i) => (
              <div key={`${e.nombre}-${i}`} className="flex justify-between gap-4 py-1.5">
                <dt className="text-muted-foreground">{e.nombre}</dt><dd className="text-right font-medium">{e.valor}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </Card>
  );
}
