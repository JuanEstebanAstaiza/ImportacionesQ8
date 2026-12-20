import { useCallback, useRef, useState, type ReactNode } from "react";

import { irARuta } from "@/app/rutas";
import { CONFIRMAR_CREAR_OPERACION } from "@apps/importaciones/features/ordenes/confirmaciones";
import { ApiError } from "@/services/api-client";
import { cuentasService } from "@/services/cuentas.service";
import { cuentaCorta } from "@apps/importaciones/features/importador/cuentas";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";

/**
 * La empresa confirma la propuesta elegida y crea la operación. Si el servidor no la
 * deja (p. ej. por una comisión vencida), lo explica en una ventana: antes el motivo
 * quedaba en un texto al final de la página y parecía que el botón no hacía nada.
 */
export function useConfirmarPropuesta(onConfirmar?: (propuestaId: string, cuentaId?: string) => Promise<void>): {
  ventana: ReactNode;
  confirmando: string;
  /** `true` si la operación quedó creada. */
  confirmar: (propuestaId: string) => Promise<boolean>;
} {
  const [ventana, preguntar] = useConfirmacion();
  const [confirmando, setConfirmando] = useState("");
  const cuentaElegida = useRef<string | undefined>(undefined);

  const confirmar = useCallback(async (propuestaId: string) => {
    if (!onConfirmar) return false;
    // Con varias cuentas verificadas se elige cuál le muestra Zarpi al comprador; si no carga, va la principal.
    const cuentas = (await cuentasService.panel().catch(() => null))?.cuentas.filter((c) => c.estado === "verificada") ?? [];
    cuentaElegida.current = cuentas.find((c) => c.principal)?.id;
    const confirmada = await preguntar(cuentas.length < 2 ? CONFIRMAR_CREAR_OPERACION : {
      ...CONFIRMAR_CREAR_OPERACION,
      descripcion: (
        <div className="space-y-3">
          {CONFIRMAR_CREAR_OPERACION.descripcion}
          <label className="block space-y-1.5 text-foreground">
            <span className="font-medium">Cuenta a la que te paga el comprador</span>
            <select className="h-10 w-full rounded-lg border border-border bg-card px-3 text-sm" defaultValue={cuentaElegida.current}
              onChange={(e) => { cuentaElegida.current = e.target.value; }}>
              {cuentas.map((c) => <option key={c.id} value={c.id}>{cuentaCorta(c)}</option>)}
            </select>
          </label>
        </div>
      ),
    });
    if (!confirmada) return false;
    setConfirmando(propuestaId);
    try {
      await onConfirmar(propuestaId, cuentas.length > 1 ? cuentaElegida.current : undefined);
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
