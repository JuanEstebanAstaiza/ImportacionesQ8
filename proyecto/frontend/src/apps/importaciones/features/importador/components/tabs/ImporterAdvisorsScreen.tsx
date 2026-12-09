import { useState, useEffect } from "react";
import { CheckCircle2, Plus, Search, X, RotateCcw, Edit2, Ban, MessageSquare } from "lucide-react";
import { clsx } from "clsx";

import { SidebarCtrl } from "@/types/portal";

import { Breadcrumb } from "@/components/navigation/Breadcrumb";

import type { LegalPage } from "@shared/legal/types";

import { authService } from "@/services/auth.service";

import { Avatar, Button, Card, Input, Select } from "@shared/ui/design-system";

// De este archivo ya solo se usan las buenas prácticas por rol: la FAQ vive
// ahora en la base de datos, mantenida por el equipo de soporte.

import { businessService, type BackendInvitacionEquipo, type CreateAsesorPayload } from "@/services/business.service";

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

import { Modal } from "@shared/ui/kit/Modal";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER_IMPORTADORA } from "@shared/layout/AppHeader";
import type { CompanyAdvisor } from "@/types/portal";

export function ImporterAdvisorsScreen({sb,initialAdvisors,onCreateAdvisor,onSetAdvisorActive,onOpenInternalChat}:{sb:SidebarCtrl;initialAdvisors:CompanyAdvisor[];onCreateAdvisor:(payload:CreateAsesorPayload)=>Promise<BackendInvitacionEquipo>;onSetAdvisorActive:(advisorId:string,activo:boolean)=>Promise<string>;onOpenInternalChat:(advisorId:string)=>Promise<void>}) {
  const [advisors,setAdvisors]=useState(initialAdvisors);
  const [invitations,setInvitations]=useState<BackendInvitacionEquipo[]>([]);
  const [search,setSearch]=useState("");
  const [showModal,setShowModal]=useState(false);
  const [editAdv,setEditAdv]=useState<CompanyAdvisor|null>(null);
  const [form,setForm]=useState({name:"",role:"",email:"",phone:"",status:"activo" as CompanyAdvisor["status"],availability:"alta" as CompanyAdvisor["availability"]});
  const [formError,setFormError]=useState("");
  const [statusMessage,setStatusMessage]=useState("");

  const filtered=advisors.filter(a=>!search||[a.name,a.role,a.email].some(v=>v.toLowerCase().includes(search.toLowerCase())));

  useEffect(()=>{
    setAdvisors(initialAdvisors);
  },[initialAdvisors]);

  useEffect(()=>{
    businessService.listCompanyInvitations().then(setInvitations).catch(error=>{
      setStatusMessage(error instanceof Error?error.message:"No se pudieron cargar las invitaciones.");
    });
  },[]);

  function openCreate(){setEditAdv(null);setFormError("");setForm({name:"",role:"",email:"",phone:"",status:"activo",availability:"alta"});setShowModal(true);}
  function openEdit(a:CompanyAdvisor){setEditAdv(a);setFormError("");setForm({name:a.name,role:a.role,email:a.email,phone:a.phone,status:a.status,availability:a.availability});setShowModal(true);}
  async function save(){
    if(editAdv){
      setAdvisors(prev=>prev.map(a=>a.id===editAdv.id?{...a,...form}:a));
      setShowModal(false);
      return;
    }

    if(!form.email.trim()){
      setFormError("Escribe el correo de la persona que vas a invitar.");
      return;
    }

    const invitation=await onCreateAdvisor({
      email:form.email.trim(),
      nombre:form.name,
    });
    setInvitations(prev=>[invitation,...prev.filter(item=>item.id!==invitation.id)]);
    setStatusMessage(invitation.correo_enviado===false
      ? "No se pudo enviar el correo. Corrige el correo o vuelve a invitar a la persona."
      : `Invitación enviada a ${invitation.email}. La persona elegirá su propia contraseña.`);
    setShowModal(false);
  }
  async function abrirCanal(asesor:CompanyAdvisor){
    try{
      await onOpenInternalChat(asesor.id);
    }catch(err){
      setStatusMessage(err instanceof Error ? err.message : "No se pudo abrir el canal con esa persona.");
    }
  }

  async function reiniciarClave(asesor:CompanyAdvisor){
    try{
      await authService.forgotPassword({email:asesor.email});
      setStatusMessage(`Se envió a ${asesor.email} un enlace para que ${asesor.name} defina una contraseña nueva.`);
    }catch(err){
      setStatusMessage(err instanceof Error ? err.message : "No se pudo enviar el correo de restablecimiento.");
    }
  }

  async function toggle(id:string){
    const target = advisors.find((advisor) => advisor.id === id);
    if (!target) {
      return;
    }
    const nextActivo = target.status !== "activo";
    setStatusMessage(await onSetAdvisorActive(id, nextActivo));
    setAdvisors((prev) => prev.map((advisor) => (
      advisor.id === id
        ? {
            ...advisor,
            status: nextActivo ? "activo" : "inactivo",
          }
        : advisor
    )));
  }
  async function deactivate(id:string){
    // Se advierte del traspaso: el backend mueve sus cotizaciones y chats a la
    // cuenta dueña para que ninguna negociación quede sin responsable.
    if(!confirm("¿Quitar a esta persona del equipo? Sus solicitudes y conversaciones abiertas pasarán a tu cuenta."))return;
    setStatusMessage(await onSetAdvisorActive(id, false));
    setAdvisors((prev) => prev.map((advisor) => (
      advisor.id === id
        ? {
            ...advisor,
            status: "inactivo",
          }
        : advisor
    )));
  }

  const STATUS_CLS:Record<CompanyAdvisor["status"],string>={activo:"bg-emerald-50 text-emerald-700",inactivo:"bg-slate-100 text-slate-600",ausente:"bg-amber-50 text-amber-700"};
  const AVAIL_CLS:Record<CompanyAdvisor["availability"],string>={alta:"text-emerald-600",media:"text-amber-600",baja:"text-rose-600"};

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <Sidebar {...sb} active="imp-advisors"/>
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <AppHeader user={USER_IMPORTADORA} sb={sb}/>
        <main className="flex-1 overflow-y-auto px-6 py-6 space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <Breadcrumb items={[{label:"Inicio",onClick:()=>sb.onNav("imp-dashboard")},{label:"Equipo"}]}/>
              <h1 className="text-xl font-semibold mt-3">Equipo de la importadora</h1>
              <p className="text-sm text-muted-foreground">{advisors.filter(a=>a.status==="activo").length} activos · {advisors.length} en total</p>
            </div>
            <Button variant="primary" icon={<Plus className="w-4 h-4"/>} onClick={openCreate}>Agregar persona</Button>
          </div>
          {statusMessage&&(
            <Card padding="sm" className="border-emerald-200 bg-emerald-50">
              <div className="flex items-start justify-between gap-3">
                <p className="text-xs text-emerald-800">{statusMessage}</p>
                <button type="button" onClick={()=>setStatusMessage("")} className="text-emerald-700 hover:text-emerald-900" aria-label="Cerrar aviso"><X className="w-3.5 h-3.5"/></button>
              </div>
            </Card>
          )}
          <div className="max-w-sm">
            <Input placeholder="Buscar por nombre, cargo o correo…" value={search} onChange={e=>setSearch(e.target.value)} prefix={<Search className="w-4 h-4"/>}/>
          </div>
          <Card padding="none">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground uppercase tracking-wide">
                  <th className="text-left px-5 py-3 font-medium">Persona</th>
                  <th className="text-left px-3 py-3 font-medium hidden md:table-cell">Estado</th>
                  <th className="text-left px-3 py-3 font-medium hidden lg:table-cell">Disponibilidad</th>
                  <th className="text-left px-3 py-3 font-medium hidden lg:table-cell">Cotizaciones</th>
                  <th className="text-left px-3 py-3 font-medium hidden xl:table-cell">Resp. prom.</th>
                  <th className="text-right px-5 py-3 font-medium">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {filtered.map(a=>(
                  <tr key={a.id} className="hover:bg-muted/30 transition-colors">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <Avatar initials={a.initials} size="sm" color={a.color}/>
                        <div>
                          <p className="font-medium text-foreground">{a.name}</p>
                          <p className="text-xs text-muted-foreground">{a.role} · {a.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3 hidden md:table-cell"><span className={clsx("px-2 py-0.5 rounded-md text-xs font-medium capitalize",STATUS_CLS[a.status])}>{a.status}</span></td>
                    <td className={clsx("px-3 py-3 text-xs font-medium capitalize hidden lg:table-cell",AVAIL_CLS[a.availability])}>{a.availability}</td>
                    <td className="px-3 py-3 text-xs hidden lg:table-cell">{a.activeQuotes} activas</td>
                    <td className="px-3 py-3 text-xs hidden xl:table-cell">{a.avgResponse}</td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <Button variant="ghost" size="sm" icon={<MessageSquare className="w-3.5 h-3.5"/>} title="Abrir canal interno para coordinar sus operaciones" onClick={()=>{void abrirCanal(a);}}/>
                        <Button variant="ghost" size="sm" icon={<Edit2 className="w-3.5 h-3.5"/>} onClick={()=>openEdit(a)}/>
                        <Button variant="ghost" size="sm" icon={<RotateCcw className="w-3.5 h-3.5"/>} title="Enviar enlace para restablecer la contraseña" onClick={()=>{void reiniciarClave(a);}}/>
                        <Button variant="ghost" size="sm" icon={a.status==="activo"?<Ban className="w-3.5 h-3.5"/>:<CheckCircle2 className="w-3.5 h-3.5"/>} onClick={()=>{void toggle(a.id);}}/>
                        <Button variant="ghost" size="sm" icon={<X className="w-3.5 h-3.5 text-destructive"/>} onClick={()=>{void deactivate(a.id);}}/>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card padding="sm" className="space-y-3">
            <div>
              <p className="font-semibold">Invitaciones al equipo</p>
              <p className="text-xs text-muted-foreground">Cada persona crea su propia contraseña desde el enlace enviado a su correo.</p>
            </div>
            {invitations.length?invitations.map(invitation=>(
              <div key={invitation.id} className="flex items-center justify-between gap-3 border-t border-border pt-3 text-sm">
                <div><p className="font-medium">{invitation.nombre||invitation.email}</p><p className="text-xs text-muted-foreground">{invitation.email}</p></div>
                <span className="text-xs capitalize text-muted-foreground">{invitation.estado.replace("_"," ")}</span>
              </div>
            )):<p className="text-sm text-muted-foreground">Todavía no hay invitaciones.</p>}
          </Card>
        </main>
      </div>
      <Modal open={showModal} onClose={()=>setShowModal(false)} title={editAdv?"Editar persona del equipo":"Agregar persona al equipo"}>
        <div className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <Input label="Nombre completo" value={form.name} onChange={e=>setForm(p=>({...p,name:e.target.value}))}/>
            {editAdv&&<Input label="Cargo" value={form.role} onChange={e=>setForm(p=>({...p,role:e.target.value}))}/>}
            <Input label="Correo" type="email" value={form.email} onChange={e=>setForm(p=>({...p,email:e.target.value}))}/>
            {editAdv&&<Input label="Teléfono" value={form.phone} onChange={e=>setForm(p=>({...p,phone:e.target.value}))}/>}
            {editAdv&&<Select label="Estado" value={form.status} onChange={e=>setForm(p=>({...p,status:e.target.value as CompanyAdvisor["status"]}))}>
              <option value="activo">Activo</option><option value="inactivo">Inactivo</option><option value="ausente">Ausente</option>
            </Select>}
            {editAdv&&<Select label="Disponibilidad" value={form.availability} onChange={e=>setForm(p=>({...p,availability:e.target.value as CompanyAdvisor["availability"]}))}>
              <option value="alta">Alta</option><option value="media">Media</option><option value="baja">Baja</option>
            </Select>}
          </div>
          {formError&&<p className="text-xs text-destructive">{formError}</p>}
          <div className="flex justify-end gap-2 pt-2 border-t border-border">
            <Button variant="secondary" onClick={()=>setShowModal(false)}>Cancelar</Button>
            <Button variant="primary" onClick={save}>{editAdv?"Guardar cambios":"Enviar invitación"}</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// IMPORTER PORTAL — QUOTES
// ─────────────────────────────────────────────────────────────────────────────

