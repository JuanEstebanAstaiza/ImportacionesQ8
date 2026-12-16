import { useCallback, useState, type ReactNode } from "react";

import { irARuta } from "@/app/rutas";
import { CONFIRMAR_CREAR_OPERACION } from "@apps/importaciones/features/ordenes/confirmaciones";
import { ApiError } from "@/services/api-client";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";

/**
 * La empresa confirma la propuesta elegida y crea la operación. Si el servidor no la
 * deja (p. ej. por una comisión vencida), lo explica en una ventana: antes el motivo
 * quedaba en un texto al final de la página y parecía que el botón no hacía nada.
 */
export function useConfirmarPropuesta(onConfirmar?: (propuestaId: string) => Promise<void>): {
  ventana: ReactNode;
  confirmando: string;
  /** `true` si la operación quedó creada. */
  confirmar: (propuestaId: string) => Promise<boolean>;
} {
  const [ventana, preguntar] = useConfirmacion();
  const [confirmando, setConfirmando] = useState("");

  const confirmar = useCallback(async (propuestaId: string) => {
    if (!onConfirmar || !(await preguntar(CONFIRMAR_CREAR_OPERACION))) return false;
    setConfirmando(propuestaId);
    try {
      await onConfirmar(propuestaId);
      return true;
    } catch (error) {
      setConfirmando("");
      const detalle = error instanceof ApiError ? (error.detail as { codigo?: string } | null) : null;
      const porComision = detalle?.codigo === "comision_vencida";
      const irACuenta = await preguntar({
        titulo: "No podemos crear la operación todavía",
        descripcion: error instanceof Error ? error.message : "Inténtalo otra vez.",
        confirmar: porComision ? "Ir a Mi cuenta con Zarpi" : null,
        cancelar: "Cerrar",
        irreversible: false,
      });
      if (porComision && irACuenta) irARuta("/empresa/cuenta-zarpi");
      return false;
    } finally {
      setConfirmando("");
    }
  }, [onConfirmar, preguntar]);

  return { ventana, confirmando, confirmar };
}
