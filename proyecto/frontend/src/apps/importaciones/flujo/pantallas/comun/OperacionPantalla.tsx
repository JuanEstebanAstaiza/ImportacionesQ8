import { useEffect, useMemo, useState } from "react";
import { clsx } from "clsx";
import { toast } from "sonner";
import { ArrowLeft, Check, CircleAlert, Info, Loader2, Lock, Star, Upload } from "lucide-react";

import { Button, Select, Textarea } from "@shared/ui/design-system";
import { fecha, fechaHora, mensajeError, numero, pesos, type Tono } from "@apps/importaciones/flujo/formato";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useOperacion } from "@apps/importaciones/flujo/useFlujo";
import type { EstadoHito, HitoOperacion, Operacion } from "@apps/importaciones/flujo/tipos";
import { Etiqueta } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import { SubirArchivo, type ArchivoFlujo } from "@apps/importaciones/flujo/componentes/SubirArchivo";
import { Aviso, BotonArchivo, Cargando, Dato, Tarjeta, avisarError } from "@apps/importaciones/flujo/pantallas/comun/piezas";

/** O1 Operación: etapas con soporte, pagos por hitos, factura para cerrar. */
export interface OperacionPantallaProps {
  ordenId: string;
  esComprador: boolean;
  /** Equipo de Zarpi: ve la Operación sin botones de las partes. */
  soloLectura?: boolean;
  onConexion: (cotizacionId: string) => void;
  /** Abre la calificación de la importadora (reseña) al llegar a Entregado. */
  onCalificar?: () => void;
}

const TONO_HITO: Record<EstadoHito, Tono> = {
  bloqueado: "cerrado",
  pendiente: "espera",
  registrado: "atencion",
  confirmado: "exito",
  observado: "atencion",
};

// ---------- Pagos ----------

function RegistrarPago({ ordenId, hito }: { ordenId: string; hito: HitoOperacion }) {
  const [abierto, setAbierto] = useState(false);
  const [archivo, setArchivo] = useState<ArchivoFlujo | null>(null);
  const [nota, setNota] = useState("");
  const registrar = useAccion(
    (a: { url: string; nota?: string }) => flujoService.registrarPago(ordenId, hito.id, a.url, a.nota),
    () => {
      toast.success("Pago registrado. El comprador debe confirmarlo.");
      setAbierto(false);
      setArchivo(null);
      setNota("");
    },
  );

  if (!abierto) {
    return (
      <Button size="sm" variant="secondary" onClick={() => setAbierto(true)}>
        Registrar pago recibido
      </Button>
    );
  }
  return (
    <div className="mt-2 space-y-3 rounded-lg border border-border bg-muted/30 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <SubirArchivo etiqueta={archivo ? "Cambiar comprobante" : "Adjuntar comprobante"} onSubido={(a) => setArchivo(a[0] ?? null)} />
        {archivo && <span className="truncate text-xs text-muted-foreground">{archivo.nombre}</span>}
      </div>
      <Textarea
        label="Nota (opcional)"
        rows={2}
        maxLength={500}
        value={nota}
        onChange={(e) => setNota(e.target.value)}
        placeholder="Por ejemplo: transferencia recibida el martes"
      />
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="acento"
          loading={registrar.isPending}
          disabled={!archivo}
          onClick={() => archivo && registrar.mutate({ url: archivo.url, nota: nota.trim() || undefined }, { onError: (e) => avisarError(e) })}
        >
          Registrar pago
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setAbierto(false)} disabled={registrar.isPending}>
          Cancelar
        </Button>
      </div>
      {!archivo && <p className="text-xs text-muted-foreground">Adjunta el comprobante para registrar el pago.</p>}
    </div>
  );
}

function ConfirmarPago({ ordenId, hito }: { ordenId: string; hito: HitoOperacion }) {
  const [observando, setObservando] = useState(false);
  const [observacion, setObservacion] = useState("");
  const confirmar = useAccion(
    (a: { confirmar: boolean; observacion?: string }) => flujoService.confirmarPago(ordenId, hito.id, a.confirmar, a.observacion),
    (_r, a) => {
      toast.success(a.confirmar ? "Pago confirmado" : "Observación enviada a la importadora");
      setObservando(false);
      setObservacion("");
    },
  );
  const textoValido = observacion.trim().length >= 5;

  return (
    <div className="mt-2 space-y-2">
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="acento"
          icon={<Check className="h-3.5 w-3.5" />}
          loading={confirmar.isPending && !observando}
          disabled={confirmar.isPending}
          onClick={() => confirmar.mutate({ confirmar: true }, { onError: (e) => avisarError(e) })}
        >
          Confirmar
        </Button>
        <Button size="sm" variant="secondary" disabled={confirmar.isPending} onClick={() => setObservando((v) => !v)}>
          Observar
        </Button>
      </div>
      {observando && (
        <div className="space-y-2 rounded-lg border border-border bg-muted/30 p-3">
          <Textarea
            label="¿Qué está mal con este pago?"
            rows={3}
            maxLength={500}
            value={observacion}
            onChange={(e) => setObservacion(e.target.value)}
            hint="Obligatorio. La importadora lo verá y podrá registrar el pago de nuevo."
          />
          <Button
            size="sm"
            variant="secondary"
            loading={confirmar.isPending}
            disabled={!textoValido}
            onClick={() => confirmar.mutate({ confirmar: false, observacion: observacion.trim() }, { onError: (e) => avisarError(e) })}
          >
            Enviar observación
          </Button>
        </div>
      )}
    </div>
  );
}

