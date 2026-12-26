import { useEffect, useState } from "react";
import { CheckCircle2, ChevronLeft, ClipboardList, FileText, Pencil } from "lucide-react";

import { AppHeader } from "@shared/layout/AppHeader";
import { Sidebar } from "@shared/layout/Sidebar";
import { Breadcrumb } from "@/components/navigation/Breadcrumb";
import { Button, Card } from "@shared/ui/design-system";
import type { SidebarCtrl } from "@/types/portal";
import type { Quote } from "@/types/quote";
import { businessService, type BackendPropuesta, type CreatePropuestaPayload } from "@/services/business.service";
import { FormularioPropuesta } from "@apps/importaciones/features/propuestas/FormularioPropuesta";
import { leerPropuesta, type FormularioPropuesta as FormularioPropuestaDatos } from "@apps/importaciones/features/propuestas/calculo";
import { referenciaDe } from "@apps/importaciones/features/quotes/referencia";
import { textoCantidadPedida } from "@/utils/formatos";
import { usePuede } from "@shared/permisos/permisos";
import { VersionesPropuesta } from "@apps/importaciones/features/propuestas/VersionesPropuesta";
import { DetallePropuesta, TotalesPropuesta } from "@apps/importaciones/features/propuestas/DetallePropuesta";

function extractFirstNumber(value: string | null | undefined): number {
  const text = String(value || "");
  const match = text.match(/(-?\d+(?:[.,]\d+)?)/);
  if (!match) {
    return 0;
  }
  const parsed = Number.parseFloat(match[1].replace(",", "."));
  if (!Number.isFinite(parsed)) {
    return 0;
  }

  return Math.round(parsed);
}

