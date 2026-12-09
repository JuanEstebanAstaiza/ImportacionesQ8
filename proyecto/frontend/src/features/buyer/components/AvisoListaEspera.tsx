import { Hourglass } from "lucide-react";

/** Mismo texto que responde el backend (services/lista_espera.MENSAJE_EN_ESPERA). */
export const MENSAJE_LISTA_ESPERA =
  "Tu cuenta está en la lista de espera de apertura. Te avisaremos por correo cuando puedas publicar solicitudes.";

/** Registro público apagado: la cuenta navega, pero no publica hasta la apertura. */
export function AvisoListaEspera({ className = "" }: { className?: string }) {
  return (
    <div
      role="status"
      className={`flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs text-amber-900 dark:border-accent/30 dark:bg-accent/10 dark:text-accent ${className}`}
    >
      <Hourglass className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <p>
        <span className="font-semibold">Estás en la lista de espera.</span>{" "}
        {MENSAJE_LISTA_ESPERA.replace("Tu cuenta está en la lista de espera de apertura. ", "")}
      </p>
    </div>
  );
}
