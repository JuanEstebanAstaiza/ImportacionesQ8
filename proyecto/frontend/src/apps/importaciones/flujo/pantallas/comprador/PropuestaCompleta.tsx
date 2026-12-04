import { useState, type ReactNode } from "react";
import { Check, ChevronLeft, Clock, EyeOff, Minus } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@shared/ui/design-system";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useParametros, usePropuesta, useSolicitud, useVersiones } from "@apps/importaciones/flujo/useFlujo";
import { aFecha, fecha, fechaHora, fechaLimite, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import { Etiqueta } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import type { Parametros, Pregunta, Propuesta } from "@apps/importaciones/flujo/tipos";
import { DialogoElegir } from "./DialogoElegir";
import { Aviso, Caja, CabeceraEmpresa, Cargando, Dato, ErrorCarga, SelloVerificada, TituloCaja, leerPropuesta, textoEntrega, textoOperaciones } from "./comun";

/** C4 Propuesta completa: condiciones, versiones, preguntas y Elegir. */
export interface PropuestaCompletaProps {
  propuestaId: string;
  onVolver: (cotizacionId: string) => void;
}

const ETAPAS_CANCELACION: { clave: "antes_compra" | "en_produccion" | "embarcado"; texto: string }[] = [
  { clave: "antes_compra", texto: "Antes de la compra" },
  { clave: "en_produccion", texto: "En producción" },
  { clave: "embarcado", texto: "Embarcado" },
];

export function PropuestaCompleta({ propuestaId, onVolver }: PropuestaCompletaProps) {
  const { data: p, isLoading, error } = usePropuesta(propuestaId);
  const { data: parametros } = useParametros();
  const { data: solicitud } = useSolicitud(p?.cotizacion_id ?? "");
  const { data: versiones } = useVersiones(propuestaId, Boolean(p && p.versiones > 1));
  const [eligiendo, setEligiendo] = useState(false);

  if (isLoading) return <Cargando />;
  if (error || !p) return <ErrorCarga error={error} texto="No se pudo cargar la propuesta." />;

  const vencida = p.estado === "rechazada" || (aFecha(p.vigencia_hasta)?.getTime() ?? Infinity) < Date.now();
  const estadoSolicitud = solicitud?.estado_publico;
  const puedeElegir = !vencida && (estadoSolicitud === "publicada" || estadoSolicitud === "con_propuestas");
  const esLaElegida = solicitud?.elegida?.propuesta_id === p.id;
  const preguntas = (solicitud?.preguntas ?? []).filter((q) => q.tipo === "propuesta" && q.propuesta_id === p.id);
  const sePuedePreguntar = estadoSolicitud === "publicada" || estadoSolicitud === "con_propuestas" || estadoSolicitud === "elegida_por_confirmar";

  return (
    <div className="mx-auto max-w-4xl space-y-4 pb-24 sm:pb-0">
      <button type="button" onClick={() => onVolver(p.cotizacion_id)} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ChevronLeft className="h-4 w-4" /> Volver a la solicitud
      </button>

      <Caja className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <CabeceraEmpresa empresa={p.empresa} />
          {esLaElegida && <Etiqueta texto={estadoSolicitud === "conectada" ? "Conectada" : "Elegida"} tono={estadoSolicitud === "conectada" ? "exito" : "espera"} />}
        </div>
        <p className="text-xs text-muted-foreground">
          {solicitud ? `${solicitud.nombre_producto} · ` : ""}Llegó el {fechaHora(p.enviada_en)}
          {p.version > 1 && ` · versión ${p.version}, actualizada el ${fechaHora(p.modificada_en)}`}
          {p.vigencia_hasta && ` · vigente hasta el ${fecha(p.vigencia_hasta)}`}
        </p>
        {vencida && !esLaElegida && <Aviso tono="atencion">Esta propuesta ya no está vigente.</Aviso>}
        {puedeElegir && (
          <div className="hidden sm:block">
            <Button variant="acento" onClick={() => setEligiendo(true)}>Elegir esta</Button>
          </div>
        )}
      </Caja>

      {p.datos ? <Condiciones p={p} parametros={parametros} /> : <PropuestaAntigua p={p} />}

      <FichaEmpresa p={p} />

      {versiones && versiones.length > 1 && (
        <Caja>
          <TituloCaja>Versiones</TituloCaja>
          <p className="mb-2 text-xs text-muted-foreground">Si la importadora cambia la propuesta, sube una versión nueva y la anterior queda guardada aquí.</p>
          <ul className="divide-y divide-border">
            {versiones.map((v) => {
              const l = leerPropuesta({ datos: v.datos, total_cop: v.total_cop }, parametros);
              return (
                <li key={v.version} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-sm">
                  <span>
                    Versión {v.version}
                    {v.version === p.version && <span className="text-muted-foreground"> · actual</span>}
                    {solicitud?.elegida?.version === v.version && esLaElegida && <span className="text-muted-foreground"> · la que elegiste</span>}
                  </span>
                  <span className="text-right">
                    <span className="font-medium">{pesos(l.total)}</span>
                    <span className="block text-xs text-muted-foreground">{fechaHora(v.fecha)}{l.f ? ` · ${textoEntrega(l.f)}` : ""}</span>
                  </span>
                </li>
              );
            })}
          </ul>
        </Caja>
      )}

      <Preguntas propuestaId={p.id} preguntas={preguntas} habilitado={sePuedePreguntar} />

      {puedeElegir && (
        <div className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-background p-3 sm:hidden">
          <Button variant="acento" className="w-full" onClick={() => setEligiendo(true)}>Elegir esta</Button>
        </div>
      )}

      <DialogoElegir propuesta={p} abierto={eligiendo} onCambiar={setEligiendo} onElegida={() => onVolver(p.cotizacion_id)} />
    </div>
  );
}

function Fila({ etiqueta, children }: { etiqueta: ReactNode; children: ReactNode }) {
  return <Dato etiqueta={etiqueta}>{children}</Dato>;
}

function Condiciones({ p, parametros }: { p: Propuesta; parametros?: Parametros }) {
  const l = leerPropuesta(p, parametros);
  const f = l.f;
  const c = l.c;
  const opciones = parametros?.incluye_opciones ?? {};
  const momentos = parametros?.momentos_pago;
  const subtotal = c?.subtotal_cop ?? p.subtotal_cop;
  const iva = c?.iva_cop ?? p.iva_cop;
  const unitarioConIva = c?.unitario_con_iva_cop ?? null;

  return (
    <>
      <Caja>
        <TituloCaja>Precio</TituloCaja>
        <dl className="divide-y divide-border">
          <Fila etiqueta="Precio por unidad antes de IVA">{pesos(l.unitario)}</Fila>
          <Fila etiqueta="Cantidad">
            {numero(f?.cantidad ?? p.cantidad)} unidades
            {f?.cantidad_minima != null && <span className="text-muted-foreground"> · mínima {numero(f.cantidad_minima)}</span>}
          </Fila>
          <Fila etiqueta="Subtotal">{pesos(subtotal)}</Fila>
          <Fila etiqueta={`IVA${f?.iva_pct != null ? ` (${f.iva_pct} %)` : ""}`}>{pesos(iva)}</Fila>
          <Fila etiqueta="Total con IVA"><span className="text-base font-semibold">{pesos(l.total)}</span></Fila>
          <Fila etiqueta="Precio por unidad con IVA">{pesos(unitarioConIva)}</Fila>
        </dl>
      </Caja>

      <Caja>
        <TituloCaja>Entrega y pagos</TituloCaja>
        <dl className="divide-y divide-border">
          <Fila etiqueta="Lugar de entrega">{f?.lugar_entrega || "—"}</Fila>
          <Fila etiqueta="Tiempo de entrega">{textoEntrega(f)}</Fila>
          <Fila etiqueta="Pagos por etapas">
            {l.hitos.length ? (
              <ul className="space-y-1">
                {l.hitos.map((h, i) => (
                  <li key={`${h.nombre}-${i}`} className="flex flex-wrap justify-between gap-x-4">
                    <span>{h.nombre} · {numero(h.porcentaje)} % · {(momentos?.[h.momento] ?? h.momento).toLowerCase()}</span>
                    {h.monto_cop != null && <span className="font-medium">{pesos(h.monto_cop)}</span>}
                  </li>
                ))}
              </ul>
            ) : "—"}
            <p className="mt-1 text-xs text-muted-foreground">Le pagas directo a la importadora. El dinero nunca pasa por Zarpi.</p>
          </Fila>
        </dl>
      </Caja>

      <Caja>
        <TituloCaja>Qué incluye</TituloCaja>
        {Object.keys(opciones).length ? (
          <ul className="grid gap-1.5 sm:grid-cols-2">
            {Object.entries(opciones).map(([clave, texto]) => {
              const si = f?.incluye?.includes(clave);
              return (
                <li key={clave} className="flex items-center gap-2 text-sm">
                  {si ? <Check className="h-4 w-4 text-emerald-600 dark:text-emerald-300" /> : <Minus className="h-4 w-4 text-muted-foreground" />}
                  <span className={si ? undefined : "text-muted-foreground"}>{si ? texto : `No incluye: ${texto.toLowerCase()}`}</span>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="text-sm">{l.incluye.join(", ") || "—"}</p>
        )}
        {f?.no_incluye_otros && <p className="mt-2 text-sm"><span className="text-muted-foreground">Tampoco incluye:</span> {f.no_incluye_otros}</p>}
      </Caja>

      <Caja>
        <TituloCaja>Condiciones</TituloCaja>
        <dl className="divide-y divide-border">
          <Fila etiqueta="Registros o permisos">{f?.permisos || "—"}</Fila>
          <Fila etiqueta="Lo que puede mover el precio">{f?.supuestos || "—"}</Fila>
          <Fila etiqueta="Tolerancia en cantidad">{f?.tolerancia_pct != null ? `± ${numero(f.tolerancia_pct)} %` : "—"}</Fila>
          <Fila etiqueta="Seguro de transporte">{f?.seguro_transporte || "—"}</Fila>
          <Fila etiqueta="Días para reportar faltantes">{f?.dias_reporte_faltantes != null ? `${f.dias_reporte_faltantes} días hábiles desde que lo recibes` : "—"}</Fila>
          <Fila etiqueta="Si cancelas, costos no recuperables">
            {f?.cancelacion ? (
              <ul className="space-y-0.5">
                {ETAPAS_CANCELACION.map((e) => (
                  <li key={e.clave}>{e.texto}: hasta {numero(f.cancelacion[e.clave])} %</li>
                ))}
              </ul>
            ) : "—"}
          </Fila>
          <Fila etiqueta="Documentos que entrega">{f?.documentos || "—"}</Fila>
          <Fila etiqueta="Descargue y recepción">{f?.descargue || "—"}</Fila>
          {f?.responsable_operativo && <Fila etiqueta="Responsable operativo">{f.responsable_operativo}</Fila>}
          {f?.agencia_aduanas && <Fila etiqueta="Agencia de aduanas">{f.agencia_aduanas}</Fila>}
          {f?.nota && <Fila etiqueta="Nota de la importadora"><span className="whitespace-pre-line">{f.nota}</span></Fila>}
          <Fila etiqueta="Vigente hasta">{p.vigencia_hasta ? fecha(p.vigencia_hasta) : "—"}</Fila>
        </dl>
      </Caja>
    </>
  );
}

/** Propuesta enviada antes del formulario nuevo: solo hay totales y texto libre. */
function PropuestaAntigua({ p }: { p: Propuesta }) {
  let texto: string | null = null;
  if (p.condiciones_adicionales) {
    try {
      JSON.parse(p.condiciones_adicionales);
    } catch {
      texto = p.condiciones_adicionales;
    }
  }
  return (
    <Caja>
      <TituloCaja>Precio y condiciones</TituloCaja>
      <p className="mb-2 text-xs text-muted-foreground">Esta propuesta se envió con el formato anterior; por eso tiene menos detalle.</p>
      <dl className="divide-y divide-border">
        <Fila etiqueta="Precio por unidad antes de IVA">{pesos(p.precio_unitario_cop)}</Fila>
        <Fila etiqueta="Cantidad">{numero(p.cantidad)}</Fila>
        <Fila etiqueta="Subtotal">{pesos(p.subtotal_cop)}</Fila>
        <Fila etiqueta="IVA">{pesos(p.iva_cop)}</Fila>
        <Fila etiqueta="Total con IVA"><span className="font-semibold">{pesos(p.total_cop)}</span></Fila>
        <Fila etiqueta="Vigente hasta">{p.vigencia_hasta ? fecha(p.vigencia_hasta) : "—"}</Fila>
        {texto && <Fila etiqueta="Condiciones"><span className="whitespace-pre-line">{texto}</span></Fila>}
      </dl>
    </Caja>
  );
}

function FichaEmpresa({ p }: { p: Propuesta }) {
  const e = p.empresa;
  return (
    <Caja>
      <TituloCaja>La importadora</TituloCaja>
      <dl className="divide-y divide-border">
        <Fila etiqueta="Empresa">{e.nombre}</Fila>
        <Fila etiqueta="Ciudad">{e.ciudad || "—"}</Fila>
        <Fila etiqueta="En Zarpi desde">{e.en_zarpi_desde ? fecha(e.en_zarpi_desde) : "—"}</Fila>
        <Fila etiqueta="Verificación">{e.verificada ? <SelloVerificada /> : "Sin verificar"}</Fila>
        <Fila etiqueta="Operaciones">
          {textoOperaciones(e.operaciones_entregadas)}
          {e.operaciones_entregadas > 0 && e.calificacion ? ` · calificación ${e.calificacion.toLocaleString("es-CO", { maximumFractionDigits: 1 })} de 5` : ""}
        </Fila>
      </dl>
      <p className="mt-2 text-xs text-muted-foreground">Sus datos de contacto aparecen cuando confirme tu elección y se abra la Conexión.</p>
    </Caja>
  );
}

function Preguntas({ propuestaId, preguntas, habilitado }: { propuestaId: string; preguntas: Pregunta[]; habilitado: boolean }) {
  const [texto, setTexto] = useState("");
  const preguntar = useAccion(
    (t: string) => flujoService.preguntar(propuestaId, t),
    () => {
      setTexto("");
      toast.success("Enviaste tu pregunta. Te avisamos cuando respondan.");
    },
  );

  return (
    <Caja>
      <TituloCaja>Preguntas sobre esta propuesta</TituloCaja>
      {preguntas.length > 0 ? (
        <ul className="mb-4 space-y-3">
          {preguntas.map((q) => (
            <li key={q.id} className="rounded-lg border border-border p-3 text-sm">
              <p className="text-xs text-muted-foreground">Tu pregunta · {fechaHora(q.fecha)}</p>
              <p className="mt-1 whitespace-pre-line">{q.pregunta}</p>
              {q.respuesta ? (
                <div className="mt-2 border-l-2 border-border pl-3">
                  <p className="text-xs text-muted-foreground">Respuesta de la importadora · {fechaHora(q.respondida_en)}</p>
                  <p className="whitespace-pre-line">{q.respuesta}</p>
                </div>
              ) : (
                <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground">
                  <Clock className="h-3.5 w-3.5" />
                  Sin respuesta todavía{q.limite_respuesta_en ? ` · responden hasta el ${fechaLimite(q.limite_respuesta_en)}` : ""}
                </p>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="mb-3 text-sm text-muted-foreground">Aún no has hecho preguntas sobre esta propuesta.</p>
      )}

      {habilitado ? (
        <div className="space-y-2">
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            rows={3}
            maxLength={2000}
            placeholder="¿Qué quieres saber de esta propuesta?"
            className="w-full resize-none rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
          />
          <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
            <EyeOff className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
            Te responden en 1 día hábil. Los teléfonos, correos y enlaces se ocultan: los datos de contacto se comparten solo cuando se abre la Conexión.
          </p>
          {preguntar.error && <p className="text-xs text-destructive">{mensajeError(preguntar.error)}</p>}
          <Button size="sm" variant="secondary" disabled={!texto.trim()} loading={preguntar.isPending} onClick={() => preguntar.mutate(texto.trim())}>
            Enviar pregunta
          </Button>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">Ya no se pueden hacer preguntas sobre esta propuesta.</p>
      )}
    </Caja>
  );
}
