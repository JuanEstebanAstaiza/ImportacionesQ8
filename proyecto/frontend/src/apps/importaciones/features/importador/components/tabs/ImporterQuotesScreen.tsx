import { useEffect, useState } from "react";
import { Eye, CheckCircle2, Search, X, Send, Users } from "lucide-react";
import { clsx } from "clsx";

import { Quote } from "@/types/quote";

import { SidebarCtrl } from "@/types/portal";

import { Breadcrumb } from "@/components/navigation/Breadcrumb";


import { ModalRechazoCotizacion } from "@apps/importaciones/features/importador/RechazarCotizacion";

import { Avatar, Badge, Button, Card, Input } from "@shared/ui/design-system";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { type BackendPropuesta } from "@/services/business.service";

import { leerPropuesta, pesos as pesosCop } from "@apps/importaciones/features/propuestas/calculo";

import { RUTA_RESTABLECER } from "@/app/rutas";

const RESET_PASSWORD_PATH = RUTA_RESTABLECER;
/** Producto de Tendencias que un visitante quiso cotizar antes de registrarse. */
const CLAVE_PREFILL_PENDIENTE = "zarpi:prefill-pendiente";
import { Modal } from "@shared/ui/kit/Modal";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER_IMPORTADORA } from "@shared/layout/AppHeader";
import { AdvisorQuoteDetailModal } from "@/features/advisor/components/tabs/AdvisorQuoteDetailModal";
import type { CompanyAdvisor } from "@/types/portal";
import type { ChatConv } from "@/types/chat";
import { VerComo } from "@shared/videos/TarjetaVideo";
import { cupoDe } from "@apps/importaciones/features/propuestas/cupo";
import { textoResumenComprador } from "@apps/importaciones/features/importador/resumenComprador";
import { tomarSolicitudPorAbrir } from "@apps/importaciones/features/importador/abrirSolicitud";
import { useConfirmarPropuesta } from "@apps/importaciones/features/propuestas/useConfirmarPropuesta";
import { usePuede } from "@shared/permisos/permisos";
import { formatFechaColombia } from "@/utils/format";
import { parseBackendDate } from "@/utils/date";

/** Estados en los que la solicitud todavía recibe propuestas. */
const SE_COTIZA=new Set(["created","directed","open","responses"]);

/** «Vence en 5 días» mientras se puede cotizar; «Venció el 10 de dic» después. */
function textoPlazo(q:Quote):string{
  if(!q.fechaLimitePropuestas)return "";
  const limite=parseBackendDate(q.fechaLimitePropuestas);
  const dias=Math.ceil((limite.getTime()-Date.now())/86_400_000);
  if(dias<=0)return `Venció el ${limite.toLocaleDateString("es-CO",{timeZone:"America/Bogota",day:"numeric",month:"short"})}`;
  if(!SE_COTIZA.has(q.status))return "";
  return dias===1?"Vence en menos de un día":`Vence en ${dias} días`;
}

