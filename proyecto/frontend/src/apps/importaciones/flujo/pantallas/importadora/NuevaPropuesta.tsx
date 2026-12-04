import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { clsx } from "clsx";
import { ArrowDownUp, ArrowLeft, ChevronDown, Lock, Plus, Save, Send, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { useQueryClient } from "@tanstack/react-query";

import { ApiError } from "@/services/api-client";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { claves, useAccion, useFormularioPropuesta, useSolicitud } from "@apps/importaciones/flujo/useFlujo";
import { mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import type {
  Desglose, FormularioPropuesta, FormularioPropuestaInicial, GuardarPropuestaEntrada, MomentoPago,
} from "@apps/importaciones/flujo/tipos";
import {
  Aviso, Bloque, Boton, CLASE_AREA, CLASE_CAMPO, Campo, Cargando, ErrorCarga, Plazo, aNumero, aTexto, cantidadTexto,
  conPuntos, soloDigitos, textoCupos,
} from "@apps/importaciones/flujo/pantallas/importadora/comunes";
import {
  ORDEN_MOMENTOS, calcular, faltantes, hitosEnOrden, sumaPorcentajes,
} from "@apps/importaciones/flujo/pantallas/importadora/calculoPropuesta";

/** I3 Nueva propuesta en pesos (borrador o envío; el asesor solo guarda borrador). */
export interface NuevaPropuestaProps {
  cotizacionId: string;
  /** Cuenta dueña de la importadora: puede enviar. El asesor solo guarda borrador. */
  esDueño: boolean;
  onListo: (cotizacionId: string) => void;
  onVolver: () => void;
}

/** Mínimo de días para reportar faltantes (cl. 7.3; parámetro `dias_reporte_faltantes_min` del backend). */
const MIN_DIAS_FALTANTES = 3;
const MAX_PAGOS = 4;

interface HitoEditable {
  nombre: string;
  porcentaje: string;
  momento: MomentoPago;
}

/** El formulario tal como se escribe (los números como texto para permitir el campo vacío). */
interface Edicion {
  precio: string;
  cantidad: string;
  cantidad_minima: string;
  iva_pct: 0 | 5 | 19;
  lugar_entrega: string;
  dias_entrega: string;
  hitos: HitoEditable[];
  incluye: string[];
  no_incluye_otros: string;
  permisos: string;
  supuestos: string;
  tolerancia_pct: string;
  seguro_transporte: string;
  dias_reporte_faltantes: string;
  en_produccion: string;
  embarcado: string;
  documentos: string;
  descargue: string;
  responsable_operativo: string;
  agencia_aduanas: string;
  vigencia_dias: string;
  nota: string;
}

const CAMPOS_DESGLOSE: { clave: Exclude<keyof Desglose, "nota">; texto: string }[] = [
  { clave: "producto_cop", texto: "Producto en origen" },
  { clave: "flete_cop", texto: "Flete internacional" },
  { clave: "seguro_cop", texto: "Seguro" },
  { clave: "nacionalizacion_cop", texto: "Nacionalización e impuestos" },
  { clave: "transporte_cop", texto: "Transporte a la ciudad" },
  { clave: "otros_cop", texto: "Otros" },
];

type EdicionDesglose = Record<Exclude<keyof Desglose, "nota">, string> & { nota: string };

function desdeIniciales(d: FormularioPropuestaInicial): { edicion: Edicion; desglose: EdicionDesglose } {
  const f = (d.iniciales ?? {}) as Partial<FormularioPropuesta>;
  const iva = f.iva_pct === 0 || f.iva_pct === 5 || f.iva_pct === 19 ? f.iva_pct : 19;
  const desglose = Object.fromEntries(
    CAMPOS_DESGLOSE.map(({ clave }) => [clave, d.desglose?.[clave] != null ? String(Math.round(d.desglose[clave] as number)) : ""]),
  ) as EdicionDesglose;
  desglose.nota = d.desglose?.nota ?? "";
  return {
    edicion: {
      precio: f.precio_unitario_cop ? String(Math.round(f.precio_unitario_cop)) : "",
      cantidad: aTexto(f.cantidad),
      cantidad_minima: aTexto(f.cantidad_minima),
      iva_pct: iva,
      lugar_entrega: f.lugar_entrega ?? "",
      dias_entrega: aTexto(f.dias_entrega),
      hitos: (f.hitos_pago ?? []).map((h) => ({ nombre: h.nombre, porcentaje: aTexto(h.porcentaje), momento: h.momento })),
      incluye: f.incluye ?? [],
      no_incluye_otros: f.no_incluye_otros ?? "",
      permisos: f.permisos ?? "",
      supuestos: f.supuestos ?? "",
      tolerancia_pct: aTexto(f.tolerancia_pct),
      seguro_transporte: f.seguro_transporte ?? "",
      dias_reporte_faltantes: aTexto(f.dias_reporte_faltantes),
      en_produccion: aTexto(f.cancelacion?.en_produccion ?? d.topes_cancelacion?.en_produccion),
      embarcado: aTexto(f.cancelacion?.embarcado ?? d.topes_cancelacion?.embarcado),
      documentos: f.documentos ?? "",
      descargue: f.descargue ?? "",
      responsable_operativo: f.responsable_operativo ?? "",
      agencia_aduanas: f.agencia_aduanas ?? "",
      vigencia_dias: aTexto(f.vigencia_dias),
      nota: f.nota ?? "",
    },
    desglose,
  };
}

const opcional = (t: string) => (t.trim() ? t.trim() : null);

function aFormulario(e: Edicion): FormularioPropuesta {
  return {
    precio_unitario_cop: e.precio ? Number(e.precio) : Number.NaN,
    cantidad: aNumero(e.cantidad),
    cantidad_minima: aNumero(e.cantidad_minima),
    iva_pct: e.iva_pct,
    lugar_entrega: e.lugar_entrega.trim(),
    dias_entrega: aNumero(e.dias_entrega),
    hitos_pago: e.hitos.map((h) => ({ nombre: h.nombre.trim(), porcentaje: aNumero(h.porcentaje), momento: h.momento })),
    incluye: e.incluye,
    no_incluye_otros: opcional(e.no_incluye_otros),
    permisos: e.permisos.trim(),
    supuestos: e.supuestos.trim(),
    tolerancia_pct: aNumero(e.tolerancia_pct),
    seguro_transporte: e.seguro_transporte.trim(),
    dias_reporte_faltantes: aNumero(e.dias_reporte_faltantes),
    cancelacion: { antes_compra: 0, en_produccion: aNumero(e.en_produccion), embarcado: aNumero(e.embarcado) },
    documentos: e.documentos.trim(),
    descargue: e.descargue.trim(),
    responsable_operativo: opcional(e.responsable_operativo),
    agencia_aduanas: opcional(e.agencia_aduanas),
    vigencia_dias: aNumero(e.vigencia_dias),
    nota: opcional(e.nota),
  };
}

function aDesglose(d: EdicionDesglose): Desglose | null {
  const salida: Desglose = {};
  let alguno = false;
  for (const { clave } of CAMPOS_DESGLOSE) {
    if (d[clave]) {
      salida[clave] = Number(d[clave]);
      alguno = true;
    }
  }
  if (d.nota.trim()) {
    salida.nota = d.nota.trim();
    alguno = true;
  }
  return alguno ? salida : null;
}

function CampoPesos({
  valor,
  onCambio,
  etiqueta,
  ayuda,
  id,
}: {
  valor: string;
  onCambio: (digitos: string) => void;
  etiqueta: string;
  ayuda?: ReactNode;
  id?: string;
}) {
  return (
    <Campo etiqueta={etiqueta} ayuda={ayuda}>
      <div className="relative">
        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">$</span>
        <input
          id={id}
          type="text"
          inputMode="numeric"
          className={clsx(CLASE_CAMPO, "pl-7")}
          value={conPuntos(valor)}
          onChange={(e) => onCambio(soloDigitos(e.target.value).slice(0, 13))}
          placeholder="0"
        />
      </div>
    </Campo>
  );
}

function Fila({ etiqueta, valor, fuerte }: { etiqueta: string; valor: string; fuerte?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1">
      <dt className={clsx("text-sm", fuerte ? "font-semibold text-foreground" : "text-muted-foreground")}>{etiqueta}</dt>
      <dd className={clsx("text-right tabular-nums", fuerte ? "text-base font-semibold text-foreground" : "text-sm text-foreground")}>{valor}</dd>
    </div>
  );
}

export function NuevaPropuesta({ cotizacionId, esDueño, onListo, onVolver }: NuevaPropuestaProps) {
  const { data, isLoading, error, refetch } = useFormularioPropuesta(cotizacionId);
  const { data: solicitud } = useSolicitud(cotizacionId);
  const cliente = useQueryClient();
  const arriba = useRef<HTMLDivElement>(null);

  const [e, setE] = useState<Edicion | null>(null);
  const [desglose, setDesglose] = useState<EdicionDesglose | null>(null);
  const [compartir, setCompartir] = useState(false);
  const [verDesglose, setVerDesglose] = useState(false);
  const [conflicto, setConflicto] = useState<string | null>(null);

  // Se precarga una sola vez: un refresco de la consulta no debe pisar lo escrito.
  useEffect(() => {
    if (data && e === null) {
      const inicial = desdeIniciales(data);
      setE(inicial.edicion);
      setDesglose(inicial.desglose);
      setCompartir(Boolean(data.compartir_desglose_con_zarpi));
      setVerDesglose(Boolean(data.desglose));
    }
  }, [data, e]);

  const guardar = useAccion(
    (args: GuardarPropuestaEntrada) => flujoService.guardarPropuesta(cotizacionId, args),
    (propuesta, args) => {
      if (args.enviar) {
        toast.success(propuesta.version > 1 ? `Enviaste la versión ${propuesta.version} de tu propuesta` : "Propuesta enviada al comprador");
      } else {
        toast.success("Borrador guardado");
      }
      onListo(cotizacionId);
    },
  );

  const formulario = useMemo(() => (e ? aFormulario(e) : null), [e]);
  const topes = data?.topes_cancelacion ?? { antes_compra: 0, en_produccion: 30, embarcado: 70 };
  const falta = useMemo(() => (formulario ? faltantes(formulario, topes, MIN_DIAS_FALTANTES) : []), [formulario, topes]);
  const calculo = useMemo(
    () => (formulario ? calcular(formulario.precio_unitario_cop, formulario.cantidad, formulario.iva_pct, formulario.hitos_pago) : null),
    [formulario],
  );

  if (isLoading || (data && !e)) return <Cargando texto="Preparando tu propuesta…" />;
  if (error || !data || !e || !desglose || !formulario) return <ErrorCarga error={error} onReintentar={() => void refetch()} />;

  const propuesta = data.propuesta;
  const yaEnviada = Boolean(propuesta && propuesta.estado !== "borrador");
  const version = propuesta?.version ?? 1;
  const opciones = Object.entries(data.incluye_opciones ?? {});
  const momentos = data.momentos_pago ?? { conexion: "Al confirmar", embarque: "Al embarcar", entrega: "Contra entrega" };
  const suma = sumaPorcentajes(formulario.hitos_pago);
  const enOrden = hitosEnOrden(e.hitos);
  const noIncluye = opciones.filter(([k]) => !e.incluye.includes(k)).map(([, v]) => v);

  const poner = <K extends keyof Edicion>(campo: K, valor: Edicion[K]) => setE((prev) => (prev ? { ...prev, [campo]: valor } : prev));
  const ponerHito = (i: number, cambio: Partial<HitoEditable>) =>
    setE((prev) => (prev ? { ...prev, hitos: prev.hitos.map((h, j) => (j === i ? { ...h, ...cambio } : h)) } : prev));

  function enviar(enviarAhora: boolean) {
    if (falta.length > 0) {
      toast.error(enviarAhora ? "Completa lo que falta para enviar" : `Para guardar también hace falta: ${falta.slice(0, 3).join(", ")}${falta.length > 3 ? "…" : ""}`);
      return;
    }
    setConflicto(null);
    guardar.mutate(
      {
        formulario: formulario as FormularioPropuesta,
        enviar: enviarAhora,
        desglose: aDesglose(desglose as EdicionDesglose),
        compartir_desglose_con_zarpi: compartir && aDesglose(desglose as EdicionDesglose) !== null,
      },
      {
        onError: (err) => {
          if (err instanceof ApiError && err.status === 409) {
            // Cupo lleno o plazo vencido mientras escribía: se avisa y no se pierde lo escrito.
            setConflicto(mensajeError(err));
            void cliente.invalidateQueries({ queryKey: claves.formulario(cotizacionId) });
            arriba.current?.scrollIntoView({ behavior: "smooth", block: "start" });
          } else {
            toast.error(mensajeError(err));
          }
        },
      },
    );
  }

  const puedeEnviar = esDueño && data.puede_enviar && falta.length === 0;
  const textoEnviar = yaEnviada ? `Enviar versión ${version + 1}` : "Enviar propuesta";

  const resumen = (
    <div className="space-y-4">
      <Bloque titulo="Lo que verá el comprador">
        <dl className="divide-y divide-border">
          <Fila etiqueta="Precio por unidad + IVA" valor={pesos(formulario.precio_unitario_cop || null)} />
          <Fila etiqueta="Subtotal (antes de IVA)" valor={pesos(calculo?.subtotal)} />
          <Fila etiqueta={`IVA ${e.iva_pct} %`} valor={pesos(calculo?.iva)} />
          <Fila etiqueta="Total con IVA" valor={pesos(calculo?.total)} fuerte />
          <Fila etiqueta="Precio por unidad con IVA" valor={pesos(calculo?.unitarioConIva)} />
        </dl>
        {calculo && formulario.hitos_pago.length > 0 && (
          <div className="mt-3 border-t border-border pt-3">
            <p className="text-xs font-medium text-muted-foreground">Pagos del comprador</p>
            <ul className="mt-1 space-y-0.5">
              {formulario.hitos_pago.map((h, i) => (
                <li key={i} className="flex justify-between gap-2 text-sm">
                  <span className="min-w-0 truncate text-muted-foreground">
                    {h.nombre || `Pago ${i + 1}`} · {Number.isFinite(h.porcentaje) ? numero(h.porcentaje) : 0} %
                  </span>
                  <span className="tabular-nums text-foreground">{pesos(calculo.montos[i])}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Bloque>

      <Bloque>
        <div className="space-y-2">
          {esDueño ? (
            <>
              <Boton variante="principal" className="w-full" icono={<Send className="h-4 w-4" />} disabled={!puedeEnviar} cargando={guardar.isPending && guardar.variables?.enviar} onClick={() => enviar(true)}>
                {textoEnviar}
              </Boton>
              {yaEnviada && (
                <p className="text-xs text-muted-foreground">
                  Tu versión {version} queda guardada. El comprador ve la versión {version + 1} y que la cambiaste.
                </p>
              )}
            </>
          ) : (
            <p className="text-xs text-muted-foreground">
              La propuesta la envía la cuenta dueña de la importadora. Guarda el borrador para que la revise y la envíe.
            </p>
          )}
          {!yaEnviada && (
            <Boton
              variante={esDueño ? "secundario" : "principal"}
              className="w-full"
              icono={<Save className="h-4 w-4" />}
              disabled={!data.puede_enviar}
              cargando={guardar.isPending && guardar.variables?.enviar === false}
              onClick={() => enviar(false)}
            >
              Guardar borrador
            </Boton>
          )}
          {yaEnviada && !esDueño && (
            <p className="text-xs text-muted-foreground">Esta propuesta ya está enviada: los cambios los envía la cuenta dueña como versión nueva.</p>
          )}
          {esDueño && data.puede_enviar && falta.length > 0 && (
            <div className="rounded-lg bg-muted/60 p-3">
              <p className="text-xs font-medium text-foreground">Para enviar falta:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-muted-foreground">
                {falta.map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            </div>
          )}
          <p className="pt-1 text-xs text-muted-foreground">Cotizar es gratis; Zarpi cobra comisión solo si cierras la venta.</p>
        </div>
      </Bloque>
    </div>
  );

  return (
    <div ref={arriba} className="space-y-4">
      <button type="button" onClick={onVolver} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-4 w-4" /> Volver a la solicitud
      </button>

      <div>
        <h1 className="text-xl font-semibold text-foreground">{yaEnviada ? `Editar propuesta · versión ${version}` : "Nueva propuesta"}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {solicitud ? `${solicitud.nombre_producto} · pide ${cantidadTexto(solicitud.cantidad, solicitud.unidad)}${solicitud.ciudad_entrega ? ` en ${solicitud.ciudad_entrega}` : ""}` : "Oferta en firme y en pesos."}
          {solicitud?.precio_objetivo_cop ? ` · precio objetivo ${pesos(solicitud.precio_objetivo_cop)} por unidad` : ""}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <Plazo limite={data.limite_propuestas_en} pausado={solicitud?.plazo_pausado} />
          <span className="text-muted-foreground">{textoCupos(data.cupos?.libres, data.cupos?.pedidas)}</span>
        </div>
      </div>

      {!data.puede_enviar && data.motivo && (
        <Aviso tono="peligro" titulo="No puedes enviar esta propuesta">{data.motivo}</Aviso>
      )}
      {conflicto && (
        <Aviso tono="peligro" titulo="Tu propuesta no se envió">
          {conflicto}. Lo que escribiste sigue aquí.
        </Aviso>
      )}
      {!esDueño && (
        <Aviso tono="info">Puedes preparar la propuesta y guardarla como borrador. La envía la cuenta dueña de la importadora.</Aviso>
      )}
      {yaEnviada && esDueño && (
        <Aviso tono="info">
          Ya enviaste la versión {version}. Si cambias algo, se envía como versión {version + 1}: la anterior queda guardada y el comprador ve el cambio.
        </Aviso>
      )}
      <p className="text-sm text-muted-foreground">
        Las condiciones habituales vienen de «Mi empresa»: revísalas para esta solicitud. El cupo se ocupa al enviar, no al abrir este formulario.
      </p>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-4">
          <Bloque titulo="Precio y cantidades" descripcion="Precio cerrado por unidad, antes de IVA. No se aceptan estimados.">
            <div className="grid gap-4 sm:grid-cols-2">
              <CampoPesos
                etiqueta="Precio por unidad, antes de IVA"
                valor={e.precio}
                onCambio={(v) => poner("precio", v)}
                ayuda="En pesos colombianos, sin decimales."
              />
              <Campo etiqueta="IVA">
                <select className={CLASE_CAMPO} value={e.iva_pct} onChange={(ev) => poner("iva_pct", Number(ev.target.value) as 0 | 5 | 19)}>
                  <option value={19}>19 %</option>
                  <option value={5}>5 %</option>
                  <option value={0}>0 % (excluido o exento)</option>
                </select>
              </Campo>
              <Campo etiqueta="Cantidad cotizada" ayuda={solicitud ? `El comprador pide ${cantidadTexto(solicitud.cantidad, solicitud.unidad)}.` : undefined}>
                <input type="number" min={0} inputMode="decimal" className={CLASE_CAMPO} value={e.cantidad} onChange={(ev) => poner("cantidad", ev.target.value)} />
              </Campo>
              <Campo etiqueta="Cantidad mínima" ayuda="Lo mínimo que aceptas vender con este precio.">
                <input type="number" min={0} inputMode="decimal" className={CLASE_CAMPO} value={e.cantidad_minima} onChange={(ev) => poner("cantidad_minima", ev.target.value)} />
              </Campo>
            </div>
          </Bloque>

          <Bloque titulo="Entrega">
            <div className="grid gap-4 sm:grid-cols-2">
              <Campo etiqueta="Lugar de entrega">
                <input type="text" maxLength={200} className={CLASE_CAMPO} value={e.lugar_entrega} onChange={(ev) => poner("lugar_entrega", ev.target.value)} placeholder="Bodega del comprador en Medellín" />
              </Campo>
              <Campo etiqueta="Días de entrega" ayuda="Días calendario desde el anticipo.">
                <input type="number" min={1} max={730} inputMode="numeric" className={CLASE_CAMPO} value={e.dias_entrega} onChange={(ev) => poner("dias_entrega", ev.target.value)} />
              </Campo>
            </div>
          </Bloque>

          <Bloque
            titulo="Pagos por etapas"
            descripcion="De 1 a 4 pagos. El comprador te paga directo a tu Cuenta Registrada; el dinero no pasa por Zarpi."
            accion={
              <span
                className={clsx(
                  "rounded-full px-2.5 py-0.5 text-xs font-medium",
                  suma === 100 ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300" : "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300",
                )}
              >
                Suman {numero(suma)} %{suma !== 100 ? (suma < 100 ? ` · faltan ${numero(Math.round((100 - suma) * 100) / 100)} %` : ` · sobran ${numero(Math.round((suma - 100) * 100) / 100)} %`) : ""}
              </span>
            }
          >
            <ul className="space-y-3">
              {e.hitos.map((h, i) => (
                <li key={i} className="grid grid-cols-[minmax(0,1fr)_88px] gap-2 rounded-lg border border-border p-3 sm:grid-cols-[minmax(0,1.4fr)_96px_minmax(0,1fr)_auto] sm:items-end">
                  <Campo etiqueta={`Pago ${i + 1}`}>
                    <input type="text" maxLength={60} className={CLASE_CAMPO} value={h.nombre} onChange={(ev) => ponerHito(i, { nombre: ev.target.value })} placeholder="Anticipo" />
                  </Campo>
                  <Campo etiqueta="%">
                    <input type="number" min={0} max={100} inputMode="decimal" className={CLASE_CAMPO} value={h.porcentaje} onChange={(ev) => ponerHito(i, { porcentaje: ev.target.value })} />
                  </Campo>
                  <Campo etiqueta="Cuándo" className="col-span-2 sm:col-span-1">
                    <select className={CLASE_CAMPO} value={h.momento} onChange={(ev) => ponerHito(i, { momento: ev.target.value as MomentoPago })}>
                      {ORDEN_MOMENTOS.map((m) => (
                        <option key={m} value={m}>{momentos[m]}</option>
                      ))}
                    </select>
                  </Campo>
                  <div className="col-span-2 flex items-center justify-between gap-2 sm:col-span-1 sm:flex-col sm:items-end sm:justify-end">
                    <span className="text-xs tabular-nums text-muted-foreground">{calculo ? pesos(calculo.montos[i]) : "—"}</span>
                    {e.hitos.length > 1 && (
                      <button
                        type="button"
                        aria-label={`Quitar el pago ${i + 1}`}
                        onClick={() => poner("hitos", e.hitos.filter((_, j) => j !== i))}
                        className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-muted hover:text-destructive"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {e.hitos.length < MAX_PAGOS && (
                <Boton
                  tamaño="sm"
                  icono={<Plus className="h-3.5 w-3.5" />}
                  onClick={() => poner("hitos", [...e.hitos, { nombre: "", porcentaje: suma < 100 ? String(Math.round((100 - suma) * 100) / 100) : "", momento: "entrega" }])}
                >
                  Agregar pago
                </Boton>
              )}
              {!enOrden && (
                <>
                  <p className="text-xs text-amber-700 dark:text-amber-300">Deben ir así: al confirmar, al embarcar y contra entrega.</p>
                  <Boton
                    tamaño="sm"
                    variante="suave"
                    icono={<ArrowDownUp className="h-3.5 w-3.5" />}
                    onClick={() => poner("hitos", [...e.hitos].sort((a, b) => ORDEN_MOMENTOS.indexOf(a.momento) - ORDEN_MOMENTOS.indexOf(b.momento)))}
                  >
                    Ordenar
                  </Boton>
                </>
              )}
            </div>
          </Bloque>

          <Bloque titulo="Qué incluye" descripcion="Las mismas opciones para todas las propuestas, para que el comprador compare igual.">
            <div className="grid gap-2 sm:grid-cols-2">
              {opciones.map(([clave, texto]) => {
                const marcado = e.incluye.includes(clave);
                return (
                  <label key={clave} className={clsx("flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2.5 text-sm", marcado ? "border-foreground/50" : "border-border")}>
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-current"
                      checked={marcado}
                      onChange={() =>
                        poner(
                          "incluye",
                          marcado ? e.incluye.filter((x) => x !== clave) : opciones.map(([k]) => k).filter((k) => k === clave || e.incluye.includes(k)),
                        )
                      }
                    />
                    {texto}
                  </label>
                );
              })}
            </div>
            <div className="mt-4">
              <p className="text-sm font-medium text-foreground">No incluye</p>
              <p className="mt-0.5 text-sm text-muted-foreground">{noIncluye.length ? noIncluye.join(" · ") : "Marcaste todo: no hay nada por fuera."}</p>
              <Campo etiqueta="Algo más que no incluye" opcional className="mt-3">
                <input type="text" maxLength={300} className={CLASE_CAMPO} value={e.no_incluye_otros} onChange={(ev) => poner("no_incluye_otros", ev.target.value)} placeholder="Por ejemplo: instalación" />
              </Campo>
            </div>
          </Bloque>

          <Bloque titulo="Permisos y supuestos">
            <div className="grid gap-4">
              <Campo etiqueta="Registros o permisos que requiere" ayuda="Escribe «Ninguno» si no aplica.">
                <input type="text" maxLength={300} className={CLASE_CAMPO} value={e.permisos} onChange={(ev) => poner("permisos", ev.target.value)} placeholder="Registro INVIMA, certificado RETIE…" />
              </Campo>
              <Campo etiqueta="Supuestos que pueden mover el precio">
                <textarea maxLength={500} className={CLASE_AREA} value={e.supuestos} onChange={(ev) => poner("supuestos", ev.target.value)} placeholder="Por ejemplo: tasa de cambio ±3 % frente a la de hoy." />
              </Campo>
            </div>
          </Bloque>

          <Bloque titulo="Condiciones (cl. 7.3)" descripcion="Lo que firma el comprador al elegir tu propuesta.">
            <div className="grid gap-4 sm:grid-cols-2">
              <Campo etiqueta="Tolerancia en cantidad (%)" ayuda="Diferencia aceptada entre lo pedido y lo entregado (0 a 20 %).">
                <input type="number" min={0} max={20} inputMode="decimal" className={CLASE_CAMPO} value={e.tolerancia_pct} onChange={(ev) => poner("tolerancia_pct", ev.target.value)} />
              </Campo>
              <Campo etiqueta="Días para reportar faltantes" ayuda={`Días hábiles desde la entrega; mínimo ${MIN_DIAS_FALTANTES}.`}>
                <input type="number" min={MIN_DIAS_FALTANTES} max={60} inputMode="numeric" className={CLASE_CAMPO} value={e.dias_reporte_faltantes} onChange={(ev) => poner("dias_reporte_faltantes", ev.target.value)} />
              </Campo>
              <Campo etiqueta="Seguro de transporte" className="sm:col-span-2">
                <input type="text" maxLength={200} className={CLASE_CAMPO} value={e.seguro_transporte} onChange={(ev) => poner("seguro_transporte", ev.target.value)} placeholder="Incluido, por el 100 % del valor" />
              </Campo>
            </div>

            <fieldset className="mt-4">
              <legend className="text-sm font-medium text-foreground">Cancelación: costos no recuperables por etapa</legend>
              <p className="mt-0.5 text-xs text-muted-foreground">Lo que el comprador asume si cancela, como porcentaje del total. Tienen tope por contrato.</p>
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Campo etiqueta="Antes de la compra" ayuda={`Siempre ${topes.antes_compra} %.`}>
                  <input type="number" className={CLASE_CAMPO} value={topes.antes_compra} disabled readOnly />
                </Campo>
                <Campo etiqueta="En producción (%)" ayuda={`Hasta ${topes.en_produccion} %.`}>
                  <input type="number" min={0} max={topes.en_produccion} inputMode="decimal" className={CLASE_CAMPO} value={e.en_produccion} onChange={(ev) => poner("en_produccion", ev.target.value)} />
                </Campo>
                <Campo etiqueta="Embarcado (%)" ayuda={`Hasta ${topes.embarcado} %.`}>
                  <input type="number" min={0} max={topes.embarcado} inputMode="decimal" className={CLASE_CAMPO} value={e.embarcado} onChange={(ev) => poner("embarcado", ev.target.value)} />
                </Campo>
              </div>
            </fieldset>

            <div className="mt-4 grid gap-4">
              <Campo etiqueta="Documentos que entregas y cuándo">
                <textarea maxLength={500} className={CLASE_AREA} value={e.documentos} onChange={(ev) => poner("documentos", ev.target.value)} />
              </Campo>
              <Campo etiqueta="Descargue y recepción">
                <input type="text" maxLength={200} className={CLASE_CAMPO} value={e.descargue} onChange={(ev) => poner("descargue", ev.target.value)} placeholder="Descargue a cargo de la importadora, en primer piso" />
              </Campo>
              <div className="grid gap-4 sm:grid-cols-2">
                <Campo etiqueta="Responsable operativo" opcional>
                  <input type="text" maxLength={120} className={CLASE_CAMPO} value={e.responsable_operativo} onChange={(ev) => poner("responsable_operativo", ev.target.value)} />
                </Campo>
                <Campo etiqueta="Agencia de aduanas" opcional>
                  <input type="text" maxLength={120} className={CLASE_CAMPO} value={e.agencia_aduanas} onChange={(ev) => poner("agencia_aduanas", ev.target.value)} />
                </Campo>
              </div>
            </div>
          </Bloque>

          <Bloque titulo="Vigencia y nota">
            <div className="grid gap-4 sm:grid-cols-[200px_minmax(0,1fr)]">
              <Campo etiqueta="Vigencia (días)" ayuda="De 1 a 90 días desde que la envías.">
                <input type="number" min={1} max={90} inputMode="numeric" className={CLASE_CAMPO} value={e.vigencia_dias} onChange={(ev) => poner("vigencia_dias", ev.target.value)} />
              </Campo>
              <Campo etiqueta="Nota para el comprador" opcional ayuda="Sin teléfonos, correos ni enlaces: se ocultan antes de llegar al comprador.">
                <textarea maxLength={1000} className={CLASE_AREA} value={e.nota} onChange={(ev) => poner("nota", ev.target.value)} />
              </Campo>
            </div>
          </Bloque>

          <section className="rounded-lg border border-border bg-card">
            <button
              type="button"
              onClick={() => setVerDesglose((v) => !v)}
              aria-expanded={verDesglose}
              className="flex w-full items-center justify-between gap-3 p-4 text-left sm:p-5"
            >
              <span className="min-w-0">
                <span className="flex items-center gap-1.5 text-base font-semibold text-foreground">
                  <Lock className="h-4 w-4" /> Desglose de costos
                </span>
                <span className="mt-0.5 block text-sm text-muted-foreground">
                  Opcional y privado: el comprador nunca lo ve; Zarpi solo lo ve si lo compartes.
                </span>
              </span>
              <ChevronDown className={clsx("h-4 w-4 flex-shrink-0 text-muted-foreground transition", verDesglose && "rotate-180")} />
            </button>
            {verDesglose && (
              <div className="border-t border-border p-4 sm:p-5">
                <div className="grid gap-4 sm:grid-cols-2">
                  {CAMPOS_DESGLOSE.map(({ clave, texto }) => (
                    <CampoPesos key={clave} etiqueta={texto} valor={desglose[clave]} onCambio={(v) => setDesglose({ ...desglose, [clave]: v })} />
                  ))}
                  <Campo etiqueta="Nota" opcional className="sm:col-span-2">
                    <input type="text" maxLength={500} className={CLASE_CAMPO} value={desglose.nota} onChange={(ev) => setDesglose({ ...desglose, nota: ev.target.value })} />
                  </Campo>
                </div>
                <label className="mt-4 flex items-start gap-2.5 text-sm text-foreground">
                  <input type="checkbox" className="mt-0.5 h-4 w-4" checked={compartir} onChange={(ev) => setCompartir(ev.target.checked)} />
                  <span>
                    Compartir el desglose con Zarpi
                    <span className="block text-xs text-muted-foreground">Nos ayuda a entender los costos del mercado. Zarpi nunca lo calcula ni lo muestra a nadie.</span>
                  </span>
                </label>
              </div>
            )}
          </section>
        </div>

        <aside className="lg:sticky lg:top-4 lg:self-start">{resumen}</aside>
      </div>
    </div>
  );
}
