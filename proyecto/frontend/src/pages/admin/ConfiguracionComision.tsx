import { useCallback, useEffect, useState } from "react";
import { Percent, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";

import {
  comisionesService,
  type ConfiguracionComision as Configuracion,
  type SimulacionComision,
  type TramoConfig,
} from "@/services/comisiones.service";

const COP = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const EJEMPLO_SUBTOTAL = 24_405_000;

/** Fila editable: los números viajan como texto mientras se escriben. */
interface TramoForm {
  hasta: string;
  tasa: string;
}

function aFormulario(tramos: TramoConfig[]): TramoForm[] {
  return tramos.map((tramo) => ({ hasta: tramo.hasta_cop === null ? "" : String(tramo.hasta_cop), tasa: String(tramo.tasa_pct) }));
}

function aTramos(filas: TramoForm[]): TramoConfig[] {
  return filas.map((fila, indice) => ({
    hasta_cop: indice === filas.length - 1 || fila.hasta.trim() === "" ? null : Number(fila.hasta),
    tasa_pct: Number(fila.tasa.replace(",", ".")),
  }));
}

export function resumenTramos(tramos: TramoConfig[]): string {
  if (tramos.length === 1) return `${tramos[0].tasa_pct} % sobre todo el valor`;
  return tramos
    .map((tramo) => (tramo.hasta_cop === null ? `${tramo.tasa_pct} % sobre el resto` : `${tramo.tasa_pct} % hasta ${COP.format(tramo.hasta_cop)}`))
    .join(" · ");
}

function fechaHora(valor: string): string {
  const fecha = new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(valor) ? valor : `${valor}Z`);
  return fecha.toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short" });
}

/**
 * Admin › Comisiones › Configuración: tramos e IVA editables a mano.
 *
 * Los accesos rápidos solo llenan el formulario; nada se aplica hasta «Guardar».
 * Cada comisión guarda el cálculo con que se causó, así que un cambio aquí solo
 * afecta las operaciones que se confirmen después.
 */
