import { Anchor, CheckCircle, ClipboardList, Factory, FileCheck2, Handshake, Scale, Send, Ship, Warehouse } from "lucide-react";
import type { TimelineStage } from "@/types/design-system";

// Las etapas del documento «Flujos en pantallas», de la solicitud al cierre con factura.
export const ORDER_LIFECYCLE_STEPS=[
  {key:"solicitud_publicada",label:"Solicitud publicada",icon:<Send className="w-3.5 h-3.5"/>},
  {key:"propuestas_recibidas",label:"Propuestas recibidas",icon:<ClipboardList className="w-3.5 h-3.5"/>},
  {key:"elegida_por_confirmar",label:"Elegida, por confirmar",icon:<Scale className="w-3.5 h-3.5"/>},
  {key:"conectada",label:"Conectada · anticipo",icon:<Handshake className="w-3.5 h-3.5"/>},
  {key:"en_produccion",label:"En producción",icon:<Factory className="w-3.5 h-3.5"/>},
  {key:"en_transito",label:"En tránsito",icon:<Ship className="w-3.5 h-3.5"/>},
  {key:"en_aduana",label:"En aduana",icon:<Anchor className="w-3.5 h-3.5"/>},
  {key:"en_bodega",label:"En bodega / En ruta",icon:<Warehouse className="w-3.5 h-3.5"/>},
  {key:"entregado",label:"Entregado · por facturar",icon:<CheckCircle className="w-3.5 h-3.5"/>},
  {key:"cerrada",label:"Cerrada",icon:<FileCheck2 className="w-3.5 h-3.5"/>},
];

// Los estados REALES de una orden en el backend (`EstadoOrden`), en el orden en
// que ocurren. La línea de tiempo de arriba es una vista comercial más detallada
// del ciclo completo (incluye pasos previos a la orden y un "en ruta" que el
// backend no distingue); usar sus claves para escribir era el motivo de que
// actualizar el estado no hiciera nada: el backend las rechazaba por inválidas.
// La orden nace esperando el anticipo; pasa a producción cuando la empresa
// confirma el comprobante (o, con los pagos apagados, cuando marca la etapa).
// «Entregado» queda por facturar: se cierra desde la tarjeta «Factura de la operación».
// `accion` es el texto del botón que lleva a ese estado.
export const ORDER_STATES:ReadonlyArray<{key:string;label:string;accion?:string}>=[
  {key:"cotizacion_aceptada",     label:"Anticipo pendiente"},
  {key:"en_produccion",           label:"En producción"},
  {key:"transito_internacional",  label:"En tránsito"},
  {key:"aduana_nacionalizacion",  label:"En aduana"},
  {key:"bodega_local",            label:"En bodega / En ruta"},
  {key:"entregado",               label:"Entregado · por facturar", accion:"Entregado"},
  {key:"cerrada",                 label:"Cerrada"},
];

export const ORDER_DOCUMENT_LABELS:Record<string,string>={
  factura_proforma:"Factura proforma",
  factura_comercial:"Factura comercial",
  packing_list:"Packing list",
  comprobante_pago:"Comprobante de pago",
  otro:"Documento",
};

export function orderDocumentTypeLabel(tipo:string|undefined|null):string{
  return ORDER_DOCUMENT_LABELS[String(tipo||"")]||"Documento";
}

export function orderStateLabel(key:string|undefined|null):string{
  // Fuera de la secuencia: el admin la anula al aprobar una recreación.
  if(String(key||"")==="cancelada")return "Cancelada";
  const found=ORDER_STATES.find((s)=>s.key===String(key||""));
  return found?found.label:(key?String(key):"Sin estado");
}

/** En el historial cada estado es un hecho: el primero es la Conexión, no «Anticipo pendiente». */
export function orderEventLabel(key:string|undefined|null):string{
  if(String(key||"")==="cotizacion_aceptada")return "Conexión · orden generada";
  return orderStateLabel(key);
}

export function nextOrderState(current:string|undefined|null):{key:string;label:string}|null{
  const index=ORDER_STATES.findIndex((s)=>s.key===String(current||""));
  if(index<0||index>=ORDER_STATES.length-1)return null;
  const next=ORDER_STATES[index+1];
  return {key:next.key,label:next.accion??next.label};
}

export function inferLifecycleStageIndex(rawState:string|undefined|null):number{
  const normalized=String(rawState||"").trim().toLowerCase();
  if(!normalized)return 0;
  if(normalized.includes("cerrad"))return 9;
  if(normalized.includes("entreg"))return 8;
  if(normalized.includes("ruta")||normalized.includes("bodega"))return 7;
  if(normalized.includes("aduan"))return 6;
  if(normalized.includes("transit")||normalized.includes("enviad"))return 5;
  if(normalized.includes("produ")||normalized.includes("proceso"))return 4;
  if(normalized.includes("orden")||normalized.includes("cotizacion_aceptada")||normalized.includes("cotización aceptada")||normalized.includes("conectad"))return 3;
  if(normalized.includes("negoci")||normalized.includes("elegid"))return 2;
  if(normalized.includes("respond")||normalized.includes("propuesta")||normalized.includes("respuesta"))return 1;
  return 0;
}

export function buildLifecycleTimeline(currentStageIndex:number):TimelineStage[]{
  const bounded=Math.max(0,Math.min(ORDER_LIFECYCLE_STEPS.length-1,currentStageIndex));
  return ORDER_LIFECYCLE_STEPS.map((step,index)=>({
    label:step.label,
    icon:step.icon,
    // «Cerrada» es el final: no queda «en curso».
    status:index<bounded||bounded===ORDER_LIFECYCLE_STEPS.length-1?"done":index===bounded?"current":"pending",
  }));
}
