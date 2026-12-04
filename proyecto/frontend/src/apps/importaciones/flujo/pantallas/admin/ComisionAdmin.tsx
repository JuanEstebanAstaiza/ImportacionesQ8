import { useEffect, useMemo, useState } from "react";
import { clsx } from "clsx";
import { toast } from "sonner";
import { Calculator, CirclePlus, History, Percent, Save, Trash2, Wand2 } from "lucide-react";

import { Button, Input } from "@shared/ui/design-system";
import { fecha, fechaHora, fechaLimite, mensajeError, numero, pesos, type Tono } from "@apps/importaciones/flujo/formato";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useComisionesAdmin, useConfigComision } from "@apps/importaciones/flujo/useFlujo";
import type { Comision, EstadoComision, FraccionComision, SimulacionComision, Tramo } from "@apps/importaciones/flujo/tipos";
import { Etiqueta } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import { Aviso, Cargando, Dato, Tarjeta, avisarError } from "@apps/importaciones/flujo/pantallas/comun/piezas";

/** Fila del editor: los pesos se guardan como dígitos para poder vaciar el campo mientras se escribe. */
interface Fila {
  hasta: string;
  porcentaje: string;
}

const EJEMPLO_VALOR = "24405000";

const ESTADO_COMISION: Record<EstadoComision, { texto: string; tono: Tono }> = {
  pendiente: { texto: "Pendiente", tono: "espera" },
  vencida: { texto: "Vencida", tono: "atencion" },
  en_revision: { texto: "En revisión", tono: "activo" },
  pagada: { texto: "Pagada", tono: "exito" },
};

const ESTADO_FRACCION: Record<FraccionComision["estado"], string> = {
  por_causar: "Por causar",
  por_pagar: "Por pagar",
  pagada: "Pagada",
};

const soloDigitos = (v: string) => v.replace(/\D/g, "");
const conPuntos = (digitos: string) => (digitos ? Number(digitos).toLocaleString("es-CO") : "");

function aFilas(tramos: Tramo[]): Fila[] {
  return tramos.map((t) => ({ hasta: t.hasta == null ? "" : String(Math.round(t.hasta)), porcentaje: String(t.porcentaje) }));
}

/** Tramos del editor y, si no cuadran, el motivo (espejo de `validar_tramos` del backend). */
function leerTramos(filas: Fila[]): { tramos: Tramo[]; error: string | null } {
  if (!filas.length) return { tramos: [], error: "Define al menos un tramo" };
  const tramos: Tramo[] = [];
  let anterior = 0;
  for (let i = 0; i < filas.length; i += 1) {
    const f = filas[i];
    const pct = Number(f.porcentaje.replace(",", "."));
    if (f.porcentaje.trim() === "" || Number.isNaN(pct) || pct < 0 || pct > 50) {
      return { tramos, error: "Cada porcentaje debe estar entre 0 y 50" };
    }
    const ultimo = i === filas.length - 1;
    if (ultimo) {
      tramos.push({ hasta: null, porcentaje: pct });
    } else {
      const hasta = Number(f.hasta);
      if (!f.hasta || hasta <= anterior) return { tramos, error: "Los topes de los tramos deben ir de menor a mayor" };
      anterior = hasta;
      tramos.push({ hasta, porcentaje: pct });
    }
  }
  return { tramos, error: null };
}

function resumenTramos(tramos: Tramo[]): string {
  let desde = 0;
  return tramos
    .map((t) => {
      const texto = t.hasta == null
        ? `${numero(t.porcentaje)} % ${desde ? `sobre ${pesos(desde)}` : "sobre todo el valor"}`
        : `${numero(t.porcentaje)} % ${desde ? `de ${pesos(desde)} a ${pesos(t.hasta)}` : `de los primeros ${pesos(t.hasta)}`}`;
      desde = t.hasta ?? desde;
      return texto;
    })
    .join(" · ");
}

// ---------- Configuración ----------

