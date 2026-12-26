import { useState, useRef } from "react";
import { Eye, CheckCircle2, Loader2, FileText, FolderOpen, Clock, BadgeCheck, Truck, Anchor, Warehouse, Receipt, FileCheck, Download, Boxes, Ship, Factory, PackageCheck, Navigation2, MessageSquare } from "lucide-react";
import { clsx } from "clsx";

import { Breadcrumb } from "@/components/navigation/Breadcrumb";

import { PagoOrden } from "@apps/importaciones/features/ordenes/PagoOrden";
import { RecepcionOperacion } from "@apps/importaciones/features/ordenes/RecepcionOperacion";
import { FotosOperacion } from "@apps/importaciones/features/ordenes/FotosOperacion";
import { FacturaOperacion } from "@apps/importaciones/features/ordenes/FacturaOperacion";
import { EstadoOperacion } from "@apps/importaciones/features/ordenes/EstadoOperacion";
import { LineasReferencias } from "@apps/importaciones/features/propuestas/LineasReferencias";
import { PropuestasJuntar, SolicitudesUnidas } from "@apps/importaciones/features/ordenes/PropuestaJuntar";

import { Avatar, Button, Card, ContactBtn, openSmartContact, Timeline } from "@shared/ui/design-system";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { abrirArchivoEnPestana, descargarArchivo } from "@/utils/abrir-archivo";

import { RUTA_RESTABLECER } from "@/app/rutas";

const RESET_PASSWORD_PATH = RUTA_RESTABLECER;
/** Producto de Tendencias que un visitante quiso cotizar antes de registrarse. */
const CLAVE_PREFILL_PENDIENTE = "zarpi:prefill-pendiente";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER } from "@shared/layout/AppHeader";
import { formatShortDate } from "@/utils/format";
import { initialsFromName } from "@/utils/profile";
import { usePuede } from "@shared/permisos/permisos";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { confirmarEtapa } from "@apps/importaciones/features/ordenes/confirmaciones";
import { orderDocumentTypeLabel, orderEventLabel, orderStateLabel, nextOrderState, inferLifecycleStageIndex, buildLifecycleTimeline } from "@apps/importaciones/features/ordenes/constants";

/** WhatsApp del comprador como enlace wa.me (los números de 10 dígitos son de Colombia). */
function enlaceWhatsApp(numero:string|null|undefined):string|null{
  const digitos=String(numero||"").replace(/\D/g,"");
  if(!digitos)return null;
  return `https://wa.me/${digitos.length===10?`57${digitos}`:digitos}`;
}

/**
 * Detalle de la operación. El comprador ve su pedido, sus pagos y el «¿lo recibiste
 * bien?»; la importadora (`esCliente` falso) ve su propia vista: quién es su cliente,
 * el siguiente paso, los pagos por revisar y el cierre con la factura.
 */
