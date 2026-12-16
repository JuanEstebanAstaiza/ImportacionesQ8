import { useCallback, useRef, useState, type ReactNode } from "react";
import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@shared/ui/kit/alert-dialog";
import { Button } from "@shared/ui/design-system";

/**
 * Ventana corta antes de un paso que no se devuelve (revisión 9 dic, punto 41):
 * elegir propuesta, crear la operación, marcar etapa, confirmar un pago.
 *
 *   const [ventana, confirmar] = useConfirmacion();
 *   if (!(await confirmar({ titulo: "¿Confirmas…?" }))) return;
 *   …
 *   return <>{ventana}…</>;
 */
export interface OpcionesConfirmacion {
  titulo: string;
  descripcion?: ReactNode;
  /** Texto del botón principal. Por defecto «Sí, confirmar»; `null` deja solo el de cerrar. */
  confirmar?: string | null;
  cancelar?: string;
  /** Por defecto avisa que no se puede deshacer; `false` lo quita. */
  irreversible?: boolean;
}

export function useConfirmacion(): [ReactNode, (opciones: OpcionesConfirmacion) => Promise<boolean>] {
  const [opciones, setOpciones] = useState<OpcionesConfirmacion | null>(null);
  const resolver = useRef<((valor: boolean) => void) | null>(null);

  const cerrar = useCallback((valor: boolean) => {
    resolver.current?.(valor);
    resolver.current = null;
    setOpciones(null);
  }, []);

  const confirmar = useCallback((nuevas: OpcionesConfirmacion) => {
    resolver.current?.(false);
    setOpciones(nuevas);
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  const ventana = (
    <AlertDialog open={opciones !== null} onOpenChange={(abierta) => { if (!abierta) cerrar(false); }}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{opciones?.titulo}</AlertDialogTitle>
          {(opciones?.descripcion || opciones?.irreversible !== false) && (
            <AlertDialogDescription asChild>
              <div className="space-y-2 text-sm text-muted-foreground">
                {opciones?.descripcion && <div>{opciones.descripcion}</div>}
                {opciones?.irreversible !== false && <p className="font-medium text-foreground">Esto no se puede deshacer.</p>}
              </div>
            </AlertDialogDescription>
          )}
        </AlertDialogHeader>
        <AlertDialogFooter>
          <Button variant="secondary" size="sm" onClick={() => cerrar(false)}>{opciones?.cancelar ?? "Volver"}</Button>
          {opciones?.confirmar !== null && (
            <Button variant="primary" size="sm" onClick={() => cerrar(true)}>
              {opciones?.confirmar ?? "Sí, confirmar"}
            </Button>
          )}
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );

  return [ventana, confirmar];
}
