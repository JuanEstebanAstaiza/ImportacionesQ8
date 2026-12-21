import type { ReactNode } from "react";
import { BadgeCheck, Gift, Moon, Sun } from "lucide-react";

import { PublicSicLogo } from "@/components/navigation/PublicSicLogo";
import { useBrandTheme } from "@/hooks/useBrandTheme";
import { Logo } from "@shared/ui/design-system";
import type { LegalPage } from "@shared/legal/types";

const ENLACES: [LegalPage, string][] = [["data", "Tratamiento de Datos"], ["terms", "Términos"], ["payments", "Pagos y Reembolsos"]];

/** Marco de las páginas de entrada: por qué Zarpi a la izquierda (solo en escritorio) y el formulario a la derecha. */
export function MarcoEntrada({ onInicio, onPolicy, children }: {
  onInicio: () => void;
  onPolicy: (page: LegalPage) => void;
  children: ReactNode;
}) {
  const { dark, toggleTheme } = useBrandTheme();
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="flex items-center justify-between border-b border-border px-4 py-3.5 sm:px-6">
        <button type="button" onClick={onInicio} aria-label="Ir al inicio"><Logo /></button>
        <button type="button" onClick={toggleTheme} aria-label={dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}
          className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-primary hover:text-primary-foreground dark:hover:bg-accent dark:hover:text-accent-foreground">
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </header>

      <main className="flex flex-1 lg:grid lg:grid-cols-2">
        <section className="relative hidden flex-col justify-end overflow-hidden bg-primary p-12 text-white lg:flex xl:p-16">
          <img src="/brand/fondo-2.png" alt="" className="absolute inset-0 h-full w-full object-cover opacity-50" />
          <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/30 to-transparent" />
          <div className="relative max-w-lg">
            <h2 className="text-3xl font-semibold leading-tight tracking-tight xl:text-4xl">Importa de China con empresas verificadas.</h2>
            <p className="mt-4 text-base leading-relaxed text-white/85">
              Pide propuestas, compáralas con el precio puesto en tu bodega y paga solo a cuentas verificadas.
            </p>
            <ul className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm font-medium">
              <li className="flex items-center gap-2"><BadgeCheck className="h-4 w-4 text-accent" /> Importadoras verificadas</li>
              <li className="flex items-center gap-2"><Gift className="h-4 w-4 text-accent" /> Gratis en el lanzamiento</li>
            </ul>
          </div>
        </section>
        <div className="flex flex-1 items-start justify-center px-4 py-8 sm:items-center sm:py-12">
          <div className="w-full max-w-[400px]">{children}</div>
        </div>
      </main>

      <footer className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 border-t border-border px-4 py-4 text-center text-xs text-muted-foreground">
        <span>© 2026 Zarpi</span>
        {ENLACES.map(([pagina, texto]) => (
          <button key={pagina} type="button" onClick={() => onPolicy(pagina)} className="text-xs transition-colors hover:text-foreground">{texto}</button>
        ))}
        <PublicSicLogo />
      </footer>
    </div>
  );
}

export function TituloEntrada({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-semibold tracking-tight">{titulo}</h1>
      {children && <div className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{children}</div>}
    </div>
  );
}

export const CLASE_ENLACE = "[font-size:inherit] font-medium text-primary underline-offset-2 hover:underline dark:text-accent";
