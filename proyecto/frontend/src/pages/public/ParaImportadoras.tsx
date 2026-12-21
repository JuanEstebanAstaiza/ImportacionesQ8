import { BadgeCheck } from "lucide-react";

import { Button } from "@shared/ui/design-system";
import { ReproductorVideo } from "@shared/videos/ReproductorVideo";
import { useVideo } from "@shared/videos/useVideo";

const PASOS = [
  ["Crea tu cuenta", "Con el NIT, tu nombre y tu correo."],
  ["Completa el expediente", "Cámara de comercio, RUT, cédula del representante y certificación bancaria."],
  ["Zarpi revisa tu empresa", "Te avisamos cuando quede verificada."],
  ["Recibe solicitudes", "Cotizas solo lo que te interesa y no tiene costo."],
];

const irAPasos = () => document.getElementById("pasos-importadora")?.scrollIntoView({ behavior: "smooth", block: "center" });

/** Página pública /importadoras: por qué entrar a Zarpi y cómo registrar la empresa. */
export function ParaImportadoras({ onRegistrar, onEntrar }: { onRegistrar: () => void; onEntrar: () => void }) {
  const video = useVideo("importadoras");
  const soloVertical = video && !video.horizontal;
  return (
    <div className="space-y-16 py-6 sm:py-12">
      <section className={video ? `grid items-center gap-10 ${soloVertical ? "md:grid-cols-[1fr_300px]" : "lg:grid-cols-2"}` : "max-w-3xl"}>
        <div>
          <p className="text-sm font-semibold text-primary dark:text-accent">Para importadoras</p>
          <h1 className="mt-3 text-3xl font-bold leading-tight tracking-tight sm:text-4xl">Recibe solicitudes de compradores que ya saben qué quieren traer</h1>
          <p className="mt-4 text-base leading-relaxed text-muted-foreground">
            {video ? "Mira en 30 segundos cómo registrar tu empresa." : "Registra tu empresa, completa el expediente y empieza a cotizar."}
          </p>
          <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-3">
            <Button size="lg" onClick={onRegistrar}>{video?.boton_texto || "Registrar mi empresa"}</Button>
            <button type="button" onClick={onEntrar} className="text-sm font-medium text-primary underline-offset-4 hover:underline dark:text-accent">Ya tengo cuenta</button>
          </div>
        </div>
        {video && <ReproductorVideo video={video} onVerPasos={irAPasos} className={video.vertical ? `mx-auto max-w-[300px] ${soloVertical ? "" : "md:max-w-none"}` : ""} />}
      </section>

      <section id="pasos-importadora" className="scroll-mt-24">
        <h2 className="text-2xl font-bold tracking-tight">Cómo registrar tu empresa</h2>
        <ol className="mt-6 grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
          {PASOS.map(([titulo, texto], i) => (
            <li key={titulo} className="border-t-2 border-primary pt-4 dark:border-accent">
              <span className="text-sm font-semibold tabular-nums text-primary dark:text-accent">0{i + 1}</span>
              <h3 className="mt-1 font-semibold">{titulo}</h3>
              <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{texto}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="flex flex-col gap-5 rounded-2xl border border-border bg-card p-6 sm:flex-row sm:items-center sm:justify-between sm:p-8">
        <p className="flex items-start gap-3 text-sm leading-relaxed"><BadgeCheck className="mt-0.5 h-5 w-5 shrink-0 text-primary dark:text-accent" />
          <span>Facturas y cobras directamente al comprador, en la cuenta que registras. Zarpi no recibe el dinero de la operación.</span>
        </p>
        <Button className="shrink-0" onClick={onRegistrar}>Registrar mi empresa</Button>
      </section>
    </div>
  );
}
