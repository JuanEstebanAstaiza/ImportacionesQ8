import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, Download, Eye, FileText, Loader2, Wallet, X } from "lucide-react";
import { toast } from "sonner";

import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import {
  CLASE_BOTON_PRIMARIO,
  CLASE_BOTON_SECUNDARIO,
  CLASE_INPUT,
  fechaCorta,
  mensajeError,
} from "@apps/importaciones/features/tendencias/AprobacionComun";
import { abrirArchivoEnPestana, descargarArchivo } from "@/utils/abrir-archivo";
import type { BackendArchivoItem } from "@/services/business.service";
import { ACEPTA_COMPROBANTE, ORIGEN_COMPROBANTE } from "@/services/comprobantes.service";
import {
  pagosOrdenService,
  type ComprobanteOrden,
  type HitoPagoOrden,
  type PagosOrden,
  type SoporteEtapaOrden,
} from "@/services/pagosOrden.service";
import { orderStateLabel } from "./constants";
import { confirmarPago } from "./confirmaciones";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { usePuede } from "@shared/permisos/permisos";
import { CuentaRegistradaPago, EnlaceExpediente } from "@apps/importaciones/features/importador/CuentaRegistrada";

/**
 * «Pago» de una orden. La orden nace como «Anticipo pendiente» (ORD-…): el
 * cliente sube el comprobante (queda en su carpeta «Pagos/Operaciones» de
 * Documentos) y la empresa lo confirma o lo rechaza con un motivo. Con el
 * anticipo confirmado pasa a operación (OP-…, mismo número) y la empresa puede
 * pasarla a producción. La factura y el cierre van aparte (FacturaOperacion.tsx).
 */

const FORMATO_COP = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });

