import { useEffect, useRef, useState } from "react";
import { Loader2, Play } from "lucide-react";
import { clsx } from "clsx";

import { resolveApiUrl } from "@/services/api-client";
import type { Encuadre, VideoPublico } from "@/services/videos.service";

const ESPERA_MAXIMA = 15_000;
const ESCRITORIO = "(min-width: 768px)";

function useEscritorio(): boolean {
  const [ancho, setAncho] = useState(() => window.matchMedia(ESCRITORIO).matches);
  useEffect(() => {
    const consulta = window.matchMedia(ESCRITORIO);
    const alCambiar = () => setAncho(consulta.matches);
    consulta.addEventListener("change", alCambiar);
    return () => consulta.removeEventListener("change", alCambiar);
  }, []);
  return ancho;
}

/** Los reproductores avisan por mensajes cuando están listos o cuando el video no existe. */
function leerMensaje(datos: unknown): "listo" | "fallo" | null {
  let mensaje = datos;
  if (typeof datos === "string") {
    try { mensaje = JSON.parse(datos); } catch { return null; }
  }
  const evento = (mensaje as { event?: string } | null)?.event;
  if (evento === "onError" || evento === "error") return "fallo";
  return evento === "onReady" || evento === "initialDelivery" || evento === "ready" ? "listo" : null;
}

/**
 * Portada con botón de reproducir; el reproductor solo se pide al tocarla. 9:16 en celular y 16:9 en
 * computador, o el que haya. Si no carga, un aviso con el paso al texto: nunca un recuadro negro.
 */
export function ReproductorVideo({ video, onVerPasos, className }: {
  video: VideoPublico;
  /** Lleva a los pasos en texto. Sin él, el aviso ofrece reintentar. */
  onVerPasos?: () => void;
  className?: string;
}) {
  const escritorio = useEscritorio();
  const encuadre = (escritorio ? video.horizontal ?? video.vertical : video.vertical ?? video.horizontal) as Encuadre;
  const vertical = encuadre === video.vertical;
  const [estado, setEstado] = useState<"portada" | "cargando" | "listo" | "fallo">("portada");
  const [portadaRota, setPortadaRota] = useState(false);
  const marco = useRef<HTMLIFrameElement>(null);

  useEffect(() => { setEstado("portada"); setPortadaRota(false); }, [encuadre.embed_url, encuadre.portada]);

  useEffect(() => {
    if (estado !== "cargando" && estado !== "listo") return;
    const alRecibir = (e: MessageEvent) => {
      if (!marco.current || e.source !== marco.current.contentWindow) return;
      const aviso = leerMensaje(e.data);
      if (aviso) setEstado((actual) => (aviso === "fallo" ? "fallo" : actual === "cargando" ? "listo" : actual));
    };
    window.addEventListener("message", alRecibir);
    const reloj = estado === "cargando" ? window.setTimeout(() => setEstado("fallo"), ESPERA_MAXIMA) : undefined;
    return () => { window.removeEventListener("message", alRecibir); window.clearTimeout(reloj); };
  }, [estado]);

  const alCargarMarco = () => {
    // Bunny no avisa siempre; con la página cargada basta.
    if (encuadre.proveedor === "bunny") { setEstado((e) => (e === "cargando" ? "listo" : e)); return; }
    if (encuadre.proveedor !== "youtube") return;
    const origen = new URL(encuadre.embed_url).origin;
    const enviar = (mensaje: object) => marco.current?.contentWindow?.postMessage(JSON.stringify(mensaje), origen);
    enviar({ event: "listening", id: "zarpi", channel: "widget" });
    enviar({ event: "command", func: "addEventListener", args: ["onError"], id: "zarpi", channel: "widget" });
  };

  const reproduciendo = estado === "cargando" || estado === "listo";
  const portada = encuadre.portada && !portadaRota ? encuadre.portada : null;
  return (
    <div className={clsx("relative isolate w-full overflow-hidden rounded-2xl bg-primary text-white", vertical ? "aspect-[9/16]" : "aspect-video", className)}>
      {reproduciendo && (
        <iframe ref={marco} src={encuadre.embed_url} title={video.titulo} onLoad={alCargarMarco}
          allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowFullScreen referrerPolicy="strict-origin-when-cross-origin"
          className="absolute inset-0 h-full w-full border-0" />
      )}
      {estado !== "listo" && (
        <div className="absolute inset-0 bg-primary">
          {portada
            ? <img src={portada.startsWith("/") ? resolveApiUrl(portada) : portada} alt="" loading="lazy" onError={() => setPortadaRota(true)} className={clsx("h-full w-full object-cover", estado === "fallo" && "opacity-20")} />
            : <div className="flex h-full items-end bg-gradient-to-br from-primary to-[#1d0a5e] p-5"><p className="text-lg font-semibold leading-snug">{video.titulo}</p></div>}
        </div>
      )}
      {estado === "portada" && (
        <button type="button" onClick={() => setEstado("cargando")} aria-label={`Reproducir: ${video.titulo}`}
          className="group absolute inset-0 flex items-center justify-center bg-black/10 transition-colors hover:bg-black/20 focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-accent">
          <span className="flex h-16 w-16 items-center justify-center rounded-full bg-accent text-black shadow-lg transition-transform group-hover:scale-105"><Play className="ml-1 h-7 w-7 fill-current" /></span>
        </button>
      )}
      {estado === "cargando" && (
        <div role="status" className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/55 text-sm font-medium">
          <Loader2 className="h-7 w-7 animate-spin" />Cargando video…
        </div>
      )}
      {estado === "fallo" && (
        <div role="alert" className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-5 text-center">
          <p className="text-sm font-semibold">No pudimos cargar el video.</p>
          <button type="button" onClick={onVerPasos ?? (() => setEstado("cargando"))} className="text-sm font-semibold text-accent underline underline-offset-4">
            {onVerPasos ? "Ver los pasos en texto ↓" : "Intentar otra vez"}
          </button>
        </div>
      )}
    </div>
  );
}
