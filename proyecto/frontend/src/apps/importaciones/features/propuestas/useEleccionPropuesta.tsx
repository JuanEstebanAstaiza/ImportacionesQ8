import { useState } from "react";
import { clsx } from "clsx";

import { MOTIVOS_ELECCION } from "@/config/business";
import { businessService, type BackendPropuesta, type MotivoEleccion } from "@/services/business.service";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { Button, Textarea } from "@shared/ui/design-system";
import { Modal } from "@shared/ui/kit/Modal";

/**
 * Elegir una propuesta o retirar la elección, igual desde la solicitud que
 * desde el detalle de la propuesta. Si hay otras, antes se pregunta qué decidió
 * la elección; si es la única, basta confirmar.
 */
export function useEleccionPropuesta(onCambio: () => Promise<void>) {
  const [ventanaConfirmacion, pedirConfirmacion] = useConfirmacion();
  const [eligiendo, setEligiendo] = useState<{ id: string; empresa: string; cantidad?: number; cantidades?: Record<string, number> } | null>(null);
  const [motivo, setMotivo] = useState<MotivoEleccion | null>(null);
  const [detalle, setDetalle] = useState("");
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [guardando, setGuardando] = useState(false);

  async function decidir(id: string, aceptar: boolean,
    extra?: { motivo_eleccion?: MotivoEleccion; motivo_detalle?: string; cantidad?: number; cantidades?: Record<string, number> }) {
    setError("");
    setMensaje("");
    setGuardando(true);
    try {
      await businessService.preAcceptProposal(id, aceptar, extra);
      setEligiendo(null);
      setMensaje(aceptar
        ? "Propuesta elegida. Espera la confirmación de la empresa para abrir el chat."
        : "Retiraste tu elección. Puedes elegir otra propuesta.");
      await onCambio();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar tu elección.");
    } finally {
      setGuardando(false);
    }
  }

  /** `cantidad`: la que eligió el comprador, si no es la de la propuesta. */
  async function elegir(propuesta: BackendPropuesta, empresa: string, hayOtras: boolean, cantidad?: number,
    cantidades?: Record<string, number>) {
    setError("");
    const otraCantidad = cantidad != null && cantidad !== propuesta.cantidad ? cantidad : undefined;
    const otras = cantidades && Object.keys(cantidades).length ? cantidades : undefined;
    if (hayOtras) {
      setMotivo(null);
      setDetalle("");
      setEligiendo({ id: propuesta.id, empresa, cantidad: otraCantidad, cantidades: otras });
      return;
    }
    const ok = await pedirConfirmacion({
      titulo: otraCantidad || otras
        ? otraCantidad ? `¿Pides ${otraCantidad.toLocaleString("es-CO")} unidades a ${empresa}?` : `¿Pides esas cantidades a ${empresa}?`
        : `¿Eliges la propuesta de ${empresa}?`,
      descripcion: otraCantidad || otras
        ? "La importadora confirma la cantidad dentro de su plazo y ahí se crea la operación. Mientras tanto puedes retirar tu elección."
        : "La importadora tiene un plazo para confirmarla y crear la operación. Mientras tanto puedes retirar tu elección.",
      confirmar: "Sí, elegir",
      irreversible: false,
    });
    if (ok) await decidir(propuesta.id, true, otraCantidad || otras ? { cantidad: otraCantidad, cantidades: otras } : undefined);
  }

  async function retirar(propuesta: BackendPropuesta) {
    const ok = await pedirConfirmacion({
      titulo: "¿Retiras tu elección?",
      descripcion: "La propuesta vuelve a quedar pendiente y la importadora ya no podrá confirmarla.",
      confirmar: "Sí, retirar",
      irreversible: false,
    });
    if (ok) await decidir(propuesta.id, false);
  }

  /** Sin cantidad: renovar una vencida. Con cantidad: el precio fuera de los escalones. */
  async function pedirActualizacion(propuesta: BackendPropuesta, empresa: string, cantidad?: number) {
    setError("");
    setMensaje("");
    setGuardando(true);
    try {
      await businessService.requestProposalUpdate(propuesta.id, cantidad);
      setMensaje(cantidad
        ? `Le pedimos a ${empresa} el precio para ${cantidad.toLocaleString("es-CO")} unidades. Te avisamos cuando actualice la propuesta.`
        : `Le pedimos a ${empresa} el precio actualizado. Te avisamos cuando lo envíe.`);
      await onCambio();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo pedir la actualización.");
    } finally {
      setGuardando(false);
    }
  }

  const ventanas = (
    <>
      {ventanaConfirmacion}
      <Modal open={Boolean(eligiendo)} onClose={() => setEligiendo(null)} title="¿Qué te hizo elegir esta propuesta?">
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Vas a elegir a <span className="font-medium text-foreground">{eligiendo?.empresa}</span> para esta solicitud. Tu respuesta ayuda a las demás empresas a mejorar sus próximas propuestas; no ven quién ganó ni a qué precio.
          </p>
          <p className="text-sm text-muted-foreground">Elegir no significa pagar. El chat se habilita cuando la empresa también confirma.</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2" role="radiogroup" aria-label="Motivo de la elección">
            {MOTIVOS_ELECCION.map((m) => (
              <button
                key={m.clave}
                type="button"
                role="radio"
                aria-checked={motivo === m.clave}
                onClick={() => setMotivo(m.clave)}
                className={clsx("rounded-xl border p-3 text-left transition-all", motivo === m.clave ? "border-primary bg-primary/5 dark:border-accent dark:bg-accent/10" : "border-border hover:border-primary/40")}
              >
                <p className="text-sm font-semibold">{m.etiqueta}</p>
                <p className="text-xs text-muted-foreground">{m.ayuda}</p>
              </button>
            ))}
          </div>
          <Textarea label="Detalle (opcional)" placeholder="Cuéntanos en una frase" value={detalle} maxLength={500} onChange={(e) => setDetalle(e.target.value)} />
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEligiendo(null)}>Cancelar</Button>
            <Button variant="primary" disabled={!motivo} loading={guardando}
              onClick={() => { if (eligiendo && motivo) void decidir(eligiendo.id, true, { motivo_eleccion: motivo, motivo_detalle: detalle.trim() || undefined, cantidad: eligiendo.cantidad, cantidades: eligiendo.cantidades }); }}>
              Elegir esta propuesta
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );

  return { elegir, retirar, pedirActualizacion, ventanas, error, mensaje, guardando };
}
