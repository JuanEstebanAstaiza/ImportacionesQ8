import { useState, useEffect, useCallback } from "react";
import { Star, Eye, CheckCircle2, Loader2, FolderOpen, Tag, GitCompare, ClipboardList, Copy, Receipt, Download, MessageSquare } from "lucide-react";
import { clsx } from "clsx";

import { Breadcrumb } from "@/components/navigation/Breadcrumb";

import { Avatar, Badge, Button, Card, ContactBtn, openSmartContact, Textarea, Timeline } from "@shared/ui/design-system";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { businessService, type BackendPropuesta, type MotivoEleccion } from "@/services/business.service";

import { abrirArchivoEnPestana, descargarArchivo } from "@/utils/abrir-archivo";

import { RUTA_RESTABLECER } from "@/app/rutas";
import type { LegalPage } from "@shared/legal/types";
import type { Screen } from "@/app/rutas";
import type { Quote } from "@/types/quote";
import type { SidebarCtrl } from "@/types/portal";
import { cantidadConUnidad } from "@/utils/formatos";

const RESET_PASSWORD_PATH = RUTA_RESTABLECER;
/** Producto de Tendencias que un visitante quiso cotizar antes de registrarse. */
const CLAVE_PREFILL_PENDIENTE = "zarpi:prefill-pendiente";
/** Pantalla (y por tanto URL) de cada documento legal. */
const PANTALLA_LEGAL: Record<LegalPage, Screen> = {
  data: "policy-data",
  terms: "policy-terms",
  payments: "policy-payments",
  planes: "policy-planes",
};

import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER } from "@shared/layout/AppHeader";
import { formatFechaColombia } from "@/utils/format";
import { inferLifecycleStageIndex, buildLifecycleTimeline } from "@apps/importaciones/features/ordenes/constants";
import { Modal } from "@shared/ui/kit/Modal";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { diasHabiles, usePlatformConfig } from "@/hooks/usePlatformConfig";
import type { ChatConv } from "@/types/chat";
import type { Order } from "@/types/order";
import type { UserRole } from "@/types/roles";
import { initialsFromName } from "@/utils/profile";
import { GaleriaFotosProducto } from "@apps/importaciones/features/quotes/components/GaleriaFotosProducto";
import { ComparadorPropuestas } from "@apps/importaciones/features/propuestas/ComparadorPropuestas";
import { INCOTERM_INCLUYE, MOTIVOS_ELECCION } from "@/config/business";
import { leerCondicionesPropuesta, PrecioPropuesta } from "@apps/importaciones/features/propuestas/presentacion";
import { incluyeYNo, leerPropuesta } from "@apps/importaciones/features/propuestas/calculo";
import { PreguntasPropuesta } from "@apps/importaciones/features/propuestas/PreguntasPropuesta";
import { VersionesPropuesta } from "@apps/importaciones/features/propuestas/VersionesPropuesta";
import { cupoDe } from "@apps/importaciones/features/propuestas/cupo";
import { AclaracionesSolicitud } from "@apps/importaciones/features/propuestas/AclaracionesSolicitud";
import { ReenviarSolicitud } from "./ReenviarSolicitud";
import { EstadoSolicitud } from "@apps/importaciones/features/solicitudes/EstadoSolicitud";
import { CerrarSinElegir } from "@apps/importaciones/features/solicitudes/CerrarSinElegir";

