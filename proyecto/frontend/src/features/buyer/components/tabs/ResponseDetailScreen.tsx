import { UserRound, CheckCircle2, ShoppingCart, ExternalLink, MapPin, BadgeCheck, GitCompare, TrendingUp, MessageSquare } from "lucide-react";

import { Quote } from "@/types/quote";
import type { ResponseFrom } from "@/types/quote";
import { Importer } from "@/types/importer";
import { SidebarCtrl } from "@/types/portal";

import { Breadcrumb } from "@/components/navigation/Breadcrumb";

import type { LegalPage } from "@shared/legal/types";

import { Avatar, Badge, Button, Card, Timeline } from "@shared/ui/design-system";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { resolveApiUrl } from "@/services/api-client";

import { RUTA_RESTABLECER, type Screen } from "@/app/rutas";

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
import { inferLifecycleStageIndex, buildLifecycleTimeline } from "@apps/importaciones/features/ordenes/constants";
import type { Order } from "@/types/order";
import type { ChatConv } from "@/types/chat";
import type { QuoteResponse } from "@/types/response";
import { cantidadConUnidad } from "@/utils/formatos";
import { PreguntasPropuesta } from "@apps/importaciones/features/propuestas/PreguntasPropuesta";

function initialsFromName(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return words.length > 1 ? `${words[0][0]}${words[1][0]}`.toUpperCase() : (words[0] || "?").slice(0, 2).toUpperCase();
}

