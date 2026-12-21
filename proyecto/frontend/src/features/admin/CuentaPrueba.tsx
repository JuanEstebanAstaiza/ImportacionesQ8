/** Piezas de la marca «Cuenta de prueba» (Admin › Usuarios y Empresas, y las listas que la muestran). */
import type { AlcancePrueba } from "@/services/admin.service";

export type FiltroPrueba = "reales" | "prueba" | "todos";

export function pasaFiltroPrueba(filtro: FiltroPrueba, esPrueba: boolean | undefined): boolean {
  return filtro === "todos" || Boolean(esPrueba) === (filtro === "prueba");
}

export function EtiquetaPrueba() {
  return (
    <span className="inline-flex items-center rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800 dark:border-amber-400/40 dark:bg-amber-400/10 dark:text-amber-200">
      Prueba
    </span>
  );
}

const OPCIONES: Array<{ valor: FiltroPrueba; texto: string }> = [
  { valor: "reales", texto: "Reales" },
  { valor: "prueba", texto: "Prueba" },
  { valor: "todos", texto: "Todos" },
];

export function SelectorPrueba({ valor, onChange }: { valor: FiltroPrueba; onChange: (valor: FiltroPrueba) => void }) {
  return (
    <div role="group" aria-label="Cuentas reales o de prueba" className="inline-flex rounded-lg border border-border p-0.5">
      {OPCIONES.map((o) => (
        <button
          key={o.valor}
          type="button"
          aria-pressed={valor === o.valor}
          onClick={() => onChange(o.valor)}
          className={`min-h-8 rounded-md px-3 text-sm font-medium transition-colors ${
            valor === o.valor
              ? "bg-primary text-primary-foreground dark:bg-accent dark:text-accent-foreground"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {o.texto}
        </button>
      ))}
    </div>
  );
}

/** Celda de la tabla: la etiqueta con «Quitar», o el botón para marcar. */
export function CeldaPrueba({ esPrueba, nombre, onCambiar }: { esPrueba: boolean | undefined; nombre: string; onCambiar: () => void }) {
  return esPrueba ? (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <EtiquetaPrueba />
      <button type="button" onClick={onCambiar} aria-label={`Quitar la marca de prueba a ${nombre}`}
        className="text-xs font-medium text-muted-foreground underline hover:text-foreground">
        Quitar
      </button>
    </span>
  ) : (
    <button type="button" onClick={onCambiar} aria-label={`Marcar ${nombre} como prueba`}
      className="whitespace-nowrap rounded-md border border-border px-2.5 py-1.5 text-xs font-medium hover:bg-muted">
      Marcar
    </button>
  );
}

function enPalabras(a: AlcancePrueba): string {
  const partes = [
    [a.solicitudes, "solicitud", "solicitudes"],
    [a.propuestas, "propuesta", "propuestas"],
    [a.operaciones, "operación", "operaciones"],
    [a.lotes, "lote", "lotes"],
  ] as const;
  const con = partes.filter(([n]) => n > 0).map(([n, uno, varios]) => `${n} ${n === 1 ? uno : varios}`);
  return con.length > 1 ? `${con.slice(0, -1).join(", ")} y ${con[con.length - 1]}` : con[0] ?? "";
}

/** Texto de la ventana antes de marcar o quitar: dice cuánto deja de contar. */
export function textoConfirmacionPrueba(nombre: string, marcar: boolean, alcance: AlcancePrueba) {
  const cuanto = enPalabras(alcance);
  const total = alcance.solicitudes + alcance.propuestas + alcance.operaciones + alcance.lotes;
  return marcar
    ? {
        titulo: `¿Marcas ${nombre} como cuenta de prueba?`,
        descripcion: `${nombre} y todo lo que creó dejan de verse para las cuentas reales.${
          cuanto ? ` ${total === 1 ? "Deja" : "Dejan"} de contar en las cifras: ${cuanto}.` : ""
        } La cuenta sigue activa y no se borra nada.`,
        confirmar: "Marcar",
        irreversible: false,
      }
    : {
        titulo: `¿Quitas la marca de prueba a ${nombre}?`,
        descripcion: `Las cuentas reales vuelven a ver a ${nombre}${cuanto ? ` y en las cifras ${total === 1 ? "vuelve" : "vuelven"} a contar ${cuanto}` : ""}.`,
        confirmar: "Quitar marca",
        irreversible: false,
      };
}