export function CreateResponseScreen({quoteId,onBack,sb,quotes,onSubmitted,existingProposal,headerUser,companyName,clientName,onEditConditions}:{quoteId:string;onBack:()=>void;sb:SidebarCtrl;quotes:Quote[];onSubmitted?:()=>Promise<void>;existingProposal?:BackendPropuesta|null;headerUser:{name:string;company:string;initials:string};companyName:string;clientName?:string;onEditConditions?:()=>void}) {
  const quote=quotes.find(q=>q.id===quoteId) ?? null;

  // Abrir la solicitud es el "vista" de la bitácora; el backend solo cuenta la primera.
  useEffect(()=>{
    if(!quoteId)return;
    void businessService.markQuoteViewed(quoteId).catch(()=>undefined);
  },[quoteId]);
  const [submitted,setSubmitted]=useState(false);
  // Una propuesta enviada se abre para leerla; se edita solo al pulsar «Editar».
  const [editando,setEditando]=useState(false);
  const [submittedTitle,setSubmittedTitle]=useState("Propuesta enviada");
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");

  // Administradores y cotizadores envían; un borrador lo puede terminar cualquiera de los dos.
  const puede = usePuede();
  const esBorradorPendienteDeEnvio = existingProposal?.estado==="borrador";

  // No es lo mismo responder por primera vez que reescribir algo que el
  // comprador ya tiene delante: la pantalla se llamaba "Responder cotización"
  // en los dos casos, y parecía que se podía responder varias veces.
  const esPropuestaYaVista = existingProposal?.estado === "pendiente";
  const revisionesPrevias = existingProposal?.revisiones ?? 0;
  const tituloPantalla = esPropuestaYaVista ? "Editar mi propuesta" : "Nueva propuesta";
  // La propuesta con las cinco líneas se edita tal cual; a una de un formato
  // anterior (precio en USD) se le llenan las líneas y las fotos que no traía.
  const inicial = leerPropuesta(existingProposal?.condiciones_adicionales);
  const esFormatoAnterior = Boolean(existingProposal) && !inicial?.formulario.lineas;
  const textoEnviar = esPropuestaYaVista ? "Enviar versión nueva" : "Enviar propuesta";

  // Se guarda borrador de una propuesta nueva o de un borrador sin enviar (revisión 9 dic, 39).
  const puedeGuardarBorrador = !existingProposal || esBorradorPendienteDeEnvio;

  async function guardarBorrador(formulario:FormularioPropuestaDatos){
    if(!quote)return;
    try{
      setSaving(true);
      setError("");
      const payload:CreatePropuestaPayload = {cotizacion_id: quote.id, formulario};
      if(existingProposal?.id){
        await businessService.updateProposal(existingProposal.id, payload);
      }else{
        await businessService.createProposalDraft(payload);
      }
      setSubmittedTitle("Borrador guardado");
      if(onSubmitted){
        await onSubmitted();
      }
      setSubmitted(true);
    }catch(err){
      setError(err instanceof Error ? err.message : "No se pudo guardar el borrador.");
    }finally{
      setSaving(false);
    }
  }

  async function submit(formulario:FormularioPropuestaDatos){
    if(!quote){
      setError("No se encontró la cotización seleccionada.");
      return;
    }
    try{
      setSaving(true);
      setError("");
      const payload:CreatePropuestaPayload = {cotizacion_id: quote.id, formulario};

      if(existingProposal?.id){
        await businessService.updateProposal(existingProposal.id, payload);
        if(esBorradorPendienteDeEnvio){
          await businessService.sendProposal(existingProposal.id);
          setSubmittedTitle("Propuesta enviada");
        }else{
          setSubmittedTitle("Versión nueva enviada");
        }
      }else{
        await businessService.createProposal(payload);
        setSubmittedTitle("Propuesta enviada");
      }

      if(onSubmitted){
        await onSubmitted();
      }
      setSubmitted(true);
      setEditando(false);
    }catch(err){
      setError(err instanceof Error ? err.message : "No se pudo enviar la propuesta.");
    }finally{
      setSaving(false);
    }
  }
  const activeNav="imp-quotes";
  const yaEnviada = Boolean(existingProposal) && !esBorradorPendienteDeEnvio;
  if(quote&&existingProposal&&yaEnviada&&!editando){
    return <PropuestaEnviada
      propuesta={existingProposal} quote={quote} empresa={companyName} sb={sb} headerUser={headerUser} onBack={onBack}
      aviso={submitted?submittedTitle:""}
      onEditar={puede("propuestas")&&existingProposal.estado==="pendiente"&&!existingProposal.preaceptada_por_empresa
        ?()=>{setSubmitted(false);setError("");setEditando(true);}:undefined}/>;
  }
  if(!quote||!puede("propuestas")){
    return (
      <div className="flex h-screen bg-background overflow-hidden">
        <Sidebar {...sb} active={activeNav}/>
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
            <AppHeader user={headerUser} sb={sb}/>
          <main className="flex-1 flex items-center justify-center p-6">
            <Card padding="lg" className="max-w-md w-full text-center border-dashed">
              <ClipboardList className="w-10 h-10 text-muted-foreground/40 mx-auto mb-3"/>
              <p className="font-semibold">{quote?"Todavía no hay propuesta enviada":"Solicitud no disponible"}</p>
              <p className="text-sm text-muted-foreground mt-1">{quote?"La prepara alguien de tu equipo con el rol Cotizador o Administrador.":"Puede que ya no esté abierta o que no sea para tu empresa."}</p>
              <Button variant="secondary" className="mt-4" onClick={onBack}>Volver</Button>
            </Card>
          </main>
        </div>
      </div>
    );
  }
  if(submitted)return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active={activeNav}/>
      <div className="flex-1 flex flex-col"><AppHeader user={headerUser} sb={sb}/>
        <div className="flex-1 flex items-center justify-center"><div className="flex flex-col items-center gap-4 text-center max-w-sm">
          <div className="w-14 h-14 rounded-full bg-emerald-50 dark:!bg-accent/10 border border-emerald-200 flex items-center justify-center"><CheckCircle2 className="w-7 h-7 text-emerald-500 dark:text-accent"/></div>
          <div>
            <h2 className="text-lg font-semibold">{submittedTitle}</h2>
            <p className="text-sm text-muted-foreground mt-1">
              {submittedTitle==="Borrador guardado"
                ? "Guardamos tu borrador. El comprador todavía no lo ve. Tú o alguien de tu equipo pueden terminarlo y enviarlo después."
                : "El comprador verá tu propuesta en su solicitud. El chat se habilita cuando ambas partes confirman la propuesta elegida."}
            </p>
          </div>
          <div className="flex gap-2 flex-wrap justify-center">
            <Button variant="primary" onClick={onBack}>Volver</Button>
          </div>
        </div></div>
      </div>
    </div>
  );
  const cantidad = Number(String(quote.minQuantity ?? "").replace(",", ".")) || extractFirstNumber(quote.minQuantity) || 0;
  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active={activeNav}/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={headerUser} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <div className="mx-auto max-w-7xl">
          <div className="flex items-center gap-3 mb-1">
            <Button variant="ghost" size="sm" icon={<ChevronLeft className="w-3.5 h-3.5"/>} onClick={onBack}>Volver</Button>
          </div>
          <Breadcrumb items={[{label:"Solicitudes",onClick:onBack},{label:tituloPantalla}]}/>
          <h1 className="text-xl font-semibold mt-3">{tituloPantalla} · {quote.product}</h1>
          <p className="mb-4 mt-0.5 text-sm text-muted-foreground">
            {[clientName || (quote.deliveryCity ? `Comprador en ${quote.deliveryCity}` : "Comprador"), textoCantidadPedida(quote), quote.code, "formato único de Zarpi"].join(" · ")}
          </p>
          {existingProposal?.actualizacion_pedida_en&&(
            <div className="mb-4 p-3 rounded-lg border border-amber-200 bg-amber-50 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200 flex items-start gap-2">
              <FileText className="w-4 h-4 mt-0.5 flex-shrink-0"/>
              <span><strong>El comprador pidió un precio actualizado.</strong> Tu propuesta venció: revisa las líneas y envíala de nuevo.</span>
            </div>
          )}
          {esPropuestaYaVista&&(
            <div className="mb-4 p-3 rounded-lg border border-sky-200 bg-sky-50 text-sm text-sky-900 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-200 flex items-start gap-2">
              <FileText className="w-4 h-4 mt-0.5 flex-shrink-0"/>
              <span>
                No estás respondiendo de nuevo: estás <strong>enviando una versión nueva de tu propuesta</strong>.
                El comprador la ve como una nueva versión en la comparación y la anterior queda marcada como reemplazada.
                {revisionesPrevias>0&&<> Ya la has cambiado {revisionesPrevias===1?"una vez":`${revisionesPrevias} veces`}.</>}
                {existingProposal?.enviada_por&&<> Enviada por {existingProposal.enviada_por}.</>}
                {" "}Guardar también anula la aceptación que hubiera de cualquiera de las dos partes.
                {existingProposal && <VersionesPropuesta propuestaId={existingProposal.id} version={revisionesPrevias+1} className="mt-1 -ml-2"/>}
              </span>
            </div>
          )}
          {esFormatoAnterior&&(
            <div className="mb-4 p-3 rounded-lg border border-amber-200 bg-amber-50 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200 flex items-start gap-2">
              <FileText className="w-4 h-4 mt-0.5 flex-shrink-0"/>
              <span>Esta propuesta se hizo con el formulario anterior. Llena las cinco líneas del precio y sube las fotos: así el comprador la puede comparar con las demás.</span>
            </div>
          )}
          {esBorradorPendienteDeEnvio&&(
            <div className="mb-4 p-3 rounded-lg border border-amber-200 bg-amber-50 text-sm text-amber-900 dark:text-accent dark:!bg-accent/15 flex items-start gap-2">
              <FileText className="w-4 h-4 mt-0.5 flex-shrink-0"/>
              <span>Esta propuesta está guardada como borrador. Revisa las cifras y pulsa <strong>Enviar propuesta</strong>: hasta entonces el comprador no la ve.</span>
            </div>
          )}
          {/* La propuesta guardada puede llegar después de abrir la pantalla (al recargar): el formulario se rearma con ella. */}
          <FormularioPropuesta
            key={existingProposal?.id ?? "nueva"}
            cotizacion={{
              codigo: quote.code,
              producto: quote.product,
              cantidad,
              cantidadTexto: textoCantidadPedida(quote),
              presupuesto: quote.modoCantidad === "presupuesto" && quote.presupuestoMin && quote.presupuestoMax
                ? { desde: quote.presupuestoMin, hasta: quote.presupuestoMax } : null,
              cantidadPedida: existingProposal?.cantidad_pedida ?? null,
              referenciasExtra: quote.referenciasExtra ?? [],
              cliente: clientName,
              ciudad: quote.deliveryCity,
              referencia: referenciaDe(quote),
            }}
            empresa={companyName}
            inicial={inicial}
            textoEnviar={textoEnviar}
            guardando={saving}
            error={error}
            onEnviar={(f)=>{void submit(f);}}
            onCancelar={yaEnviada?()=>setEditando(false):onBack}
            onEditarCondiciones={puede("empresa")?onEditConditions:undefined}
            onGuardarBorrador={puedeGuardarBorrador?(f)=>{void guardarBorrador(f);}:undefined}
          />
          </div>
        </main>
      </div>
    </div>
  );
}

