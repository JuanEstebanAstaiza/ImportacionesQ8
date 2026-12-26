import { Building2, ChevronRight, FileText, Users } from "lucide-react";
import { pedirAbrirSolicitud } from "@apps/importaciones/features/importador/abrirSolicitud";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER_IMPORTADORA } from "@shared/layout/AppHeader";
import { Breadcrumb } from "@/components/navigation/Breadcrumb";
import { Badge, Button, Card } from "@shared/ui/design-system";
import { PanelEmpresa } from "@apps/importaciones/features/importador/PanelEmpresa";
import { EmpresaEnRevision } from "@apps/importaciones/features/importador/EmpresaEnRevision";
import { TarjetaVideo } from "@shared/videos/TarjetaVideo";
import { AvisoComisiones } from "@apps/importaciones/features/importador/AvisoComisiones";
import { usePuede } from "@shared/permisos/permisos";
import type { SidebarCtrl } from "@/types/portal";
import type { BadgeVariant } from "@/types/design-system";
import type { ChatConv } from "@/types/chat";
import type { CompanyAdvisor } from "@/types/portal";
import type { Quote } from "@/types/quote";

/** Panel de la empresa. Los datos los carga App y llegan por el portal: pedirlos aquí
 * otra vez duplicaba decenas de peticiones (mensajes y adjuntos de cada chat). */
export function ImporterDashboardScreen({sb,companyName,quotes,advisors,chats}:{sb:SidebarCtrl;companyName:string;quotes:Quote[];advisors:CompanyAdvisor[];chats:ChatConv[]}) {
  const puede = usePuede();
  const activeChatsCount = chats.filter(c=>c.status==="activa").length;
  const activeAdvisors = advisors.filter(a=>a.status==="activo").length;
  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active="imp-dashboard"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER_IMPORTADORA} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
          <div>
            <Breadcrumb items={[{label:"Inicio",onClick:()=>sb.onNav("imp-dashboard")},{label:"Dashboard"}]}/>
            <h1 className="text-xl font-semibold mt-3">Panel de la empresa</h1>
            <p className="text-sm text-muted-foreground mt-0.5">{companyName ? `${companyName} - Resumen de actividad` : "Resumen de actividad"}</p>
          </div>
          {puede("empresa")?<EmpresaEnRevision onExpediente={()=>sb.onNav("imp-expediente")}/>:<TarjetaVideo lugar="operar_importadora"/>}
          {puede("empresa")&&<AvisoComisiones/>}
          <PanelEmpresa
            asesoresConectados={puede("empresa")?activeAdvisors:null}
            chatsActivos={activeChatsCount}
            onAbrirSolicitudes={(id)=>{if(id)pedirAbrirSolicitud(id);sb.onNav("imp-quotes");}}
            onAbrirPedidos={()=>sb.onNav("orders")}
          />
          <div className="grid lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2">
              <Card padding="none">
                <div className="px-5 py-4 border-b border-border flex items-center justify-between">
                  <h2 className="font-semibold text-sm">Solicitudes recientes</h2>
                  <Button variant="ghost" size="sm" iconRight={<ChevronRight className="w-3.5 h-3.5"/>} onClick={()=>sb.onNav("imp-quotes")}>Ver todas</Button>
                </div>
                <div className="divide-y divide-border">
                  {quotes.slice(0,5).map(q=>(
                    <button type="button" key={q.id} onClick={()=>{pedirAbrirSolicitud(q.id);sb.onNav("imp-quotes");}} className="flex w-full items-center gap-4 px-5 py-3 text-left hover:bg-muted/40">
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">{q.product}</p>
                        <p className="text-xs text-muted-foreground">{q.code} · {q.date}</p>
                      </div>
                      <Badge variant={q.operacionCerrada?"success":q.status as BadgeVariant} label={q.operacionCerrada?"Cerrada":undefined}/>
                    </button>
                  ))}
                  {quotes.length===0&&<div className="px-5 py-8 text-sm text-muted-foreground text-center">Sin solicitudes todavía.</div>}
                </div>
              </Card>
            </div>
            <div className="space-y-4">
              <Card padding="md">
                <p className="text-sm font-semibold mb-3">Accesos rápidos</p>
                <div className="space-y-2">
                  {puede("empresa")&&<Button variant="secondary" size="sm" fullWidth icon={<Users className="w-3.5 h-3.5"/>} onClick={()=>sb.onNav("imp-advisors")}>Gestionar el equipo</Button>}
                  <Button variant="secondary" size="sm" fullWidth icon={<FileText className="w-3.5 h-3.5"/>} onClick={()=>sb.onNav("imp-quotes")}>Ver solicitudes</Button>
                  {puede("empresa")&&<Button variant="secondary" size="sm" fullWidth icon={<Building2 className="w-3.5 h-3.5"/>} onClick={()=>sb.onNav("imp-profile")}>Editar perfil</Button>}
                </div>
              </Card>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

