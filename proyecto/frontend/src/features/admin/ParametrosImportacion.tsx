import { useCallback, useEffect, useMemo, useState } from "react";
import { CirclePlus, History, Loader2, RotateCcw, Save, SlidersHorizontal, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Button, Input } from "@shared/ui/design-system";
import { mensajeError } from "@apps/importaciones/features/tendencias/AprobacionComun";
import { Interruptor } from "@/features/admin/ModulosPlataforma";
import {
  parametrosImportacionService,
  type ParametroLista,
  type ParametrosImportacion as Datos,
  type ValoresParametros,
} from "@/services/parametrosImportacion.service";

/**
 * Parámetros de Importación: plazos (días hábiles sin festivos de Colombia),
 * cupos, reglas de rotación y las opciones de «¿Dónde lo recibes?». Un cambio
 * aplica a lo que ocurra después; los plazos ya fijados conservan su fecha.
 * Las etiquetas, ayudas y rangos vienen del backend, que es quien valida.
 */

/** Los números se editan como texto para poder vaciar el campo mientras se escribe. */
type Formulario = Record<string, string | string[]>;

function aFormulario(d: Datos): Formulario {
  const form: Formulario = {};
  d.numeros.forEach(({ clave }) => { form[clave] = String(d.valores[clave] ?? ""); });
  d.listas.forEach(({ clave }) => { form[clave] = [...((d.valores[clave] as string[]) ?? [])]; });
  (d.sino ?? []).forEach(({ clave }) => { form[clave] = d.valores[clave] ? "1" : "0"; });
  return form;
}

/** Solo se mandan los campos que cambiaron, para no pisar lo que otro admin guardó a la vez. */
function cambiosDe(form: Formulario, d: Datos): ValoresParametros {
  const cambios: ValoresParametros = {};
  d.numeros.forEach(({ clave }) => {
    const texto = String(form[clave] ?? "").trim();
    if (texto !== "" && Number(texto) !== d.valores[clave]) cambios[clave] = Number(texto);
  });
  d.listas.forEach(({ clave }) => {
    const lista = ((form[clave] as string[]) ?? []).map((x) => x.trim()).filter(Boolean);
    if (JSON.stringify(lista) !== JSON.stringify(d.valores[clave])) cambios[clave] = lista;
  });
  (d.sino ?? []).forEach(({ clave }) => {
    const activo = form[clave] === "1";
    if (activo !== Boolean(d.valores[clave])) cambios[clave] = activo;
  });
  return cambios;
}

function EditorLista({ meta, items, onCambiar }: { meta: ParametroLista; items: string[]; onCambiar: (items: string[]) => void }) {
  const [nuevo, setNuevo] = useState("");
  const agregar = () => {
    const texto = nuevo.trim();
    if (!texto) return;
    if (items.some((x) => x.trim().toLowerCase() === texto.toLowerCase())) {
      toast.error("Esa opción ya está en la lista.");
      return;
    }
    onCambiar([...items, texto]);
    setNuevo("");
  };
  return (
    <div className="rounded-xl border border-border bg-white p-4 shadow-sm dark:bg-card">
      <p className="text-sm font-semibold">{meta.etiqueta}</p>
      <p className="mb-3 text-xs text-muted-foreground">{meta.ayuda} Hasta {meta.max_items} opciones.</p>
      <ul className="space-y-1.5">
        {items.map((item, i) => (
          <li key={i} className="flex items-center gap-2">
            <input
              value={item}
              maxLength={meta.max_largo}
              onChange={(e) => onCambiar(items.map((actual, j) => (j === i ? e.target.value : actual)))}
              className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20 dark:bg-background"
              aria-label={`${meta.etiqueta} ${i + 1}`}
            />
            <button
              type="button"
              onClick={() => onCambiar(items.filter((_, j) => j !== i))}
              className="inline-flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-destructive"
              aria-label="Quitar"
              title="Quitar"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </li>
        ))}
        {items.length === 0 && <li className="text-xs text-muted-foreground">La lista no puede quedar vacía.</li>}
      </ul>
      <div className="mt-2 flex items-center gap-2">
        <input
          value={nuevo}
          maxLength={meta.max_largo}
          onChange={(e) => setNuevo(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); agregar(); } }}
          placeholder="Nueva opción"
          className="h-9 w-full rounded-lg border border-dashed border-border bg-white px-3 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20 dark:bg-background"
        />
        <Button size="sm" variant="secondary" icon={<CirclePlus className="h-3.5 w-3.5" />} onClick={agregar} disabled={!nuevo.trim()}>
          Agregar
        </Button>
      </div>
    </div>
  );
}

function fechaCambio(iso: string | null): string {
  if (!iso) return "";
  // El backend guarda UTC sin zona: se marca como tal para mostrar la hora local.
  const fecha = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
  return Number.isNaN(fecha.getTime()) ? iso : fecha.toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short" });
}