/** Estado de una propuesta enviada, del lado de la empresa. */
function estadoEnviada(p: BackendPropuesta): { texto: string; nota: string } {
  if (p.estado === "aceptada") return { texto: "Conectada", nota: "El comprador la eligió y la operación ya está creada." };
  if (p.estado === "rechazada") return { texto: "No elegida", nota: "Ya no se puede editar." };
  if (p.preaceptada_por_solicitante) return { texto: "Elegida, por confirmar", nota: "El comprador la eligió: ya no se puede editar." };
  return { texto: "Enviada", nota: "El comprador todavía no elige." };
}

/** La propuesta como la lee el comprador, sin formulario. */
function PropuestaEnviada({propuesta,quote,empresa,sb,headerUser,onBack,aviso,onEditar}:{propuesta:BackendPropuesta;quote:Quote;empresa:string;sb:SidebarCtrl;headerUser:{name:string;company:string;initials:string};onBack:()=>void;aviso:string;onEditar?:()=>void}) {
  const estado=estadoEnviada(propuesta);
  const version=(propuesta.revisiones??0)+1;
  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active="imp-quotes"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={headerUser} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto max-w-6xl">
            <Button variant="ghost" size="sm" icon={<ChevronLeft className="w-3.5 h-3.5"/>} onClick={onBack}>Volver</Button>
            <div className="mt-2"><Breadcrumb items={[{label:"Solicitudes",onClick:onBack},{label:"Mi propuesta"}]}/></div>
            <div className="mt-3 mb-4 flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h1 className="text-xl font-semibold">Mi propuesta</h1>
                <p className="text-sm text-muted-foreground">{quote.code} · {quote.product}{quote.deliveryCity?` · ${quote.deliveryCity}`:""}</p>
              </div>
              {onEditar&&(
                <div className="flex flex-col items-start gap-1 sm:items-end">
                  <Button variant="secondary" size="sm" icon={<Pencil className="w-3.5 h-3.5"/>} onClick={onEditar}>Editar</Button>
                  <p className="text-xs text-muted-foreground">{propuesta.preaceptada_por_solicitante
                    ? "Si cambias el precio, la elección se retira y el comprador vuelve a elegir."
                    : "Se puede editar hasta que confirmes la elección."}</p>
                </div>
              )}
            </div>
            {propuesta.actualizacion_pedida_en&&propuesta.estado==="pendiente"&&(
              <div className="mb-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                <FileText className="mt-0.5 h-4 w-4 flex-shrink-0"/>
                {propuesta.cantidad_pedida
                  ? <span><strong>El comprador pidió precio para {propuesta.cantidad_pedida.toLocaleString("es-CO")} unidades.</strong> Está fuera de tus escalones. Pulsa «Editar», cotiza esa cantidad y envíala: se actualiza esta misma propuesta.</span>
                  : <span><strong>El comprador pidió un precio actualizado.</strong> Tu propuesta venció y así no la puede elegir. Pulsa «Editar», revisa las líneas y envíala de nuevo.</span>}
              </div>
            )}
            {aviso&&(
              <div role="status" className="mb-4 flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200">
                <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0"/>
                <span><strong>{aviso}.</strong> El comprador ya la ve así en su solicitud.</span>
              </div>
            )}
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
              <div className="order-2 min-w-0 lg:order-1"><DetallePropuesta propuesta={propuesta} empresa={empresa} referencia={referenciaDe(quote)} lado="empresa"/></div>
              <div className="order-1 lg:order-2 lg:sticky lg:top-0">
                <Card padding="md">
                  <TotalesPropuesta propuesta={propuesta}/>
                  <div className="mt-3 space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
                    <p className="text-sm font-semibold text-foreground">{estado.texto}</p>
                    <p>{estado.nota}</p>
                    {propuesta.enviada_por&&<p>Enviada por {propuesta.enviada_por}</p>}
                    {version>1&&<VersionesPropuesta propuestaId={propuesta.id} version={version} className="-ml-2"/>}
                  </div>
                </Card>
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