function FilaHito({ op, hito, esComprador, esEmpresa }: { op: Operacion; hito: HitoOperacion; esComprador: boolean; esEmpresa: boolean }) {
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-medium text-foreground">
            {hito.nombre} <span className="font-normal text-muted-foreground">· {numero(hito.porcentaje)} %</span>
          </p>
          <p className="text-base font-semibold text-foreground">{pesos(hito.monto_cop)}</p>
        </div>
        <Etiqueta texto={hito.etiqueta} tono={TONO_HITO[hito.estado] ?? "cerrado"} />
      </div>

      <div className="mt-1 space-y-1 text-xs text-muted-foreground">
        {hito.estado === "bloqueado" && (
          <p className="flex items-center gap-1"><Lock className="h-3 w-3" /> Se habilita al llegar a la etapa que corresponde.</p>
        )}
        {hito.registrado_en && <p>Registrado el {fechaHora(hito.registrado_en)}</p>}
        {hito.confirmado_en && <p>Confirmado el {fechaHora(hito.confirmado_en)}</p>}
        {hito.nota && <p>Nota de la importadora: {hito.nota}</p>}
      </div>
      {hito.estado === "observado" && hito.observacion && (
        <Aviso tono="alerta" className="mt-2">Observación del comprador: {hito.observacion}</Aviso>
      )}
      {hito.comprobante_url && (
        <BotonArchivo url={hito.comprobante_url} nombre={`Comprobante ${hito.nombre}`} className="mt-2">
          Ver comprobante
        </BotonArchivo>
      )}

      {esEmpresa && (hito.estado === "pendiente" || hito.estado === "observado") && (
        <div className="mt-2"><RegistrarPago ordenId={op.id} hito={hito} /></div>
      )}
      {esComprador && hito.estado === "registrado" && <ConfirmarPago ordenId={op.id} hito={hito} />}
    </li>
  );
}

// ---------- Etapas ----------

