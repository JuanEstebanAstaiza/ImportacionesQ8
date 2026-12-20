import { useRef, useState } from "react";
import { BadgeCheck, GitCompare, MessageSquare, ShoppingCart } from "lucide-react";

import type { Quote, ResponseFrom } from "@/types/quote";
import type { Importer } from "@/types/importer";
import type { SidebarCtrl } from "@/types/portal";
import type { Order } from "@/types/order";
import type { ChatConv } from "@/types/chat";
import type { QuoteResponse } from "@/types/response";
import { Breadcrumb } from "@/components/navigation/Breadcrumb";
import { resolveApiUrl } from "@/services/api-client";
import { cantidadConUnidad } from "@/utils/formatos";
import { formatFechaColombia } from "@/utils/format";
import { Avatar, Button, Card } from "@shared/ui/design-system";
import { Modal } from "@shared/ui/kit/Modal";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER } from "@shared/layout/AppHeader";
import { ComparadorPropuestas } from "@apps/importaciones/features/propuestas/ComparadorPropuestas";
import { DetallePropuesta, TotalesPropuesta } from "@apps/importaciones/features/propuestas/DetallePropuesta";
import { PreguntasPropuesta } from "@apps/importaciones/features/propuestas/PreguntasPropuesta";
import { BotonEleccion } from "@apps/importaciones/features/propuestas/BotonEleccion";
import { ElegirCantidad, referenciasFueraDeRango } from "@apps/importaciones/features/propuestas/ElegirCantidad";
import { conCantidad, leerPropuesta, rangoDeCantidad } from "@apps/importaciones/features/propuestas/calculo";
import { referenciaDe } from "@apps/importaciones/features/quotes/referencia";
import { VersionesPropuesta } from "@apps/importaciones/features/propuestas/VersionesPropuesta";
import { useEleccionPropuesta } from "@apps/importaciones/features/propuestas/useEleccionPropuesta";

/**
 * El detalle de una propuesta para el comprador: quién la hace y cuánto cuesta,
 * el resumen, la entrega, los pagos, el empaque y qué incluye, con «Comparar» y
 * «Elegir esta propuesta» siempre a la mano (abajo en celular, a la derecha en
 * computador).
 */
