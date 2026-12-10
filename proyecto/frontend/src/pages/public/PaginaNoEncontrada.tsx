import { Compass } from "lucide-react";

import { Button } from "@shared/ui/design-system";

/** Dirección que no existe (revisión 9 dic, punto 15): antes llevaba al inicio sin decir nada. */
export function PaginaNoEncontrada({ onInicio, autenticado }: { onInicio: () => void; autenticado: boolean }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <Compass className="mx-auto h-10 w-10 text-primary dark:text-accent" aria-hidden="true" />
        <p className="mt-4 text-sm font-semibold text-muted-foreground">Error 404</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">Esta página no existe</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Puede que el enlace esté mal escrito o que la página ya no esté disponible.
        </p>
        <Button variant="primary" className="mt-6" onClick={onInicio}>
          {autenticado ? "Ir a mi panel" : "Ir al inicio"}
        </Button>
      </div>
    </main>
  );
}
