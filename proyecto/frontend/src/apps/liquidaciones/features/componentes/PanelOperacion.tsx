import { useEffect, useRef, useState } from "react";
import { clsx } from "clsx";
import { toast } from "sonner";
import {
  CircleCheck, FileText, Hourglass, LifeBuoy, Loader2, Mail, MapPin, PackageCheck, Phone, Send, ShieldCheck,
} from "lucide-react";

import { Button, Card, Textarea } from "@shared/ui/design-system";
import { Modal } from "@shared/ui/kit/Modal";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { liquidacionesService } from "@/services/liquidaciones.service";
import { InsigniaEstadoOperacion } from "@apps/liquidaciones/features/componentes/Insignias";
import { FotoLote } from "@apps/liquidaciones/features/componentes/MediosLote";
import { useAhora } from "@apps/liquidaciones/features/componentes/CuentaRegresiva";
import { SubirArchivo } from "@apps/liquidaciones/features/componentes/SubirArchivo";
import { AVISO_PAGO_DIRECTO, ENTREGAS, cantidad, cop, fechaHora, tiempoRestante } from "@apps/liquidaciones/features/constantes";
import { useInvalidarLiquidaciones, useOperacion } from "@apps/liquidaciones/features/useLiquidaciones";
import type { ComprobantePago, Contacto, DocumentoRef, EstadoEntrega, LadoOperacion, MensajeOperacion } from "@apps/liquidaciones/features/tipos";

const ETIQUETAS_ENTREGA: Record<EstadoEntrega, string> = {
  pendiente: "Pendiente",
  listo_para_recoger: "Listo para recoger",
  recogido: "Recogido",
  despachado: "Despachado",
  recibido: "Recibido",
};

function TarjetaContacto({ titulo, contacto, esYo }: { titulo: string; contacto: Contacto | null; esYo: boolean }) {
  return (
    <Card padding="sm" className="min-w-0">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">{titulo}</p>
        {esYo && <span className="text-[10px] font-medium text-muted-foreground">Tú</span>}
      </div>
      {!contacto ? (
        <p className="text-sm text-muted-foreground">Sin datos</p>
      ) : (
        <div className="space-y-1 text-sm">
          <p className="font-semibold text-foreground">{contacto.razon_social}</p>
          <p className="text-xs text-muted-foreground">{contacto.contacto} · NIT {contacto.nit}</p>
          {contacto.telefono && <p className="flex items-center gap-1.5 text-xs"><Phone className="h-3 w-3 text-muted-foreground" />{contacto.telefono}</p>}
          {contacto.email && <p className="flex items-center gap-1.5 text-xs break-all"><Mail className="h-3 w-3 flex-shrink-0 text-muted-foreground" />{contacto.email}</p>}
          {contacto.direccion && <p className="flex items-center gap-1.5 text-xs"><MapPin className="h-3 w-3 text-muted-foreground" />{contacto.direccion}{contacto.ciudad ? `, ${contacto.ciudad}` : ""}</p>}
        </div>
      )}
    </Card>
  );
}