export function ImporterQuotesScreen({sb,onRespond,quotes,advisors,chats,onOpenChat,onAssignAdvisor,proposalsByQuoteId,onConfirmProposal,onRechazada}:{sb:SidebarCtrl;onRespond:(id:string)=>void;quotes:Quote[];advisors:CompanyAdvisor[];chats:ChatConv[];onOpenChat:(conversationId:string)=>void;onAssignAdvisor:(quoteId:string,advisorId:string|null)=>Promise<void>;proposalsByQuoteId:Record<string,BackendPropuesta>;onConfirmProposal:(propuestaId:string,cuentaId?:string)=>Promise<void>;onRechazada:()=>Promise<void>}) {
  const puede=usePuede();
  const [filter,setFilter]=useState("todas");
  const [rechazando,setRechazando]=useState<Quote|null>(null);
  const [search,setSearch]=useState("");
  const [detalle,setDetalle]=useState<Quote|null>(null);
  // Desde el panel se abre la solicitud que se tocó, no la lista general.
  useEffect(()=>{
    if(quotes.length===0)return;
    const id=tomarSolicitudPorAbrir();
    const elegida=id?quotes.find(q=>q.id===id):undefined;
    if(elegida)setDetalle(elegida);
  },[quotes]);
  const [asignando,setAsignando]=useState<Quote|null>(null);
  const [mensaje,setMensaje]=useState("");
  const {ventana:ventanaConfirmacion,confirmando,confirmar:confirmarPropuesta}=useConfirmarPropuesta(onConfirmProposal);
  // I1 sin botón de chat: la conversación existe solo desde la Conexión y se abre desde Chats u Operaciones.
  void chats; void onOpenChat;

  // El comprador eligió y falta la confirmación de la empresa; todavía no hay Conexión.
  const esperandoConfirmacion=quotes.filter((q)=>{
    const p=proposalsByQuoteId[q.id];
    return p&&p.estado==="pendiente"&&p.preaceptada_por_solicitante&&!p.preaceptada_por_empresa;
  });

  async function confirmar(quote:Quote){
    const propuesta=proposalsByQuoteId[quote.id];
    if(!propuesta)return;
    setMensaje("");
    if(await confirmarPropuesta(propuesta.id)){
      setMensaje(`Confirmaste la propuesta de ${quote.product}. La operación ya está creada y el comprador recibió el aviso para pagar el anticipo.`);
    }
  }

  async function asignar(quote:Quote,advisorId:string|null){
    try{
      await onAssignAdvisor(quote.id,advisorId);
      setMensaje(advisorId?"Listo: le avisamos a quien lleva la solicitud.":"La solicitud quedó sin una persona a cargo.");
    }catch(err){
      setMensaje(err instanceof Error?err.message:"No se pudo asignar la solicitud.");
    }finally{
      setAsignando(null);
    }
  }
  const tabs=["todas","disponibles","asignadas","respondidas","vencidas","abiertas","dirigidas"];
  const filtered=quotes.filter(q=>{
    const ms=!search||[q.product,q.code,q.importer].some(v=>v.toLowerCase().includes(search.toLowerCase()));
    const mf=filter==="todas"||
      (filter==="dirigidas"&&q.mode==="Dirigida")||
      (filter==="abiertas"&&q.mode==="Abierta")||
      (filter==="disponibles"&&(q.status==="created"||q.status==="open"))||
      (filter==="asignadas"&&q.status==="directed")||
      (filter==="respondidas"&&(q.status==="responses"||q.status==="accepted"||q.status==="active-order"))||
      (filter==="vencidas"&&q.status==="expired");
    return ms&&mf;
  }).sort((a,b)=>{
    // I1: primero lo que vence antes (sin plazo, al final).
    const fa=a.fechaLimitePropuestas?Date.parse(a.fechaLimitePropuestas):Infinity;
    const fb=b.fechaLimitePropuestas?Date.parse(b.fechaLimitePropuestas):Infinity;
    return fa-fb;
  });
  const enviadaPropia=(q:Quote)=>{const p=proposalsByQuoteId[q.id];return Boolean(p&&p.estado!=="borrador");};
  const contadores=[
    ["Por cotizar",quotes.filter(q=>["created","directed","open"].includes(q.status)&&!enviadaPropia(q)).length],
    ["Propuestas enviadas",quotes.filter(enviadaPropia).length],
    ["Vencidas",quotes.filter(q=>q.status==="expired").length],
  ] as const;
  return (
    <div className="flex h-screen bg-background overflow-hidden">
      {ventanaConfirmacion}
      <Sidebar {...sb} active="imp-quotes"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER_IMPORTADORA} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6 space-y-5">
          <div>
            <Breadcrumb items={[{label:"Inicio",onClick:()=>sb.onNav("imp-dashboard")},{label:"Solicitudes"}]}/>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1"><h1 className="text-xl font-semibold">Solicitudes recibidas</h1><VerComo lugar="operar_importadora"/></div>
          </div>

          {esperandoConfirmacion.length>0&&(
            <Card padding="none" className="border-amber-300">
              <div className="px-5 py-3 border-b border-amber-200 bg-amber-50 dark:!bg-accent/10">
                <p className="font-semibold text-sm text-amber-900 dark:!text-accent">Esperan tu confirmación</p>
                <p className="text-xs text-amber-800 dark:!text-accent mt-0.5">
                  {puede("confirmar_eleccion")?"El comprador eligió tu propuesta. Revísala y confirma para abrir la conexión.":"El comprador eligió tu propuesta. Falta que un administrador de tu empresa la confirme."}
                </p>
              </div>
              <div className="divide-y divide-border">
                {esperandoConfirmacion.map((q)=>{
                  const propuesta=proposalsByQuoteId[q.id];
                  return (
                    <div key={q.id} className="flex items-center gap-3 px-5 py-3 flex-wrap">
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">{q.product}</p>
                        {leerPropuesta(propuesta.condiciones_adicionales)?.cantidad_del_comprador&&(
                          <p className="text-xs font-medium">{leerPropuesta(propuesta.condiciones_adicionales)!.cantidades_del_comprador ? "Ajustó las cantidades" : `Pidió ${leerPropuesta(propuesta.condiciones_adicionales)!.cantidad_del_comprador!.toLocaleString("es-CO")} unidades`}: confirma la cantidad.</p>
                        )}
                        <p className="text-xs text-muted-foreground">
                          {q.code} · {leerPropuesta(propuesta.condiciones_adicionales) ? `${pesosCop(leerPropuesta(propuesta.condiciones_adicionales)!.totales.unitario_cop)} c/u · total ${pesosCop(leerPropuesta(propuesta.condiciones_adicionales)!.totales.total_cop)}` : `US$${propuesta.precio_ofrecido_usd}`} · {propuesta.tiempo_estimado_entrega}
                        </p>
                        {propuesta.confirmar_hasta&&(
                          <p className="text-xs font-medium text-amber-800 dark:!text-accent">Confirma antes del {formatFechaColombia(propuesta.confirmar_hasta)}; si no, la elección se cancela sola.</p>
                        )}
                      </div>
                      <Button variant="secondary" size="sm" onClick={()=>setDetalle(q)}>Ver propuesta y preguntas</Button>
                      {puede("confirmar_eleccion")&&<Button variant="primary" size="sm" icon={<CheckCircle2 className="w-3.5 h-3.5"/>}
                        loading={confirmando===propuesta.id}
                        onClick={()=>{void confirmar(q);}}>
                        Confirmar y crear operación
                      </Button>}
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
          <div className="grid grid-cols-3 gap-3 max-w-xl">
            {contadores.map(([etiqueta,valor])=>(
              <Card key={etiqueta} padding="sm"><p className="text-xs text-muted-foreground">{etiqueta}</p><p className="text-lg font-semibold">{valor}</p></Card>
            ))}
          </div>
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <div className="flex gap-1 flex-wrap">
              {tabs.map(t=>
                <button key={t}
                  onClick={()=>setFilter(t)}
                  className={clsx("px-3 py-1.5 text-xs font-medium rounded-lg capitalize transition-colors",filter===t?"bg-primary dark:bg-accent text-white dark:text-black":"border hover:bg-primary/20 dark:hover:bg-accent/20 hover:text-primary dark:hover:text-accent hover:!border-primary/40 dark:hover:!border-accent/40")}>{t}
                </button>
              )}
            </div>
            <div className="w-64"><Input placeholder="Buscar…" value={search} onChange={e=>setSearch(e.target.value)} prefix={<Search className="w-4 h-4"/>}/></div>
          </div>
          <Card padding="none">
            <table className="w-full text-sm">
              {/* En celular cada solicitud va en bloque: el estado y los botones no caben al lado. */}
              <thead className="hidden sm:table-header-group">
                <tr className="border-b border-border text-xs text-muted-foreground uppercase tracking-wide">
                  <th className="text-left px-5 py-3 font-medium">Solicitud</th>
                  <th className="text-left px-3 py-3 font-medium hidden md:table-cell">Modalidad</th>
                  <th className="text-left px-3 py-3 font-medium hidden sm:table-cell">Fecha</th>
                  <th className="text-left px-3 py-3 font-medium">Estado</th>
                  <th className="text-right px-5 py-3 font-medium">Acciones</th>
                </tr>
              </thead>
              <tbody className="block divide-y divide-border sm:table-row-group">
                {filtered.map(q=>(
                  <tr key={q.id} className="flex flex-wrap items-center justify-between sm:table-row hover:bg-muted/30 dark:hover:!bg-accent/10 transition-colors">
                    <td className="w-full px-5 pt-3 sm:w-auto sm:pb-3">
                      <p className="font-medium truncate max-w-[260px] sm:max-w-[200px]">{q.product}</p>
                      <p className="text-xs text-muted-foreground">{q.code}{cupoDe(q)&&!cupoDe(q)!.lleno?` · quedan ${cupoDe(q)!.quedan} de ${cupoDe(q)!.tope} cupos`:""}</p>
                      {!enviadaPropia(q)&&textoPlazo(q)&&<p className="text-xs font-medium text-muted-foreground">{textoPlazo(q)}</p>}
                      {proposalsByQuoteId[q.id]?.actualizacion_pedida_en&&proposalsByQuoteId[q.id].estado==="pendiente"&&<p className="text-xs font-medium text-amber-800 dark:text-amber-200">Tu propuesta venció: el comprador pidió el precio actualizado.</p>}
                      {textoResumenComprador(q)&&<p className="text-xs text-muted-foreground truncate max-w-[260px]" title="Quién pide (sin su nombre ni contacto)">{textoResumenComprador(q)}</p>}
                    </td>
                    <td className="px-3 py-3 hidden md:table-cell"><span className={clsx("px-2 py-0.5 text-xs rounded-md font-medium dark:!bg-accent/10 dark:!text-accent",q.mode==="Dirigida"?"bg-blue-50 text-blue-700":"bg-orange-50 text-orange-700")}>{q.mode}</span></td>
                    <td className="px-3 py-3 text-xs text-muted-foreground hidden sm:table-cell">{q.date}</td>
                    <td className="py-3 pl-5 sm:px-3">{esperandoConfirmacion.includes(q)?<Badge variant="warning" label="Elegida, por confirmar"/>:q.operacionCerrada?<Badge variant="success" label="Cerrada"/>:<Badge variant={q.status}/>}</td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <Button variant="ghost" size="sm" className="dark:border dark:border-accent/80 dark:bg-accent/10 dark:text-accent dark:hover:bg-accent/20" icon={<Eye className="w-3.5 h-3.5"/>} title="Ver detalle" onClick={()=>setDetalle(q)}/>
                        {puede("empresa")&&<Button variant="ghost" size="sm" className="dark:border dark:border-accent/80 dark:bg-accent/10 dark:text-accent dark:hover:bg-accent/20" icon={<Users className="w-3.5 h-3.5"/>} title="Asignar a alguien del equipo" onClick={()=>setAsignando(q)}/>}
                        {puede("propuestas")&&(q.status === "created" || q.status === "directed" || q.status === "open")&&<Button variant="ghost" size="sm" className="dark:border dark:border-accent/80 dark:bg-accent/10 dark:text-accent dark:hover:bg-accent/20" icon={<X className="w-3.5 h-3.5"/>} title="No voy a cotizar" onClick={()=>setRechazando(q)}/>}
                        {/* Sin plazo ni propuesta propia no hay nada que cotizar: solo se consulta. */}
                        {puede("propuestas")&&!enviadaPropia(q)&&!SE_COTIZA.has(q.status)&&<Button variant="secondary" size="sm" onClick={()=>setDetalle(q)}>Ver</Button>}
                        {!puede("propuestas")&&enviadaPropia(q)&&<Button variant="secondary" size="sm" onClick={()=>onRespond(q.id)}>Ver propuesta</Button>}
                        {puede("propuestas")&&(enviadaPropia(q)||SE_COTIZA.has(q.status))&&(()=>{
                          // Con el cupo lleno ya no se envía: solo puede seguir quien ya envió la suya.
                          const cupo=cupoDe(q);
                          const propia=proposalsByQuoteId[q.id];
                          const bloqueada=Boolean(cupo?.lleno && !(propia && propia.estado!=="borrador"));
                          return <Button variant="primary" size="sm" icon={<Send className="w-3.5 h-3.5"/>} disabled={bloqueada} title={bloqueada?"Cupo lleno: ya llegaron las propuestas que pidió el comprador":undefined} onClick={()=>onRespond(q.id)}>{bloqueada?"Cupo lleno":propia&&propia.estado!=="borrador"?"Ver propuesta":"Cotizar"}</Button>;
                        })()}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {filtered.length===0&&<div className="py-12 text-center text-sm text-muted-foreground">No hay solicitudes para este filtro.</div>}
            <ModalRechazoCotizacion cotizacion={rechazando} onCerrar={()=>setRechazando(null)} onRechazada={onRechazada}/>
          </Card>
          {mensaje&&<div className="p-3 rounded-lg border border-border bg-muted/40 text-sm">{mensaje}</div>}
        </main>
      </div>
      <AdvisorQuoteDetailModal
        quote={detalle}
        open={Boolean(detalle)}
        onClose={()=>setDetalle(null)}
        proposal={detalle ? proposalsByQuoteId[detalle.id] : undefined}
        onConfirmProposal={onConfirmProposal}
        onProposalDeclined={onRechazada}
        onActualizarPrecio={detalle ? ()=>{const id=detalle.id;setDetalle(null);onRespond(id);} : undefined}
      />
      <Modal open={Boolean(asignando)} onClose={()=>setAsignando(null)} title="Asignar a alguien del equipo">
        <p className="text-sm text-muted-foreground mb-4">
          Es quien la lleva y recibe los avisos. El resto del equipo la sigue viendo según su rol.
        </p>
        <div className="space-y-2">
          {advisors.filter((a)=>a.status==="activo").map((a)=>(
            <button key={a.id} type="button" onClick={()=>{if(asignando) void asignar(asignando,a.id);}}
              className="w-full flex items-center gap-3 rounded-lg border border-border px-3 py-2 text-left hover:border-primary/40 hover:bg-muted/40 transition-colors">
              <Avatar initials={a.initials} size="sm" color={a.color}/>
              <div className="min-w-0"><p className="text-sm font-medium truncate">{a.name}</p><p className="text-xs text-muted-foreground truncate">{a.email}</p></div>
            </button>
          ))}
          {advisors.filter((a)=>a.status==="activo").length===0&&(
            <p className="text-sm text-muted-foreground">No hay más personas activas en tu equipo.</p>
          )}
        </div>
        <div className="mt-4 pt-3 border-t border-border">
          <Button variant="secondary" size="sm" fullWidth onClick={()=>{if(asignando) void asignar(asignando,null);}}>
            Dejar sin persona a cargo
          </Button>
        </div>
      </Modal>
    </div>
  );
}

