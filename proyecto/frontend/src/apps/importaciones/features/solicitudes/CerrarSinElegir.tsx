import { useState } from "react";
import { Button, Card, Textarea } from "@shared/ui/design-system";
import { Modal } from "@shared/ui/kit/Modal";
import { businessService, type MotivoCierre } from "@/services/business.service";
import { formatFechaColombia } from "@/utils/format";
import type { Quote } from "@/types/quote";

const MOTIVOS: Array<{ valor: MotivoCierre; etiqueta: string }> = [
  { valor: "precio", etiqueta: "Los precios no me sirven" },
  { valor: "tiempo", etiqueta: "Los tiempos de entrega no me sirven" },
  { valor: "condiciones", etiqueta: "Las condiciones no me convencen" },
  { valor: "ya_no_lo_necesito", etiqueta: "Ya no lo necesito" },
  { valor: "otro", etiqueta: "Otro motivo" },
];

export const ETIQUETA_MOTIVO_CIERRE: Record<string, string> = {
  ...Object.fromEntries(MOTIVOS.map((m) => [m.valor, m.etiqueta])),
  sin_respuesta: "No elegiste dentro del plazo",
};

/**
 * Decisión E del documento. Con propuestas y sin elección en curso, el comprador
 * ve hasta cuándo puede elegir y puede cerrar la solicitud diciendo por qué.
 * Cerrada, ve cuándo y por qué.
 */
export function CerrarSinElegir({ quote, onCerrada }: { quote: Quote; onCerrada?: () => Promise<void> | void }) {
  const [abierto, setAbierto] = useState(false);
  const [motivo, setMotivo] = useState<MotivoCierre | null>(null);
  const [detalle, setDetalle] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (quote.estadoPublico === "cerrada_sin_eleccion") {
    return (
      <Card padding="md" className="mb-5">
        <p className="font-semibold">Solicitud cerrada sin elección</p>
        <p className="text-sm text-muted-foreground">
          {quote.cerradaEn ? `Se cerró el ${formatFechaColombia(quote.cerradaEn)}. ` : ""}
          {quote.motivoCierre ? `Motivo: ${ETIQUETA_MOTIVO_CIERRE[quote.motivoCierre] ?? quote.motivoCierre}.` : ""}
          {" "}Ya no cuenta entre tus solicitudes en curso: si todavía lo necesitas, puedes crear una nueva.
        </p>
      </Card>
    );
  }
  if (quote.estadoPublico !== "con_propuestas") return null;

  const puedeEnviar = motivo !== null && (motivo !== "otro" || detalle.trim().length > 0) && !enviando;
  const cerrar = async () => {
    if (!motivo) return;
    setEnviando(true);
    setError(null);
    try {
      await businessService.closeWithoutChoosing(quote.id, motivo, detalle.trim() || undefined);
      setAbierto(false);
      await onCerrada?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo cerrar la solicitud.");
    } finally {
      setEnviando(false);
    }
  };

  return (
    <>
      <div className="mb-4 flex flex-col gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-muted-foreground">
          {quote.cierreSinEleccionEn
            ? `Si no eliges una propuesta, la solicitud se cierra sola al final del ${formatFechaColombia(quote.cierreSinEleccionEn)}. Te avisamos un día antes.`
            : "Si ninguna propuesta te sirve, puedes cerrar la solicitud sin elegir."}
        </p>
        <Button variant="secondary" size="sm" onClick={() => setAbierto(true)}>Cerrar sin elegir</Button>
      </div>
      <Modal open={abierto} onClose={() => setAbierto(false)} title="Cerrar sin elegir">
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Las importadoras sabrán que cerraste la solicitud, pero no el motivo: ese lo ve solo Zarpi para mejorar.
            Esto no se puede deshacer.
          </p>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium mb-1">¿Por qué la cierras?</legend>
            {MOTIVOS.map((m) => (
              <label key={m.valor} className="flex items-center gap-2 text-sm">
                <input type="radio" name="motivo-cierre" value={m.valor} checked={motivo === m.valor} onChange={() => setMotivo(m.valor)} />
                {m.etiqueta}
              </label>
            ))}
          </fieldset>
          {motivo === "otro" && (
            <Textarea label="Cuéntanos el motivo" value={detalle} maxLength={500} rows={3} onChange={(e) => setDetalle(e.target.value)} />
          )}
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAbierto(false)}>Volver</Button>
            <Button variant="primary" disabled={!puedeEnviar} onClick={() => { void cerrar(); }}>
              {enviando ? "Cerrando…" : "Cerrar la solicitud"}
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
