import { useEffect, useState } from "react";

import { videosService, type LugarVideo, type VideoPublico } from "@/services/videos.service";

/** El video de un lugar, o null si está apagado, no tiene enlace o no se pudo consultar. */
export function useVideo(lugar: LugarVideo): VideoPublico | null {
  const [video, setVideo] = useState<VideoPublico | null>(null);
  useEffect(() => {
    let vivo = true;
    videosService.publicos().then((v) => { if (vivo) setVideo(v[lugar] ?? null); }).catch(() => undefined);
    return () => { vivo = false; };
  }, [lugar]);
  return video;
}
