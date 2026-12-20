import { Button } from "@shared/ui/design-system";
import { ReproductorVideo } from "@shared/videos/ReproductorVideo";
import type { VideoPublico } from "@/services/videos.service";

const PASOS = [
  ["Producto ganador", "Escoge qué quieres traer."],
  ["Publícalo en Zarpi", "Pide cotización gratis."],
  ["Estudia el mercado", "Compara propuestas y decide."],
  ["Comienza a vender", "La importadora te entrega."],
];

const irAPasos = () => document.getElementById("pasos-en-texto")?.scrollIntoView({ behavior: "smooth", block: "center" });

/** «Cómo funciona» del inicio con el video: a la izquierda en computador, arriba en celular. */
export function ComoFuncionaVideo({ video, onCotizar, onVerImportadoras }: { video: VideoPublico; onCotizar: () => void; onVerImportadoras: () => void }) {
  return (
    <section id="como-funciona" className="scroll-mt-20 bg-background px-6 py-20">
      <div className={`mx-auto grid max-w-6xl items-center gap-10 ${video.horizontal ? "lg:grid-cols-2" : "md:grid-cols-[320px_1fr] md:gap-16"}`}>
        {/* En celular el título va antes del video; en computador, junto a los pasos. */}
        <div className={video.horizontal ? "lg:hidden" : "md:hidden"}><Titulo titulo={video.titulo} /></div>
        <div>
          <ReproductorVideo video={video} onVerPasos={irAPasos} className={video.vertical ? `mx-auto max-w-[320px] ${video.horizontal ? "md:max-w-none" : ""}` : ""} />
          {video.pie && <p className="mt-3 text-center text-sm text-muted-foreground">{video.pie}</p>}
        </div>
        <div>
          <div className={video.horizontal ? "hidden lg:block" : "hidden md:block"}><Titulo titulo={video.titulo} /></div>
          <ol id="pasos-en-texto" className="scroll-mt-24 divide-y divide-border md:mt-8">
            {PASOS.map(([titulo, texto], i) => (
              <li key={titulo} className="flex gap-5 py-4">
                <span className="w-7 shrink-0 text-lg font-bold tabular-nums text-primary dark:text-accent">0{i + 1}</span>
                <div><h3 className="font-semibold">{titulo}</h3><p className="mt-0.5 text-sm text-muted-foreground">{texto}</p></div>
              </li>
            ))}
          </ol>
          <div className="mt-7 flex flex-col gap-3 sm:flex-row">
            <Button size="lg" onClick={onCotizar}>{video.boton_texto || "Cotiza gratis"}</Button>
            <Button variant="secondary" size="lg" onClick={onVerImportadoras}>Ver importadoras</Button>
          </div>
        </div>
      </div>
    </section>
  );
}

function Titulo({ titulo }: { titulo: string }) {
  return (
    <>
      <p className="text-sm font-semibold text-primary dark:text-accent">Cómo funciona</p>
      <h2 className="mt-2 text-2xl font-bold tracking-tight sm:text-3xl">{titulo}</h2>
    </>
  );
}