function Configuracion() {
  const { data, isLoading, error } = useConfigComision();
  const [filas, setFilas] = useState<Fila[] | null>(null);
  const [iva, setIva] = useState("19");
  const [nota, setNota] = useState("");
  const [valor, setValor] = useState(EJEMPLO_VALOR);
  const [simulacion, setSimulacion] = useState<SimulacionComision | null>(null);
  const [errorSim, setErrorSim] = useState<string | null>(null);

  // Se carga una vez: un refresco en segundo plano no pisa lo que se está editando.
  useEffect(() => {
    if (data && !filas) {
      setFilas(aFilas(data.tramos));
      setIva(String(data.iva_pct));
    }
  }, [data, filas]);

  const { tramos, error: errorTramos } = useMemo(() => leerTramos(filas ?? []), [filas]);
  const ivaNum = Number(iva.replace(",", "."));
  const errorIva = iva.trim() === "" || Number.isNaN(ivaNum) || ivaNum < 0 || ivaNum > 30 ? "El IVA debe estar entre 0 y 30 %" : null;
  const valorNum = Number(valor);

  // Simulador en vivo con los tramos del editor (sin guardar nada).
  const claveSim = JSON.stringify(tramos) + valor;
  useEffect(() => {
    if (!filas || errorTramos || !valorNum) {
      setSimulacion(null);
      return;
    }
    let vigente = true;
    const t = setTimeout(() => {
      flujoService
        .simularComision(valorNum, tramos)
        .then((r) => { if (vigente) { setSimulacion(r); setErrorSim(null); } })
        .catch((e) => { if (vigente) { setSimulacion(null); setErrorSim(mensajeError(e)); } });
    }, 350);
    return () => { vigente = false; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [claveSim, Boolean(filas), errorTramos]);

  const guardar = useAccion(
    (a: { tramos: Tramo[]; iva: number; nota?: string }) => flujoService.guardarConfigComision(a.tramos, a.iva, a.nota),
    (r) => {
      setFilas(aFilas(r.tramos));
      setIva(String(r.iva_pct));
      setNota("");
      toast.success("Comisión guardada. Aplica a las Operaciones nuevas.");
    },
  );

  if (isLoading || (!filas && !error)) return <Cargando texto="Cargando la configuración…" />;
  if (error || !data || !filas) {
    return <Tarjeta><p className="text-sm text-muted-foreground">No pudimos cargar la configuración. {mensajeError(error, "")}</p></Tarjeta>;
  }

  const cambiarFila = (i: number, cambio: Partial<Fila>) => setFilas(filas.map((f, j) => (j === i ? { ...f, ...cambio } : f)));
  const quitarFila = (i: number) => setFilas(filas.filter((_, j) => j !== i));
  // El tramo nuevo entra antes del último, que siempre es «sin límite».
  const agregarFila = () => setFilas([...filas.slice(0, -1), { hasta: "", porcentaje: "" }, ...filas.slice(-1)]);
  const ivaSim = simulacion ? Math.round((simulacion.comision_cop * (errorIva ? 0 : ivaNum)) / 100) : 0;

  return (
    <>
      {!data.activa && (
        <Aviso tono="alerta">La comisión está apagada en Admin › Módulos: no se causa ni bloquea.</Aviso>
      )}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Tarjeta titulo={<span className="flex items-center gap-2"><Percent className="h-4 w-4" /> Tramos de la comisión</span>}>
          <p className="mb-3 text-xs text-muted-foreground">
            Comisión marginal sobre el Valor Base (subtotal sin IVA de la Propuesta aceptada): cada tramo cobra su porcentaje solo sobre la parte del valor que cae en él.
          </p>

          <div className="mb-4 flex flex-wrap gap-2">
            {Object.entries(data.accesos_rapidos).map(([clave, acceso]) => (
              <Button
                key={clave}
                size="sm"
                variant="secondary"
                icon={<Wand2 className="h-3.5 w-3.5" />}
                onClick={() => setFilas(aFilas(acceso.tramos))}
                title="Llena el editor; no guarda"
              >
                {acceso.nombre.startsWith("Tramos") ? `Aplicar ${acceso.nombre}` : acceso.nombre}
              </Button>
            ))}
          </div>

          <div className="space-y-2">
            <div className="hidden grid-cols-[minmax(0,1fr)_120px_36px] gap-2 text-xs text-muted-foreground sm:grid">
              <span>Hasta (pesos)</span>
              <span>Porcentaje</span>
              <span />
            </div>
            {filas.map((f, i) => {
              const ultimo = i === filas.length - 1;
              return (
                <div key={i} className="grid grid-cols-[minmax(0,1fr)_96px_36px] items-center gap-2 sm:grid-cols-[minmax(0,1fr)_120px_36px]">
                  <input
                    aria-label={`Tope del tramo ${i + 1}`}
                    inputMode="numeric"
                    disabled={ultimo}
                    placeholder={ultimo ? "Sin límite" : "Tope en pesos"}
                    value={ultimo ? "" : conPuntos(f.hasta)}
                    onChange={(e) => cambiarFila(i, { hasta: soloDigitos(e.target.value) })}
                    className="h-9 w-full rounded-lg border border-border bg-white px-3 text-sm disabled:bg-muted disabled:text-muted-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
                  />
                  <div className="relative">
                    <input
                      aria-label={`Porcentaje del tramo ${i + 1}`}
                      inputMode="decimal"
                      value={f.porcentaje}
                      onChange={(e) => cambiarFila(i, { porcentaje: e.target.value.replace(/[^\d.,]/g, "") })}
                      className="h-9 w-full rounded-lg border border-border bg-white pl-3 pr-7 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
                    />
                    <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">%</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => quitarFila(i)}
                    disabled={filas.length === 1}
                    className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-destructive disabled:opacity-40"
                    aria-label="Quitar tramo"
                    title="Quitar tramo"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              );
            })}
            <Button size="sm" variant="ghost" icon={<CirclePlus className="h-3.5 w-3.5" />} onClick={agregarFila}>
              Agregar tramo
            </Button>
            <p className="text-xs text-muted-foreground">El último tramo no lleva tope: cubre todo lo que sigue.</p>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-[140px_minmax(0,1fr)]">
            <Input
              label="IVA"
              inputMode="decimal"
              value={iva}
              onChange={(e) => setIva(e.target.value.replace(/[^\d.,]/g, ""))}
              suffix={<span className="text-xs">%</span>}
              error={errorIva ?? undefined}
            />
            <Input label="Nota del cambio (opcional)" maxLength={255} value={nota} onChange={(e) => setNota(e.target.value)} placeholder="Por qué se cambia" />
          </div>

          {errorTramos && <Aviso tono="error" className="mt-3">{errorTramos}</Aviso>}

          <div className="mt-4 flex flex-col gap-2 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-muted-foreground">
              Cambiar el % no altera las comisiones ya causadas: cada Operación guarda los tramos con que se calculó.
            </p>
            <Button
              variant="acento"
              icon={<Save className="h-4 w-4" />}
              loading={guardar.isPending}
              disabled={Boolean(errorTramos || errorIva)}
              onClick={() => guardar.mutate({ tramos, iva: ivaNum, nota: nota.trim() || undefined }, { onError: (e) => avisarError(e) })}
            >
              Guardar
            </Button>
          </div>
        </Tarjeta>

        <Tarjeta titulo={<span className="flex items-center gap-2"><Calculator className="h-4 w-4" /> Simulador</span>}>
          <Input
            label="Valor base (subtotal sin IVA)"
            inputMode="numeric"
            prefix={<span className="text-xs">$</span>}
            value={conPuntos(valor)}
            onChange={(e) => setValor(soloDigitos(e.target.value))}
            hint="Calcula con los tramos del editor, aunque no estén guardados."
          />
          <div className="mt-4">
            {errorTramos ? (
              <p className="text-sm text-muted-foreground">Corrige los tramos para simular.</p>
            ) : errorSim ? (
              <Aviso tono="error">{errorSim}</Aviso>
            ) : simulacion ? (
              <>
                <ul className="divide-y divide-border text-sm">
                  {simulacion.detalle.map((d, i) => (
                    <li key={i} className="flex items-start justify-between gap-2 py-2">
                      <span className="min-w-0 text-muted-foreground">
                        {numero(d.porcentaje)} % de {pesos(d.base)}
                        <span className="block text-[11px]">
                          {d.hasta == null ? `Desde ${pesos(d.desde)}` : `De ${pesos(d.desde)} a ${pesos(d.hasta)}`}
                        </span>
                      </span>
                      <span className="flex-shrink-0 font-medium">{pesos(d.valor)}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-2 rounded-lg bg-muted px-3 py-2.5">
                  <p className="text-sm font-semibold">Comisión: {pesos(simulacion.comision_cop)} + IVA</p>
                  {!errorIva && (
                    <p className="text-xs text-muted-foreground">
                      IVA {numero(ivaNum)} %: {pesos(ivaSim)} · Total {pesos(simulacion.comision_cop + ivaSim)}
                    </p>
                  )}
                </div>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">Escribe un valor base.</p>
            )}
          </div>
        </Tarjeta>
      </div>

      <Tarjeta titulo={<span className="flex items-center gap-2"><History className="h-4 w-4" /> Historial de cambios</span>}>
        {data.historial.length === 0 ? (
          <p className="text-sm text-muted-foreground">Todavía no hay cambios: rigen los tramos del Anexo 1.3.</p>
        ) : (
          <ol className="space-y-3">
            {data.historial.map((h, i) => (
              <li key={i} className="border-l-2 border-border pl-3">
                <p className="text-sm text-foreground">{resumenTramos(h.tramos)} · IVA {numero(h.iva_pct)} %</p>
                <p className="text-xs text-muted-foreground">{[h.usuario || "Sin usuario", fechaHora(h.fecha)].join(" · ")}</p>
                {h.nota && <p className="text-xs text-muted-foreground">«{h.nota}»</p>}
              </li>
            ))}
          </ol>
        )}
      </Tarjeta>
    </>
  );
}

// ---------- Comisiones por importadora ----------

function FilaComision({ c }: { c: Comision }) {
  const [nuevoValor, setNuevoValor] = useState("");
  const pagada = useAccion((fraccionId: string) => flujoService.fraccionPagada(fraccionId), () => toast.success("Fracción marcada como pagada"));
  const resolver = useAccion(
    (valor: number | undefined) => flujoService.resolverObjecion(c.id, valor),
    () => {
      setNuevoValor("");
      toast.success("Objeción resuelta");
    },
  );
  const estado = ESTADO_COMISION[c.estado] ?? { texto: c.estado, tono: "cerrado" as Tono };

  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-foreground">Operación {c.codigo_operacion}</p>
          {c.producto && <p className="truncate text-xs text-muted-foreground">{c.producto}</p>}
        </div>
        <Etiqueta texto={estado.texto} tono={estado.tono} />
      </div>
      <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Dato etiqueta="Valor base">{pesos(c.valor_base_cop)}</Dato>
        <Dato etiqueta="Comisión">
          <span className="font-medium">{pesos(c.comision_cop)}</span> + IVA {pesos(c.iva_cop)}
        </Dato>
        <Dato etiqueta="Causada">{fecha(c.fecha_creacion)}</Dato>
      </div>

      {c.fracciones.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {c.fracciones.map((f) => (
            <li
              key={f.id}
              className={clsx(
                "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm",
                f.vencida ? "border-rose-300 bg-rose-50 dark:border-rose-500/40 dark:bg-rose-500/10" : "border-border",
              )}
            >
              <div className="min-w-0">
                <p className="text-foreground">
                  {f.nombre} · {numero(f.porcentaje)} % · <span className="font-medium">{pesos(f.monto_cop)}</span>
                </p>
                <p className={clsx("text-xs", f.vencida ? "font-medium text-rose-700 dark:text-rose-300" : "text-muted-foreground")}>
                  {f.estado === "pagada"
                    ? `Pagada el ${fecha(f.pagada_en)}`
                    : f.vencida
                      ? `Vencida desde ${fecha(f.vence_en)}`
                      : f.vence_en
                        ? `${ESTADO_FRACCION[f.estado]} · vence ${fechaLimite(f.vence_en)}`
                        : ESTADO_FRACCION[f.estado]}
                </p>
              </div>
              {f.estado === "por_pagar" && (
                <Button
                  size="sm"
                  variant="secondary"
                  loading={pagada.isPending && pagada.variables === f.id}
                  disabled={pagada.isPending}
                  onClick={() => pagada.mutate(f.id, { onError: (e) => avisarError(e) })}
                >
                  Marcar pagada
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      {c.estado === "en_revision" && (
        <div className="mt-3 rounded-lg border border-border bg-muted/40 p-3">
          <p className="text-xs font-semibold text-foreground">
            Objeción de la importadora{c.limite_revision_en ? ` · resolver ${fechaLimite(c.limite_revision_en)}` : ""}
          </p>
          <p className="mt-1 whitespace-pre-line text-sm text-foreground">{c.objecion || "—"}</p>
          <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="sm:w-56">
              <Input
                label="Nuevo valor de la comisión (opcional)"
                inputMode="numeric"
                prefix={<span className="text-xs">$</span>}
                value={conPuntos(nuevoValor)}
                onChange={(e) => setNuevoValor(soloDigitos(e.target.value))}
                placeholder="Igual al actual"
              />
            </div>
            <Button
              size="sm"
              variant="secondary"
              loading={resolver.isPending}
              onClick={() => resolver.mutate(nuevoValor ? Number(nuevoValor) : undefined, { onError: (e) => avisarError(e) })}
            >
              Resolver
            </Button>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">Sin valor nuevo se confirma la comisión que había; con valor nuevo se reparten de nuevo las fracciones sin pagar.</p>
        </div>
      )}
    </li>
  );
}

function Comisiones() {
  const { data, isLoading, error } = useComisionesAdmin();

  const grupos = useMemo(() => {
    const mapa = new Map<string, Comision[]>();
    (data ?? []).forEach((c) => {
      const clave = c.importadora || "Importadora sin nombre";
      mapa.set(clave, [...(mapa.get(clave) ?? []), c]);
    });
    return [...mapa.entries()].sort(([a], [b]) => a.localeCompare(b, "es"));
  }, [data]);

  return (
    <Tarjeta titulo="Comisiones por importadora">
      {isLoading ? (
        <Cargando />
      ) : error ? (
        <p className="text-sm text-muted-foreground">No pudimos cargar las comisiones. {mensajeError(error, "")}</p>
      ) : grupos.length === 0 ? (
        <p className="text-sm text-muted-foreground">Todavía no se ha causado ninguna comisión.</p>
      ) : (
        <div className="space-y-5">
          {grupos.map(([importadora, lista]) => (
            <div key={importadora}>
              <p className="mb-2 border-b border-border pb-1 text-sm font-semibold text-foreground">
                {importadora} <span className="font-normal text-muted-foreground">· {lista.length}</span>
              </p>
              <ul className="divide-y divide-border">
                {lista.map((c) => <FilaComision key={c.id} c={c} />)}
              </ul>
            </div>
          ))}
        </div>
      )}
    </Tarjeta>
  );
}

/** Comisión: configuración manual de tramos con accesos rápidos, simulador y comisiones por importadora. */
export function ComisionAdmin() {
  return (
    <div className="space-y-4">
      <Configuracion />
      <Comisiones />
    </div>
  );
}
