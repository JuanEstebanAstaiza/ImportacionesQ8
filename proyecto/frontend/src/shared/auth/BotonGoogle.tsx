import { useEffect, useRef, useState } from "react";

import { useBrandTheme } from "@/hooks/useBrandTheme";

interface GoogleId {
  initialize: (opciones: { client_id: string; callback: (r: { credential: string }) => void; ux_mode: "popup"; use_fedcm_for_button?: boolean }) => void;
  renderButton: (destino: HTMLElement, opciones: Record<string, string | number>) => void;
}
const google = () => (window as unknown as { google?: { accounts?: { id?: GoogleId } } }).google?.accounts?.id;

let carga: Promise<void> | null = null;
function cargarGoogle(): Promise<void> {
  carga ??= new Promise<void>((listo, fallo) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = () => listo();
    script.onerror = () => { carga = null; script.remove(); fallo(new Error("Google no cargó")); };
    document.head.appendChild(script);
  });
  return carga;
}

/** El botón lo dibuja Google. Sin `clientId` (o si su script no carga) no aparece nada. */
export function BotonGoogle({ clientId, onCredencial }: { clientId: string; onCredencial: (credencial: string) => void }) {
  const destino = useRef<HTMLDivElement>(null);
  const alEntrar = useRef(onCredencial);
  alEntrar.current = onCredencial;
  const [falla, setFalla] = useState(false);
  const { dark } = useBrandTheme();

  useEffect(() => {
    if (!clientId) return;
    let vigente = true;
    cargarGoogle().then(() => {
      const id = google();
      if (!vigente || !id || !destino.current) return;
      id.initialize({ client_id: clientId, callback: (r) => alEntrar.current(r.credential), ux_mode: "popup", use_fedcm_for_button: true });
      destino.current.replaceChildren();
      id.renderButton(destino.current, {
        type: "standard", theme: dark ? "filled_black" : "outline", size: "large", text: "continue_with", shape: "rectangular",
        logo_alignment: "center", locale: "es", width: Math.min(400, destino.current.clientWidth || 320),
      });
    }).catch(() => { if (vigente) setFalla(true); });
    return () => { vigente = false; };
  }, [clientId, dark]);

  if (!clientId || falla) return null;
  return (
    <>
      <div className="flex items-center gap-3 text-xs text-muted-foreground"><span className="h-px flex-1 bg-border" />o<span className="h-px flex-1 bg-border" /></div>
      <div ref={destino} className="flex min-h-11 justify-center [color-scheme:light]" />
    </>
  );
}
