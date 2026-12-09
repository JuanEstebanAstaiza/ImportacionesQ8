import { useEffect, useState } from "react";
import { businessService, type PreguntaPropuesta } from "@/services/business.service";
import { Button } from "@shared/ui/design-system";
import { formatFechaColombia } from "@/utils/format";

export function PreguntasPropuesta({ propuestaId, lado, editable }: {
  propuestaId: string;
  lado: "comprador" | "empresa";
  editable: boolean;
}) {
  const [preguntas, setPreguntas] = useState<PreguntaPropuesta[]>([]);
  const [texto, setTexto] = useState("");
  const [respondiendo, setRespondiendo] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(true);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError("");
    businessService.listProposalQuestions(propuestaId)
      .then((filas) => { if (vigente) setPreguntas(filas); })
      .catch((err) => { if (vigente) setError(err instanceof Error ? err.message : "No se pudieron cargar las preguntas."); })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [propuestaId]);

  async function enviar() {
    if (!texto.trim()) return;
    setEnviando(true);
    setError("");
    try {
      if (lado === "comprador") {
        const nueva = await businessService.askProposalQuestion(propuestaId, texto.trim());
        setPreguntas((actuales) => [...actuales, nueva]);
      } else if (respondiendo) {
        const actualizada = await businessService.answerProposalQuestion(propuestaId, respondiendo, texto.trim());
        setPreguntas((actuales) => actuales.map((item) => item.id === actualizada.id ? actualizada : item));
        setRespondiendo(null);
      }
      setTexto("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo enviar el mensaje.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section className="border-t border-border pt-3 mt-3 space-y-3">
      <h4 className="text-sm font-semibold">Preguntas sobre esta propuesta</h4>
      <p className="text-xs text-muted-foreground">No incluyas teléfonos, correos, enlaces ni redes sociales.</p>
      {cargando && <p className="text-xs text-muted-foreground">Cargando preguntas…</p>}
      {!cargando && !error && preguntas.length === 0 && <p className="text-xs text-muted-foreground">Todavía no hay preguntas.</p>}
      {preguntas.map((item) => (
        <div key={item.id} className="rounded-lg border border-border p-3 text-sm space-y-2">
          <p className="whitespace-pre-wrap break-words"><strong>Comprador:</strong> {item.pregunta}</p>
          {item.respuesta
            ? <p className="whitespace-pre-wrap break-words"><strong>Importadora:</strong> {item.respuesta}</p>
            : <p className="text-xs text-muted-foreground">{item.estado === "vencida" ? "Plazo vencido; sigue pendiente de respuesta." : "Pendiente de respuesta"} · hasta el {formatFechaColombia(item.responder_hasta)}, al final del día en Colombia.</p>}
          {lado === "empresa" && editable && !item.respuesta && (
            <Button variant="secondary" size="sm" onClick={() => { setRespondiendo(item.id); setTexto(""); setError(""); }}>Responder</Button>
          )}
        </div>
      ))}
      {editable && (lado === "comprador" || respondiendo) && (
        <div className="space-y-2">
          <label className="block text-xs font-medium" htmlFor={`pregunta-${propuestaId}`}>
            {lado === "comprador" ? "Tu pregunta" : "Tu respuesta"}
          </label>
          <textarea id={`pregunta-${propuestaId}`} className="w-full rounded-lg border border-border bg-background p-2 text-sm" maxLength={2000}
            value={texto} onChange={(event) => setTexto(event.target.value)} />
          <div className="flex gap-2">
            <Button variant="primary" size="sm" loading={enviando} disabled={!texto.trim() || enviando} onClick={() => void enviar()}>Enviar</Button>
            {lado === "empresa" && <Button variant="ghost" size="sm" onClick={() => { setRespondiendo(null); setTexto(""); }}>Cancelar</Button>}
          </div>
        </div>
      )}
      {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
    </section>
  );
}