export function ResponseDetailScreen({ responseId, from, fromQuoteId, onBack, onBackToQuote, onOpenChat, sb, responses, quotes, chats, importers, orders, onRefreshData }: {
  responseId: string; from: ResponseFrom; fromQuoteId?: string;
  onBack: () => void; onBackToQuote: (id: string) => void; onOpenChat: (id: string) => void; sb: SidebarCtrl;
  responses: QuoteResponse[]; quotes: Quote[]; chats: ChatConv[]; importers: Importer[]; orders: Order[]; onRefreshData?: () => Promise<void>;
}) {
  const [comparando, setComparando] = useState(false);
  // La cantidad que el comprador está mirando; null = la de la propuesta.
  const [cantidadElegida, setCantidadElegida] = useState<number | null>(null);
  // Con varias referencias: lo que cambió de cada referencia extra.
  const [cantidadesElegidas, setCantidadesElegidas] = useState<Record<string, number>>({});
  const preguntasRef = useRef<HTMLDivElement | null>(null);
  const eleccion = useEleccionPropuesta(async () => { await onRefreshData?.(); });

  const resp = responses.find((r) => r.id === responseId);
  const quote = resp ? quotes.find((q) => q.id === resp.quoteId) : undefined;
  const menu = from === "quote-detail" ? "quotes" : "responses";

  if (!resp || !quote) {
    return (
      <div className="flex h-screen overflow-hidden bg-background">
        <Sidebar {...sb} active="responses" />
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <AppHeader user={USER} sb={sb} />
          <main className="flex-1 overflow-y-auto px-6 py-6">
            <Card padding="lg" className="border-dashed"><p className="text-center text-sm text-muted-foreground">Propuesta no disponible.</p></Card>
          </main>
        </div>
      </div>
    );
  }

  const enviada = resp.propuesta;
  const datos = leerPropuesta(enviada.condiciones_adicionales);
  const cantidadActual = enviada.cantidad ?? datos?.formulario.cantidad ?? 0;
  const puedeCambiarCantidad = Boolean(datos?.formulario.lineas) && enviada.estado === "pendiente"
    && !enviada.preaceptada_por_solicitante && !resp.vencida;
  const cantidad = puedeCambiarCantidad ? cantidadElegida ?? cantidadActual : cantidadActual;
  const rango = datos ? rangoDeCantidad(datos.formulario) : null;
  const cantidades = puedeCambiarCantidad ? cantidadesElegidas : {};
  const refsFuera = datos ? referenciasFueraDeRango(datos, cantidades) : [];
  const cambiaron = Object.keys(cantidades).length > 0;
  // Lo que se ve (precio, total, anticipo, empaque) va con la cantidad elegida.
  const p = datos && rango && (cantidad !== cantidadActual || cambiaron) && !refsFuera.length
    && cantidad >= rango.desde && cantidad <= rango.hasta
    ? { ...enviada, cantidad, condiciones_adicionales: JSON.stringify(conCantidad(datos, cantidad, cantidades)) }
    : enviada;
  const importadora = importers.find((i) => i.id === resp.importerId) ?? null;
  const empresa = p.empresa?.nombre_empresa || importadora?.name || "Empresa importadora";
  const verificada = p.empresa?.verificado ?? importadora?.verified ?? false;
  const logo = p.empresa?.logo_url || importadora?.logoUrl || "";
  const resenas = p.empresa?.total_resenas ?? 0;
  const entregadas = p.empresa?.pedidos_entregados ?? 0;

  const hermanas = responses.filter((r) => r.quoteId === resp.quoteId).map((r) => r.propuesta);
  const otras = hermanas.filter((x) => x.id !== p.id);
  const orden = p.estado === "aceptada" ? orders.find((o) => o.quoteCode === quote.code) ?? null : null;
  const chat = p.estado === "aceptada"
    ? chats.find((c) => (c.type === "cotizacion" || c.type === "orden") && (c.quoteId === quote.id || c.refId === quote.id))
    : undefined;

  const volverASolicitud = () => onBackToQuote(fromQuoteId || quote.id);
  const migas = from === "quote-detail"
    ? [{ label: "Solicitudes", onClick: volverASolicitud }, { label: quote.code, onClick: volverASolicitud }, { label: `Propuesta de ${empresa}` }]
    : [{ label: "Propuestas", onClick: onBack }, { label: `Propuesta de ${empresa}` }];

  const comparar = (
    <Button variant="secondary" className="flex-1 whitespace-nowrap lg:w-full lg:flex-none" icon={<GitCompare className="h-4 w-4" />}
      disabled={otras.length === 0} title={otras.length === 0 ? "Esta solicitud tiene una sola propuesta" : undefined}
      onClick={() => setComparando(true)}>
      Comparar
    </Button>
  );

  // Un solo botón principal según en qué va la propuesta.
  const principal = (() => {
    const clase = "flex-[2] whitespace-nowrap lg:w-full lg:flex-none";
    if (p.estado === "aceptada") {
      return <Button variant="primary" className={clase} icon={<ShoppingCart className="h-4 w-4" />} onClick={() => sb.onNav("orders")}>Ir a la operación</Button>;
    }
    if (refsFuera.length) return <Button variant="primary" className={clase} disabled>Revisa las cantidades</Button>;
    return <BotonEleccion propuesta={enviada} empresa={empresa} hermanas={hermanas} eleccion={eleccion} className={clase}
      cantidad={puedeCambiarCantidad ? cantidad : null} cantidades={cambiaron ? cantidades : null} />;
  })();

  const apagada = p.estado === "pendiente" && resp.vencida && !p.preaceptada_por_solicitante;
  const estado = p.estado === "aceptada"
    ? { tono: "verde", texto: orden ? `La importadora confirmó y se creó la operación ${orden.code}.` : "La importadora confirmó tu elección." }
    : p.preaceptada_por_solicitante
      ? { tono: "verde", texto: `${datos?.cantidades_del_comprador ? "Ajustaste las cantidades. Falta que la importadora las confirme" : datos?.cantidad_del_comprador ? `Pediste ${cantidadConUnidad(String(datos.cantidad_del_comprador), quote.unit, true)}. Falta que la importadora confirme la cantidad` : "Elegiste esta propuesta. Falta que la importadora la confirme"}${p.confirmar_hasta ? `, hasta el ${formatFechaColombia(p.confirmar_hasta)}` : ""}.` }
      : p.estado === "pendiente" && resp.vencida
        ? { tono: "ambar", texto: `Esta propuesta venció el ${resp.validaHasta}. El precio puede haber cambiado.${p.actualizacion_pedida_en ? " Ya pediste que la actualicen: te avisamos cuando llegue la versión nueva." : ""}` }
        : null;

  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar {...sb} active={menu} />
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <AppHeader user={USER} sb={sb} />
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto max-w-6xl">
            <Breadcrumb items={[{ label: "Inicio", onClick: onBack }, ...migas]} />
            <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
              <div className="min-w-0 space-y-4">
                <Card padding="md">
                  <div className="flex items-start gap-4">
                    <Avatar initials={importadora?.initials || empresa.slice(0, 2).toUpperCase()} size="2xl" color={importadora?.color || "bg-slate-600"} src={logo ? resolveApiUrl(logo) : undefined} variant="logo" />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h1 className="text-lg font-semibold">{empresa}</h1>
                        {verificada && <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700"><BadgeCheck className="h-3 w-3" />Verificada</span>}
                      </div>
                      <p className="mt-0.5 text-sm text-muted-foreground">
                        {resenas > 0 ? `${p.empresa?.calificacion_promedio.toFixed(1)} de 5 (${resenas} ${resenas === 1 ? "reseña" : "reseñas"})` : "Sin reseñas todavía"}
                        {entregadas > 0 && ` · ${entregadas} ${entregadas === 1 ? "operación entregada" : "operaciones entregadas"}`}
                      </p>
                      <p className="mt-1 text-sm">{quote.product} · {cantidadConUnidad(p.cantidad != null ? String(p.cantidad) : quote.minQuantity, quote.unit)}{quote.referenciasExtra?.length ? ` y ${quote.referenciasExtra.length} ${quote.referenciasExtra.length === 1 ? "referencia más" : "referencias más"}` : ""}</p>
                      <p className="text-xs text-muted-foreground">
                        Para tu solicitud <button type="button" className="font-mono text-xs font-medium text-primary hover:underline dark:text-accent" onClick={volverASolicitud}>{quote.code}</button> · recibida el {resp.date}
                        {(p.revisiones ?? 0) > 0 && ` · versión ${(p.revisiones ?? 0) + 1}`}
                      </p>
                      <VersionesPropuesta propuestaId={p.id} version={(p.revisiones ?? 0) + 1} className="-ml-2 mt-1" />
                    </div>
                  </div>
                  <div className="mt-4 border-t border-border pt-4 lg:hidden"><div className={apagada ? "opacity-50" : undefined}><TotalesPropuesta propuesta={p} /></div></div>
                </Card>

                {estado && (
                  <p className={estado.tono === "verde"
                    ? "rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-sm text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200"
                    : "rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"}>
                    {estado.texto}
                  </p>
                )}

                {puedeCambiarCantidad && datos && (
                  <ElegirCantidad datos={datos} cantidad={cantidad} onCantidad={setCantidadElegida}
                    cantidades={cantidades} onCantidades={setCantidadesElegidas}
                    cantidadPedida={enviada.cantidad_pedida ?? null}
                    presupuesto={quote.modoCantidad === "presupuesto" && quote.presupuestoMin && quote.presupuestoMax
                      ? { desde: quote.presupuestoMin, hasta: quote.presupuestoMax } : null} />
                )}

                <DetallePropuesta propuesta={p} empresa={empresa} referencia={referenciaDe(quote)}
                  onPreguntar={p.estado === "pendiente" ? () => {
                    preguntasRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
                    preguntasRef.current?.querySelector("textarea")?.focus({ preventScroll: true });
                  } : undefined} />

                <div ref={preguntasRef}><Card padding="md" className="[&>section]:mt-0 [&>section]:border-0 [&>section]:pt-0"><PreguntasPropuesta propuestaId={p.id} lado="comprador" editable={p.estado === "pendiente"} /></Card></div>
              </div>

              <aside className="hidden lg:sticky lg:top-0 lg:block">
                <Card padding="md">
                  <div className={apagada ? "opacity-50" : undefined}><TotalesPropuesta propuesta={p} /></div>
                  <div className="mt-4 flex flex-col gap-2">
                    {principal}
                    {comparar}
                    {chat && <Button variant="ghost" className="w-full" icon={<MessageSquare className="h-4 w-4" />} onClick={() => onOpenChat(chat.id)}>Ir al chat</Button>}
                  </div>
                  {eleccion.error && <p role="alert" className="mt-3 text-sm text-destructive">{eleccion.error}</p>}
                  {eleccion.mensaje && <p role="status" className="mt-3 text-sm text-emerald-700 dark:text-emerald-300">{eleccion.mensaje}</p>}
                  {p.estado === "pendiente" && <p className="mt-3 text-xs text-muted-foreground">Elegir no significa pagar. El chat se abre cuando la importadora confirma.</p>}
                </Card>
              </aside>
            </div>
          </div>
        </main>
        {/* En celular los botones quedan fijos, encima de la barra de navegación. */}
        <div className="mb-[3.75rem] border-t border-border bg-background px-4 py-3 md:mb-0 lg:hidden">
          {eleccion.error && <p role="alert" className="mb-2 text-sm text-destructive">{eleccion.error}</p>}
          <div className="flex gap-2">{comparar}{principal}</div>
        </div>
      </div>
      {/* Antes de las ventanas de elegir, para que queden encima. */}
      <Modal open={comparando} onClose={() => setComparando(false)} title={`Compara las ${hermanas.length} propuestas`} width="max-w-5xl">
        {eleccion.error && <p role="alert" className="mb-3 text-sm text-destructive">{eleccion.error}</p>}
        <ComparadorPropuestas propuestas={hermanas} accion={(x) => (
          <BotonEleccion propuesta={x} empresa={x.empresa?.nombre_empresa || "la importadora"} hermanas={hermanas} eleccion={eleccion} texto="Elegir" size="sm" />
        )} />
      </Modal>
      {eleccion.ventanas}
    </div>
  );
}
