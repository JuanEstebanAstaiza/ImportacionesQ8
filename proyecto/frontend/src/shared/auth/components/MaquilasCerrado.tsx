import { LifeBuoy, LogOut, Mail } from "lucide-react";

import { Button, Logo } from "@shared/ui/design-system";

/**
 * Con Zarpi Maquilas apagado, la cuenta de una maquila no se queda en un error
 * rojo sin salida (revisión 9 dic): ve que abre pronto, y puede escribir a
 * Soporte o cerrar sesión.
 */
export function MaquilasCerrado({ onSoporte, onCerrarSesion }: { onSoporte: () => void; onCerrarSesion: () => void }) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="flex items-center border-b border-border px-6 py-3.5"><Logo /></header>
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="w-full max-w-md rounded-2xl border border-border bg-card p-8 text-center shadow-sm">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary dark:bg-accent/15 dark:text-accent">
            <Mail className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-semibold">Zarpi Maquilas abre pronto</h1>
          <p className="mt-2 text-sm text-muted-foreground">Te avisamos por correo.</p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            <Button variant="secondary" icon={<LifeBuoy className="h-4 w-4" />} onClick={onSoporte}>Soporte</Button>
            <Button variant="ghost" icon={<LogOut className="h-4 w-4" />} onClick={onCerrarSesion}>Cerrar sesión</Button>
          </div>
        </div>
      </main>
    </div>
  );
}