const CHIP_COMPROBANTE: Record<ComprobanteOrden["estado"], { texto: string; clase: string }> = {
  pendiente: { texto: "Por confirmar", clase: "bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300" },
  confirmado: { texto: "Confirmado", clase: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" },
  rechazado: { texto: "Rechazado", clase: "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300" },
};

const CLASE_ESTADO_PAGO: Record<NonNullable<PagosOrden["estado_pago"]>["clave"], string> = {
  pendiente: CHIP_COMPROBANTE.pendiente.clase,
  en_revision: "bg-sky-50 text-sky-700 dark:bg-sky-950/40 dark:text-sky-300",
  parcial: CHIP_COMPROBANTE.confirmado.clase,
  saldo: CHIP_COMPROBANTE.pendiente.clase,
  completo: CHIP_COMPROBANTE.confirmado.clase,
  opcional: "bg-muted text-muted-foreground",
};

function estadoGeneral(p: PagosOrden): { texto: string; clase: string } {
  if (p.estado_pago) return { texto: p.estado_pago.texto, clase: CLASE_ESTADO_PAGO[p.estado_pago.clave] };
  if (p.comprobante_por_revisar) return { texto: "Comprobante en revisión", clase: "bg-sky-50 text-sky-700 dark:bg-sky-950/40 dark:text-sky-300" };
  if (p.pago_confirmado && p.saldo_pendiente_cop === 0) return { texto: "Pago completo", clase: CHIP_COMPROBANTE.confirmado.clase };
  if (p.total_pagado_cop != null && p.total_pagado_cop > 0 && (p.saldo_pendiente_cop ?? 0) > 0 && p.hitos_pago.length === 0) {
    return { texto: "Anticipo confirmado", clase: CHIP_COMPROBANTE.confirmado.clase };
  }
  const ultimoHitoConfirmado = [...p.hitos_pago].reverse().find((hito) => hito.estado === "confirmado");
  if (ultimoHitoConfirmado) {
    return { texto: `${ultimoHitoConfirmado.nombre} confirmado`, clase: CHIP_COMPROBANTE.confirmado.clase };
  }
  if (p.pago_confirmado) return { texto: "Comprobante confirmado", clase: CHIP_COMPROBANTE.confirmado.clase };
  if (p.pagos_obligatorios === false) return { texto: "Pago opcional", clase: "bg-muted text-muted-foreground" };
  return { texto: "Pago pendiente", clase: CHIP_COMPROBANTE.pendiente.clase };
}

function explicacion(p: PagosOrden, esCliente: boolean): string {
  const sinCuenta = esCliente && !p.cuenta_registrada;
  if (p.pago_confirmado && p.saldo_pendiente_cop === 0) {
    return "La empresa confirmó todos los pagos acordados para esta operación.";
  }
  if (p.pago_confirmado && p.saldo_pendiente_cop == null) {
    return "La empresa confirmó el comprobante; el monto pagado y el saldo no constan en el historial.";
  }
  if (p.comprobante_por_revisar) {
    return esCliente
      ? "Enviaste el comprobante: la empresa lo está revisando."
      : "El cliente envió un comprobante. Verifica que el dinero llegó y confírmalo o envíale el motivo para observarlo.";
  }
  if (p.total_pagado_cop != null && p.total_pagado_cop > 0) {
    return `Pago confirmado: ${FORMATO_COP.format(p.total_pagado_cop)}. Saldo pendiente: ${
      p.saldo_pendiente_cop == null ? "por determinar" : FORMATO_COP.format(p.saldo_pendiente_cop)
    }.`;
  }
  const hito = p.hitos_pago.find((item) => item.disponible);
  if (hito) {
    if (sinCuenta) return `Sigue el pago de «${hito.nombre}» (${hito.porcentaje} %). Podrás hacerlo cuando la importadora registre su cuenta.`;
    return esCliente
      ? `Realiza el pago de «${hito.nombre}» (${hito.porcentaje} %) y sube aquí el comprobante. Condición: ${hito.condicion}`
      : `Esperando el comprobante del hito «${hito.nombre}» (${hito.porcentaje} %). Condición: ${hito.condicion}`;
  }
  if (p.estado_orden === "cotizacion_aceptada" && p.hitos_pago.length === 0) {
    const monto = p.monto_hito_disponible_cop == null ? "" : ` (${FORMATO_COP.format(p.monto_hito_disponible_cop)})`;
    if (sinCuenta) return `Sigue el pago total acordado${monto}. Podrás hacerlo cuando la importadora registre su cuenta.`;
    return esCliente
      ? `Realiza el pago total acordado${monto} y sube aquí el comprobante.`
      : `Esperando el comprobante del pago total acordado${monto}.`;
  }
  if (p.estado_orden === "cerrada") return "La operación ya está cerrada: no quedan pagos por registrar aquí.";
  return "El siguiente pago se habilitará cuando la operación alcance la etapa y condición acordadas.";
}

/** Lo que toca pagar ahora: «Anticipo 50 % · $8.502.219». */
function pagoQueSigue(p: PagosOrden): string {
  const hito = p.hitos_pago.find((item) => item.disponible);
  const monto = p.monto_hito_disponible_cop ?? (hito ? hito.monto_cop : p.saldo_pendiente_cop);
  const nombre = hito ? `${hito.nombre} ${hito.porcentaje} %` : (p.total_pagado_cop ?? 0) > 0 ? "Saldo pendiente" : "Pago de la orden";
  return monto == null ? nombre : `${nombre} · ${FORMATO_COP.format(monto)}`;
}

/** Ancla para volver a los pagos desde la ventana de cierre. */
export const ID_PAGOS = "pagos-de-la-orden";

/**
 * El comprador sube su comprobante y la empresa lo revisa. Con `comoEmpresa`, la importadora
 * registra un pago que ya le llegó: queda confirmado sin esperar al comprador.
 */
function FormularioComprobante({ pagos, comoEmpresa = false, onEnviado }: {
  pagos: PagosOrden;
  comoEmpresa?: boolean;
  onEnviado: () => Promise<void>;
}) {
  const [abierto, setAbierto] = useState(false);
  const [ventana, confirmar] = useConfirmacion();
  const [archivo, setArchivo] = useState<BackendArchivoItem | null>(null);
  const sugerido = pagos.monto_hito_disponible_cop ?? ((pagos.total_pagado_cop ?? 0) > 0 ? pagos.saldo_pendiente_cop : null);
  const [monto, setMonto] = useState(sugerido == null ? "" : String(sugerido));
  const [nota, setNota] = useState("");
  const [enviando, setEnviando] = useState(false);
  const hito = pagos.hitos_pago.find((item) => item.disponible);

  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    if (!archivo) return;
    const montoNum = Number(monto);
    if (monto.trim() !== "" && (!Number.isFinite(montoNum) || montoNum < 0)) {
      toast.error("Escribe el monto en pesos, sin puntos ni símbolos.");
      return;
    }
    if (comoEmpresa && !(await confirmar(confirmarPago(monto.trim() === "" ? null : FORMATO_COP.format(montoNum))))) return;
    setEnviando(true);
    try {
      const datos = {
        archivo_id: archivo.id,
        hito_pago_id: pagos.hito_pago_disponible_id,
        monto_cop: monto.trim() === "" ? undefined : Math.round(montoNum),
        nota: nota.trim() || undefined,
      };
      if (comoEmpresa) {
        await pagosOrdenService.registrarRecibido(pagos.orden_id, datos);
        toast.success("Pago registrado. El comprador recibe el aviso.");
      } else {
        await pagosOrdenService.enviar(pagos.orden_id, datos);
        toast.success("Comprobante enviado. Te avisaremos cuando la empresa lo confirme.");
      }
      setArchivo(null);
      setMonto("");
      setNota("");
      await onEnviado();
    } catch (err) {
      toast.error(mensajeError(err, comoEmpresa ? "No se pudo registrar el pago." : "No se pudo enviar el comprobante."));
    } finally {
      setEnviando(false);
    }
  };

  if (!abierto) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3">
        <div>
          <p className="text-sm font-semibold">{pagoQueSigue(pagos)}</p>
          <p className="text-xs text-muted-foreground">
            {comoEmpresa ? "¿Ya te llegó? Regístralo con su comprobante, aunque el comprador no lo suba." : hito?.condicion ?? "Sube el comprobante cuando hagas la transferencia."}
          </p>
        </div>
        <button type="button" className={comoEmpresa ? CLASE_BOTON_SECUNDARIO : CLASE_BOTON_PRIMARIO} onClick={() => setAbierto(true)}>
          {comoEmpresa ? "Registrar pago recibido" : "Subir comprobante"}
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={(e) => void enviar(e)} className="space-y-3 rounded-lg border border-border p-3">
      {ventana}
      <div className="rounded-lg bg-muted/40 px-3 py-2 text-sm">
        <p className="font-medium">{pagoQueSigue(pagos)}</p>
        {hito && <p className="text-xs text-muted-foreground">{hito.condicion}</p>}
      </div>
      <div>
        <p className="mb-1 text-xs font-medium text-muted-foreground">
          Comprobante <span className="text-rose-600">*</span>
        </p>
        {archivo ? (
          <div className="flex items-center gap-2 rounded-lg border border-border bg-muted/40 px-2.5 py-2">
            <FileText className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate text-sm" title={archivo.nombre}>{archivo.nombre}</span>
            <button
              type="button"
              onClick={() => setArchivo(null)}
              disabled={enviando}
              className="inline-flex flex-shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50 dark:text-rose-400 dark:hover:bg-rose-950/30"
            >
              <X className="h-3.5 w-3.5" /> Quitar
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <DocumentUploadButton
              label="Elegir archivo"
              carpetaId={comoEmpresa ? null : pagos.carpeta_id}
              origen={ORIGEN_COMPROBANTE}
              accept={ACEPTA_COMPROBANTE}
              disabled={enviando}
              onUploaded={(a) => setArchivo(a)}
              onError={(m) => toast.error(m)}
            />
            <span className="text-xs text-muted-foreground">Imagen o PDF.{!comoEmpresa && " Queda guardado en Documentos › Pagos › Operaciones."}</span>
          </div>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-muted-foreground">
            {pagos.monto_hito_disponible_cop != null
              ? "Monto acordado para esta etapa (COP)"
              : (pagos.total_pagado_cop ?? 0) > 0 ? "Monto pagado (COP)" : "Monto pagado (COP, opcional)"}
          </span>
          <input
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={monto}
            onChange={(e) => setMonto(e.target.value)}
            readOnly={pagos.monto_hito_disponible_cop != null}
            placeholder="Monto en pesos"
            className={CLASE_INPUT}
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-muted-foreground">{comoEmpresa ? "Nota (opcional)" : "Nota para la empresa (opcional)"}</span>
          <input
            type="text"
            maxLength={500}
            value={nota}
            onChange={(e) => setNota(e.target.value)}
            placeholder="Ej.: transferencia Bancolombia"
            className={CLASE_INPUT}
          />
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={!archivo || enviando} className={CLASE_BOTON_PRIMARIO}>
          {enviando && <Loader2 className="h-3.5 w-3.5 animate-spin" />} {comoEmpresa ? "Registrar pago" : "Enviar comprobante a la empresa"}
        </button>
        <button type="button" disabled={enviando} className={CLASE_BOTON_SECUNDARIO} onClick={() => setAbierto(false)}>Cancelar</button>
      </div>
    </form>
  );
}

/** Cuándo se habilita un hito: la etapa como hecho («Conexión», «En tránsito»), no como pendiente. */
function etapaDeHito(estado: string): string {
  if (estado === "cotizacion_aceptada") return "Conexión";
  if (estado === "entregado") return "Entregado";
  return orderStateLabel(estado);
}

function etiquetaHito(estado: HitoPagoOrden["estado"]): { texto: string; clase: string } {
  if (estado === "confirmado") return CHIP_COMPROBANTE.confirmado;
  if (estado === "rechazado") return CHIP_COMPROBANTE.rechazado;
  if (estado === "en_revision") return CHIP_COMPROBANTE.pendiente;
  return { texto: "Por pagar", clase: CHIP_COMPROBANTE.pendiente.clase };
}

function SoporteEtapa({ pagos, esCliente, onSubido }: { pagos: PagosOrden; esCliente: boolean; onSubido: () => Promise<void> }) {
  const subir = async (archivo: BackendArchivoItem) => {
    if (!pagos.estado_siguiente) return;
    try {
      await pagosOrdenService.subirSoporte(pagos.orden_id, {
        archivo_id: archivo.id,
        estado: pagos.estado_siguiente,
      });
      toast.success("Soporte adjuntado a la siguiente etapa.");
      await onSubido();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo adjuntar el soporte."));
    }
  };

  const abrir = async (soporte: SoporteEtapaOrden, descargar: boolean) => {
    const nombre = soporte.nombre || "Soporte de etapa";
    const resultado = descargar
      ? await descargarArchivo(soporte.archivo.url, nombre)
      : await abrirArchivoEnPestana(soporte.archivo.url, nombre);
    if (!resultado.ok) toast.error(resultado.motivo);
  };

  return (
    <div className="space-y-2 rounded-lg border border-border p-3">
      <div>
        <p className="text-sm font-medium">Soportes de la operación</p>
        <p className="text-xs text-muted-foreground">
          {pagos.puede_subir_soporte && pagos.estado_siguiente
            ? <>Adjunta el soporte de «{orderStateLabel(pagos.estado_siguiente)}» antes de actualizar la etapa.</>
            : esCliente
              ? "Los archivos que la importadora adjunta en cada etapa."
              : "Los archivos adjuntos en cada etapa."}
        </p>
      </div>
      {pagos.puede_subir_soporte && pagos.estado_siguiente && (
        <DocumentUploadButton
          label="Adjuntar soporte de etapa"
          carpetaId={null}
          origen="soporte-orden"
          accept={ACEPTA_COMPROBANTE}
          onUploaded={subir}
          onError={(mensaje) => toast.error(mensaje)}
        />
      )}
      {pagos.soportes.length > 0 ? (
        <ul className="divide-y divide-border/60">
          {pagos.soportes.map((soporte) => (
            <li key={soporte.id} className="flex items-center justify-between gap-2 py-2">
              <span className="min-w-0 truncate text-xs">
                {orderStateLabel(soporte.estado)} · {soporte.nombre || "Soporte"}{soporte.por ? ` · Subido por ${soporte.por}` : ""}{soporte.fecha ? ` · ${fechaCorta(soporte.fecha)}` : ""}
              </span>
              <span className="flex shrink-0 gap-3">
                <button type="button" className="text-xs text-primary hover:underline dark:text-accent" onClick={() => void abrir(soporte, false)}>Ver</button>
                <button type="button" className="text-xs text-primary hover:underline dark:text-accent" onClick={() => void abrir(soporte, true)}>Descargar</button>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted-foreground">Todavía no hay soportes adjuntos.</p>
      )}
    </div>
  );
}

function FilaComprobante({ c, puedeRevisar, ordenId, onRevisado }: {
  c: ComprobanteOrden;
  puedeRevisar: boolean;
  ordenId: string;
  onRevisado: () => Promise<void>;
}) {
  const [rechazando, setRechazando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [trabajando, setTrabajando] = useState(false);
  const [ventanaConfirmacion, pedirConfirmacion] = useConfirmacion();
  const chip = CHIP_COMPROBANTE[c.estado];
  const nombre = c.archivo.nombre || "Comprobante";

  const confirmar = async () => {
    if (!(await pedirConfirmacion(confirmarPago(c.monto_cop != null ? FORMATO_COP.format(c.monto_cop) : null)))) return;
    setTrabajando(true);
    try {
      await pagosOrdenService.confirmar(ordenId, c.id);
      toast.success("Pago confirmado. El cliente recibe el aviso.");
      await onRevisado();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo confirmar el pago."));
    } finally {
      setTrabajando(false);
    }
  };

  const rechazar = async () => {
    if (motivo.trim().length < 5) {
      toast.error("Cuéntale al cliente por qué no confirmas el pago.");
      return;
    }
    setTrabajando(true);
    try {
      await pagosOrdenService.rechazar(ordenId, c.id, motivo.trim());
      toast.success("Le avisamos al cliente para que envíe otro comprobante.");
      setRechazando(false);
      setMotivo("");
      await onRevisado();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo rechazar el comprobante."));
    } finally {
      setTrabajando(false);
    }
  };

  const abrir = async (descargar: boolean) => {
    const r = descargar ? await descargarArchivo(c.archivo.url, nombre) : await abrirArchivoEnPestana(c.archivo.url, nombre);
    if (!r.ok) toast.error(r.motivo);
  };

  return (
    <li className="px-1 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2.5">
          <FileText className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
          <div className="min-w-0">
            <p className="truncate text-sm font-medium" title={nombre}>{nombre}</p>
            <p className="text-xs text-muted-foreground">
              {c.registrado_por_empresa ? "Registrado por la importadora el" : "Enviado el"} {fechaCorta(c.fecha)}
              {c.monto_cop != null && ` · ${FORMATO_COP.format(c.monto_cop)}`}
            </p>
            {c.nota && <p className="mt-0.5 text-xs text-muted-foreground">«{c.nota}»</p>}
            {c.estado === "rechazado" && c.motivo_rechazo && (
              <p className="mt-1 text-xs text-rose-700 dark:text-rose-400">Motivo: {c.motivo_rechazo}</p>
            )}
          </div>
        </div>
        <div className="flex flex-shrink-0 items-center gap-1.5">
          <span className={`rounded px-2 py-0.5 text-xs font-medium ${chip.clase}`}>{chip.texto}</span>
          <button type="button" onClick={() => void abrir(false)} className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground" title="Ver" aria-label={`Ver ${nombre}`}>
            <Eye className="h-3.5 w-3.5" />
          </button>
          <button type="button" onClick={() => void abrir(true)} className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground" title="Descargar" aria-label={`Descargar ${nombre}`}>
            <Download className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
      {puedeRevisar && c.estado === "pendiente" && (
        rechazando ? (
          <div className="mt-3 space-y-2 pl-6">
            <textarea
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
              maxLength={300}
              rows={2}
              placeholder="Ej.: el valor no coincide con el total acordado, o el dinero no ha llegado."
              className={CLASE_INPUT}
            />
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => void rechazar()} disabled={trabajando} className={CLASE_BOTON_PRIMARIO}>
                {trabajando && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Enviar motivo al cliente
              </button>
              <button type="button" onClick={() => setRechazando(false)} disabled={trabajando} className={CLASE_BOTON_SECUNDARIO}>
                Cancelar
              </button>
            </div>
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap gap-2 pl-6">
            {ventanaConfirmacion}
            <button type="button" onClick={() => void confirmar()} disabled={trabajando} className={CLASE_BOTON_PRIMARIO}>
              {trabajando ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />} Confirmar pago recibido
            </button>
            <button type="button" onClick={() => setRechazando(true)} disabled={trabajando} className={CLASE_BOTON_SECUNDARIO}>
              No llegó / rechazar
            </button>
          </div>
        )
      )}
    </li>
  );
}

export function PagoOrden({ ordenId, estadoOrden, esCliente, onPagoConfirmado, onOrdenActualizada }: {
  ordenId: string;
  estadoOrden: string;
  esCliente: boolean;
  /** Avisa si se cumplen los pagos y soportes necesarios para la siguiente etapa. */
  onPagoConfirmado?: (confirmado: boolean) => void;
  /** Un soporte o un pago cambió la operación (código, etapa, cierre): recargar el detalle. */
  onOrdenActualizada?: () => Promise<void> | void;
}) {
  const puede = usePuede();
  const [pagos, setPagos] = useState<PagosOrden | null>(null);
  const [error, setError] = useState("");

  const cargar = useCallback(async () => {
    try {
      const datos = await pagosOrdenService.ver(ordenId);
      setPagos(datos);
      setError("");
      onPagoConfirmado?.(datos.puede_avanzar_estado);
    } catch (err) {
      setError(mensajeError(err, "No se pudo cargar el pago de la orden."));
    }
  }, [ordenId, estadoOrden, onPagoConfirmado]);

  useEffect(() => {
    setPagos(null);
    void cargar();
  }, [cargar]);

  const cargarYAvisar = useCallback(async () => {
    await cargar();
    await onOrdenActualizada?.();
  }, [cargar, onOrdenActualizada]);

  const chip = pagos ? estadoGeneral(pagos) : null;

  return (
    <div id={ID_PAGOS} className="scroll-mt-20 rounded-xl border border-border bg-card p-5 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <Wallet className="h-4 w-4 text-primary dark:text-accent" /> {esCliente ? "Pago de la orden" : "Pagos del cliente"}
        </h3>
        {chip && <span className={`rounded px-2 py-0.5 text-xs font-medium ${chip.clase}`}>{chip.texto}</span>}
      </div>
      {error ? (
        <p className="text-sm text-destructive">{error}</p>
      ) : !pagos ? (
        <div className="flex items-center gap-2 py-4 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Cargando…</div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-x-8 gap-y-2">
            <div>
              <p className="text-xs text-muted-foreground">Valor acordado</p>
              {pagos.valor ? (
                <>
                  <p className="text-sm font-semibold">{FORMATO_COP.format(pagos.valor.total_cop)} con IVA</p>
                  {pagos.valor.subtotal_cop != null && pagos.valor.iva_cop != null && (
                    <p className="text-xs text-muted-foreground">Subtotal {FORMATO_COP.format(pagos.valor.subtotal_cop)} + IVA {FORMATO_COP.format(pagos.valor.iva_cop)}</p>
                  )}
                  {pagos.valor.unitario_sin_iva_cop != null && pagos.valor.unitario_con_iva_cop != null && (
                    <p className="text-xs text-muted-foreground">Por unidad: {FORMATO_COP.format(pagos.valor.unitario_sin_iva_cop)} + IVA · {FORMATO_COP.format(pagos.valor.unitario_con_iva_cop)} con IVA</p>
                  )}
                </>
              ) : (
                <p className="text-sm font-semibold">
                  {pagos.monto_acordado ?? (pagos.precio_acordado_usd != null ? `US$${pagos.precio_acordado_usd.toLocaleString("es-CO")}` : "Ver propuesta")}
                </p>
              )}
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Referencia</p>
              <p className="font-mono text-sm font-medium">{pagos.codigo}</p>
            </div>
            {pagos.etapa && (
              <div>
                <p className="text-xs text-muted-foreground">Etapa</p>
                <p className="text-sm font-medium">{pagos.etapa}</p>
              </div>
            )}
            <div>
              <p className="text-xs text-muted-foreground">Pagado</p>
              <p className="text-sm font-semibold">
                {pagos.total_pagado_cop == null ? "No consta" : FORMATO_COP.format(pagos.total_pagado_cop)}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Saldo pendiente</p>
              <p className="text-sm font-semibold">
                {pagos.saldo_pendiente_cop == null ? "No consta" : FORMATO_COP.format(pagos.saldo_pendiente_cop)}
              </p>
            </div>
          </div>
          {/* Con todo pagado ya no hace falta el aviso de «no pagues». */}
          {pagos.estado_orden === "cerrada" ? null : !esCliente && !puede("empresa")
            ? !pagos.tiene_cuenta_registrada && <p className="text-xs text-amber-700 dark:text-amber-300">Tu empresa todavía no registra la cuenta de pagos. La registra un administrador en <EnlaceExpediente />.</p>
            : !(pagos.pago_confirmado && pagos.saldo_pendiente_cop === 0 && !pagos.cuenta_registrada) && (
              <CuentaRegistradaPago cuenta={pagos.cuenta_registrada} empresa={pagos.empresa} esCliente={esCliente} />
            )}
          {pagos.hitos_pago.length > 0 && (
            <ol className="space-y-2">
              {pagos.hitos_pago.map((hito) => {
                const chipHito = etiquetaHito(hito.estado);
                return (
                  <li key={hito.id || `${hito.numero}-${hito.nombre}`} className="rounded-lg border border-border px-3 py-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-medium">{hito.numero}. {hito.nombre} · {hito.porcentaje} %</p>
                      <span className={`rounded px-2 py-0.5 text-xs font-medium ${chipHito.clase}`}>{chipHito.texto}</span>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {hito.monto_cop == null ? "Monto no registrado" : FORMATO_COP.format(hito.monto_cop)}
                      {" · "}{etapaDeHito(hito.estado_condicion)} · {hito.condicion}
                    </p>
                  </li>
                );
              })}
            </ol>
          )}
          <p className="text-sm text-muted-foreground">{explicacion(pagos, esCliente)}</p>
          {pagos.pagos_obligatorios === false && (
            <p className="rounded-lg border border-border bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
              Pago opcional: {esCliente
                ? "puedes subir el comprobante para que quede el registro, pero no hace falta para que la operación avance."
                : "el comprobante queda como registro y no frena las etapas; basta el soporte de cada etapa."}
            </p>
          )}
          {pagos.puede_subir && (
            <FormularioComprobante
              key={pagos.hito_pago_disponible_id || `${pagos.estado_orden}-pago`}
              pagos={pagos}
              onEnviado={cargar}
            />
          )}
          {pagos.puede_registrar && (
            <FormularioComprobante
              key={`empresa-${pagos.hito_pago_disponible_id || pagos.comprobantes.length}`}
              pagos={pagos}
              comoEmpresa
              onEnviado={cargarYAvisar}
            />
          )}
          {pagos.flujo_operativo_v2 && (
            <SoporteEtapa pagos={pagos} esCliente={esCliente} onSubido={cargarYAvisar} />
          )}
          {pagos.comprobantes.length > 0 ? (
            <ul className="divide-y divide-border/60 border-t border-border">
              {pagos.comprobantes.map((c) => (
                <FilaComprobante key={c.id} c={c} ordenId={pagos.orden_id} puedeRevisar={pagos.puede_revisar} onRevisado={cargarYAvisar} />
              ))}
            </ul>
          ) : (
            !pagos.puede_subir && <p className="text-xs text-muted-foreground">Aún no hay comprobantes.</p>
          )}
        </div>
      )}
    </div>
  );
}
