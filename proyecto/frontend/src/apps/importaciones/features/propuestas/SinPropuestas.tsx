import type { Quote } from "@/types/quote";
import { usePlatformConfig } from "@/hooks/usePlatformConfig";
import { parseBackendDate } from "@/utils/date";
import { Card } from "@shared/ui/design-system";

/** Mientras llega la primera: cuántas la están cotizando, cuánto queda y por dónde avisamos. */
export function SinPropuestas({ quote }: { quote: Quote }) {
  const { avisos_whatsapp } = usePlatformConfig().config;
  const n = quote.importadorasCotizando ?? 0;
  const dias = quote.fechaLimitePropuestas && !quote.plazoSuspendidoEn
    ? Math.ceil((parseBackendDate(quote.fechaLimitePropuestas).getTime() - Date.now()) / 86_400_000) : 0;
  return (
    <Card padding="md" className="border-dashed text-center">
      <p className="font-semibold">Aún no hay propuestas</p>
      {n > 0 && <p className="mt-1 text-sm">{n === 1 ? "1 importadora está cotizando." : `${n} importadoras están cotizando.`}</p>}
      {dias > 0 && <p className="mt-1 text-sm">{dias === 1 ? "Vence en menos de un día." : `Vence en ${dias} días.`}</p>}
      {(n > 0 || dias > 0) && (
        <p className="mt-2 text-xs text-muted-foreground">Te avisamos {avisos_whatsapp ? "por WhatsApp" : "aquí y a tu correo"} cuando llegue la primera.</p>
      )}
    </Card>
  );
}
