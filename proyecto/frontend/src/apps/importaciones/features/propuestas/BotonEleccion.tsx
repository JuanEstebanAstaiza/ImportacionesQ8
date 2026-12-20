import { CheckCircle2, MessageSquareQuote, RefreshCw } from "lucide-react";

import type { BackendPropuesta } from "@/services/business.service";
import { Button } from "@shared/ui/design-system";
import { estaVencida, leerPropuesta, rangoDeCantidad } from "./calculo";
import { sinCotizar } from "./LineasReferencias";
import type { useEleccionPropuesta } from "./useEleccionPropuesta";

/**
 * El botón del comprador según en qué va la propuesta: elegir, retirar la
 * elección o, si venció, pedir que la actualicen. El mismo en la lista, el
 * detalle y el comparador.
 */
export function BotonEleccion({ propuesta: p, empresa, hermanas, eleccion, texto, cantidad, cantidades, size, className }: {
  propuesta: BackendPropuesta;
  empresa: string;
  /** Todas las propuestas de la solicitud. */
  hermanas: BackendPropuesta[];
  eleccion: ReturnType<typeof useEleccionPropuesta>;
  texto?: string;
  /** La cantidad que eligió el comprador en el detalle, si la cambió. */
  cantidad?: number | null;
  /** Las que cambió de las referencias extra ({ref_id: cantidad}). */
  cantidades?: Record<string, number> | null;
  size?: "sm";
  className?: string;
}) {
  const comun = { size, className };
  if (p.estado === "aceptada") return <Button variant="primary" {...comun} disabled>Conectada</Button>;
  if (p.estado !== "pendiente") return <Button variant="secondary" {...comun} disabled>No elegida</Button>;
  if (p.preaceptada_por_solicitante) {
    return <Button variant="secondary" {...comun} loading={eleccion.guardando} onClick={() => { void eleccion.retirar(p); }}>Retirar elección</Button>;
  }
  const otras = hermanas.filter((x) => x.id !== p.id);
  if (otras.some((x) => x.estado === "aceptada" || x.preaceptada_por_solicitante)) {
    return <Button variant="secondary" {...comun} disabled>Ya elegiste otra</Button>;
  }
  const datos = leerPropuesta(p.condiciones_adicionales);
  if (datos && estaVencida(datos)) {
    return p.actualizacion_pedida_en
      ? <Button variant="secondary" {...comun} disabled>Actualización pedida</Button>
      : <Button variant="primary" {...comun} loading={eleccion.guardando} icon={<RefreshCw className="h-4 w-4" />} onClick={() => { void eleccion.pedirActualizacion(p, empresa); }}>Pedir que la actualice</Button>;
  }
  const otra = cantidad != null && cantidad > 0 && cantidad !== p.cantidad ? cantidad : null;
  const rango = otra && datos ? rangoDeCantidad(datos.formulario) : null;
  if (otra && rango && (otra < rango.desde || otra > rango.hasta)) {
    return p.cantidad_pedida === otra
      ? <Button variant="secondary" {...comun} disabled>Precio pedido</Button>
      : <Button variant="primary" {...comun} loading={eleccion.guardando} icon={size ? undefined : <MessageSquareQuote className="h-4 w-4" />}
          onClick={() => { void eleccion.pedirActualizacion(p, empresa, otra); }}>
          Pedir precio para {otra.toLocaleString("es-CO")} u
        </Button>;
  }
  return (
    <Button variant="primary" {...comun} loading={eleccion.guardando} icon={size ? undefined : <CheckCircle2 className="h-4 w-4" />}
      onClick={() => { void eleccion.elegir(p, empresa, otras.some((x) => x.estado === "pendiente"), otra ?? undefined, cantidades ?? undefined); }}>
      {texto ?? (otra ? `Elegir ${otra.toLocaleString("es-CO")} unidades` : sinCotizar(datos) ? `Elegir sin ${sinCotizar(datos)}` : "Elegir esta propuesta")}
    </Button>
  );
}
