import { useState } from "react";
import { Building2, ShoppingBag } from "lucide-react";

import { entradaService, type Perfil, type PerfilCuenta } from "@/services/entrada.service";
import type { LegalPage } from "@shared/legal/types";
import type { LoginResponse } from "@/types/auth";
import { Button } from "@shared/ui/design-system";
import { MarcoEntrada, TituloEntrada } from "./MarcoEntrada";

/** El otro perfil es otra cuenta con otro rol: se recarga la app para no mezclar lo ya cargado de la anterior. */
export async function abrirPerfil(iniciarSesionCon: (sesion: LoginResponse, email: string) => Promise<void>, sesion: LoginResponse, volver = ""): Promise<void> {
  await iniciarSesionCon(sesion, "");
  window.location.assign(volver || "/entrar");
}

export const textoPerfil = (p: PerfilCuenta) => p.perfil === "comprador"
  ? { titulo: "Comprar", detalle: "Importaciones y lotes" }
  : { titulo: p.empresa || "Mi empresa", detalle: "Solicitudes y operaciones" };

/** Solo con dos perfiles en el correo, y una vez: después se cambia desde la foto. */
export function ElegirPerfil({ perfiles, onElegido, onInicio, onPolicy }: {
  perfiles: PerfilCuenta[];
  onElegido: (sesion: LoginResponse) => Promise<void>;
  onInicio: () => void;
  onPolicy: (page: LegalPage) => void;
}) {
  const [elegido, setElegido] = useState<Perfil>(() => perfiles.find((p) => p.actual)?.perfil ?? "comprador");
  const [recordar, setRecordar] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");

  async function entrar() {
    setOcupado(true);
    setError("");
    try {
      await onElegido(await entradaService.elegirPerfil(elegido, recordar));
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No pudimos entrar con ese perfil.");
      setOcupado(false);
    }
  }

  return (
    <MarcoEntrada onInicio={onInicio} onPolicy={onPolicy}>
      <TituloEntrada titulo="¿Qué vas a hacer hoy?">Tu correo tiene dos perfiles.</TituloEntrada>
      <div role="radiogroup" aria-label="Perfil" className="space-y-3">
        {perfiles.map((p) => {
          const { titulo, detalle } = textoPerfil(p);
          const activo = p.perfil === elegido;
          const Icono = p.perfil === "comprador" ? ShoppingBag : Building2;
          return (
            <button key={p.perfil} type="button" role="radio" aria-checked={activo} onClick={() => setElegido(p.perfil)}
              className={`flex w-full items-center gap-3 rounded-xl border p-4 text-left transition-colors ${activo
                ? "border-primary bg-primary/5 dark:border-accent dark:bg-accent/10" : "border-border hover:border-primary/40 dark:hover:border-accent/40"}`}>
              <Icono className={`h-5 w-5 shrink-0 ${activo ? "text-primary dark:text-accent" : "text-muted-foreground"}`} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold">{titulo}</span>
                <span className="block text-sm text-muted-foreground">{detalle}</span>
              </span>
            </button>
          );
        })}
      </div>
      <label className="my-5 flex items-center gap-2.5 text-sm">
        <input type="checkbox" checked={recordar} onChange={(e) => setRecordar(e.target.checked)} className="h-4 w-4 accent-primary dark:accent-accent" />
        Recordar mi elección
      </label>
      {error && <p role="alert" className="mb-3 text-sm font-medium text-destructive">{error}</p>}
      <Button size="lg" fullWidth loading={ocupado} onClick={() => void entrar()}>Entrar</Button>
      <p className="mt-3 text-center text-xs text-muted-foreground">Después lo cambias desde tu foto, arriba.</p>
    </MarcoEntrada>
  );
}