export function ConfiguracionComision() {
  const [configuracion, setConfiguracion] = useState<Configuracion | null>(null);
  const [filas, setFilas] = useState<TramoForm[]>([]);
  const [iva, setIva] = useState("19");
  const [nota, setNota] = useState("");
  const [subtotal, setSubtotal] = useState(String(EJEMPLO_SUBTOTAL));
  const [simulacion, setSimulacion] = useState<SimulacionComision | null>(null);
  const [errorSimulacion, setErrorSimulacion] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState("");

  const llenar = useCallback((datos: Configuracion) => {
    setConfiguracion(datos);
    setFilas(aFormulario(datos.tramos));
    setIva(String(datos.iva_pct));
  }, []);

  useEffect(() => {
    comisionesService
      .configuracion()
      .then(llenar)
      .catch((fallo) => setError(fallo instanceof Error ? fallo.message : "No se pudo cargar la configuración."));
  }, [llenar]);

  // Vista previa con lo que hay en el formulario (sin guardar).
  useEffect(() => {
    if (!filas.length) return undefined;
    const valor = Number(subtotal);
    if (!Number.isFinite(valor) || valor < 0) return undefined;
    const temporizador = window.setTimeout(() => {
      comisionesService
        .simular({ subtotal_cop: Math.round(valor), tramos: aTramos(filas), iva_pct: Number(iva.replace(",", ".")) })
        .then((resultado) => {
          setSimulacion(resultado);
          setErrorSimulacion("");
        })
        .catch((fallo) => {
          setSimulacion(null);
          setErrorSimulacion(fallo instanceof Error ? fallo.message : "Revisa los tramos.");
        });
    }, 400);
    return () => window.clearTimeout(temporizador);
  }, [filas, iva, subtotal]);

  const cambiarFila = (indice: number, campo: keyof TramoForm, valor: string) => {
    setFilas((actuales) => actuales.map((fila, i) => (i === indice ? { ...fila, [campo]: valor } : fila)));
  };

  const agregarTramo = () => {
    // El nuevo tramo entra antes del último, que siempre es «el resto».
    setFilas((actuales) => [...actuales.slice(0, -1), { hasta: "", tasa: "" }, ...actuales.slice(-1)]);
  };

  const quitarTramo = (indice: number) => {
    setFilas((actuales) => (actuales.length > 1 ? actuales.filter((_, i) => i !== indice) : actuales));
  };

  const guardar = async () => {
    setGuardando(true);
    try {
      const datos = await comisionesService.guardarConfiguracion({
        tramos: aTramos(filas),
        iva_pct: Number(iva.replace(",", ".")),
        nota: nota.trim() || undefined,
      });
      llenar(datos);
      setNota("");
      toast.success("Configuración guardada. Aplica a las operaciones que se confirmen desde ahora.");
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No se pudo guardar la configuración.");
    } finally {
      setGuardando(false);
    }
  };

  if (error) {
    return <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>;
  }
  if (!configuracion) {
    return <p className="rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground">Cargando configuración...</p>;
  }

  const sinCambios =
    JSON.stringify(aTramos(filas)) === JSON.stringify(configuracion.tramos) && Number(iva.replace(",", ".")) === configuracion.iva_pct;

  return (
    <section className="space-y-4 rounded-xl border border-border bg-card p-5" aria-labelledby="config-comision">
      <header className="flex items-start gap-3">
        <Percent className="mt-1 h-5 w-5 text-primary" />
        <div>
          <h3 id="config-comision" className="font-semibold">Porcentaje de comisión</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Vigente: {resumenTramos(configuracion.tramos)} · IVA {configuracion.iva_pct} %. Cada tramo cobra su porcentaje solo
            sobre la parte del subtotal (sin IVA) que cae dentro de él.
          </p>
          {configuracion.gratuidad_activa ? (
            <p className="mt-2 text-sm text-amber-800">
              «Comisiones Zarpi gratis» está encendido en Módulos: mientras siga así no se causan comisiones nuevas.
            </p>
          ) : null}
        </div>
      </header>

      <div className="flex flex-wrap gap-2">
        {configuracion.accesos_rapidos.map((acceso) => (
          <button
            key={acceso.clave}
            type="button"
            className="rounded-md border border-border px-3 py-2 text-xs hover:bg-muted"
            onClick={() => setFilas(aFormulario(acceso.tramos))}
          >
            {acceso.nombre}
          </button>
        ))}
      </div>

      <div className="space-y-2">
        {filas.map((fila, indice) => {
          const ultimo = indice === filas.length - 1;
          return (
            <div key={indice} className="flex flex-wrap items-end gap-2">
              <label className="flex flex-col text-xs text-muted-foreground">
                Porcentaje
                <input
                  inputMode="decimal"
                  className="mt-1 h-9 w-24 rounded-md border border-border bg-background px-2 text-sm text-foreground"
                  value={fila.tasa}
                  onChange={(event) => cambiarFila(indice, "tasa", event.target.value)}
                  aria-label={`Porcentaje del tramo ${indice + 1}`}
                />
              </label>
              {ultimo ? (
                <p className="pb-2 text-sm text-muted-foreground">{filas.length === 1 ? "sobre todo el valor" : "sobre el resto del valor"}</p>
              ) : (
                <label className="flex flex-col text-xs text-muted-foreground">
                  Hasta (COP)
                  <input
                    inputMode="numeric"
                    className="mt-1 h-9 w-40 rounded-md border border-border bg-background px-2 text-sm text-foreground"
                    value={fila.hasta}
                    onChange={(event) => cambiarFila(indice, "hasta", event.target.value.replace(/\D/g, ""))}
                    aria-label={`Tope del tramo ${indice + 1}`}
                  />
                </label>
              )}
              {filas.length > 1 ? (
                <button
                  type="button"
                  className="mb-1 inline-flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted"
                  onClick={() => quitarTramo(indice)}
                  aria-label={`Quitar tramo ${indice + 1}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              ) : null}
            </div>
          );
        })}
        <button type="button" className="inline-flex items-center gap-1 text-xs text-primary underline" onClick={agregarTramo}>
          <Plus className="h-3 w-3" /> Agregar tramo
        </button>
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col text-xs text-muted-foreground">
          IVA (%)
          <input
            inputMode="decimal"
            className="mt-1 h-9 w-24 rounded-md border border-border bg-background px-2 text-sm text-foreground"
            value={iva}
            onChange={(event) => setIva(event.target.value)}
          />
        </label>
        <label className="flex min-w-60 flex-1 flex-col text-xs text-muted-foreground">
          Nota del cambio (opcional)
          <input
            maxLength={255}
            className="mt-1 h-9 rounded-md border border-border bg-background px-2 text-sm text-foreground"
            value={nota}
            onChange={(event) => setNota(event.target.value)}
            placeholder="Por qué cambia"
          />
        </label>
      </div>

      <div className="rounded-lg bg-muted/50 p-3 text-sm">
        <label className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          Simular con un subtotal de
          <input
            inputMode="numeric"
            className="h-8 w-36 rounded-md border border-border bg-background px-2 text-sm text-foreground"
            value={subtotal}
            onChange={(event) => setSubtotal(event.target.value.replace(/\D/g, ""))}
          />
        </label>
        {errorSimulacion ? <p className="mt-2 text-rose-700">{errorSimulacion}</p> : null}
        {simulacion && !errorSimulacion ? (
          <p className="mt-2">
            Comisión {COP.format(simulacion.base_comision_cop)} + IVA {COP.format(simulacion.iva_total_cop)} ={" "}
            <span className="font-semibold">{COP.format(simulacion.total_cop)}</span>
          </p>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          disabled={guardando || sinCambios || Boolean(errorSimulacion)}
          className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          onClick={() => void guardar()}
        >
          {guardando ? "Guardando..." : "Guardar"}
        </button>
        {!sinCambios ? (
          <button type="button" className="text-xs text-muted-foreground underline" onClick={() => llenar(configuracion)}>
            Descartar cambios
          </button>
        ) : null}
        <p className="text-xs text-muted-foreground">Las comisiones ya causadas conservan el cálculo con que nacieron.</p>
      </div>

      {configuracion.historial.length ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-xs text-muted-foreground">Historial de cambios ({configuracion.historial.length})</summary>
          <ul className="mt-2 space-y-2">
            {configuracion.historial.map((cambio) => (
              <li key={cambio.id} className="rounded-md border border-border p-2 text-xs">
                <p className="font-medium">
                  {fechaHora(cambio.fecha)} · {cambio.usuario_nombre ?? "Administrador"}
                </p>
                <p className="mt-1">
                  {resumenTramos(cambio.tramos)} · IVA {cambio.iva_pct} %
                </p>
                {cambio.tramos_anteriores ? (
                  <p className="text-muted-foreground">
                    Antes: {resumenTramos(cambio.tramos_anteriores)} · IVA {cambio.iva_pct_anterior} %
                  </p>
                ) : null}
                {cambio.nota ? <p className="mt-1 italic text-muted-foreground">{cambio.nota}</p> : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}