export function ParametrosImportacion({ onCambio }: { onCambio?: () => void }) {
  const [datos, setDatos] = useState<Datos | null>(null);
  const [form, setForm] = useState<Formulario | null>(null);
  const [error, setError] = useState("");
  const [guardando, setGuardando] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const respuesta = await parametrosImportacionService.ver();
      setDatos(respuesta);
      setForm(aFormulario(respuesta));
      setError("");
    } catch (err) {
      setError(mensajeError(err, "No pudimos cargar los parámetros."));
    }
  }, []);

  useEffect(() => { void cargar(); }, [cargar]);

  const cambios = form && datos ? cambiosDe(form, datos) : {};
  const hayCambios = Object.keys(cambios).length > 0;
  const grupos = useMemo(() => {
    const porGrupo = new Map<string, { numeros: Datos["numeros"]; sino: Datos["sino"] }>();
    const de = (g: string) => porGrupo.get(g) ?? { numeros: [], sino: [] };
    datos?.numeros.forEach((n) => { const g = de(n.grupo); porGrupo.set(n.grupo, { ...g, numeros: [...g.numeros, n] }); });
    (datos?.sino ?? []).forEach((n) => { const g = de(n.grupo); porGrupo.set(n.grupo, { ...g, sino: [...g.sino, n] }); });
    return [...porGrupo.entries()];
  }, [datos]);
  const claveSiNo = useMemo(() => new Set((datos?.sino ?? []).map((n) => n.clave)), [datos]);
  const leerValor = (clave: string, valor: string) => (claveSiNo.has(clave) ? (valor === "1" ? "Sí" : "No") : valor);
  const etiquetaDe = useMemo(() => {
    const mapa = new Map<string, string>();
    datos?.numeros.forEach((n) => mapa.set(n.clave, n.etiqueta));
    datos?.listas.forEach((l) => mapa.set(l.clave, l.etiqueta));
    (datos?.sino ?? []).forEach((l) => mapa.set(l.clave, l.etiqueta));
    return mapa;
  }, [datos]);

  async function guardar() {
    if (!hayCambios) return;
    setGuardando(true);
    try {
      const respuesta = await parametrosImportacionService.guardar(cambios);
      setDatos(respuesta);
      setForm(aFormulario(respuesta));
      toast.success("Parámetros guardados. Aplican a lo que ocurra desde ahora.");
      onCambio?.();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudieron guardar los parámetros."));
    } finally {
      setGuardando(false);
    }
  }

  if (error) {
    return <p className="rounded-xl border border-border bg-white p-6 text-center text-sm text-muted-foreground shadow-sm dark:bg-card">{error}</p>;
  }
  if (!datos || !form) {
    return <p className="flex items-center gap-2 px-1 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Cargando parámetros…</p>;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-white p-4 shadow-sm dark:bg-card">
        <div>
          <p className="flex items-center gap-2 text-base font-semibold">
            <SlidersHorizontal className="h-4 w-4 text-primary dark:text-accent" />
            Parámetros de Importación
          </p>
          <p className="text-sm text-muted-foreground">
            Los plazos se cuentan en días hábiles, sin festivos de Colombia. Un cambio aplica a lo que ocurra después:
            las solicitudes, elecciones y fracciones que ya tienen fecha la conservan.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="ghost" size="sm" icon={<RotateCcw className="h-3.5 w-3.5" />} disabled={!hayCambios || guardando} onClick={() => setForm(aFormulario(datos))}>
            Descartar
          </Button>
          <Button size="sm" icon={<Save className="h-3.5 w-3.5" />} loading={guardando} disabled={!hayCambios} onClick={() => void guardar()}>
            Guardar cambios
          </Button>
        </div>
      </div>

      {grupos.map(([grupo, { numeros, sino }]) => (
        <div key={grupo} className="rounded-xl border border-border bg-white p-4 shadow-sm dark:bg-card">
          <p className="mb-3 text-sm font-semibold">{grupo}</p>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {numeros.map(({ clave, etiqueta, ayuda, min, max, sufijo, defecto }) => (
              <Input
                key={clave}
                id={`param-${clave}`}
                label={etiqueta}
                type="number"
                inputMode="numeric"
                min={min}
                max={max}
                value={String(form[clave] ?? "")}
                onChange={(e) => setForm({ ...form, [clave]: e.target.value })}
                suffix={<span className="text-xs">{sufijo}</span>}
                hint={`${ayuda} Entre ${min} y ${max}; por defecto ${defecto}.`}
              />
            ))}
          </div>
          {sino.map(({ clave, etiqueta, ayuda, defecto }) => (
            <div key={clave} className="mt-4 flex items-start justify-between gap-4 border-t border-border/60 pt-4">
              <div>
                <p className="text-sm font-medium">{etiqueta}</p>
                <p id={`param-${clave}-ayuda`} className="text-xs text-muted-foreground">{ayuda} Por defecto {defecto ? "encendido" : "apagado"}.</p>
              </div>
              <Interruptor activo={form[clave] === "1"} disabled={guardando} etiqueta={etiqueta} descripcionId={`param-${clave}-ayuda`}
                onCambio={(activo) => setForm({ ...form, [clave]: activo ? "1" : "0" })} />
            </div>
          ))}
        </div>
      ))}

      {datos.listas.map((meta) => (
        <EditorLista key={meta.clave} meta={meta} items={(form[meta.clave] as string[]) ?? []}
          onCambiar={(items) => setForm({ ...form, [meta.clave]: items })} />
      ))}

      <div className="rounded-xl border border-border bg-white p-4 shadow-sm dark:bg-card">
        <p className="mb-2 flex items-center gap-2 text-sm font-semibold"><History className="h-4 w-4" /> Últimos cambios</p>
        {datos.cambios.length === 0 ? (
          <p className="text-xs text-muted-foreground">Todavía nadie ha cambiado los valores por defecto.</p>
        ) : (
          <ul className="divide-y divide-border/60">
            {datos.cambios.map((c, i) => (
              <li key={`${c.clave}-${c.fecha}-${i}`} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-xs">
                <span>
                  <span className="font-medium">{etiquetaDe.get(c.clave) ?? c.clave}</span>
                  <span className="text-muted-foreground">: {leerValor(c.clave, c.anterior)} → {leerValor(c.clave, c.nuevo)}</span>
                </span>
                <span className="text-muted-foreground">{c.autor ?? "Admin"} · {fechaCambio(c.fecha)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