function ListaDocumentos({ titulo, documentos, vacio }: { titulo: string; documentos: DocumentoRef[]; vacio: string }) {
  return (
    <div>
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">{titulo}</p>
      {documentos.length === 0 ? (
        <p className="text-xs text-muted-foreground">{vacio}</p>
      ) : (
        <ul className="space-y-1">
          {documentos.map((doc) => (
            <li key={doc.id}>
              <button
                type="button"
                onClick={() => void abrirArchivoEnPestana(doc.url, doc.nombre)}
                className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs hover:bg-muted"
              >
                <FileText className="h-3.5 w-3.5 flex-shrink-0 text-primary dark:text-accent" />
                <span className="truncate">{doc.nombre || "Documento"}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const CHIP_COMPROBANTE: Record<NonNullable<ComprobantePago["estado"]>, { texto: string; clase: string }> = {
  enviado: { texto: "Por confirmar", clase: "bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300" },
  confirmado: { texto: "Confirmado", clase: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300" },
  rechazado: { texto: "Rechazado", clase: "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300" },
};

/** Comprobantes del comprador; con los pagos encendidos, el vendedor confirma o rechaza cada uno. */
function ListaComprobantes({ comprobantes, puedeRevisar, mostrarEstado, onRevisar }: {
  comprobantes: ComprobantePago[];
  puedeRevisar: boolean;
  mostrarEstado: boolean;
  onRevisar: (archivoId: string, confirmado: boolean, motivo?: string) => Promise<void>;
}) {
  const [rechazando, setRechazando] = useState<string | null>(null);
  const [motivo, setMotivo] = useState("");
  return (
    <div>
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">Comprobantes de pago</p>
      {comprobantes.length === 0 ? (
        <p className="text-xs text-muted-foreground">El comprador aún no sube el comprobante.</p>
      ) : (
        <ul className="space-y-1">
          {comprobantes.map((doc) => {
            const estado = doc.estado ?? "enviado";
            const chip = CHIP_COMPROBANTE[estado];
            return (
              <li key={doc.id} className="rounded-md px-2 py-1.5 hover:bg-muted/60">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void abrirArchivoEnPestana(doc.url, doc.nombre)}
                    className="flex min-w-0 flex-1 items-center gap-2 text-left text-xs"
                  >
                    <FileText className="h-3.5 w-3.5 flex-shrink-0 text-primary dark:text-accent" />
                    <span className="truncate">{doc.nombre || "Documento"}</span>
                  </button>
                  {mostrarEstado && <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${chip.clase}`}>{chip.texto}</span>}
                </div>
                {estado === "rechazado" && doc.motivo_rechazo && (
                  <p className="mt-1 text-[11px] text-muted-foreground">Motivo: {doc.motivo_rechazo}</p>
                )}
                {puedeRevisar && estado === "enviado" && (
                  rechazando === doc.id ? (
                    <div className="mt-1.5 space-y-1.5">
                      <Textarea rows={2} value={motivo} onChange={(e) => setMotivo(e.target.value)}
                        placeholder="Por qué no puedes confirmar el pago" maxLength={300} />
                      <div className="flex gap-2">
                        <Button size="sm" variant="secondary" onClick={() => { setRechazando(null); setMotivo(""); }}>Volver</Button>
                        <Button size="sm" variant="primary" disabled={motivo.trim().length < 3}
                          onClick={() => void onRevisar(doc.id, false, motivo.trim()).then(() => { setRechazando(null); setMotivo(""); })}>
                          Rechazar comprobante
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-1.5 flex gap-2">
                      <Button size="sm" variant="acento" onClick={() => void onRevisar(doc.id, true)}>Confirmar pago</Button>
                      <Button size="sm" variant="secondary" onClick={() => setRechazando(doc.id)}>Rechazar</Button>
                    </div>
                  )
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Burbuja({ mensaje }: { mensaje: MensajeOperacion }) {
  if (mensaje.tipo === "sistema") {
    const equipo = mensaje.autor === "equipo";
    return (
      <div className="flex justify-center">
        <p className={clsx(
          "max-w-[90%] rounded-full px-3 py-1 text-center text-[11px]",
          equipo ? "bg-primary/10 text-primary dark:bg-accent/15 dark:text-accent" : "bg-muted text-muted-foreground",
        )}>
          {mensaje.contenido} · {fechaHora(mensaje.fecha)}
        </p>
      </div>
    );
  }
  const mio = mensaje.autor === "yo";
  return (
    <div className={clsx("flex flex-col", mio ? "items-end" : "items-start")}>
      {!mio && mensaje.remitente_nombre && <p className="mb-0.5 text-[11px] text-muted-foreground">{mensaje.remitente_nombre}</p>}
      <div className={clsx(
        "max-w-[80%] rounded-2xl px-3 py-2 text-sm",
        mio ? "rounded-br-sm bg-accent text-black" : "rounded-bl-sm bg-muted text-foreground",
      )}>
        {mensaje.contenido}
        {mensaje.archivo && (
          <button
            type="button"
            onClick={() => void abrirArchivoEnPestana(mensaje.archivo!.url, mensaje.archivo!.nombre)}
            className="mt-1 flex items-center gap-1.5 text-xs underline underline-offset-2"
          >
            <FileText className="h-3 w-3" />{mensaje.archivo.nombre || "Ver documento"}
          </button>
        )}
        {mensaje.adjuntos?.map((adjunto) => (
          <button key={adjunto.id} type="button"
            onClick={() => void abrirArchivoEnPestana(adjunto.url, adjunto.nombre)}
            className="mt-1 flex items-center gap-1.5 text-xs underline underline-offset-2">
            <FileText className="h-3 w-3" />{adjunto.nombre}
          </button>
        ))}
      </div>
      <p className="mt-0.5 text-[10px] text-muted-foreground">{fechaHora(mensaje.fecha)}</p>
    </div>
  );
}

/**
 * Detalle de una operación (reserva): contactos de las dos partes, documentos,
 * chat registrado y acciones. Lo usan el comprador (Mis reservas), el vendedor
 * (Operaciones) y el equipo de Zarpi desde el panel admin, donde puede
 * intervenir con mensajes «[Soporte Zarpi]».
 */
export function PanelOperacion({
  operacionId,
  modo,
  onReportar,
}: {
  operacionId: string;
  modo: LadoOperacion;
  onReportar?: (referencia: string) => void;
}) {
  const { data: op, isLoading, error } = useOperacion(operacionId);
  const invalidar = useInvalidarLiquidaciones();
  const ahora = useAhora();
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [confirmar, setConfirmar] = useState<"vendido" | "cancelar" | null>(null);
  const [motivo, setMotivo] = useState("");
  const [accionando, setAccionando] = useState(false);
  const [novedadAbierta, setNovedadAbierta] = useState(false);
  const [textoNovedad, setTextoNovedad] = useState("");
  const [enviandoNovedad, setEnviandoNovedad] = useState(false);
  const finChat = useRef<HTMLDivElement>(null);
  const totalMensajes = op?.mensajes.length ?? 0;

  useEffect(() => {
    finChat.current?.scrollIntoView({ block: "nearest" });
  }, [totalMensajes]);

  useEffect(() => {
    if (!op || modo === "equipo") return;
    liquidacionesService.marcarLeida(operacionId).catch((e: unknown) => {
      toast.error(e instanceof Error ? e.message : "No se pudo marcar la operación como leída");
    });
  }, [operacionId, modo, op?.estado]);

  if (isLoading) {
    return <div className="flex items-center justify-center py-16 text-sm text-muted-foreground"><Loader2 className="mr-2 h-4 w-4 animate-spin" />Cargando operación…</div>;
  }
  if (error || !op) {
    return <Card><p className="text-sm text-muted-foreground">{error instanceof Error ? error.message : "No se encontró la operación."}</p></Card>;
  }

  const activa = op.estado === "activa";
  const abierta = op.estado === "activa" || op.estado === "vendida";
  const esEquipo = modo === "equipo";

  async function enviar() {
    const contenido = texto.trim();
    if (!contenido) return;
    setEnviando(true);
    try {
      if (esEquipo) await liquidacionesService.intervenir(operacionId, contenido);
      else await liquidacionesService.enviarMensaje(operacionId, contenido);
      setTexto("");
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo enviar el mensaje");
    } finally {
      setEnviando(false);
    }
  }

  async function ejecutar() {
    if (!confirmar) return;
    setAccionando(true);
    try {
      if (confirmar === "vendido") {
        await liquidacionesService.marcarVendido(operacionId);
        toast.success("Operación cerrada como vendida");
      } else {
        await liquidacionesService.cancelar(operacionId, motivo);
        toast.success("Reserva cancelada. El lote volvió a estar disponible.");
      }
      setConfirmar(null);
      setMotivo("");
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo completar la acción");
    } finally {
      setAccionando(false);
    }
  }

  async function adjuntar(tipo: "comprobante" | "factura", archivoId: string) {
    try {
      await liquidacionesService.adjuntar(operacionId, tipo, archivoId);
      toast.success(tipo === "comprobante" ? "Comprobante adjunto" : "Factura adjunta");
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo adjuntar el documento");
    }
  }

  async function revisarComprobante(archivoId: string, confirmado: boolean, motivoRechazo?: string) {
    try {
      await liquidacionesService.revisarComprobante(operacionId, archivoId, confirmado, motivoRechazo);
      toast.success(confirmado ? "Pago confirmado" : "Comprobante rechazado: el comprador recibió el motivo");
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo revisar el comprobante");
    }
  }

  async function adjuntarSoporte(archivoId: string) {
    try {
      await liquidacionesService.adjuntarSoporteEntrega(operacionId, archivoId);
      toast.success("Soporte adjunto a la operación");
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo adjuntar el soporte");
    }
  }

  async function actualizarEntrega(estado: EstadoEntrega) {
    try {
      await liquidacionesService.actualizarEstadoEntrega(operacionId, estado);
      toast.success(`Estado actualizado: ${ETIQUETAS_ENTREGA[estado]}`);
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo actualizar la entrega");
    }
  }

  async function enviarNovedad() {
    if (!textoNovedad.trim()) return;
    setEnviandoNovedad(true);
    try {
      await liquidacionesService.reportarNovedad(operacionId, textoNovedad.trim());
      toast.success("Novedad registrada en el historial de la operación");
      setTextoNovedad("");
      setNovedadAbierta(false);
      await invalidar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo registrar la novedad");
    } finally {
      setEnviandoNovedad(false);
    }
  }

  const plazo = tiempoRestante(op.vence_en, ahora);
  const estadoEntrega = op.estado_entrega || "pendiente";
  const accionEntrega: { estado: EstadoEntrega; etiqueta: string } | null = op.estado === "vendida"
    ? op.lote.entrega === "comprador_recoge" && modo === "vendedor" && estadoEntrega === "pendiente"
      ? { estado: "listo_para_recoger", etiqueta: "Marcar listo para recoger" }
      : op.lote.entrega === "comprador_recoge" && modo === "comprador" && estadoEntrega === "listo_para_recoger"
        ? { estado: "recogido", etiqueta: "Confirmar recogida" }
        : op.lote.entrega === "vendedor_despacha" && modo === "vendedor" && estadoEntrega === "pendiente"
          ? { estado: "despachado", etiqueta: "Marcar como despachado" }
          : op.lote.entrega === "vendedor_despacha" && modo === "comprador" && estadoEntrega === "despachado"
            ? { estado: "recibido", etiqueta: "Confirmar recepción" }
            : null
    : null;
  // Con los pagos encendidos, el vendedor no entrega sin un comprobante confirmado.
  const pagosObligatorios = op.pagos_obligatorios !== false;
  const entregaEsperaPago = !!accionEntrega && pagosObligatorios && !op.pago_confirmado
    && (accionEntrega.estado === "listo_para_recoger" || accionEntrega.estado === "despachado");

  return (
    <div className="space-y-3">
      <Card padding="sm" className="flex flex-wrap items-center gap-3">
        <div className="h-12 w-12 flex-shrink-0 overflow-hidden rounded-lg border border-border">
          <FotoLote foto={op.lote.foto} alt={op.lote.nombre} className="h-full" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold">{op.lote.nombre}</p>
          <p className="text-xs text-muted-foreground">{cantidad(op.lote)} · {cop(op.lote.precio_cop)} · {ENTREGAS[op.lote.entrega]}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <InsigniaEstadoOperacion estado={op.estado} />
          {activa && (
            <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
              <Hourglass className="h-3 w-3" />
              {modo === "vendedor" ? `Tienes ${plazo} para marcarlo vendido` : `El vendedor tiene ${plazo} para confirmar`}
            </span>
          )}
        </div>
      </Card>

      <div className="grid gap-3 md:grid-cols-2">
        <TarjetaContacto titulo="Vendedor" contacto={op.contactos.vendedor} esYo={modo === "vendedor"} />
        <TarjetaContacto titulo="Comprador" contacto={op.contactos.comprador} esYo={modo === "comprador"} />
      </div>

      <Card padding="sm">
        <p className="mb-2 text-sm font-semibold">Documentos de la operación</p>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-2">
            <ListaComprobantes comprobantes={op.comprobantes_pago} mostrarEstado={pagosObligatorios}
              puedeRevisar={pagosObligatorios && modo === "vendedor" && abierta}
              onRevisar={revisarComprobante} />
            {!pagosObligatorios && <p className="text-[11px] text-muted-foreground">Pago opcional: el comprobante queda como registro y no frena la entrega.</p>}
            {modo === "comprador" && abierta && (
              <SubirArchivo tipo="comprobante_pago" etiqueta="Subir comprobante de pago" ayuda="PDF o imagen" maxMb={15}
                onSubido={(a) => void adjuntar("comprobante", a.id)} />
            )}
          </div>
          <div className="space-y-2">
            <ListaDocumentos titulo="Facturas" documentos={op.facturas} vacio="El vendedor aún no adjunta la factura." />
            {op.por_facturar && (
              <p className="text-[11px] text-amber-700 dark:text-amber-300">
                {modo === "vendedor"
                  ? "Entrega confirmada: adjunta la factura para cerrar la operación."
                  : "Entrega confirmada: la operación se cierra cuando el vendedor adjunte la factura."}
              </p>
            )}
            {op.estado === "cerrada" && <p className="text-[11px] text-muted-foreground">Operación cerrada: entrega confirmada y factura adjunta.</p>}
            {modo === "vendedor" && abierta && (
              <SubirArchivo tipo="factura" etiqueta="Adjuntar factura" ayuda="PDF o imagen" maxMb={15}
                onSubido={(a) => void adjuntar("factura", a.id)} />
            )}
          </div>
        </div>
      </Card>

      <Card padding="sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-sm font-semibold">Entrega y novedades</p>
            <p className="text-xs text-muted-foreground">{ENTREGAS[op.lote.entrega]} · Estado: {ETIQUETAS_ENTREGA[estadoEntrega]}</p>
          </div>
          {accionEntrega && (
            <Button size="sm" variant="acento" icon={<PackageCheck className="h-3.5 w-3.5" />} disabled={entregaEsperaPago}
              onClick={() => void actualizarEntrega(accionEntrega.estado)}>
              {accionEntrega.etiqueta}
            </Button>
          )}
        </div>
        {entregaEsperaPago && (
          <p className="mt-2 text-xs text-muted-foreground">Antes de entregar, confirma el comprobante de pago del comprador.</p>
        )}
        {op.estado === "activa" && (
          <p className="mt-2 text-xs text-muted-foreground">El seguimiento de entrega comienza cuando el vendedor confirma la venta.</p>
        )}
        {op.historial_entrega.length > 0 && (
          <ol className="mt-3 space-y-2 border-l border-border pl-3">
            {op.historial_entrega.map((evento, indice) => (
              <li key={`${evento.estado}-${evento.fecha}-${indice}`} className="text-xs">
                <span className="font-medium">{ETIQUETAS_ENTREGA[evento.estado]}</span>
                <span className="text-muted-foreground"> · {evento.lado === "comprador" ? "Comprador" : "Vendedor"} · {fechaHora(evento.fecha)}</span>
              </li>
            ))}
          </ol>
        )}
        {op.novedades.length > 0 && (
          <div className="mt-4 border-t border-border pt-3">
            <p className="mb-2 text-xs font-medium text-muted-foreground">Novedades reportadas</p>
            <ul className="space-y-2">
              {op.novedades.map((novedad) => (
                <li key={novedad.id} className="rounded-md bg-muted/60 p-2 text-xs">
                  <p className="whitespace-pre-wrap break-words">{novedad.contenido}</p>
                  <p className="mt-1 text-[10px] text-muted-foreground">{novedad.lado === "comprador" ? "Comprador" : "Vendedor"} · {fechaHora(novedad.fecha)}</p>
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className="mt-3 border-t border-border pt-3">
          <ListaDocumentos titulo="Documentos y soportes de entrega" documentos={op.soportes_entrega} vacio="Aún no hay soportes adjuntos." />
          {!esEquipo && abierta && (
            <div className="mt-2">
              <SubirArchivo tipo="soporte_entrega" etiqueta="Adjuntar soporte" ayuda="PDF o imagen" maxMb={15}
                onSubido={(a) => void adjuntarSoporte(a.id)} />
            </div>
          )}
        </div>
      </Card>

      <Card padding="none" className="flex flex-col">
        <div className="border-b border-border px-4 py-3">
          <p className="text-sm font-semibold">{esEquipo ? "Chat de la operación · monitoreo" : "Chat de la operación"}</p>
          <p className="text-xs text-muted-foreground">Queda registrado en Zarpi para las dos partes.</p>
        </div>
        <div className="max-h-[420px] min-h-[160px] space-y-3 overflow-y-auto px-4 py-3">
          {op.mensajes.map((m) => <Burbuja key={m.id} mensaje={m} />)}
          <div ref={finChat} />
        </div>
        {(esEquipo || (op.estado !== "cancelada" && op.estado !== "vencida")) && (
          <form
            className="flex items-center gap-2 border-t border-border p-3"
            onSubmit={(e) => { e.preventDefault(); void enviar(); }}
          >
            <input
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
              maxLength={2000}
              placeholder={esEquipo ? "Escribe como Soporte Zarpi (lo verán las dos partes)…" : "Escribe un mensaje…"}
              className="h-10 flex-1 rounded-lg border border-border bg-white px-3 text-sm focus:border-primary dark:focus:border-accent focus:outline-none focus:ring-2 focus:ring-primary/20 dark:focus:ring-accent/20"
            />
            <button
              type="submit"
              disabled={enviando || !texto.trim()}
              className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary dark:bg-accent text-white dark:text-black transition disabled:opacity-50"
              aria-label="Enviar"
            >
              {enviando ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </button>
          </form>
        )}
      </Card>

      <div className="flex flex-wrap items-center gap-2">
        <p className="mr-auto flex max-w-xl items-start gap-1.5 text-xs text-muted-foreground">
          <ShieldCheck className="mt-px h-3.5 w-3.5 flex-shrink-0" />{AVISO_PAGO_DIRECTO}
        </p>
        {!esEquipo && onReportar && (
          <Button variant="ghost" size="sm" icon={<LifeBuoy className="h-3.5 w-3.5" />} onClick={() => onReportar(`operacion:${op.id}`)}>
            Reportar un problema
          </Button>
        )}
        {!esEquipo && abierta && (
          <Button variant="secondary" size="sm" onClick={() => setNovedadAbierta(true)}>Reportar novedad</Button>
        )}
        {activa && (
          <Button variant="secondary" size="sm" onClick={() => setConfirmar("cancelar")}>Cancelar reserva</Button>
        )}
        {activa && modo === "vendedor" && (
          <Button size="sm" icon={<CircleCheck className="h-3.5 w-3.5" />} variant="acento" onClick={() => setConfirmar("vendido")}>
            Marcar como vendido
          </Button>
        )}
      </div>

      <Modal open={novedadAbierta} onClose={() => !enviandoNovedad && setNovedadAbierta(false)} title="Reportar novedad">
        <p className="mb-3 text-sm text-muted-foreground">Describe lo ocurrido; el reporte quedará en el historial y será visible para la otra parte.</p>
        <Textarea label="Descripción" rows={4} maxLength={2000} value={textoNovedad}
          onChange={(e) => setTextoNovedad(e.target.value)} />
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setNovedadAbierta(false)} disabled={enviandoNovedad}>Cancelar</Button>
          <Button variant="primary" loading={enviandoNovedad} disabled={!textoNovedad.trim()} onClick={() => void enviarNovedad()}>
            Guardar novedad
          </Button>
        </div>
      </Modal>

      <Modal
        open={confirmar !== null}
        onClose={() => !accionando && setConfirmar(null)}
        title={confirmar === "vendido" ? "Marcar como vendido" : "Cancelar reserva"}
      >
        {confirmar === "vendido" ? (
          <p className="text-sm text-muted-foreground">
            Confirma que acordaron el pago y la entrega de «{op.lote.nombre}». La operación se cierra y el lote sale del catálogo.
          </p>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              {esEquipo ? "Se cancelará la reserva por intervención del equipo de Zarpi." : "Se libera la reserva y"} el lote vuelve a estar disponible para otros compradores.
            </p>
            <Textarea label="Motivo (opcional)" rows={3} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          </div>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirmar(null)} disabled={accionando}>Volver</Button>
          <Button variant={confirmar === "cancelar" ? "danger" : "primary"} loading={accionando} onClick={() => void ejecutar()}>
            {confirmar === "vendido" ? "Sí, marcar vendido" : "Sí, cancelar"}
          </Button>
        </div>
      </Modal>
    </div>
  );
}