export function OrderDetailScreen({order,onBack,onOpenChat,sb,isLoading,importers,advisorName,onViewImporterProfile,canManageOrder,esCliente=false,onUpdateOrderStatus,onRefresh}:{order:Order|null;onBack:()=>void;onOpenChat:(id:string)=>void;sb:SidebarCtrl;isLoading:boolean;importers:Importer[];advisorName?:string;onViewImporterProfile:(id:string)=>void;canManageOrder:boolean;esCliente?:boolean;onUpdateOrderStatus:(orderId:string,estado:string)=>Promise<void>;onRefresh?:()=>Promise<void>|void}) {
  const puede=usePuede();
  const [isAdvancing,setIsAdvancing]=useState(false);
  // Lo informa la tarjeta «Pago de la orden»: sin pago confirmado no hay producción.
  const [puedeAvanzarEstado,setPuedeAvanzarEstado]=useState(false);
  const [advanceMessage,setAdvanceMessage]=useState("");
  const [advanceError,setAdvanceError]=useState("");
  const [ventanaConfirmacion,pedirConfirmacion]=useConfirmacion();
  // Anclas de las tarjetas a las que saltan los botones de la cabecera: la
  // información ya está en esta misma pantalla, solo hay que llevar al
  // usuario hasta ella.
  const documentosRef=useRef<HTMLDivElement|null>(null);
  const seguimientoRef=useRef<HTMLDivElement|null>(null);
  const irA=(ref:React.RefObject<HTMLDivElement|null>)=>ref.current?.scrollIntoView({behavior:"smooth",block:"start"});
  if(isLoading){
    return (
      <div className="flex h-screen bg-background overflow-hidden">
        <Sidebar {...sb} active="orders"/>
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          <AppHeader user={USER} sb={sb}/>
          <main className="flex-1 overflow-y-auto px-6 py-6"><Card padding="lg" className="border-dashed"><div className="flex items-center justify-center gap-2 text-sm text-muted-foreground"><Loader2 className="w-4 h-4 animate-spin"/>Cargando detalle de la operación...</div></Card></main>
        </div>
      </div>
    );
  }

  if(!order){
    return (
      <div className="flex h-screen bg-background overflow-hidden">
        <Sidebar {...sb} active="orders"/>
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          <AppHeader user={USER} sb={sb}/>
          <main className="flex-1 overflow-y-auto px-6 py-6"><Card padding="lg" className="border-dashed"><p className="text-sm text-muted-foreground text-center">Operación no disponible.</p></Card></main>
        </div>
      </div>
    );
  }

  const imp=importers.find(i=>i.id===order.importerId);
  const resolvedAdvisorName = order.advisorName || advisorName;
  const advisor=resolvedAdvisorName
    ? {...(imp?.advisor || {initials: initialsFromName(resolvedAdvisorName), color: "bg-slate-500", role: "Equipo de la importadora", email: ""}), name: resolvedAdvisorName}
    : imp?.advisor;
  const relChatId = esCliente || puede("chat") ? order.conversationId : undefined;
  const history = order.history;
  // Cerrada la operación, la factura también queda en Documentos (revisión 9 dic).
  const archivoFactura = order.status === "cerrada" ? order.factura?.archivo : null;
  const documents = archivoFactura && !order.documents.some(d => d.url === archivoFactura.url)
    ? [...order.documents, { name: `Factura${order.factura?.numero ? ` ${order.factura.numero}` : ""} · ${archivoFactura.nombre}`, date: order.cerradaEn ? formatShortDate(order.cerradaEn) : "", status: "Disponible", url: archivoFactura.url, type: "factura", por: order.factura?.subida_por ?? null }]
    : order.documents;

  const mapOrderStateIcon = (state: string) => {
    const normalized = String(state || "").toLowerCase();
    if (normalized.includes("produ")) return <Factory className="w-3.5 h-3.5"/>;
    if (normalized.includes("inspec")) return <PackageCheck className="w-3.5 h-3.5"/>;
    if (normalized.includes("carg")) return <Boxes className="w-3.5 h-3.5"/>;
    if (normalized.includes("transit") || normalized.includes("envio")) return <Ship className="w-3.5 h-3.5"/>;
    if (normalized.includes("aduan")) return <Anchor className="w-3.5 h-3.5"/>;
    if (normalized.includes("bodega")) return <Warehouse className="w-3.5 h-3.5"/>;
    if (normalized.includes("entrega")) return <Navigation2 className="w-3.5 h-3.5"/>;
    return <CheckCircle2 className="w-3.5 h-3.5"/>;
  };

  const timelineStages: TimelineStage[] = buildLifecycleTimeline(
    inferLifecycleStageIndex(order.status || history[history.length - 1]?.estado),
  );

  const siguienteEstadoOrden = nextOrderState(order.status);
  // El cierre no se marca aquí: va con la factura, en su tarjeta.
  const siguienteEsCierre = siguienteEstadoOrden?.key === "cerrada";
  const esperaPago = siguienteEstadoOrden !== null && !puedeAvanzarEstado;
  // El despacho espera las fotos del lote y el plazo del comprador para revisarlas.
  const esperaFotos = order.fotos?.bloqueo ?? null;
  const cliente = order.cliente;
  const whatsappCliente = enlaceWhatsApp(cliente?.whatsapp || cliente?.telefono);
  const datosCabecera: [string,string][] = esCliente
    ? [["Importadora",imp?.name || "Empresa importadora"],["Contacto",advisor?.name || "Contacto de la importadora"],["Creada",order.created],["Entrega estimada",order.estimated]]
    : [["Cliente",cliente?.nombre || "Comprador"],["Ciudad",cliente?.ciudad || "Sin ciudad"],["Creada",order.created],["Entrega estimada",order.estimated]];

  async function avanzarEstado(){
    if(!order||!siguienteEstadoOrden)return;
    if(!(await pedirConfirmacion(confirmarEtapa(siguienteEstadoOrden.label))))return;
    setAdvanceMessage("");
    setAdvanceError("");
    setIsAdvancing(true);
    try{
      await onUpdateOrderStatus(order.id, siguienteEstadoOrden.key);
      setAdvanceMessage(`Operación marcada como «${siguienteEstadoOrden.label}».`);
    }catch(error){
      setAdvanceError(error instanceof Error&&error.message.trim()?error.message:"No se pudo actualizar el estado.");
    }finally{
      setIsAdvancing(false);
    }
  }

  const historyEvents = history;

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      {ventanaConfirmacion}
      <Sidebar {...sb} active="orders"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <Breadcrumb items={[{label:"Inicio",onClick:onBack},{label:"Operaciones",onClick:onBack},{label:order.code}]}/>
          <Card padding="md" className="mt-4 mb-5">
            <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
              <div className="flex flex-col gap-3">
                <div className="flex items-center gap-3 flex-wrap"><span className="font-mono text-lg font-semibold">{order.code}</span><EstadoOperacion order={order}/></div>
                <div className="flex gap-6 flex-wrap">{datosCabecera.map(([k,v])=><div key={k}><p className="text-xs text-muted-foreground">{k}</p><p className="text-sm font-medium">{v}</p></div>)}</div>
              </div>
              <div className="flex gap-2 flex-wrap">
                <Button variant="secondary" size="sm" icon={<FolderOpen className="w-3.5 h-3.5"/>} onClick={()=>irA(documentosRef)}>Ver documentos</Button>
                {relChatId&&<Button variant="secondary" size="sm" icon={<MessageSquare className="w-3.5 h-3.5"/>} onClick={()=>onOpenChat(relChatId)}>Chat</Button>}
                <Button variant="primary" size="sm" icon={<Navigation2 className="w-3.5 h-3.5"/>} onClick={()=>irA(seguimientoRef)}>Ver seguimiento</Button>
              </div>
            </div>
          </Card>
          {order.unidaAOrdenId&&<Card padding="md" className="mb-5 border-primary/40 dark:border-accent/40"><p className="text-sm font-semibold">Esta operación se juntó con otra</p><p className="text-xs text-muted-foreground mt-0.5">Sus referencias, pagos y seguimiento siguen en una sola operación.</p><a href={`/ordenes/${order.unidaAOrdenId}`} className="inline-block mt-2 text-sm font-medium text-primary dark:text-accent">Ver la operación conjunta</a></Card>}
          {esCliente&&!order.unidaAOrdenId&&<div className="mb-5"><PropuestasJuntar ordenId={order.id} onJuntadas={(id)=>{if(id===order.id)void onRefresh?.();else window.location.assign(`/ordenes/${id}`);}}/></div>}
          <div className="flex gap-5 items-start">
            <div className="flex-1 min-w-0 space-y-5">
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><Receipt className="w-4 h-4 text-primary dark:text-accent"/>Resumen comercial</h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-3">{[["Producto",order.product],["Cantidad",order.quantity],["Precio por unidad",order.unitPrice],["Shipping mark",order.shippingMark||"Sin marca"],["Valor total",order.totalValue]].map(([k,v])=>(
                  <div key={k} className={k==="Producto"?"col-span-2 sm:col-span-1":""}><p className="text-xs text-muted-foreground">{k}</p><p className={clsx("text-sm font-medium mt-0.5",k==="Valor total"&&"text-primary dark:text-accent font-semibold")}>{v}</p></div>
                ))}
                {order.conReferencias&&<div className="col-span-2 sm:col-span-3"><p className="text-xs text-muted-foreground mb-1.5">{(order.conReferencias.formulario.referencias?.length??0)+1} referencias · una operación</p><LineasReferencias datos={order.conReferencias}/></div>}
                {order.empaque&&<div className="col-span-2 sm:col-span-3"><p className="text-xs text-muted-foreground">Empaque</p><p className="text-sm font-medium mt-0.5">{order.empaque.total}</p><p className="text-xs text-muted-foreground mt-0.5">{order.empaque.caja}{order.empaque.minimo&&` · El proveedor vende desde ${order.empaque.minimo}`}</p></div>}
                </div>
                <div className="mt-4 pt-3 border-t border-border flex items-center gap-2"><FileText className="w-3.5 h-3.5 text-muted-foreground"/><span className="text-xs text-muted-foreground">Solicitud de origen:</span><span className="text-xs font-mono font-medium">{order.quoteCode}</span></div>
                <SolicitudesUnidas ordenId={order.id}/>
              </Card>
              <RecepcionOperacion ordenId={order.id} estado={order.status} recepcion={order.recepcion} fotos={order.fotos} esCliente={esCliente} onCambio={async()=>{await onRefresh?.();}}/>
              <FacturaOperacion ordenId={order.id} codigo={order.code} estado={order.status} recibido={!!order.recepcion?.recibido_confirmado_en} factura={order.factura} cerradaEn={order.cerradaEn} cerradaPor={order.cerradaPor} esCliente={esCliente} onCambio={async()=>{await onRefresh?.();}}/>
              <FotosOperacion ordenId={order.id} fotos={order.fotos} esCliente={esCliente} onCambio={async()=>{await onRefresh?.();}}/>
              {(esCliente||puede("ver_pagos"))&&<PagoOrden ordenId={order.id} estadoOrden={order.status} esCliente={esCliente} onPagoConfirmado={setPuedeAvanzarEstado} onOrdenActualizada={onRefresh}/>}
              <div ref={seguimientoRef}>
                <Card padding="md">
                  <div className="flex items-center justify-between gap-3 flex-wrap mb-5">
                    <h3 className="text-sm font-semibold flex items-center gap-2"><Truck className="w-4 h-4 text-primary dark:text-accent"/>Estado logístico</h3>
                    <span className="text-xs font-medium px-2 py-0.5 rounded bg-primary/10 dark:bg-accent/10 text-primary dark:text-accent">{order.stage || orderStateLabel(order.status)}</span>
                  </div>
                  <Timeline stages={timelineStages}/>
                  {canManageOrder&&(
                    <div className="mt-5 pt-4 border-t border-border">
                      {siguienteEsCierre?(
                        <p className="text-xs text-muted-foreground">
                          <span className="font-medium text-foreground">Siguiente paso: cierre.</span>{" "}
                          {order.recepcion?.falta_para_cerrar}
                        </p>
                      ):siguienteEstadoOrden?(
                        <div className="flex items-center gap-3 flex-wrap">
                          <Button variant="primary" size="sm" loading={isAdvancing} disabled={esperaPago||esperaFotos!==null}
                            onClick={()=>{void avanzarEstado();}}>
                            Marcar «{siguienteEstadoOrden.label}»
                          </Button>
                          <p className="text-xs text-muted-foreground">
                            {esperaFotos
                              ?esperaFotos
                              :esperaPago
                              ?(siguienteEstadoOrden?.key==="en_produccion"?"Antes, confirma el anticipo del comprador en «Pago».":"Antes, sube el soporte de la etapa y confirma el pago que toca en «Pago».")
                              :"El cliente lo verá en el chat de seguimiento y recibirá el aviso."}
                          </p>
                        </div>
                      ):(
                        <p className="text-xs text-muted-foreground">
                          {order.status==="cerrada"?"La operación está cerrada.":"Sin siguiente estado disponible."}
                        </p>
                      )}
                      {advanceMessage&&<p className="text-xs text-emerald-600 mt-2">{advanceMessage}</p>}
                      {advanceError&&<p className="text-xs text-destructive mt-2">{advanceError}</p>}
                    </div>
                  )}
                </Card>
              </div>
              <Card padding="none">
                <div ref={documentosRef} className="px-5 py-3.5 border-b border-border flex items-center justify-between"><h3 className="text-sm font-semibold flex items-center gap-2"><FolderOpen className="w-4 h-4 text-primary dark:text-accent"/>Documentos</h3><span className="text-xs text-muted-foreground">{documents.filter(d=>d.status==="Disponible").length} disponibles</span></div>
                <div className="divide-y divide-border/60">{documents.map(doc=>(
                  <div key={doc.name} className="flex items-center justify-between px-5 py-3 hover:bg-muted/30 transition-colors">
                    <div className="flex items-center gap-3"><FileCheck className={clsx("w-4 h-4 flex-shrink-0",doc.status==="Disponible"?"text-primary":"text-muted-foreground/40")}/><div><p className="text-sm font-medium">{doc.name}</p><p className="text-xs text-muted-foreground">{[doc.por?`Subido por ${doc.por}`:orderDocumentTypeLabel(doc.type),doc.date].filter(Boolean).join(" · ")}</p></div></div>
                    <div className="flex items-center gap-2">
                      <span className={clsx("text-xs font-medium px-2 py-0.5 rounded",doc.status==="Disponible"?"bg-emerald-50 text-emerald-700":"bg-slate-100 text-slate-500")}>{doc.status}</span>
                      {doc.status==="Disponible"&&<>{!doc.name.toLowerCase().endsWith(".xml")&&<Button variant="ghost" size="sm" icon={<Eye className="w-3.5 h-3.5"/>} className="text-xs" onClick={()=>{void abrirArchivoEnPestana(doc.url);}}>Ver</Button>}<Button variant="ghost" size="sm" icon={<Download className="w-3.5 h-3.5"/>} className="text-xs" onClick={()=>{void descargarArchivo(doc.url, doc.name);}}>Descargar</Button></>}
                    </div>
                  </div>
                ))}</div>
                {documents.length===0&&<div className="py-10 text-center text-sm text-muted-foreground">No hay documentos adjuntos para esta operación.</div>}
              </Card>
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><Clock className="w-4 h-4 text-primary dark:text-accent"/>Historial de eventos</h3>
                <div className="relative"><div className="absolute left-3 top-3 bottom-3 w-0.5 bg-border"/>
                  <div className="space-y-1">{historyEvents.map((ev,i)=>{
                    // Los eventos guardan el estado real de la orden
                    // (`en_produccion`), no las claves de la línea comercial.
                    const label=orderEventLabel(ev.estado);
                    return (
                    <div key={`${ev.estado}-${ev.fecha}-${i}`} className="flex items-start gap-3"><div className="w-6 h-6 rounded-full bg-primary/10 border-2 border-primary/20 flex items-center justify-center flex-shrink-0 z-10 text-primary">{mapOrderStateIcon(ev.estado)}</div><div className="pb-4 flex-1"><div className="flex items-center justify-between"><p className="text-sm">{label}</p><p className="text-xs text-muted-foreground">{ev.por?`por ${ev.por} · `:""}{formatShortDate(ev.fecha)}</p></div>{ev.nota&&<p className="text-xs text-muted-foreground mt-1">{ev.nota}</p>}</div></div>
                    );
                  })}</div>
                  {historyEvents.length===0&&<p className="relative py-3 pl-9 text-sm text-muted-foreground">Aún no hay cambios de estado registrados.</p>}
                </div>
              </Card>
            </div>
            <div className="w-64 flex-shrink-0 hidden lg:block space-y-4">
              {!esCliente&&(
                <Card padding="md"><h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-3">Cliente</h3>
                  <div className="flex items-start gap-3 mb-3"><Avatar initials={initialsFromName(cliente?.nombre || "Cliente")} size="lg" color="bg-slate-500"/><div className="min-w-0"><p className="font-semibold text-sm break-words">{cliente?.nombre || "Comprador"}</p><p className="text-xs text-muted-foreground mt-0.5">{[cliente?.negocio,cliente?.ciudad].filter(Boolean).join(" · ") || "Datos visibles desde la Conexión"}</p></div></div>
                  <div className="space-y-1.5 pt-3 border-t border-border">
                    {cliente?.email&&<a href={`mailto:${cliente.email}`} className="block truncate text-xs text-primary hover:underline dark:text-accent">{cliente.email}</a>}
                    {cliente?.telefono&&<p className="text-xs text-muted-foreground">Tel. {cliente.telefono}</p>}
                    {whatsappCliente&&<a href={whatsappCliente} target="_blank" rel="noreferrer" className="block text-xs text-primary hover:underline dark:text-accent">Escribir por WhatsApp</a>}
                    {relChatId&&<Button variant="secondary" size="sm" fullWidth className="mt-2" icon={<MessageSquare className="w-3.5 h-3.5"/>} onClick={()=>onOpenChat(relChatId)}>Chat de seguimiento</Button>}
                  </div>
                </Card>
              )}
              {esCliente&&<>
              <Card padding="md"><h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-3">Empresa importadora</h3>
                <div className="flex items-start gap-3 mb-4"><Avatar initials={imp?.initials || "NA"} size="xl" color={imp?.color || "bg-slate-500"}/><div><div className="flex items-start gap-1"><p className="font-semibold text-sm">{imp?.name || "Empresa importadora"}</p>{imp?.verified&&<BadgeCheck className="w-3.5 h-3.5 text-emerald-500 flex-shrink-0 mt-0.5"/>}</div><p className="text-xs text-muted-foreground mt-0.5">{imp?.specialty || "Sin especialidad"}</p></div></div>
                <div className="space-y-1.5 pt-3 border-t border-border mb-3">{[["Miembro desde",imp?.memberSince || "N/D"],["Operaciones entregadas",imp?.projects ? String(imp.projects) : "Sin operaciones todavía"]].map(([k,v])=><div key={k} className="flex justify-between"><span className="text-xs text-muted-foreground">{k}</span><span className="text-xs font-medium">{v}</span></div>)}</div>
                <Button variant="secondary" size="sm" fullWidth disabled={!imp?.id} onClick={()=>imp?.id&&onViewImporterProfile(imp.id)}>Ver perfil</Button>
              </Card>
              <Card padding="md"><h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-3">Contacto de la importadora</h3>
                <div className="flex items-start gap-2.5 mb-3"><Avatar initials={advisor?.initials || "IM"} size="lg" color={advisor?.color || "bg-slate-500"}/><div><p className="font-semibold text-sm">{advisor?.name || "Contacto de la importadora"}</p><p className="text-xs text-muted-foreground mt-0.5">Equipo de la importadora</p></div></div>
                <div className="flex gap-1.5">
                  <ContactBtn type="email" label="Email" size="sm" className="flex-1 justify-center" onClick={()=>openSmartContact({type:"email",email:advisor?.email,onOpenChat:()=>{if(relChatId)onOpenChat(relChatId);}})}/>
                </div>
              </Card>
              </>}
              <Card padding="md" className="border-purple-100 bg-purple-50/40"><h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-2">Estado actual</h3><div className="flex items-center gap-2 mb-1"><div className="w-2 h-2 rounded-full bg-purple-500 animate-pulse"/><span className="text-sm font-semibold text-purple-700">{order.status ? (order.stage || orderStateLabel(order.status)) : "En seguimiento"}</span></div><p className="text-xs text-muted-foreground">Última actualización: {history.length>0?formatShortDate(history[history.length-1].fecha):"Reciente"}</p></Card>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// CHATS SCREEN
// ─────────────────────────────────────────────────────────────────────────────

