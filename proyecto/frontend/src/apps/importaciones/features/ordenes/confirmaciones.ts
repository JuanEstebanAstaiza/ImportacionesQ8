import type { OpcionesConfirmacion } from "@shared/ui/ConfirmDialog";

/** Textos de las ventanas de confirmación de la operación (revisión 9 dic, punto 41). */
export const CONFIRMAR_CREAR_OPERACION: OpcionesConfirmacion = {
  titulo: "¿Confirmas y creas la operación?",
  descripcion: "Se abre la Conexión con el comprador y él recibe el aviso para pagar el anticipo a tu Cuenta Registrada.",
  confirmar: "Sí, crear operación",
};

export function confirmarEtapa(etapa: string): OpcionesConfirmacion {
  return {
    titulo: `¿Marcas la operación «${etapa}»?`,
    descripcion: "El comprador recibe el aviso con el soporte de la etapa.",
    confirmar: `Sí, marcar «${etapa}»`,
  };
}

export function confirmarPago(monto?: string | null): OpcionesConfirmacion {
  return {
    titulo: "¿Confirmas que recibiste este pago?",
    descripcion: `Confírmalo solo si el dinero${monto ? ` (${monto})` : ""} ya está en tu Cuenta Registrada. El comprador recibe el aviso.`,
    confirmar: "Sí, lo recibí",
  };
}
