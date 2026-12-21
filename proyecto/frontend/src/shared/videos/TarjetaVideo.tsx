import { useState, type ReactNode } from "react";
import { Play } from "lucide-react";

import type { LugarVideo } from "@/services/videos.service";
import { Modal } from "@shared/ui/kit/Modal";
import { ReproductorVideo } from "./ReproductorVideo";
import { useVideo } from "./useVideo";

const clave = (lugar: LugarVideo) => `zarpi:video-oculto:${lugar}`;
function estaOculto(lugar: LugarVideo): boolean {
  try { return localStorage.getItem(clave(lugar)) === "1"; } catch { return false; }
}

/** El video de ayuda dentro de un panel. Quien lo oculta no lo vuelve a ver en ese navegador. */
export function TarjetaVideo({ lugar, children }: { lugar: LugarVideo; children?: ReactNode }) {
  const video = useVideo(lugar);
  const [oculto, setOculto] = useState(() => estaOculto(lugar));
  if (!video || oculto) return null;
  const ocultar = () => {
    setOculto(true);
    try { localStorage.setItem(clave(lugar), "1"); } catch { /* sin almacenamiento: solo se oculta ahora */ }
  };
  return (
    <section aria-label={video.titulo} className="rounded-xl border border-border bg-card p-4 sm:p-5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold">{video.titulo}</h2>
        <button type="button" onClick={ocultar} className="shrink-0 text-xs font-medium text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">Ocultar</button>
      </div>
      <div className="mt-3 flex flex-col gap-4 md:flex-row md:items-center">
        <ReproductorVideo video={video} className={video.vertical ? "mx-auto max-w-[220px] md:mx-0 md:max-w-sm" : "md:max-w-sm"} />
        <div className="min-w-0 flex-1 space-y-3 text-sm">
          {video.pie && <p className="text-muted-foreground">{video.pie}</p>}
          {children}
        </div>
      </div>
    </section>
  );
}

/** Enlace «Ver cómo ▶» junto a un botón: abre el video encima. No sale si no hay video. */
export function VerComo({ lugar }: { lugar: LugarVideo }) {
  const video = useVideo(lugar);
  const [abierto, setAbierto] = useState(false);
  if (!video) return null;
  return (
    <>
      <button type="button" onClick={() => setAbierto(true)} className="inline-flex items-center gap-1 whitespace-nowrap text-sm font-medium text-primary underline-offset-2 hover:underline dark:text-accent">
        Ver cómo <Play className="h-3 w-3 fill-current" />
      </button>
      <Modal open={abierto} onClose={() => setAbierto(false)} title={video.titulo} width={video.horizontal ? "max-w-2xl" : "max-w-sm"}>
        <ReproductorVideo video={video} className={video.vertical && !video.horizontal ? "mx-auto max-w-[300px]" : video.vertical ? "mx-auto max-w-[300px] md:max-w-none" : ""} />
        {video.pie && <p className="mt-3 text-sm text-muted-foreground">{video.pie}</p>}
      </Modal>
    </>
  );
}
