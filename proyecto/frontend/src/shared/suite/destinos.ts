import type { Screen } from "@/app/rutas";

/**
 * Cómo se llega a cada app del selector radial. `undefined`: módulo apagado, no
 * se muestra. `null`: vista pública apagada, sale en gris («Próximamente») y no abre.
 */
export type DestinosSuite = Record<string, (() => void) | null | undefined>;

export function crearDestinosSuite(opts: {
  goTo: (screen: Screen) => void;
  /** Pantalla de inicio de Importaciones para quien ya tiene sesión. */
  inicioImportaciones: Screen;
  liquidacionesActiva: boolean;
  maquilasActiva: boolean;
  /** Admin › Módulos › «Maquilas visible al público». */
  maquilasVisible?: boolean;
  /** Admin › Módulos › «Marketplace visible al público». */
  marketplaceVisible?: boolean;
}): DestinosSuite {
  const { goTo, inicioImportaciones, liquidacionesActiva, maquilasActiva, maquilasVisible = true, marketplaceVisible = true } = opts;
  return {
    importaciones: () => goTo(inicioImportaciones),
    liquidaciones: liquidacionesActiva ? () => goTo("liq-landing") : undefined,
    marketplace: marketplaceVisible ? () => goTo("mkt-landing") : null,
    maquilas: !maquilasActiva ? undefined : maquilasVisible ? () => goTo("maq-landing") : null,
  };
}
