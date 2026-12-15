import { Lock } from "lucide-react";

import { Button, Card } from "@shared/ui/design-system";

/** Pantalla que el rol no permite, abierta desde un enlace o escribiendo la dirección. */
export function SinPermiso({ onInicio }: { onInicio: () => void }) {
  return (
    <div className="flex justify-center py-16">
      <Card padding="lg" className="w-full max-w-md text-center">
        <Lock className="mx-auto h-8 w-8 text-muted-foreground" aria-hidden />
        <p className="mt-4 text-sm">Tu rol no permite ver esta página. Pídele acceso a un administrador de tu empresa.</p>
        <Button variant="primary" className="mt-5" onClick={onInicio}>Ir al inicio</Button>
      </Card>
    </div>
  );
}
