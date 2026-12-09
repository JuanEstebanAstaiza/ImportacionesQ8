import { useEffect, useState } from "react";
import { businessService, type AclaracionCotizacion } from "@/services/business.service";
import { formatFechaColombia } from "@/utils/format";
import { Button } from "@shared/ui/design-system";

export function AclaracionesSolicitud({ cotizacionId, lado, puedePreguntar = false }: {
  cotizacionId: string;
  lado: "comprador" | "empresa";
  puedePreguntar?: boolean;
}) {
  const [aclaraciones, setAclaraciones] = useState<AclaracionCotizacion[]>([]);
  const [texto, setTexto] = useState("");
  const [respondiendoId, setRespondiendoId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(true);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError("");
    businessService.listQuoteClarifications(cotizacionId)
      .then((filas) => { if (vigente) setAclaraciones(filas); })
      .catch((err) => { if (vigente) setError(err instanceof Error ? err.message : "No se pudieron cargar las aclaraciones."); })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [cotizacionId]);

  async function enviar() {
    if (!texto.trim()) return;
    setEnviando(true);
    setError("");
    try {
      if (lado === "empresa" && puedePreguntar) {
        const nueva = await businessService.askQuoteClarification(cotizacionId, texto.trim());
        setAclaraciones((actuales) => [...actuales, nueva]);
      } else if (lado === "comprador" && respondiendoId) {
        const respondida = await businessService.answerQuoteClarification(cotizacionId, respondiendoId, texto.trim());
        setAclaraciones((actuales) => actuales.map((item) => item.id === respondida.id ? respondida : item));
        setRespondiendoId(null);
      }
      setTexto("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo enviar la aclaración.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <section className="space-y-3 rounded-lg border border-border p-4">
      <div>
        <h3 className="text-sm font-semibold">Aclaraciones antes de proponer</h3>
        {lado === "empresa" && <p className="mt-1 text-xs text-muted-foreground">Solo tu empresa y el comprador pueden ver estas aclaraciones. No se comparten con otras importadoras.</p>}
        <p className="mt-1 text-xs text-muted-foreground">No incluyas teléfonos, correos, enlaces ni redes sociales.</p>
      </div>
      {cargando && <p className="text-xs text-muted-foreground">Cargando aclaraciones…</p>}
      {!cargando && !error && aclaraciones.length === 0 && <p className="text-xs text-muted-foreground">Todavía no hay aclaraciones.</p>}
      {aclaraciones.map((item) => (
        <div key={item.id} className="space-y-2 rounded-lg border border-border p-3 text-sm">
          <p className="whitespace-pre-wrap break-words"><strong>Importadora:</strong> {item.pregunta}</p>
          <p className="text-xs text-muted-foreground">Enviada el {formatFechaColombia(item.fecha_pregunta)} · {item.estado === "respondida" ? "Respondida" : "Pendiente de respuesta"}</p>
          {item.respuesta
            ? <p className="whitespace-pre-wrap break-words"><strong>Comprador:</strong> {item.respuesta}</p>
            : lado === "comprador" && (
              respondiendoId === item.id ? (
                <div className="space-y-2">
                  <label className="block text-xs font-medium" htmlFor={`respuesta-aclaracion-${item.id}`}>Tu respuesta</label>
                  <textarea id={`respuesta-aclaracion-${item.id}`} className="w-full rounded-lg border border-border bg-background p-2 text-sm" maxLength={2000}
                    value={texto} onChange={(event) => setTexto(event.target.value)} />
                  <div className="flex gap-2">
                    <Button variant="primary" size="sm" loading={enviando} disabled={!texto.trim() || enviando} onClick={() => void enviar()}>Enviar respuesta</Button>
                    <Button variant="ghost" size="sm" onClick={() => { setRespondiendoId(null); setTexto(""); }}>Cancelar</Button>
                  </div>
                </div>
              ) : (
                <Button variant="secondary" size="sm" onClick={() => { setRespondiendoId(item.id); setTexto(""); setError(""); }}>Responder</Button>
              )
            )}
        </div>
      ))}
      {lado === "empresa" && puedePreguntar && (
        <div className="space-y-2">
          <label className="block text-xs font-medium" htmlFor={`aclaracion-${cotizacionId}`}>Tu pregunta</label>
          <textarea id={`aclaracion-${cotizacionId}`} className="w-full rounded-lg border border-border bg-background p-2 text-sm" maxLength={2000}
            value={texto} onChange={(event) => setTexto(event.target.value)} />
          <Button variant="primary" size="sm" loading={enviando} disabled={!texto.trim() || enviando} onClick={() => void enviar()}>Solicitar aclaración</Button>
        </div>
      )}
      {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
    </section>
  );
}
