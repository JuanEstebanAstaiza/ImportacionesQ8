import { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Tag, Receipt, Paperclip, UserRound } from "lucide-react";

import { Quote } from "@/types/quote";


import { Button, Card } from "@shared/ui/design-system";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { businessService, type BackendPropuesta } from "@/services/business.service";

import { safeHttpUrl } from "@/utils/safe-url";
import { textoCantidadPedida } from "@/utils/formatos";
import { formatFechaColombia } from "@/utils/format";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";

import { PerfilPublicoCotizanteCard } from "@apps/importaciones/features/cotizante/PerfilPublicoCotizanteCard";
import { TierBadge } from "@apps/importaciones/features/cotizante/TierBadge";

import { RUTA_RESTABLECER } from "@/app/rutas";

const RESET_PASSWORD_PATH = RUTA_RESTABLECER;
/** Producto de Tendencias que un visitante quiso cotizar antes de registrarse. */
const CLAVE_PREFILL_PENDIENTE = "zarpi:prefill-pendiente";
import { Modal } from "@shared/ui/kit/Modal";
import { GaleriaFotosProducto } from "@apps/importaciones/features/quotes/components/GaleriaFotosProducto";
import { findCustomFieldValue } from "@/utils/profile";
import { getQuoteAttachmentLinks } from "@/utils/quote-attachments";
import { PreguntasPropuesta } from "@apps/importaciones/features/propuestas/PreguntasPropuesta";
import { cupoDe } from "@apps/importaciones/features/propuestas/cupo";
import { textoResumenComprador } from "@apps/importaciones/features/importador/resumenComprador";
import { AclaracionesSolicitud } from "@apps/importaciones/features/propuestas/AclaracionesSolicitud";
import { usePuede } from "@shared/permisos/permisos";
import { useConfirmarPropuesta } from "@apps/importaciones/features/propuestas/useConfirmarPropuesta";
import { ListaReferencias } from "@apps/importaciones/features/quotes/ListaReferencias";
import { escalonPara, escalonesDe, leerPropuesta, pesos, textoEmpaque } from "@apps/importaciones/features/propuestas/calculo";
import { LineasReferencias, tieneReferencias } from "@apps/importaciones/features/propuestas/LineasReferencias";