function LineaTiempo({ op }: { op: Operacion }) {
  const actual = op.etapas.findIndex((e) => e.estado === op.estado);
  return (
    <ol className="relative space-y-0">
      {op.etapas.map((etapa, i) => {
        const pasada = actual >= 0 && i < actual;
        const esActual = i === actual;
        return (
          <li key={etapa.estado} className="relative flex gap-3 pb-4 last:pb-0">
            {i < op.etapas.length - 1 && (
              <span
                className={clsx("absolute left-[9px] top-5 h-[calc(100%-12px)] w-px", pasada ? "bg-emerald-500" : "bg-border")}
                aria-hidden
              />
            )}
            <span
              className={clsx(
                "relative z-10 mt-0.5 flex h-[19px] w-[19px] flex-shrink-0 items-center justify-center rounded-full border",
                pasada && "border-emerald-500 bg-emerald-500 text-white",
                esActual && "border-foreground bg-foreground text-background",
                !pasada && !esActual && "border-border bg-white",
              )}
            >
              {(pasada || esActual) && <Check className="h-3 w-3" />}
            </span>
            <div className={clsx("min-w-0", esActual && "rounded-lg bg-muted px-2 py-1 -my-1")}>
              <p className={clsx("text-sm", esActual ? "font-semibold text-foreground" : pasada ? "text-foreground" : "text-muted-foreground")}>
                {etapa.nombre}
                {esActual && <span className="ml-2 text-xs font-normal text-muted-foreground">Etapa actual</span>}
              </p>
              {etapa.fecha && (pasada || esActual) && <p className="text-xs text-muted-foreground">{fechaHora(etapa.fecha)}</p>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function SiguienteEtapa({ op, esComprador, esEmpresa }: { op: Operacion; esComprador: boolean; esEmpresa: boolean }) {
  const [error, setError] = useState<string | null>(null);
  const marcar = useAccion(
    (estado: string) => flujoService.marcarEtapa(op.id, estado),
    () => {
      setError(null);
      toast.success("Etapa marcada");
    },
  );
  const sig = op.siguiente;
  if (!sig) return null;
  const listo = sig.falta.length === 0;

  return (
    <div className="mt-4 border-t border-border pt-4">
      <p className="text-xs text-muted-foreground">Siguiente etapa</p>
      <p className="text-sm font-semibold text-foreground">{sig.nombre}</p>
      {!listo && (
        <div className="mt-2">
          <p className="text-xs font-medium text-foreground">{esComprador ? "Para avanzar falta:" : "Para marcarla falta:"}</p>
          <ul className="mt-1 space-y-1">
            {sig.falta.map((f) => (
              <li key={f} className="flex items-start gap-1.5 text-xs text-muted-foreground">
                <CircleAlert className="mt-0.5 h-3 w-3 flex-shrink-0 text-amber-600 dark:text-amber-400" />
                {f}
              </li>
            ))}
          </ul>
        </div>
      )}
      {esEmpresa && (
        <Button
          variant="acento"
          className="mt-3 w-full sm:w-auto"
          disabled={!listo}
          loading={marcar.isPending}
          onClick={() =>
            marcar.mutate(sig.estado, {
              onError: (e) => {
                const texto = mensajeError(e);
                setError(texto);
                toast.error(texto);
              },
            })
          }
        >
          Marcar {sig.nombre}
        </Button>
      )}
      {error && <Aviso tono="error" className="mt-3">{error}</Aviso>}
    </div>
  );
}

// ---------- Soportes ----------

function SubirSoporte({ op }: { op: Operacion }) {
  const requeridos = useMemo(() => (op.siguiente ? op.soporte_requerido[op.siguiente.estado] ?? [] : []), [op]);
  const yaSubidos = useMemo(() => new Set(op.soportes.map((s) => s.tipo)), [op]);
  const sugerido = requeridos.find((t) => !yaSubidos.has(t)) ?? requeridos[0] ?? Object.keys(op.tipos_soporte)[0] ?? "otro";
  const [tipo, setTipo] = useState(sugerido);

  // Al cambiar de etapa se preselecciona el soporte que exige la siguiente.
  useEffect(() => setTipo(sugerido), [sugerido]);

  const subir = useAccion(
    (a: { tipo: string; nombre: string; url: string }) =>
      flujoService.subirSoporte(op.id, { ...a, etapa: op.siguiente?.estado }),
    () => toast.success("Soporte subido"),
  );

  return (
    <div className="mt-4 space-y-2 border-t border-border pt-4">
      <p className="text-sm font-medium">Subir soporte</p>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <Select aria-label="Tipo de soporte" value={tipo} onChange={(e) => setTipo(e.target.value)}>
            {Object.entries(op.tipos_soporte).map(([clave, nombre]) => (
              <option key={clave} value={clave}>
                {nombre}{requeridos.includes(clave) ? " · lo pide la siguiente etapa" : ""}
              </option>
            ))}
          </Select>
        </div>
        {subir.isPending ? (
          <span className="flex items-center gap-2 px-2 py-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Guardando…</span>
        ) : (
          <SubirArchivo
            etiqueta="Elegir archivo"
            acepta="application/pdf,image/jpeg,image/png,image/webp,video/mp4,video/quicktime"
            maxMb={50}
            onSubido={(archivos) => {
              const a = archivos[0];
              if (a) subir.mutate({ tipo, nombre: a.nombre, url: a.url }, { onError: (e) => avisarError(e) });
            }}
          />
        )}
      </div>
    </div>
  );
}

function Soportes({ op, esEmpresa }: { op: Operacion; esEmpresa: boolean }) {
  const nombreEtapa = (estado: string | null) => op.etapas.find((e) => e.estado === estado)?.nombre;
  return (
    <Tarjeta titulo="Soportes">
      {op.soportes.length === 0 ? (
        <p className="text-sm text-muted-foreground">Todavía no hay soportes.</p>
      ) : (
        <ul className="divide-y divide-border">
          {op.soportes.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 first:pt-0 last:pb-0">
              <div className="min-w-0">
                <p className="text-sm font-medium text-foreground">{s.tipo_nombre}</p>
                <p className="text-xs text-muted-foreground">
                  {[nombreEtapa(s.etapa), s.fecha ? fechaHora(s.fecha) : null].filter(Boolean).join(" · ")}
                </p>
              </div>
              <BotonArchivo url={s.url} nombre={s.nombre} className="max-w-full">
                {s.nombre || "Descargar"}
              </BotonArchivo>
            </li>
          ))}
        </ul>
      )}
      {esEmpresa && op.estado !== "cerrada" && <SubirSoporte op={op} />}
    </Tarjeta>
  );
}

// ---------- Pantalla ----------

export function OperacionPantalla({ ordenId, esComprador, soloLectura = false, onConexion, onCalificar }: OperacionPantallaProps) {
  const esEmpresa = !esComprador && !soloLectura;
  const { data: op, isLoading, error } = useOperacion(ordenId);

  if (isLoading) return <Cargando texto="Cargando la Operación…" />;
  if (error || !op) {
    return (
      <div className="mx-auto max-w-md rounded-lg border border-border bg-white p-8 text-center text-sm text-muted-foreground shadow-sm">
        {mensajeError(error, "No encontramos esta Operación.")}
      </div>
    );
  }

  const cerrada = op.estado === "cerrada";
  const avance = Math.max(0, Math.min(100, op.avance_pago_pct || 0));

  return (
    <div className="mx-auto w-full max-w-5xl space-y-4">
      {/* Encabezado */}
      <Tarjeta>
        <button
          type="button"
          onClick={() => onConexion(op.cotizacion_id)}
          className="mb-2 inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Ver la Conexión
        </button>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold text-foreground">Operación {op.codigo}</h1>
            {op.producto && <p className="break-words text-sm text-muted-foreground">{op.producto}</p>}
          </div>
          <Etiqueta texto={op.etapa} tono={cerrada ? "exito" : "activo"} />
        </div>
        {cerrada && op.cerrada_en && (
          <p className="mt-3 text-sm font-medium text-emerald-700 dark:text-emerald-300">Operación cerrada el {fecha(op.cerrada_en)}</p>
        )}
        {op.pide_calificacion && onCalificar && (
          <Button variant="secondary" icon={<Star className="h-4 w-4" />} className="mt-3 w-full sm:w-auto" onClick={onCalificar}>
            Calificar a la importadora
          </Button>
        )}
        <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
          <Info className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
          Zarpi no recibe ni mueve el dinero: pagas directo a la importadora.
        </p>
      </Tarjeta>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-4">
          {/* Valor */}
          <Tarjeta titulo="Valor en pesos">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <Dato etiqueta="Subtotal">{pesos(op.subtotal_cop)}</Dato>
              <Dato etiqueta="IVA">{pesos(op.iva_cop)}</Dato>
              <Dato etiqueta="Total con IVA"><span className="font-semibold">{pesos(op.total_cop)}</span></Dato>
              <Dato etiqueta="Por unidad, antes de IVA">{pesos(op.unitario_mas_iva_cop)} <span className="text-xs text-muted-foreground">+ IVA</span></Dato>
              <Dato etiqueta="Por unidad, IVA incluido">{pesos(op.unitario_con_iva_cop)} <span className="text-xs text-muted-foreground">con IVA</span></Dato>
              <Dato etiqueta="Cantidad">{numero(op.cantidad)}</Dato>
            </div>
            {op.propuesta_version != null && (
              <p className="mt-3 text-xs text-muted-foreground">Según la Propuesta aceptada (versión {op.propuesta_version}).</p>
            )}
          </Tarjeta>

          {/* Pagos */}
          <Tarjeta titulo="Pagos">
            <div className="mb-1 flex flex-wrap items-baseline justify-between gap-1 text-sm">
              <span className="font-medium text-foreground">{pesos(op.pagado_cop)} pagado de {pesos(op.total_cop)}</span>
              <span className="text-xs text-muted-foreground">{numero(avance)} %</span>
            </div>
            <div
              className="h-2 w-full overflow-hidden rounded-full bg-muted"
              role="progressbar"
              aria-valuenow={avance}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Avance de pagos"
            >
              <div className="h-full rounded-full bg-emerald-500 transition-all" style={{ width: `${avance}%` }} />
            </div>
            {op.hitos.length === 0 ? (
              <p className="mt-4 text-sm text-muted-foreground">Esta Operación no tiene pagos por etapas.</p>
            ) : (
              <ul className="mt-4 divide-y divide-border">
                {op.hitos.map((h) => (
                  <FilaHito key={h.id} op={op} hito={h} esComprador={esComprador} esEmpresa={esEmpresa} />
                ))}
              </ul>
            )}
            {esEmpresa && (
              <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
                <Upload className="mt-0.5 h-3 w-3 flex-shrink-0" />
                Registra cada pago cuando lo recibas, con su comprobante. El comprador lo confirma u observa.
              </p>
            )}
          </Tarjeta>

          <Soportes op={op} esEmpresa={esEmpresa} />
        </div>

        {/* Etapas */}
        <div className="min-w-0">
          <Tarjeta titulo="Etapas">
            <LineaTiempo op={op} />
            {!cerrada && <SiguienteEtapa op={op} esComprador={esComprador} esEmpresa={esEmpresa} />}
          </Tarjeta>
        </div>
      </div>
    </div>
  );
}
