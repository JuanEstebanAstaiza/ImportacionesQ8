import { useEffect, useRef, useState } from "react";
import { ImageUp, Loader2, X } from "lucide-react";
import { toast } from "sonner";

import { businessService } from "@/services/business.service";
import { getStoredToken, resolveApiUrl, toApiPath } from "@/services/api-client";
import { videosService, type VideoAdmin, type VideoGuardar } from "@/services/videos.service";
import { Button, Card, Input } from "@shared/ui/design-system";
import { ReproductorVideo } from "@shared/videos/ReproductorVideo";

const FORMATOS = [
  { forma: "vertical", titulo: "Para celular (9:16)", url: "url_vertical", portada: "portada_vertical" },
  { forma: "horizontal", titulo: "Para computador (16:9)", url: "url_horizontal", portada: "portada_horizontal" },
] as const;
const mensaje = (e: unknown, defecto: string) => (e instanceof Error && e.message.trim() ? e.message : defecto);

/** La portada de un video apagado todavía no es pública: se trae con la sesión del admin. */
function usePortada(ruta: string | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    setUrl(null);
    if (!ruta) return;
    let local = "", vivo = true;
    fetch(resolveApiUrl(ruta), { headers: { Authorization: `Bearer ${getStoredToken() ?? ""}` } })
      .then((r) => (r.ok ? r.blob() : Promise.reject()))
      .then((b) => { if (vivo) { local = URL.createObjectURL(b); setUrl(local); } })
      .catch(() => undefined);
    return () => { vivo = false; if (local) URL.revokeObjectURL(local); };
  }, [ruta]);
  return url;
}