export function AdvisorQuoteDetailModal({quote,open,onClose,proposal,onConfirmProposal,onProposalDeclined,onActualizarPrecio}:{quote:Quote|null;open:boolean;onClose:()=>void;proposal?:BackendPropuesta;onConfirmProposal?:(propuestaId:string,cuentaId?:string)=>Promise<void>;onProposalDeclined?:()=>Promise<void>;
  /** Abre la propuesta para cambiar el precio (la elección se retira y el comprador vuelve a elegir). */
  onActualizarPrecio?:()=>void}) {
  const puede = usePuede();
  const { ventana: ventanaConfirmacion, confirmando, confirmar } = useConfirmarPropuesta(onConfirmProposal);
  const [confirmationError, setConfirmationError] = useState("");
  const [decliningProposal, setDecliningProposal] = useState(false);
  const [showDecline, setShowDecline] = useState<false | "propuesta" | "cantidad">(false);
  const [declineReason, setDeclineReason] = useState("");
  useEffect(() => { setShowDecline(false); setDeclineReason(""); setConfirmationError(""); }, [open, quote?.id]);
  if (!quote) {
    return null;
  }
  // El comprador eligió otra cantidad: se confirma esa, con el precio del escalón que le toca.
  const datosPropuesta = leerPropuesta(proposal?.condiciones_adicionales);
  const pedida = datosPropuesta?.cantidad_del_comprador ? (() => {
    const f = datosPropuesta.formulario;
    const escalon = escalonPara(escalonesDe(f), datosPropuesta.cantidad_del_comprador!);
    return {
      cantidad: datosPropuesta.cantidad_del_comprador!, escalon: escalon?.cantidad ?? f.cantidad,
      unitario: datosPropuesta.totales.unitario_cop, total: datosPropuesta.totales.total_cop, empaque: datosPropuesta.empaque ?? null,
    };
  })() : null;

  // Mismos campos, en el mismo orden, que el formulario que llena el
  // comprador (y que su propio detalle). Antes este modal mostraba una «ficha
  // técnica» con peso, volumen, dimensiones y destino —que el formulario no
  // pide, así que siempre decían «No especificado»— y se saltaba línea,
  // calidad, cantidad, precio objetivo y el link de referencia.
  const custom = quote.customFields;
  const peso = findCustomFieldValue(custom, ["peso", "weight"]);
  const volumen = findCustomFieldValue(custom, ["volumen", "volume", "cbm", "m3"]);
  const dimensiones = findCustomFieldValue(custom, ["dimension", "medida", "tamano", "size"]);
  const destino = findCustomFieldValue(custom, ["destino", "destination", "puerto_destino"]);
  const extras = [["Peso", peso], ["Volumen", volumen], ["Dimensiones", dimensiones], ["Destino", destino]].filter(([, v]) => v);
  const linkReferencia = safeHttpUrl(quote.referenceLink);
  const adjuntos = getQuoteAttachmentLinks(quote).filter((link) => link !== quote.referenceLink);
  const conMayuscula = (texto?: string | null) => (texto ? texto.charAt(0).toUpperCase() + texto.slice(1) : "");
  const proposito = quote.importMode === "corporativo" ? "Corporativo" : quote.importMode === "ecommerce" ? "Ecommerce" : conMayuscula(quote.importMode);
  const dato = (etiqueta: string, valor: React.ReactNode, clase = "") => (
    <div key={etiqueta} className={clase}>
      <p className="text-xs text-muted-foreground">{etiqueta}</p>
      <div className="text-sm font-medium mt-0.5 whitespace-pre-line break-words">{valor || "—"}</div>
    </div>
  );

  return (
    <Modal open={open} onClose={onClose} title={`Detalle completo · ${quote.code}`} width="max-w-3xl">
      <div className="space-y-5">
        <div className="grid sm:grid-cols-2 gap-4">
          <Card padding="sm">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs text-muted-foreground">Producto</p>
                <p className="mt-1 truncate text-sm font-semibold">{quote.product}</p>
              </div>
              <TierBadge tier={quote.solicitanteTier} />
            </div>
          </Card>
          <Card padding="sm">
            <p className="text-xs text-muted-foreground">Modalidad</p>
            <p className="text-sm font-semibold mt-1">{quote.mode}</p>
          </Card>
        </div>

        {quote.resumenComprador && proposal?.estado !== "aceptada" && (
          <Card padding="md">
            <h3 className="text-sm font-semibold mb-1 flex items-center gap-2"><UserRound className="w-4 h-4 text-primary dark:text-accent"/>Quién pide</h3>
            <p className="text-sm">{textoResumenComprador(quote)}</p>
            <p className="text-xs text-muted-foreground mt-1">Su nombre y su contacto aparecen cuando confirmas la elección y se abre la Conexión.</p>
          </Card>
        )}

        <Card padding="md">
          <h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><Tag className="w-4 h-4 text-primary dark:text-accent"/>Información del producto</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-3">
            {dato("Nombre", quote.product)}
            {dato("Línea", quote.productLine)}
            {dato("País de importación", quote.country)}
            {dato("Calidad", conMayuscula(quote.quality))}
            {dato("Personalización", quote.personalizationLevel)}
            {dato("Descripción", quote.description, "col-span-2 sm:col-span-3")}
            {quote.noPuedeCambiar && dato("Lo que no puede cambiar", quote.noPuedeCambiar, "col-span-2 sm:col-span-3")}
            {linkReferencia && dato(
              "Enlace de referencia",
              <a href={linkReferencia} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-primary dark:text-accent hover:underline break-all">
                <ExternalLink className="w-3.5 h-3.5 flex-shrink-0"/>{quote.referenceLink}
              </a>,
              "col-span-2 sm:col-span-3",
            )}
          </div>
          {(quote.productPhotoUrls??[]).length>0&&(
            <div className="mt-4 pt-4 border-t border-border"><GaleriaFotosProducto fotos={quote.productPhotoUrls??[]}/></div>
          )}
        </Card>

        <Card padding="md">
          <h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><Receipt className="w-4 h-4 text-primary dark:text-accent"/>Información comercial</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-3">
            {dato("Propósito", proposito)}
            {dato("Cantidad", textoCantidadPedida(quote))}
            {dato("Ciudad de recepción", quote.deliveryCity)}
            {dato("Dónde lo recibe", quote.receivePlace)}
            {quote.neededBy && dato("Lo necesita para", quote.neededBy)}
            {quote.dimensions && dato("Medidas", quote.dimensions)}
            {quote.color && dato("Color", quote.color)}
            {dato("Proveedor", quote.tieneProveedor == null ? "Sin indicar" : quote.tieneProveedor ? "Ya tiene proveedor" : "Necesita proveedor")}
            {dato("Precio objetivo", quote.targetPrice && quote.targetPrice !== "N/A" ? quote.targetPrice : "Sin precio objetivo")}
            {dato("Shipping mark", <span className="font-mono">{quote.shippingMark || quote.shippingMarkSufijo || "Sin marca"}</span>)}
            {extras.map(([k, v]) => dato(k, v))}
            {dato("Notas", quote.notes, "col-span-2 sm:col-span-3")}
          </div>
          <ListaReferencias referencias={quote.referenciasExtra} primera={`${quote.product} · ${textoCantidadPedida(quote)}`} className="mt-4" />
          {quote.cotizacionProveedorArchivoId && <Button variant="secondary" size="sm" className="mt-4" onClick={() => { void abrirArchivoEnPestana(`/documentos/archivos/${quote.cotizacionProveedorArchivoId}/descargar`).then((r) => { if (!r.ok) setConfirmationError(r.motivo || "No se pudo abrir el archivo."); }).catch((e) => setConfirmationError(e instanceof Error ? e.message : "No se pudo abrir el archivo.")); }}>Ver cotización del proveedor</Button>}
          {confirmationError && <p role="alert" className="text-sm text-destructive">{confirmationError}</p>}
        </Card>

        {proposal?.estado === "aceptada" && <PerfilPublicoCotizanteCard solicitanteId={quote.requesterId} />}
        {quote.plazoSuspendidoEn
          ? <p className="text-sm text-muted-foreground">El plazo para recibir propuestas está suspendido mientras el comprador responde una aclaración.</p>
          : quote.fechaLimitePropuestas && <p className="text-sm text-muted-foreground">Propuestas hasta el {formatFechaColombia(quote.fechaLimitePropuestas)}, al final del día en Colombia.</p>}
        {/* Selladas: se ve cuántos cupos quedan, nunca de quién son ni a qué precio. */}
        {cupoDe(quote) && !(proposal && proposal.estado !== "borrador") && (
          cupoDe(quote)!.lleno
            ? <p className="text-sm font-medium text-destructive">Cupo lleno: ya llegaron las {cupoDe(quote)!.tope} propuestas que pidió el comprador. Ya no se puede enviar.</p>
            : <p className="text-sm text-muted-foreground">Queda{cupoDe(quote)!.quedan === 1 ? "" : "n"} {cupoDe(quote)!.quedan} de {cupoDe(quote)!.tope} cupos de propuesta. Ocupa cupo la que se envía primero.</p>
        )}
        {quote.aclaracionesPreviasHabilitadas && (
          <AclaracionesSolicitud
            cotizacionId={quote.id}
            lado="empresa"
            puedePreguntar={puede("propuestas") && ["directed", "open", "responses"].includes(quote.status) && (!proposal || proposal.estado === "borrador")}
          />
        )}
        {proposal && proposal.estado !== "borrador" && (
          <Card padding="md">
            {proposal.enviada_por && <p className="text-xs text-muted-foreground">Enviada por {proposal.enviada_por}</p>}
            <PreguntasPropuesta propuestaId={proposal.id} lado="empresa" editable={puede("propuestas") && proposal.estado==="pendiente"}/></Card>
        )}

        {proposal?.estado==="pendiente" && proposal.preaceptada_por_solicitante && !proposal.preaceptada_por_empresa && onConfirmProposal && (
          <Card padding="md" className="border-amber-300 bg-amber-50 dark:border-accent/40 dark:!bg-accent/10">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-amber-700 dark:text-accent flex-shrink-0 mt-0.5" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-amber-900 dark:!text-accent">
                  {pedida ? (tieneReferencias(datosPropuesta) ? "El comprador ajustó las cantidades" : `El comprador pidió ${pedida.cantidad.toLocaleString("es-CO")} unidades`) : "El comprador eligió tu propuesta"}
                </p>
                {pedida && datosPropuesta && tieneReferencias(datosPropuesta) && (
                  <div className="mt-2 rounded-lg border border-amber-200 bg-white/70 p-2.5 text-foreground dark:border-accent/30 dark:bg-transparent">
                    <LineasReferencias datos={datosPropuesta} conMotivo={false} />
                    <p className="mt-2 flex justify-between border-t border-border pt-2 text-sm font-semibold"><span>Total</span><span>{pesos(pedida.total)}</span></p>
                  </div>
                )}
                {pedida && !tieneReferencias(datosPropuesta) && (
                  <div className="mt-2 rounded-lg border border-amber-200 bg-white/70 p-2.5 text-sm text-foreground dark:border-accent/30 dark:bg-transparent">
                    <p className="text-xs text-muted-foreground">Precio del escalón de {pedida.escalon.toLocaleString("es-CO")} u</p>
                    <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
                      <span>{pesos(pedida.unitario)} c/u</span>
                      {pedida.empaque && <span>{textoEmpaque(pedida.empaque)}</span>}
                      <span className="font-semibold">Total {pesos(pedida.total)}</span>
                    </p>
                  </div>
                )}
                <p className="text-xs text-amber-800 dark:!text-accent mt-0.5">Al confirmar se crea la operación y se abre la Conexión con el comprador.</p>
                {proposal.confirmar_hasta && <p className="text-xs text-amber-800 dark:!text-accent mt-0.5">Confirma hasta el {formatFechaColombia(proposal.confirmar_hasta)} (hora de Colombia).</p>}
                <p className="text-xs text-amber-800 dark:!text-accent mt-0.5">Tres elecciones sin confirmar en 12 meses suspenden tu participación en la rotación por 30 días.</p>
                {!puede("confirmar_eleccion") && <p className="text-xs text-amber-800 dark:!text-accent mt-2 font-medium">La confirma un administrador de tu empresa.</p>}
                {puede("confirmar_eleccion") && <div className="flex flex-wrap gap-2 mt-3">
                  <Button
                    variant="primary"
                    size="sm"
                    icon={<CheckCircle2 className="w-3.5 h-3.5" />}
                    loading={confirmando !== ""}
                    onClick={() => { setConfirmationError(""); void confirmar(proposal.id); }}
                    className="dark:bg-accent dark:text-accent-foreground dark:hover:bg-accent/90"
                  >
                    {pedida && !tieneReferencias(datosPropuesta) ? `Confirmar ${pedida.cantidad.toLocaleString("es-CO")} u` : pedida ? "Confirmar cantidades" : "Confirmar y crear operación"}
                  </Button>
                  {pedida && onActualizarPrecio && puede("propuestas") && <Button variant="secondary" size="sm" onClick={onActualizarPrecio}>Actualizar precio</Button>}
                  {pedida && onProposalDeclined && <Button variant="secondary" size="sm" onClick={()=>setShowDecline("cantidad")}>No puedo con esa cantidad</Button>}
                  {onProposalDeclined && <Button variant="secondary" size="sm" onClick={()=>setShowDecline("propuesta")}>No puedo cumplirla</Button>}
                </div>}
                {pedida && <p className="text-xs text-amber-800 dark:!text-accent mt-2">Si cambias el precio, el comprador lo ve marcado y vuelve a aceptar. «No puedo con esa cantidad» le deja elegir otra.</p>}
                {showDecline && onProposalDeclined && (
                  <div className="mt-3 space-y-2">
                    <label className="block text-xs font-medium" htmlFor="motivo-no-confirmar">{showDecline === "cantidad" ? "¿Por qué no puedes con esa cantidad?" : "¿Por qué no puedes cumplirla?"}</label>
                    <textarea id="motivo-no-confirmar" value={declineReason} onChange={e=>setDeclineReason(e.target.value)} maxLength={1000} className="w-full rounded border border-border bg-background p-2 text-sm" />
                    <p className="text-xs text-muted-foreground">No incluyas teléfonos, correos, enlaces ni redes sociales.</p>
                    <Button variant="secondary" size="sm" loading={decliningProposal} disabled={!declineReason.trim()} onClick={()=>{
                      setConfirmationError("");
                      setDecliningProposal(true);
                      void businessService.declineSelectedProposal(proposal.id, declineReason.trim(), showDecline === "cantidad")
                        .then(onProposalDeclined)
                        .then(onClose)
                        .catch(error=>setConfirmationError(error instanceof Error ? error.message : "No se pudo registrar el motivo."))
                        .finally(()=>setDecliningProposal(false));
                    }}>Confirmar que no puedo</Button>
                  </div>
                )}
                {confirmationError && <p role="alert" className="text-xs text-destructive mt-2">{confirmationError}</p>}
              </div>
            </div>
          </Card>
        )}

        {adjuntos.length>0&&(
          <Card padding="md">
            <h3 className="text-sm font-semibold mb-3">Archivos adjuntos</h3>
            <div className="space-y-2">
              {adjuntos.map((link)=> (
                <a key={link} href={link} target="_blank" rel="noreferrer" className="text-sm text-primary hover:underline break-all inline-flex items-center gap-1.5">
                  <Paperclip className="w-3.5 h-3.5"/>{link}
                </a>
              ))}
            </div>
          </Card>
        )}
      </div>
      {ventanaConfirmacion}
    </Modal>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// ADVISOR PORTAL — DASHBOARD
// ─────────────────────────────────────────────────────────────────────────────