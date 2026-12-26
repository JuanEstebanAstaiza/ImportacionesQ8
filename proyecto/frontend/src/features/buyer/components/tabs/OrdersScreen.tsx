
import { PropuestasJuntar } from "@apps/importaciones/features/ordenes/PropuestaJuntar";
import { usePuede } from "@shared/permisos/permisos";
import { ShoppingCart, ExternalLink, Layers } from "lucide-react";

import { Breadcrumb } from "@/components/navigation/Breadcrumb";

import { Avatar, Button, Card } from "@shared/ui/design-system";
import { resolveApiUrl } from "@/services/api-client";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { PendientesDeResena } from "@/features/resenas/PendientesDeResena";
import { EstadoOperacion } from "@apps/importaciones/features/ordenes/EstadoOperacion";

import { RUTA_RESTABLECER } from "@/app/rutas";

const RESET_PASSWORD_PATH = RUTA_RESTABLECER;
/** Producto de Tendencias que un visitante quiso cotizar antes de registrarse. */
const CLAVE_PREFILL_PENDIENTE = "zarpi:prefill-pendiente";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER } from "@shared/layout/AppHeader";

export function OrdersScreen({onViewOrder,sb,orders,importers,esCliente=true,onJuntar}:{onViewOrder:(id:string)=>void;sb:SidebarCtrl;orders:Order[];importers:Importer[];esCliente?:boolean;onJuntar?:()=>void}) {
  const puede=usePuede();
  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active="orders"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
          <div><Breadcrumb items={[{label:"Inicio",onClick:()=>sb.onNav(sb.navItems[0]?.key || "dashboard")},{label:"Operaciones"}]}/><div className="flex items-center justify-between gap-3 mt-3"><h1 className="text-xl font-semibold tracking-tight">Operaciones</h1>{!esCliente&&onJuntar&&puede("aceptar_cambios")&&<Button variant="secondary" size="sm" icon={<Layers className="w-3.5 h-3.5"/>} onClick={onJuntar}>Juntar operaciones</Button>}</div></div>
          {esCliente&&<PropuestasJuntar onJuntadas={onViewOrder}/>}
          <PendientesDeResena/>
          {orders.length===0 ? (
            <Card padding="lg" className="border-dashed"><div className="flex flex-col items-center text-center py-8 gap-2"><ShoppingCart className="w-10 h-10 text-muted-foreground/30"/><p className="font-medium">Sin operaciones</p><p className="text-sm text-muted-foreground">Aún no tienes operaciones activas.</p></div></Card>
          ) : (
          <div className="space-y-3">{orders.map(ord=>{const imp=importers.find(i=>i.id===ord.importerId);return(
            <Card key={ord.id} padding="md" className="hover:shadow-md transition-all">
              <div className="flex flex-col sm:flex-row sm:items-center gap-4">
                <div className="flex items-start gap-3 flex-1">
                  <Avatar
                    initials={imp?.initials || "NA"}
                    size="xl"
                    color={imp?.color || "bg-slate-500"}
                    src={imp?.logoUrl ? resolveApiUrl(imp.logoUrl) : undefined}
                    variant="logo"
                  />
                  <div>
                    <div className="flex items-center gap-2 flex-wrap"><span className="font-mono font-semibold">{ord.code}</span><EstadoOperacion order={ord}/></div>
                    <p className="text-sm font-medium mt-0.5">{ord.product}</p>
                    <p className="text-xs text-muted-foreground mt-0.5">{esCliente ? (imp?.name || "Empresa importadora") : (ord.cliente?.nombre || "Comprador")} · {ord.quantity}</p>
                    <div className="flex gap-4 mt-2 flex-wrap">{[["Valor",ord.totalValue],["Creada",ord.created],["Estimada",ord.estimated]].map(([k,v])=><div key={k}><span className="text-xs text-muted-foreground">{k}: </span><span className="text-xs font-semibold">{v}</span></div>)}</div>
                  </div>
                </div>
                <Button variant="secondary" size="sm" icon={<ExternalLink className="w-3 h-3"/>} onClick={()=>onViewOrder(ord.id)}>Ver detalle</Button>
              </div>
            </Card>
          );})}</div>
          )}
        </main>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// ORDER DETAIL
// ─────────────────────────────────────────────────────────────────────────────