function Portada({ ruta, onCambiar }: { ruta: string | null; onCambiar: (ruta: string | null) => void }) {
  const entrada = useRef<HTMLInputElement>(null);
  const [subiendo, setSubiendo] = useState(false);
  const vista = usePortada(ruta);
  const subir = async (archivo: File | undefined) => {
    if (!archivo) return;
    if (!archivo.type.startsWith("image/")) { toast.error("La portada debe ser una imagen."); return; }
    setSubiendo(true);
    try {
      const creado = await businessService.uploadDocumentFile(archivo, null, "landing");
      onCambiar(toApiPath(creado.storage_url || `/documentos/archivos/${creado.id}/descargar`));
    } catch (e) {
      toast.error(mensaje(e, "No se pudo subir la portada."));
    } finally {
      setSubiendo(false);
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      {vista && <img src={vista} alt="Portada" className="h-12 w-12 rounded-lg border border-border object-cover" />}
      <Button variant="secondary" size="sm" disabled={subiendo} icon={subiendo ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ImageUp className="h-3.5 w-3.5" />} onClick={() => entrada.current?.click()}>
        {ruta ? "Cambiar portada" : "Subir portada"}
      </Button>
      {ruta && <Button variant="ghost" size="sm" icon={<X className="h-3.5 w-3.5" />} onClick={() => onCambiar(null)}>Quitar</Button>}
      <input ref={entrada} type="file" accept="image/*" className="hidden" aria-label="Portada" onChange={(e) => { void subir(e.target.files?.[0]); e.target.value = ""; }} />
    </div>
  );
}

const editable = (v: VideoAdmin): VideoGuardar => ({
  url_vertical: v.url_vertical, url_horizontal: v.url_horizontal, portada_vertical: v.portada_vertical, portada_horizontal: v.portada_horizontal,
  titulo: v.titulo, pie: v.pie, boton_texto: v.boton_texto, activo: v.activo,
});

function Espacio({ video, onGuardado }: { video: VideoAdmin; onGuardado: (lista: VideoAdmin[]) => void }) {
  const [datos, setDatos] = useState(() => editable(video));
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState("");
  // Al guardar un espacio vuelve la lista completa: los demás no pierden lo que se estaba escribiendo.
  const guardado = JSON.stringify(editable(video));
  useEffect(() => { setDatos(JSON.parse(guardado) as VideoGuardar); }, [guardado]);
  const poner = (cambio: Partial<VideoGuardar>) => setDatos((d) => ({ ...d, ...cambio }));

  const guardar = async () => {
    setGuardando(true);
    setError("");
    try {
      onGuardado(await videosService.guardar(video.lugar, datos));
      toast.success(datos.activo ? `«${video.nombre}» ya se ve así.` : `«${video.nombre}» quedó guardado, sin mostrarse.`);
    } catch (e) {
      setError(mensaje(e, "No se pudo guardar."));
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Card padding="md" className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-base font-semibold">{video.nombre}</h2>
          <p className="text-sm text-muted-foreground">{video.donde}</p>
        </div>
        <div className="flex items-center gap-2 text-sm font-medium">
          {datos.activo ? "Visible" : "Oculto"}
          <button type="button" role="switch" aria-checked={datos.activo} aria-label={`Mostrar ${video.nombre}`} onClick={() => poner({ activo: !datos.activo })}
            className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${datos.activo ? "bg-primary dark:bg-accent" : "bg-muted-foreground/30"}`}>
            <span className={`inline-block h-4 w-4 rounded-full bg-white shadow transition-transform dark:bg-background ${datos.activo ? "translate-x-6" : "translate-x-1"}`} />
          </button>
        </div>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        {FORMATOS.map(({ forma, titulo, url, portada }) => {
          const encuadre = video.vista[forma];
          return (
            <div key={forma} className="space-y-3">
              <Input label={titulo} hint="Enlace de YouTube, Vimeo o Bunny." placeholder="https://" value={datos[url] ?? ""} onChange={(e) => poner({ [url]: e.target.value || null })} />
              <Portada ruta={datos[portada]} onCambiar={(ruta) => poner({ [portada]: ruta })} />
              {encuadre && (
                <ReproductorVideo video={{ ...video.vista, vertical: forma === "vertical" ? encuadre : null, horizontal: forma === "horizontal" ? encuadre : null }}
                  className={forma === "vertical" ? "max-w-[150px]" : "max-w-[270px]"} />
              )}
            </div>
          );
        })}
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Input label="Título" value={datos.titulo} maxLength={120} onChange={(e) => poner({ titulo: e.target.value })} />
        {video.con_boton && <Input label="Texto del botón" value={datos.boton_texto ?? ""} maxLength={40} onChange={(e) => poner({ boton_texto: e.target.value || null })} />}
        <div className="md:col-span-2"><Input label="Texto de apoyo" value={datos.pie ?? ""} maxLength={160} onChange={(e) => poner({ pie: e.target.value || null })} /></div>
      </div>

      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{error}</p>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">
          {video.actualizado_por && video.fecha_actualizacion
            ? `Último cambio: ${video.actualizado_por} · ${new Date(`${video.fecha_actualizacion}Z`).toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric" })}`
            : "Todavía sin video."}
        </p>
        <Button disabled={JSON.stringify(datos) === guardado || guardando} onClick={() => { void guardar(); }}>{guardando ? "Guardando…" : "Guardar"}</Button>
      </div>
    </Card>
  );
}

/** Contenido › Videos: un espacio por lugar. Al guardar, se actualiza sin tocar código. */
export function VideosZarpi() {
  const [videos, setVideos] = useState<VideoAdmin[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { videosService.admin().then(setVideos).catch((e) => setError(mensaje(e, "No se pudieron cargar los videos."))); }, []);
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold">Videos de Zarpi</h1>
        <p className="mt-0.5 text-sm text-muted-foreground">
          Un espacio por lugar. Cambias el enlace y se actualiza solo. En celular sale la versión 9:16 y en computador la 16:9; si solo hay una, sale esa.
        </p>
      </div>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{error}</p>}
      {!videos && !error && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />Cargando videos…</p>}
      {videos?.map((v) => <Espacio key={v.lugar} video={v} onGuardado={setVideos} />)}
    </div>
  );
}
