import { useEffect, useState } from "react";
import { ClipboardCheck } from "lucide-react";

import { businessService, type BackendExpedienteImportador } from "@/services/business.service";
import { Button } from "@shared/ui/design-system";
import { TarjetaVideo } from "@shared/videos/TarjetaVideo";

const TEXTOS: Record<string, { titulo: string; texto: (empresa: string) => string; boton: string }> = {
  en_revision: {
    titulo: "Revisamos tu empresa",
    texto: (e) => `${e} está en revisión. Te avisamos por correo y WhatsApp cuando la aprobemos.`,
    boton: "Ver expediente",
  },
  devuelto: {
    titulo: "Falta corregir tu expediente",
    texto: (e) => `Revisamos ${e} y hay algo por ajustar. Corrígelo y vuelve a enviarlo.`,
    boton: "Corregir expediente",
  },
  rechazada: {
    titulo: "No aprobamos tu empresa",
    texto: (e) => `${e} no pasó la revisión. Si crees que es un error, escríbenos por Soporte.`,
    boton: "Ver expediente",
  },
};
const POR_COMPLETAR = {
  titulo: "Completa tu expediente",
  texto: (e: string) => `${e} todavía no aparece ante los compradores. Sube lo que falta y la revisamos.`,
  boton: "Completar expediente",
};

/** La empresa sin aprobar entra igual y ve qué le falta; mientras falten documentos, con el video de cómo hacerlo. */
export function EmpresaEnRevision({ onExpediente }: { onExpediente: () => void }) {
  const [expediente, setExpediente] = useState<BackendExpedienteImportador | null>(null);
  useEffect(() => { void businessService.getImporterExpediente().then(setExpediente).catch(() => undefined); }, []);
  if (!expediente) return null;
  if (expediente.estado === "verificada") return <TarjetaVideo lugar="operar_importadora" />;

  const { titulo, texto, boton } = TEXTOS[expediente.estado] ?? POR_COMPLETAR;
  const documentos = expediente.documentos.filter((d) => !d.por_confirmar);
  const listos = documentos.filter((d) => !["faltante", "devuelto", "vencido"].includes(d.estado)).length;
  return (
    <>
    {expediente.faltantes.length > 0 && <TarjetaVideo lugar="dashboard_importadora" />}
    <section className="flex flex-col gap-4 rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-950 dark:border-amber-400/30 dark:bg-amber-400/10 dark:text-amber-50 sm:flex-row sm:items-center sm:p-5">
      <ClipboardCheck className="hidden h-6 w-6 shrink-0 sm:block" />
      <div className="min-w-0 flex-1">
        <h2 className="text-base font-semibold">{titulo}</h2>
        <p className="mt-0.5 text-sm">{texto(expediente.nombre_empresa)}</p>
        {expediente.faltantes.length > 0 && <p className="mt-2 text-sm font-medium">Faltan: {expediente.faltantes.join(", ")}.</p>}
        <div className="mt-3 flex max-w-sm items-center justify-between gap-3 text-xs font-medium">
          <span>Expediente</span><span>{listos} de {documentos.length} documentos</span>
        </div>
        <div className="mt-1.5 h-1.5 max-w-sm overflow-hidden rounded-full bg-amber-200 dark:bg-amber-400/20">
          <div className="h-full rounded-full bg-amber-600 dark:bg-amber-400" style={{ width: `${documentos.length ? (listos / documentos.length) * 100 : 0}%` }} />
        </div>
      </div>
      <Button className="shrink-0" onClick={onExpediente}>{boton}</Button>
    </section>
    </>
  );
}
