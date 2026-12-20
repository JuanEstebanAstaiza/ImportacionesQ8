import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";

import { cuentasService, type CambioPorDetener } from "@/services/cuentas.service";
import { Logo, Button, Card } from "@shared/ui/design-system";

/** Enlace «No fui yo» del correo: se confirma con un clic, sin iniciar sesión. */
export function DetenerCambioCuenta({ token, onInicio }: { token: string; onInicio: () => void }) {
  const [cambio, setCambio] = useState<CambioPorDetener | null>(null);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const fallo = (e: unknown) => setError(e instanceof Error ? e.message : "No se pudo completar. Inténtalo otra vez.");

  useEffect(() => { cuentasService.consultarCambio(token).then(setCambio).catch(fallo); }, [token]);

  const detener = () => {
    setOcupado(true);
    setError("");
    cuentasService.detenerCambio(token).then(setCambio).catch(fallo).finally(() => setOcupado(false));
  };

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-background px-4 py-10">
      <Logo />
      <Card padding="lg" className="w-full max-w-md space-y-4 text-center">
        {cambio?.detenida ? <>
          <ShieldCheck className="mx-auto h-9 w-9 text-emerald-600" />
          <h1 className="text-xl font-semibold">Detuvimos el cambio</h1>
          <p className="text-sm text-muted-foreground">Los compradores no van a ver la cuenta {cambio.cuenta}. Zarpi ya está al tanto. Cambia tu contraseña y revisa quién está en tu Equipo.</p>
          <Button variant="primary" onClick={onInicio}>Entrar a Zarpi</Button>
        </> : cambio?.se_puede_detener ? <>
          <ShieldAlert className="mx-auto h-9 w-9 text-amber-600" />
          <h1 className="text-xl font-semibold">¿No fuiste tú?</h1>
          <p className="text-sm text-muted-foreground">Pidieron que los compradores paguen a {cambio.cuenta}. Si no lo reconoces, detenlo: esa cuenta queda congelada y Zarpi revisa qué pasó.</p>
          <Button variant="primary" loading={ocupado} disabled={ocupado} onClick={detener}>Detener el cambio</Button>
        </> : cambio ? <>
          <h1 className="text-xl font-semibold">No hay nada que detener</h1>
          <p className="text-sm text-muted-foreground">La cuenta {cambio.cuenta} ya no se usa.</p>
          <Button variant="secondary" onClick={onInicio}>Entrar a Zarpi</Button>
        </> : !error && <p className="text-sm text-muted-foreground">Revisando el enlace…</p>}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {error && !cambio && <Button variant="secondary" onClick={onInicio}>Entrar a Zarpi</Button>}
      </Card>
    </main>
  );
}