export function ResponseDetailScreen({responseId,from,fromQuoteId,onBack,onBackToQuote,onOpenChat,sb,responses,quotes,chats,importers,orders,onRefreshData}:{
  responseId:string;from:ResponseFrom;fromQuoteId?:string;
  onBack:()=>void;onBackToQuote:(id:string)=>void;onOpenChat:(id:string)=>void;sb:SidebarCtrl;responses:QuoteResponse[];quotes:Quote[];chats:ChatConv[];importers:Importer[];orders:Order[];onRefreshData?:()=>Promise<void>;
}) {
  const resp=responses.find(r=>r.id===responseId);
  const quote=resp ? quotes.find(q=>q.id===resp.quoteId) : undefined;
  if(!resp || !quote){
    return (
      <div className="flex h-screen bg-background overflow-hidden">
        <Sidebar {...sb} active="responses"/>
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden"><AppHeader user={USER} sb={sb}/><main className="flex-1 overflow-y-auto px-6 py-6"><Card padding="lg" className="border-dashed"><p className="text-sm text-muted-foreground text-center">Respuesta no disponible.</p></Card></main></div>
      </div>
    );
  }
  const imp=importers.find(i=>i.id===resp.importerId)||null;
  const relChat=chats.find(c=>c.importerId===resp.importerId&&(c.refId===resp.quoteId||c.type==="cotizacion"));
  const relatedOrder=orders.find((order)=>order.quoteCode===quote.code)||null;
  const acceptedByMe=resp.status==="resp-aceptada";
  const acceptedByAdvisor=acceptedByMe;
  const orderCreated=resp.status==="resp-aceptada" && orders.some((order)=>order.quoteCode===quote.code||order.id===quote.id);
  const responseLifecycleIndex = relatedOrder
    ? inferLifecycleStageIndex(relatedOrder.status || relatedOrder.history[relatedOrder.history.length - 1]?.estado)
    : (acceptedByMe || acceptedByAdvisor)
      ? 2
      : 1;
  const negotiationStages=buildLifecycleTimeline(responseLifecycleIndex);

  const companyName = imp?.name || "Empresa importadora";
  const importerLogo = imp?.logoUrl ? resolveApiUrl(imp.logoUrl) : "";
  const crumbs=from==="quote-detail"
    ?[{label:"Solicitudes",onClick:()=>onBackToQuote(fromQuoteId||quote.id)},{label:quote.code,onClick:()=>onBackToQuote(fromQuoteId||quote.id)},{label:`Propuesta — ${companyName}`}]
    :[{label:"Propuestas",onClick:onBack},{label:`Propuesta de ${companyName}`}];

  const compRows=[
    {label:"Precio objetivo",target:quote.targetPrice,offer:resp.price},
    {label:"Cantidad solicitada",target:cantidadConUnidad(quote.minQuantity,quote.unit),offer:resp.moq},
    {label:"Incoterm",target:quote.incoterm,offer:resp.incoterm},
    {label:"Plazo estimado",target:"No especificado",offer:resp.deliveryTime},
  ];

  if(orderCreated){
    return (
      <div className="flex h-screen bg-background overflow-hidden">
        <Sidebar {...sb} active={from==="quote-detail"?"quotes":"responses"}/>
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          <AppHeader user={USER} sb={sb}/>
          <div className="flex-1 flex items-center justify-center p-6">
            <div className="flex flex-col items-center text-center gap-5 max-w-sm">
              <div className="w-16 h-16 rounded-full bg-emerald-50 border-2 border-emerald-200 flex items-center justify-center"><CheckCircle2 className="w-8 h-8 text-emerald-500"/></div>
              <div>
                <h2 className="text-lg font-semibold">¡Operación creada!</h2>
                <p className="text-sm text-muted-foreground mt-2 leading-relaxed">Ambas partes aceptaron. La respuesta fue <span className="font-medium text-emerald-600">Seleccionada</span> y las demás propuestas quedaron <span className="font-medium text-slate-500">Canceladas</span>.</p>
              </div>
              <div className="flex gap-2 flex-wrap justify-center">
                <Button variant="secondary" onClick={onBack}>Volver</Button>
                <Button variant="primary" icon={<ShoppingCart className="w-4 h-4"/>} onClick={()=>sb.onNav("orders")}>Ir a la operación</Button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active={from==="quote-detail"?"quotes":"responses"}/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <Breadcrumb items={[{label:"Inicio",onClick:onBack},...crumbs]}/>
          <Card padding="md" className="mt-4 mb-5">
            <div className="flex flex-col sm:flex-row sm:items-center gap-4">
              <div className="flex items-center gap-4 flex-1">
                <Avatar initials={imp?.initials || "IM"} size="2xl" color={imp?.color || "bg-slate-600"} src={importerLogo||undefined} variant="logo"/>
                <div>
                  <div className="flex items-center gap-2 flex-wrap"><h1 className="text-lg font-semibold">{companyName}</h1>{imp?.verified&&<span className="inline-flex items-center gap-1 px-2 py-0.5 bg-emerald-50 text-emerald-700 rounded-md text-xs font-medium"><BadgeCheck className="w-3 h-3"/>Verificada</span>}<Badge variant={resp.status}/></div>
                  <p className="text-sm text-muted-foreground mt-0.5">{imp?.specialty || "Especialidad no disponible"}</p>
                  <div className="flex items-center gap-4 mt-1.5 flex-wrap"><div className="flex items-center gap-1 text-muted-foreground"><MapPin className="w-3.5 h-3.5"/><span className="text-xs">{imp?.country || "N/A"}</span></div></div>
                </div>
              </div>
              <p className="text-xs text-muted-foreground">Solicitud: <span className="font-mono font-medium text-foreground">{quote.code}</span></p>
            </div>
          </Card>
          <div className="flex flex-col lg:flex-row gap-5 items-start">
            <div className="flex-1 min-w-0 space-y-5">
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><UserRound className="w-4 h-4 text-primary"/>Importadora</h3>
                <div className="flex items-start gap-3 mb-4"><Avatar initials={imp?.initials || initialsFromName(companyName)} size="xl" color={imp?.color || "bg-slate-600"} src={importerLogo||undefined} variant="logo"/><div><p className="font-semibold">{imp?.name || "Empresa importadora"}</p><p className="text-xs text-muted-foreground mt-0.5">{imp?.specialty || "Especialidad no disponible"}</p></div></div>
                <p className="text-xs text-muted-foreground">El contacto se habilita cuando la empresa confirma la propuesta elegida.</p>
              </Card>
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><TrendingUp className="w-4 h-4 text-primary"/>Oferta comercial</h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-4">{[["Total ofrecido",resp.price],["Cantidad",resp.moq],["Plazo",resp.deliveryTime],["Incoterm",resp.incoterm]].map(([k,v])=><div key={k}><p className="text-xs text-muted-foreground">{k}</p><p className="text-sm font-semibold mt-0.5">{v}</p></div>)}<div className="col-span-2 sm:col-span-3"><p className="text-xs text-muted-foreground">Observaciones</p><p className="text-sm mt-0.5 leading-relaxed">{resp.observations}</p></div></div>
                <PreguntasPropuesta propuestaId={resp.id} lado="comprador" editable={resp.status==="resp-nueva"||resp.status==="resp-vista"}/>
              </Card>
              <Card padding="md"><h3 className="text-sm font-semibold mb-4 flex items-center gap-2"><GitCompare className="w-4 h-4 text-primary"/>Objetivo vs propuesta</h3>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] text-sm"><thead><tr className="border-b border-border">{["Criterio","Tu objetivo","Propuesta"].map(h=><th key={h} className="text-left text-xs font-semibold text-muted-foreground uppercase tracking-wide pb-2 pr-4">{h}</th>)}</tr></thead>
                  <tbody className="divide-y divide-border/60">{compRows.map(row=>(
                    <tr key={row.label} className="hover:bg-muted/30 transition-colors">
                      <td className="py-2.5 text-muted-foreground pr-4">{row.label}</td><td className="py-2.5 font-medium pr-4">{row.target}</td><td className="py-2.5 font-medium pr-4">{row.offer}</td>
                    </tr>
                  ))}</tbody></table>
                </div>
              </Card>
            </div>
            <div className="w-full lg:w-64 flex-shrink-0 space-y-4">
              {/* Negotiation timeline */}
              <Card padding="md">
                <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-4">Flujo de ciclo de vida</h3>
                <Timeline stages={negotiationStages}/>
              </Card>
              {/* Accept actions */}
              <Card padding="md">
                <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-3">Acciones</h3>
                {acceptedByMe&&!orderCreated&&(
                  <div className="mb-3 flex items-center gap-2 p-2.5 bg-emerald-50 border border-emerald-200 rounded-lg">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0"/>
                    <p className="text-xs text-emerald-700">Has elegido la propuesta. Esperando a la importadora…</p>
                  </div>
                )}
                <div className="flex flex-col gap-2">
                  {!acceptedByMe
                    ?<Button variant="primary" fullWidth icon={<CheckCircle2 className="w-4 h-4"/>} onClick={()=>onBackToQuote(resp.quoteId)}>Elegir propuesta</Button>
                    :<Button variant="secondary" fullWidth icon={<CheckCircle2 className="w-4 h-4 text-emerald-600"/>} disabled>Propuesta aceptada</Button>
                  }
                  <div className="pt-2 border-t border-border flex flex-col gap-1.5">
                    <Button variant="ghost" fullWidth icon={<ExternalLink className="w-3.5 h-3.5"/>} className="text-primary hover:text-blue-700 hover:bg-primary/5" onClick={()=>onBackToQuote(resp.quoteId)}>Ver solicitud</Button>
                    {relChat&&<Button variant="ghost" fullWidth icon={<MessageSquare className="w-3.5 h-3.5"/>} className="text-foreground hover:bg-muted" onClick={()=>onOpenChat(relChat.id)}>Ver chat</Button>}
                  </div>
                </div>
              </Card>
              <Card padding="md"><div className="space-y-2">{[["Empresa",companyName],["Miembro desde",imp?.memberSince || "N/D"],["Operaciones entregadas",imp?.projects ? String(imp.projects) : "Sin operaciones todavía"]].map(([k,v])=><div key={k} className="flex justify-between gap-2"><span className="text-xs text-muted-foreground">{k}</span><span className="text-xs font-medium text-right">{v}</span></div>)}</div></Card>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// RESPONSES SCREEN
// ─────────────────────────────────────────────────────────────────────────────

