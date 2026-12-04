import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CirclePlus, RotateCcw, Save, Settings, Trash2 } from "lucide-react";

import { Button, Input } from "@shared/ui/design-system";
import { mensajeError } from "@apps/importaciones/flujo/formato";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useParametrosAdmin } from "@apps/importaciones/flujo/useFlujo";
import type { ParametrosAdmin } from "@apps/importaciones/flujo/tipos";
import { Aviso, Cargando, Tarjeta } from "@apps/importaciones/flujo/pantallas/comun/piezas";

/** Los números se editan como texto para poder vaciar el campo mientras se escribe. */
interface Formulario {
  numericos: Record<string, string>;
  lugares: string[];
}

function aFormulario(p: ParametrosAdmin): Formulario {
  return {
    numericos: Object.fromEntries(Object.entries(p.numericos).map(([k, v]) => [k, String(v.valor)])),
    lugares: [...p.lugares_recepcion],
  };
}

/** Solo lo que cambió, para no pisar lo que otro admin guardó a la vez. */
function cambiosDe(form: Formulario, original: ParametrosAdmin): Record<string, number | string[]> {
  const cambios: Record<string, number | string[]> = {};
  Object.entries(original.numericos).forEach(([clave, p]) => {
    const texto = (form.numericos[clave] ?? "").trim();
    if (texto !== "" && Number(texto) !== p.valor) cambios[clave] = Number(texto);
  });
  const lugares = form.lugares.map((l) => l.trim()).filter(Boolean);
  if (JSON.stringify(lugares) !== JSON.stringify(original.lugares_recepcion)) cambios.lugares_recepcion = lugares;
  return cambios;
}

/** Parámetros del flujo (plazos, cupos, lugares de recepción). */
export function ParametrosImportacion() {
  const { data, isLoading, error } = useParametrosAdmin();
  const [form, setForm] = useState<Formulario | null>(null);
  const [nuevo, setNuevo] = useState("");
  const [errorGuardar, setErrorGuardar] = useState<string | null>(null);

  // Se carga una vez: un refresco en segundo plano no pisa lo que se está editando.
  useEffect(() => {
    if (data && !form) setForm(aFormulario(data));
  }, [data, form]);

  const guardar = useAccion(
    (cambios: Record<string, number | string[]>) => flujoService.guardarParametros(cambios),
    (r) => {
      setForm(aFormulario(r));
      setErrorGuardar(null);
      toast.success("Parámetros guardados");
    },
  );

  if (isLoading || (!form && !error)) return <Cargando texto="Cargando parámetros…" />;
  if (error || !data || !form) {
    return <Tarjeta><p className="text-sm text-muted-foreground">No pudimos cargar los parámetros. {mensajeError(error, "")}</p></Tarjeta>;
  }

  const cambios = cambiosDe(form, data);
  const hayCambios = Object.keys(cambios).length > 0;

  function agregarLugar() {
    const texto = nuevo.trim();
    if (!texto || !form) return;
    if (form.lugares.some((l) => l.trim().toLowerCase() === texto.toLowerCase())) {
      toast.error("Ese lugar ya está en la lista.");
      return;
    }
    setForm({ ...form, lugares: [...form.lugares, texto] });
    setNuevo("");
  }

  function enviar() {
    guardar.mutate(cambios, {
      onError: (e) => {
        const texto = mensajeError(e);
        setErrorGuardar(texto);
        toast.error(texto);
      },
    });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-white p-4 shadow-sm">
        <div>
          <p className="flex items-center gap-2 text-base font-semibold">
            <Settings className="h-4 w-4" /> Parámetros de Importación
          </p>
          <p className="text-sm text-muted-foreground">Plazos en días hábiles de Colombia. Aplican a lo que pase desde que guardas.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="ghost" size="sm" icon={<RotateCcw className="h-3.5 w-3.5" />} disabled={!hayCambios || guardar.isPending} onClick={() => { setForm(aFormulario(data)); setErrorGuardar(null); }}>
            Descartar
          </Button>
          <Button variant="acento" size="sm" icon={<Save className="h-3.5 w-3.5" />} loading={guardar.isPending} disabled={!hayCambios} onClick={enviar}>
            Guardar
          </Button>
        </div>
      </div>

      {errorGuardar && <Aviso tono="error">{errorGuardar}</Aviso>}

      <Tarjeta titulo="Plazos y cupos">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Object.entries(data.numericos).map(([clave, p]) => (
            <Input
              key={clave}
              id={`imf-param-${clave}`}
              label={p.descripcion}
              type="number"
              inputMode="numeric"
              min={p.minimo}
              max={p.maximo}
              value={form.numericos[clave] ?? ""}
              onChange={(e) => setForm({ ...form, numericos: { ...form.numericos, [clave]: e.target.value } })}
              hint={`Entre ${p.minimo} y ${p.maximo}.`}
            />
          ))}
        </div>
      </Tarjeta>

      <Tarjeta titulo="Lugares de recepción">
        <p className="mb-3 text-xs text-muted-foreground">Opciones de «¿Dónde lo recibes?» en la solicitud nueva.</p>
        <ul className="space-y-1.5">
          {form.lugares.map((lugar, i) => (
            <li key={i} className="flex items-center gap-2">
              <input
                value={lugar}
                maxLength={60}
                onChange={(e) => setForm({ ...form, lugares: form.lugares.map((l, j) => (j === i ? e.target.value : l)) })}
                className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
                aria-label={`Lugar de recepción ${i + 1}`}
              />
              <button
                type="button"
                onClick={() => setForm({ ...form, lugares: form.lugares.filter((_, j) => j !== i) })}
                className="inline-flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-destructive"
                aria-label="Quitar"
                title="Quitar"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </li>
          ))}
          {form.lugares.length === 0 && <li className="text-xs text-muted-foreground">Deja al menos un lugar de recepción.</li>}
        </ul>
        <div className="mt-2 flex items-center gap-2">
          <input
            value={nuevo}
            maxLength={60}
            onChange={(e) => setNuevo(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); agregarLugar(); } }}
            placeholder="Nuevo lugar"
            className="h-9 w-full rounded-lg border border-dashed border-border bg-white px-3 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
          />
          <Button size="sm" variant="secondary" icon={<CirclePlus className="h-3.5 w-3.5" />} onClick={agregarLugar} disabled={!nuevo.trim()}>
            Agregar
          </Button>
        </div>
      </Tarjeta>
    </div>
  );
}