export function QuoteDetailScreen({quoteId,quotes,onBack,onOpenChat,sb,onRefreshQuotes,chats,orders,onDuplicate,userRole,onConfirmProposal}:{quoteId:string;quotes:Quote[];onBack:()=>void;onOpenChat:(id:string)=>void;sb:SidebarCtrl;onRefreshQuotes?:()=>Promise<void>;chats:ChatConv[];orders:Order[];onDuplicate:(quote:Quote)=>void;userRole:UserRole|"admin";onConfirmProposal?:(propuestaId:string)=>Promise<void>}) {
  const quote=quotes.find(q=>q.id===quoteId)??null;
  const [proposals,setProposals]=useState<BackendPropuesta[]>([]);
  const [loadingProposals,setLoadingProposals]=useState(true);
  const [actionMessage,setActionMessage]=useState("");
  // Aceptar habiendo otras propuestas: antes se pregunta qué decidió la elección.
  const [eligiendo,setEligiendo]=useState<BackendPropuesta|null>(null);
  const [motivoEleccion,setMotivoEleccion]=useState<MotivoEleccion|null>(null);
  const [motivoDetalle,setMotivoDetalle]=useState("");
  const [decisionError,setDecisionError]=useState("");
  const [confirmingCompanyProposal,setConfirmingCompanyProposal]=useState(false);
  const [ventanaConfirmacion,pedirConfirmacion]=useConfirmacion();
  const [companyConfirmationError,setCompanyConfirmationError]=useState("");

  const loadProposals=useCallback(async()=>{
    if(!quote){
      setProposals([]);
      setLoadingProposals(false);
      return;
    }
    setLoadingProposals(true);
    try{
      const rows=await businessService.listQuoteProposals(quote.id);
      setProposals(rows);
    }finally{
      setLoadingProposals(false);
    }
  },[quote]);

  useEffect(()=>{void loadProposals();},[loadProposals]);

  const handleDecision=useCallback(async(propuestaId:string,aceptar:boolean,motivo?:{motivo_eleccion:MotivoEleccion;motivo_detalle?:string})=>{
    setActionMessage("");
    const targetProposal = proposals.find((proposal) => proposal.id === propuestaId);
    if (!targetProposal) {
      throw new Error("No se encontró la propuesta seleccionada.");
    }

    await businessService.preAcceptProposal(propuestaId,aceptar,motivo);
    await loadProposals();
    if(onRefreshQuotes){
      await onRefreshQuotes();
    }
    setActionMessage(aceptar?"Propuesta elegida. Espera la confirmación de la empresa para abrir el chat." :"Retiraste tu elección. Puedes elegir otra propuesta.");
  },[loadProposals,onRefreshQuotes,proposals]);

  if(!quote){
    return (
      <div className="flex h-screen bg-background overflow-hidden">
        <Sidebar {...sb} active="quotes"/>
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          <AppHeader user={USER} sb={sb}/>
          <main className="flex-1 overflow-y-auto px-6 py-6">
            <Card padding="lg" className="max-w-xl mx-auto mt-10 text-center">
              <ClipboardList className="w-10 h-10 text-muted-foreground/40 mx-auto mb-3"/>
              <p className="font-semibold">Solicitud no encontrada</p>
              <p className="text-sm text-muted-foreground mt-1">No se pudo cargar la solicitud seleccionada.</p>
              <Button variant="secondary" className="mt-4" onClick={onBack}>Volver</Button>
            </Card>
          </main>
        </div>
      </div>
    );
  }

  const visibleProposals = quote.mode === "Dirigida"
    ? proposals.filter((proposal) => !quote.importadorId || proposal.importador_id === quote.importadorId)
    : proposals;
  const otrasPendientes=(id:string)=>visibleProposals.filter(p=>p.id!==id&&p.estado==="pendiente").length;
  const aceptarPropuesta=async(p:BackendPropuesta)=>{
    setDecisionError("");
    if(otrasPendientes(p.id)>0){
      setMotivoEleccion(null);
      setMotivoDetalle("");
      setEligiendo(p);
      return;
    }
    const ok=await pedirConfirmacion({
      titulo:`¿Eliges la propuesta de ${p.empresa?.nombre_empresa||"esta importadora"}?`,
      descripcion:"La importadora tiene un plazo para confirmarla y crear la operación. Mientras tanto puedes retirar tu elección.",
      confirmar:"Sí, elegir",
      irreversible:false,
    });
    if(!ok)return;
    void handleDecision(p.id,true).catch((e)=>setDecisionError(e instanceof Error?e.message:"No se pudo aceptar la propuesta."));
  };
  const confirmarEleccion=async()=>{
    if(!eligiendo||!motivoEleccion)return;
    try{
      await handleDecision(eligiendo.id,true,{motivo_eleccion:motivoEleccion,motivo_detalle:motivoDetalle.trim()||undefined});
      setEligiendo(null);
    }catch(e){
      setDecisionError(e instanceof Error?e.message:"No se pudo aceptar la propuesta.");
    }
  };
  const nombreEmpresa=(p:BackendPropuesta)=>p.empresa?.nombre_empresa||(quote.mode==="Dirigida"?quote.importer:"Empresa importadora");
  const activeProposal=visibleProposals[0]??null;
  const companyConfirmationProposal = visibleProposals.find((proposal) => (
    proposal.estado==="pendiente"
    && proposal.preaceptada_por_solicitante
    && !proposal.preaceptada_por_empresa
  )) ?? null;
  const hayPropuestaAceptada = visibleProposals.some((proposal) => proposal.estado === "aceptada" || proposal.preaceptada_por_solicitante);
  const relatedOrder = orders.find((order) => order.quoteCode === quote.code) ?? null;
  const hayConexion = Boolean(relatedOrder) || visibleProposals.some((proposal) => proposal.estado === "aceptada");
  const contactAsesor=hayConexion ? visibleProposals.find(p=>p.contacto_asesor)?.contacto_asesor??null : null;
  const relChat=hayConexion ? chats.find(c=>(c.type==="cotizacion"||c.type==="orden")&&(c.quoteId===quoteId||c.refId===quoteId)) : undefined;
  const waitingCompanyConfirmation = userRole==="importadora"
    && Boolean(onConfirmProposal)
    && Boolean(companyConfirmationProposal);
  const quoteLifecycleIndex = relatedOrder
    ? inferLifecycleStageIndex(relatedOrder.status || relatedOrder.history[relatedOrder.history.length - 1]?.estado)
    : hayPropuestaAceptada
      ? 2
      : visibleProposals.length > 0
        ? 1
        : 0;
  const quoteTimelineStages = buildLifecycleTimeline(quoteLifecycleIndex);

  const orderDocByType = (matchers: string[]) => {
    if (!relatedOrder) return null;
    const matcher = matchers.map((value) => value.toLowerCase());
    return relatedOrder.documents.find((doc) => matcher.some((item) => (doc.type || "").toLowerCase().includes(item))) ?? null;
  };

  const solicitudDoc = orderDocByType(["cotizacion", "solicitud"]);
  const propuestaDoc = orderDocByType(["propuesta"]);
  const ordenDoc = orderDocByType(["orden"]);

  const lifecycleDocs: LifecycleDocItem[] = [
    {
      label: "Solicitud",
      name: solicitudDoc?.name || `Solicitud-${quote.code}.pdf`,
      status: solicitudDoc?.url ? "Disponible" : "Pendiente",
      url: solicitudDoc?.url || null,
      source: solicitudDoc ? "Operación" : "Pendiente de generación",
    },
    {
      label: "Propuesta",
      name: propuestaDoc?.name || `Propuesta-${quote.code}.pdf`,
      status: propuestaDoc?.url ? "Disponible" : "Pendiente",
      url: propuestaDoc?.url || null,
      source: propuestaDoc ? "Operación" : (activeProposal ? "Negociación" : "Sin propuesta aceptada"),
    },
    {
      label: "Operación",
      name: ordenDoc?.name || `Operacion-${quote.code}.pdf`,
      status: ordenDoc?.url ? "Disponible" : "Pendiente",
      url: ordenDoc?.url || null,
      source: relatedOrder ? "Operación activa" : "Aún no creada",
    },
  ];

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active="quotes"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <Breadcrumb items={[{label:"Inicio",onClick:onBack},{label:"Solicitudes",onClick:onBack},{label:quote.code}]}/>
          <Card padding="md" className="mt-4 mb-5">
            <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
              <div className="flex flex-col gap-3">
                <div className="flex items-center gap-3 flex-wrap">
                  <span className="font-mono text-lg font-semibold">{quote.code}</span>
                  {userRole==="solicitante" ? <EstadoSolicitud quote={quote}/> : <Badge variant={quote.status}/>}
                  <span className={clsx("inline-flex items-center px-2 py-0.5 rounded text-xs font-medium rounded-full dark:!text-accent dark:!bg-accent/20", quote.mode === "Dirigida" ? "bg-blue-50 text-blue-700" : "bg-primary/20 text-primary")}>{quote.mode}</span>
                </div>
                <div className="flex gap-6 flex-wrap">{[["Fecha",quote.date],["País",quote.country],...(quote.shippingMark?[["Shipping mark",quote.shippingMark]]:[])].map(([k,v])=><div key={k}><p className="text-xs text-muted-foreground">{k}</p><p className="text-sm font-medium">{v}</p></div>)}{quote.mode==="Dirigida"&&<div><p className="text-xs text-muted-foreground">Empresa</p><p className="text-sm font-medium">{quote.importer}</p></div>}</div>
              </div>
              <div className="flex gap-2 flex-wrap">
                <Button variant="secondary" size="sm" icon={<Copy className="w-3.5 h-3.5"/>} onClick={()=>onDuplicate(quote)}>Duplicar</Button>
                {relChat&&<Button variant="secondary" size="sm" icon={<MessageSquare className="w-3.5 h-3.5"/>} onClick={()=>onOpenChat(relChat.id)}>Chat</Button>}
              </div>
            </div>
          </Card>
          {quote.plazoSuspendidoEn
            ? <p className="mb-4 text-sm text-muted-foreground">El plazo para recibir propuestas está suspendido mientras respondes una aclaración.</p>
            : quote.fechaLimitePropuestas && <p className="mb-4 text-sm text-muted-foreground">Plazo para recibir propuestas: hasta el {formatFechaColombia(quote.fechaLimitePropuestas)}, al final del día en Colombia.</p>}
          {userRole==="solicitante" && !hayConexion && visibleProposals.some((proposal) => proposal.estado === "pendiente") && (
            <p className="mb-4 rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm text-muted-foreground">
              Elegir una propuesta no significa pagar. El chat y los datos de contacto se habilitan cuando ambas partes confirman. Si vence el plazo, podrás elegir otra propuesta disponible.
            </p>
          )}
          {userRole==="solicitante" && <CerrarSinElegir quote={quote} onCerrada={onRefreshQuotes}/>}
          {userRole === "solicitante" && quote.aclaracionesPreviasHabilitadas && <AclaracionesSolicitud cotizacionId={quote.id} lado="comprador" />}
          {userRole==="solicitante" && quote.status==="review" && <AvisoRevision/>}
          {userRole==="solicitante" && quote.status==="returned" && <ReenviarSolicitud key={quote.id} quote={quote} onRefresh={onRefreshQuotes} />}
          {quote.status==="rejected-review" && quote.motivoRechazo && <Card padding="md" className="mb-5"><p className="font-semibold">Zarpi rechazó la solicitud</p><p className="text-sm whitespace-pre-wrap">{quote.motivoRechazo}</p></Card>}
          {quote.status==="rejected-importer"&&quote.motivoRechazo&&(
            <Card padding="md" className="mb-5 border-rose-300/60 bg-rose-50 dark:border-rose-900/60 dark:bg-rose-950/30">
              <p className="text-sm font-semibold text-rose-800 dark:text-rose-300">{quote.importer} rechazó esta solicitud</p>
              <p className="mt-1 text-sm text-rose-800/90 dark:text-rose-200 whitespace-pre-line">Motivo: {quote.motivoRechazo}</p>
            </Card>
          )}
          {waitingCompanyConfirmation&&companyConfirmationProposal&&(
            <Card padding="md" className="mb-5 border-amber-300 bg-amber-50 dark:border-accent/40 dark:!bg-accent/10">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="w-5 h-5 text-amber-700 dark:text-accent flex-shrink-0 mt-0.5"/>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-amber-900 dark:!text-accent">El comprador ya aceptó la propuesta</p>
                  <p className="text-xs text-amber-800 dark:!text-accent mt-0.5">Confirma para crear la operación y abrir la Conexión con el comprador.</p>
                  <div className="flex flex-wrap gap-2 mt-3">
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<CheckCircle2 className="w-3.5 h-3.5"/>}
                      loading={confirmingCompanyProposal}
                      onClick={async()=>{
                        if(!onConfirmProposal)return;
                        const ok=await pedirConfirmacion({
                          titulo:"¿Confirmas y creas la operación?",
                          descripcion:"Se abre la Conexión con el comprador y él recibe el aviso para pagar el anticipo a tu Cuenta Registrada.",
                          confirmar:"Sí, crear operación",
                        });
                        if(!ok)return;
                        setCompanyConfirmationError("");
                        setConfirmingCompanyProposal(true);
                        void onConfirmProposal(companyConfirmationProposal.id)
                          .catch((error)=>setCompanyConfirmationError(error instanceof Error?error.message:"No se pudo confirmar la propuesta."))
                          .finally(()=>setConfirmingCompanyProposal(false));
                      }}
                      className="dark:bg-accent dark:text-accent-foreground dark:hover:bg-accent/90"
                    >
                      Confirmar y crear operación
                    </Button>
                  </div>
                  {companyConfirmationError&&<p role="alert" className="text-xs text-destructive mt-2">{companyConfirmationError}</p>}
                </div>
              </div>
            </Card>
          )}
          <div className="flex flex-col gap-5 items-start lg:flex-row">
            <div className="flex-1 min-w-0 space-y-5">
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><Tag className="w-4 h-4 text-primary dark:text-accent"/>Información del producto</h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-3">{[["Nombre",quote.product],["Línea",quote.productLine],["País",quote.country],["Calidad",quote.quality],["Descripción",quote.description||"—"]].map(([k,v])=><div key={k} className={k==="Descripción"?"col-span-2 sm:col-span-3":""}><p className="text-xs text-muted-foreground">{k}</p><p className="text-sm font-medium mt-0.5 whitespace-pre-line">{v}</p></div>)}</div>
                {(quote.productPhotoUrls??[]).length>0&&<div className="mt-4 pt-4 border-t border-border"><GaleriaFotosProducto fotos={quote.productPhotoUrls??[]}/></div>}
              </Card>
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><Receipt className="w-4 h-4 text-primary dark:text-accent"/>Información comercial</h3>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-3">{[["Cantidad",cantidadConUnidad(quote.minQuantity,quote.unit)],["Precio objetivo",quote.targetPrice],["Dónde lo recibes",quote.receivePlace||"—"],["Notas",quote.notes||"—"]].map(([k,v])=><div key={k}><p className="text-xs text-muted-foreground">{k}</p><p className="text-sm font-medium mt-0.5">{v}</p></div>)}</div>
              </Card>
              <Card padding="md">
                <div className="flex flex-col gap-2 mb-3 sm:flex-row sm:items-center sm:justify-between">
                  <h3 className="text-sm font-semibold flex items-center gap-2"><FolderOpen className="w-4 h-4 text-primary dark:text-accent"/>Documentos del ciclo</h3>
                  <span className="text-xs text-muted-foreground">Solicitud · Propuesta · Operación</span>
                </div>
                <div className="space-y-2">
                  {lifecycleDocs.map((doc) => (
                    <div key={doc.label} className="rounded-xl border border-border px-3 py-2.5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <p className="text-xs text-muted-foreground uppercase tracking-wide">{doc.label}</p>
                        <p className="text-sm font-semibold truncate">{doc.name}</p>
                        <p className="text-xs text-muted-foreground">{doc.source}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 sm:flex-shrink-0">
                        <span className={clsx("text-[11px] font-medium px-2 py-0.5 rounded",doc.url?"bg-emerald-50 text-emerald-700":"bg-amber-50 text-amber-700")}>{doc.status}</span>
                        {doc.url && (
                          <>
                            <Button variant="ghost" size="sm" icon={<Eye className="w-3.5 h-3.5"/>} onClick={()=>{void abrirArchivoEnPestana(doc.url);}}>Ver PDF</Button>
                            <Button variant="ghost" size="sm" icon={<Download className="w-3.5 h-3.5"/>} onClick={()=>{void descargarArchivo(doc.url, doc.name);}}>Descargar</Button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </Card>
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold flex items-center gap-2"><ClipboardList className="w-4 h-4 text-primary dark:text-accent"/>Propuestas recibidas{visibleProposals.length>0&&<span className="w-5 h-5 rounded-full bg-primary dark:bg-accent text-white dark:text-black text-[10px] font-bold flex items-center justify-center">{visibleProposals.length}</span>}</h3>
                  {actionMessage&&<span className="text-xs text-emerald-600 font-medium">{actionMessage}</span>}
                  {!actionMessage&&cupoDe(quote)&&<span className="text-xs text-muted-foreground">{cupoDe(quote)!.enviadas} de {cupoDe(quote)!.tope} propuestas{cupoDe(quote)!.lleno?" · ya no recibe más":""}</span>}
                </div>
                {loadingProposals?<Card padding="md" className="border-dashed"><div className="py-6 text-center"><Loader2 className="w-8 h-8 text-muted-foreground/40 mx-auto mb-2 animate-spin"/><p className="text-sm text-muted-foreground">Cargando propuestas...</p></div></Card>:visibleProposals.length===0?<Card padding="md" className="border-dashed"><div className="py-6 text-center"><ClipboardList className="w-8 h-8 text-muted-foreground/30 mx-auto mb-2"/><p className="text-sm text-muted-foreground">Aún no hay propuestas para esta solicitud.</p></div></Card>:(
                  <>
                    {quote.mode === "Abierta" && visibleProposals.length > 1 && (
                      <Card padding="md" className="mb-3">
                        <h4 className="text-sm font-semibold flex items-center gap-2"><GitCompare className="w-4 h-4 text-primary dark:text-accent"/>Comparador de propuestas</h4>
                        <p className="text-xs text-muted-foreground mt-0.5 mb-3">Compara las mismas condiciones para cada empresa. Las propuestas históricas conservan su moneda original cuando no hay datos para compararlas en COP.</p>
                        <ComparadorPropuestas propuestas={visibleProposals} />
                      </Card>
                    )}
                  {decisionError&&<p role="alert" className="mb-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{decisionError}</p>}
                  <div className="space-y-3">{visibleProposals.map(p=>{
                    const contactName=p.contacto_asesor?.nombre||(hayConexion?"Contacto de la importadora":"Contacto disponible después de la Conexión");
                    const companyName=nombreEmpresa(p);
                    const condiciones=leerCondicionesPropuesta(p.condiciones_adicionales);
                    return(
                      <Card key={p.id} padding="md" className="hover:shadow-md transition-shadow">
                        <div className="flex flex-col gap-3">
                          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
                            <div className="min-w-0">
                              <div className="flex items-center gap-2 flex-wrap">
                                <p className="font-semibold text-sm">{companyName}</p>
                                <span className={clsx("px-2 py-0.5 rounded text-xs font-medium",p.estado==="aceptada"?"bg-emerald-50 text-emerald-700":p.estado==="rechazada"?"bg-rose-50 text-rose-700":"bg-amber-50 text-amber-700")}>{p.estado==="aceptada"?"Conectada":p.estado==="rechazada"?"Descartada":p.preaceptada_por_solicitante?"Elegida, por confirmar":"Recibida"}</span>
                                {/* La empresa puede ajustar su propuesta tras enviarla. Se avisa
                                    de forma visible para distinguir la versión que se compara. */}
                                {(p.revisiones??0)>0&&(
                                  <span
                                    className="px-2 py-0.5 rounded text-xs font-medium bg-sky-50 text-sky-700"
                                    title={p.fecha_modificacion?`Última modificación: ${new Date(p.fecha_modificacion).toLocaleString("es-CO")}`:undefined}
                                  >
                                    Versión {(p.revisiones??0)+1}
                                  </span>
                                )}
                              </div>
                              <p className="text-xs text-muted-foreground mt-0.5">{contactName}</p>
                              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-3">
                                <div><p className="text-[10px] text-muted-foreground uppercase">Precio</p><PrecioPropuesta propuesta={p}/></div>
                                <div><p className="text-[10px] text-muted-foreground uppercase">Tiempo</p><p className="text-sm font-semibold">{p.tiempo_estimado_entrega}</p></div>
                                <div><p className="text-[10px] text-muted-foreground uppercase">Incluye</p>{(()=>{const datos=leerPropuesta(p.condiciones_adicionales);if(!datos)return <><p className="text-sm font-semibold">{p.incoterm}</p><p className="text-[11px] text-muted-foreground">{INCOTERM_INCLUYE[(p.incoterm||"").toUpperCase()]??"Según lo acordado"}</p></>;const {incluye,noIncluye}=incluyeYNo(datos);return <><p className="text-[11px] leading-snug">{incluye.join(", ")}</p>{noIncluye.length>0&&<p className="text-[11px] leading-snug text-muted-foreground mt-0.5"><span className="font-medium">No incluye:</span> {noIncluye.join(", ")}</p>}</>;})()}</div>
                                <div><p className="text-[10px] text-muted-foreground uppercase">Cumplimiento</p>{p.empresa&&(p.empresa.total_resenas>0||p.empresa.pedidos_entregados>0)?<><p className="text-sm font-semibold flex items-center gap-1"><Star className="w-3.5 h-3.5 text-amber-500"/>{p.empresa.calificacion_promedio.toFixed(1)}</p><p className="text-[11px] text-muted-foreground">{p.empresa.pedidos_entregados} entregados</p></>:<p className="text-sm font-semibold">{p.empresa?"Sin operaciones todavía":"—"}</p>}</div>
                              </div>
                              {(condiciones.descripcion||condiciones.ventajas||condiciones.detalles.length>0)?(
                                <div className="text-xs text-muted-foreground mt-3 leading-relaxed space-y-1">
                                  {condiciones.descripcion&&<p>{condiciones.descripcion}</p>}
                                  {condiciones.ventajas&&<p><span className="font-medium text-foreground">Ventajas:</span> {condiciones.ventajas}</p>}
                                  {condiciones.detalles.length>0&&<p>{condiciones.detalles.join(" · ")}</p>}
                                </div>
                              ):<p className="text-xs text-muted-foreground mt-3">Sin observaciones adicionales.</p>}
                              {(p.revisiones??0)>0&&p.fecha_modificacion&&(
                                <p className="text-[11px] text-sky-700 mt-2">
                                  La empresa modificó esta propuesta el {new Date(p.fecha_modificacion).toLocaleString("es-CO",{dateStyle:"medium",timeStyle:"short"})}
                                  {(p.revisiones??0)>1?` (${p.revisiones} cambios desde que la envió)`:""}.
                                </p>
                              )}
                              <VersionesPropuesta propuestaId={p.id} version={(p.revisiones??0)+1} className="mt-1 -ml-2"/>
                              {p.estado==="rechazada"&&p.motivo_descarte&&<p className="text-[11px] text-muted-foreground mt-2">Elegiste otra propuesta por: {MOTIVOS_ELECCION.find(m=>m.clave===p.motivo_descarte)?.etiqueta??p.motivo_descarte}</p>}
                            </div>
                            <div className="flex flex-wrap items-center gap-2 sm:flex-shrink-0 sm:flex-col sm:items-end">
                              {userRole==="solicitante" && p.estado==="pendiente" && p.preaceptada_por_solicitante ? (
                                <>
                                  <span className="text-xs text-muted-foreground">Elegida, por confirmar</span>
                                  {p.confirmar_hasta && <span className="text-xs text-muted-foreground">Confirma hasta el {formatFechaColombia(p.confirmar_hasta)} (hora de Colombia) · versión {p.version_elegida}</span>}
                                  <Button variant="secondary" size="sm" onClick={()=>{void (async()=>{
                                    if(!(await pedirConfirmacion({titulo:"¿Retiras tu elección?",descripcion:"La propuesta vuelve a quedar pendiente y la importadora ya no podrá confirmarla.",confirmar:"Sí, retirar",irreversible:false})))return;
                                    await handleDecision(p.id,false);
                                  })().catch((e)=>setDecisionError(e instanceof Error?e.message:"No se pudo retirar la elección."));}}>Retirar elección</Button>
                                </>
                              ) : userRole==="solicitante" && p.estado==="pendiente"&&!hayPropuestaAceptada?(
                                <Button variant="primary" size="sm" onClick={()=>void aceptarPropuesta(p)}>Elegir</Button>
                              ):(
                                <span className="text-xs text-muted-foreground">Acción registrada</span>
                              )}
                                {relChat && <Button variant="ghost" size="sm" icon={<MessageSquare className="w-3.5 h-3.5"/>} onClick={()=>onOpenChat(relChat.id)}>Ir al chat</Button>}
                            </div>
                          </div>
                          {userRole==="solicitante" && <PreguntasPropuesta propuestaId={p.id} lado="comprador" editable={p.estado==="pendiente"}/>}
                        </div>
                      </Card>
                    );})}
                  </div>
                  </>
                )}
              </div>
            </div>
            <div className="w-60 xl:w-64 flex-shrink-0 hidden lg:block space-y-4">
              <Card padding="md"><h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-4">Línea de tiempo logística</h3><Timeline stages={quoteTimelineStages}/></Card>
              {contactAsesor?<Card padding="md">
                <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-3">Contacto de la importadora</h3>
                <div className="flex flex-col gap-3">
                  <div className="flex items-start gap-2.5"><Avatar initials={initialsFromName(contactAsesor.nombre||"IM")} size="md"/><div><p className="text-sm font-semibold">{contactAsesor.nombre||"Contacto de la importadora"}</p><p className="text-xs text-muted-foreground">Contacto de la propuesta</p></div></div>
                  <div className="flex flex-col gap-1.5">
                    <ContactBtn type="chat" size="sm" className="w-full justify-center" onClick={()=>openSmartContact({type:"chat",onOpenChat:()=>{if(relChat)onOpenChat(relChat.id);}})}/>
                  </div>
                </div>
              </Card>:<Card padding="md" className="border-dashed"><div className="py-4 text-center"><p className="text-xs text-muted-foreground">{hayConexion?"Sin contacto disponible":"El contacto de la importadora estará disponible después de la Conexión"}</p></div></Card>}
              {relChat&&<Card padding="md"><h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-3">Chat asociado</h3><p className="text-xs text-muted-foreground mb-3">{quote.importer}</p><Button variant="secondary" size="sm" fullWidth icon={<MessageSquare className="w-3.5 h-3.5"/>} onClick={()=>onOpenChat(relChat.id)}>Abrir chat</Button></Card>}
            </div>
          </div>
        </main>
      </div>
      {ventanaConfirmacion}
      <Modal open={Boolean(eligiendo)} onClose={()=>setEligiendo(null)} title="¿Qué te hizo elegir esta propuesta?">
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Elegiste la de <span className="font-medium text-foreground">{eligiendo?nombreEmpresa(eligiendo):""}</span>. Tu respuesta ayuda a las demás empresas a mejorar sus próximas propuestas; no ven quién ganó ni a qué precio.
          </p>
          <p className="text-sm text-muted-foreground">Elegir no significa pagar. El chat se habilita cuando la empresa también confirma.</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2" role="radiogroup" aria-label="Motivo de la elección">
            {MOTIVOS_ELECCION.map(m=>(
              <button
                key={m.clave}
                type="button"
                role="radio"
                aria-checked={motivoEleccion===m.clave}
                onClick={()=>setMotivoEleccion(m.clave)}
                className={clsx("rounded-xl border p-3 text-left transition-all",motivoEleccion===m.clave?"border-primary bg-primary/5":"border-border hover:border-primary/40")}
              >
                <p className="text-sm font-semibold">{m.etiqueta}</p>
                <p className="text-xs text-muted-foreground">{m.ayuda}</p>
              </button>
            ))}
          </div>
          <Textarea label="Detalle (opcional)" placeholder="Cuéntanos en una frase" value={motivoDetalle} maxLength={500} onChange={e=>setMotivoDetalle(e.target.value)}/>
          {decisionError&&<p role="alert" className="text-sm text-rose-700">{decisionError}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={()=>setEligiendo(null)}>Cancelar</Button>
            <Button variant="primary" disabled={!motivoEleccion} onClick={()=>{void confirmarEleccion();}}>Aceptar propuesta</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// RESPONSE DETAIL — contextual back navigation
// ─────────────────────────────────────────────────────────────────────────────

/** Revisión 9 dic (46): mientras Zarpi la revisa, el comprador sabe cuánto tarda. */
function AvisoRevision() {
  const { config } = usePlatformConfig();
  return (
    <Card padding="md" className="mb-5">
      <p className="font-semibold">Zarpi está revisando tu solicitud</p>
      <p className="text-sm text-muted-foreground">
        La revisión tarda hasta {diasHabiles(config.parametros_importacion.dias_revision_solicitud)}. Te avisamos en la app
        y por correo cuando esté publicada, o si le falta algo.
      </p>
    </Card>
  );
}
