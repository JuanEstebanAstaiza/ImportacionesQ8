import { useEffect, useRef, useState } from "react";
import { Building2, ChevronDown, ChevronLeft, Layers, LifeBuoy, LogIn, LogOut, Menu, MessageSquare, ToggleRight, Users, WalletCards, X } from "lucide-react";
import { clsx } from "clsx";

import type { SidebarCtrl } from "@/types/portal";
import { useBrandTheme } from "@/hooks/useBrandTheme";
import { gruposAdminDeModulos } from "@shared/suite/suite";
import { LogoProducto } from "@shared/layout/LogoProducto";

export function Sidebar({active,onNav,pinned,onToggle,navItems,onLogout,onLogoutAll,onSoporte,showSoporte,onCanalEquipo,showCanalEquipo,productos,producto,onProducto}:SidebarCtrl) {
  const { dark } = useBrandTheme();
  const [hovered,setHovered]=useState(false);
  const [openAdminGroup,setOpenAdminGroup]=useState<string|null>(null);
  const [mobileMore,setMobileMore]=useState(false);
  const [editing,setEditing]=useState(false);
  const timer=useRef<ReturnType<typeof setTimeout>>(null);
  const floating=!pinned&&hovered;
  const isExpanded=pinned||hovered;
  const isAdminNavigation=navItems.some(item=>item.key==="admin-dashboard");
  const adminGroups=[
    {key:"gestion",label:"Gestión",icon:Building2,items:["admin-solicitudes","admin-empresas","admin-cuentas-empresas","admin-presentaciones","admin-asignacion","admin-usuarios","admin-cotizantes"]},
    {key:"comunicacion",label:"Comunicación",icon:MessageSquare,items:["admin-correos","admin-soporte","chats","documentos"]},
    {key:"contenido",label:"Contenido",icon:Layers,items:["admin-landing","admin-videos","admin-tendencias","admin-tendencias-aprobacion","diseno","admin-reto"]},
    {key:"finanzas",label:"Cobros y planes",icon:WalletCards,items:["admin-comisiones","admin-pagos","admin-planes","admin-cursos","admin-cursos-accesos"]},
    {key:"configuracion",label:"Configuración",icon:ToggleRight,items:["admin-certificaciones","admin-respaldos","admin-tipografia","admin-modulos","admin-parametros-importacion"]},
    // Un grupo por cada módulo de la suite (shared/suite/suite.ts): el panel admin es
    // uno solo para todos. Un módulo apagado no aporta entradas y su grupo no se pinta.
    ...gruposAdminDeModulos(),
  ] as {key:string;label:string;icon:typeof Building2;items:readonly string[]}[];

  useEffect(()=>{
    if(!isAdminNavigation)return;
    const activeGroup=adminGroups.find(group=>group.items.includes(active));
    if(activeGroup)setOpenAdminGroup(activeGroup.key);
  },[active,isAdminNavigation]);

  useEffect(()=>{
    const update=(event: FocusEvent)=>{
      const target=event.type==="focusin"?event.target:event.relatedTarget;
      setEditing(target instanceof HTMLElement && (target.matches("input:not([type=checkbox]):not([type=radio]), textarea, select") || target.isContentEditable));
    };
    document.addEventListener("focusin",update);
    document.addEventListener("focusout",update);
    return ()=>{document.removeEventListener("focusin",update);document.removeEventListener("focusout",update);};
  },[]);

  function onEnter(){timer.current=setTimeout(()=>setHovered(true),60);}
  function onLeave(){if(timer.current)clearTimeout(timer.current);setHovered(false);}

  const primaryKeys=["dashboard","imp-dashboard","quotes","imp-quotes","chats","orders"];
  const primary=primaryKeys.map(key=>navItems.find(item=>item.key===key)).filter((item):item is NonNullable<typeof item>=>Boolean(item)).slice(0,4);
  if(primary.length===0) primary.push(...navItems.slice(0,4));

  return (
    <>
    {!editing && (
      <nav aria-label="Navegación móvil" className="zarpi-mobile-nav fixed inset-x-0 bottom-0 z-[70] border-t border-border bg-background md:hidden">
        <style>{`@media (max-width: 767px) { body:has(.zarpi-mobile-nav) main { padding-bottom: 5rem; } }`}</style>
        {mobileMore && (
          <div className="max-h-[60vh] overflow-y-auto border-b border-border p-3">
            {/* En el admin, «Más» va por los mismos grupos del menú de escritorio (revisión 9 dic, 31). */}
            {(isAdminNavigation
              ? [{key:"inicio",label:"",items:["admin-dashboard"]},...adminGroups].map(grupo=>({titulo:grupo.label,items:navItems.filter(item=>grupo.items.includes(item.key))}))
              : [{titulo:"",items:navItems}]
            ).filter(grupo=>grupo.items.length>0).map(grupo=>(
              <div key={grupo.titulo||"todo"} className="mb-1">
                {grupo.titulo && <p className="px-2 pt-2 text-xs font-semibold text-muted-foreground">{grupo.titulo}</p>}
                <div className="grid grid-cols-2 gap-1">
                  {grupo.items.map(({key,label,icon:Icon})=>(
                    <button key={key} type="button" onClick={()=>{setMobileMore(false);onNav(key);}} className="flex min-w-0 items-center gap-2 rounded-lg p-2 text-left text-sm hover:bg-muted" aria-current={active===key?"page":undefined}>
                      <Icon className="h-4 w-4 shrink-0"/><span className="min-w-0 break-words leading-tight">{label}</span>
                    </button>
                  ))}
                </div>
              </div>
            ))}
            {productos && productos.length>1 && onProducto && (
              <div className="mt-2 border-t border-border pt-2">
                <p className="px-2 text-xs text-muted-foreground">Módulos</p>
                {productos.map(item=><button key={item.clave} type="button" disabled={item.bloqueado} onClick={()=>{setMobileMore(false);onProducto(item.clave);}} className="block w-full rounded-lg p-2 text-left text-sm hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent" aria-current={producto===item.clave?"page":undefined}><span className="block break-words leading-tight">{item.nombre}{item.bloqueado?" · Próximamente":""}</span></button>)}
              </div>
            )}
            {showSoporte && onSoporte && <button type="button" onClick={()=>{setMobileMore(false);onSoporte();}} className="block w-full rounded-lg p-2 text-left text-sm hover:bg-muted">Soporte técnico</button>}
            {showCanalEquipo && onCanalEquipo && <button type="button" onClick={()=>{setMobileMore(false);onCanalEquipo();}} className="block w-full rounded-lg p-2 text-left text-sm hover:bg-muted">Canal del equipo</button>}
            {onLogout && <button type="button" onClick={onLogout} className="block w-full rounded-lg p-2 text-left text-sm hover:bg-muted">Cerrar sesión</button>}
            {onLogoutAll && <button type="button" onClick={onLogoutAll} className="block w-full rounded-lg p-2 text-left text-sm hover:bg-muted">Cerrar todas las sesiones</button>}
          </div>
        )}
        <div className="flex items-stretch justify-around pb-[env(safe-area-inset-bottom)]">
          {primary.map(({key,label,icon:Icon})=>(
            <button key={key} type="button" onClick={()=>{setMobileMore(false);onNav(key);}} aria-current={active===key?"page":undefined} className={clsx("flex min-w-0 flex-1 flex-col items-center gap-1 px-1 py-2 text-[10px]",active===key?"text-primary dark:text-accent":"text-muted-foreground")}>
              <Icon className="h-5 w-5"/><span className="truncate max-w-full">{key==="dashboard"?"Inicio":key==="imp-dashboard"?"Panel":key==="quotes"?"Solicitudes":key==="chats"?"Mensajes":label}</span>
            </button>
          ))}
          <button type="button" onClick={()=>setMobileMore(value=>!value)} aria-expanded={mobileMore} className="flex flex-1 flex-col items-center gap-1 px-1 py-2 text-[10px] text-muted-foreground">
            {mobileMore?<X className="h-5 w-5"/>:<Menu className="h-5 w-5"/>}<span>Más</span>
          </button>
        </div>
      </nav>
    )}
    <div
      className={clsx("relative hidden md:block flex-shrink-0 transition-all duration-250 ease-in-out h-screen",pinned?"w-52":"w-14")}
      onMouseEnter={onEnter}
      onMouseLeave={onLeave}
    >
      <div className={clsx(
        "flex flex-col bg-white border-r border-border h-full",
        "transition-all duration-250 ease-in-out overflow-hidden",
        floating
          ? "absolute top-0 left-0 z-50 shadow-2xl shadow-black/10 w-52"
          : pinned ? "w-full" : "w-14"
      )}>
        <div className={clsx("flex items-center h-[57px] border-b border-sidebar-border",isExpanded?"px-2.5":"justify-center px-0")}>
          <LogoProducto dark={dark} expandido={isExpanded}/>
        </div>

        <nav className="flex flex-col gap-0.5 p-2 mt-1 flex-1 overflow-y-auto">
          {isAdminNavigation ? (
            <>
              {navItems.filter(item=>item.key==="admin-dashboard").map(({icon:Icon,label,key})=>{
                const isActive=active===key;
                return (
                  <button
                    key={key}
                    onClick={()=>onNav(key)}
                    className={clsx(
                      "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full",
                      isActive
                        ? "bg-primary/8 text-primary dark:bg-accent/15 dark:text-accent"
                        : "text-muted-foreground hover:text-foreground hover:bg-muted",
                      isExpanded ? "gap-2.5" : "justify-center gap-0"
                    )}
                    title={!isExpanded ? label : undefined}
                  >
                    <Icon className={clsx("w-4 h-4 flex-shrink-0",isActive&&"text-primary dark:text-accent")}/>
                    <div className={clsx("overflow-hidden transition-all duration-200",isExpanded?"w-auto opacity-100":"w-0 opacity-0")}>
                      <span className="whitespace-nowrap">{label}</span>
                    </div>
                    {isExpanded&&isActive&&<span className="ml-auto w-1 h-4 rounded-full bg-primary dark:bg-accent flex-shrink-0"/>}
                  </button>
                );
              })}
              {adminGroups.map(group=>{
                const GroupIcon=group.icon;
                const groupItems=navItems.filter(item=>group.items.includes(item.key));
                if(groupItems.length===0)return null;
                const isOpen=openAdminGroup===group.key;
                const hasActiveItem=groupItems.some(item=>item.key===active);
                return (
                  <div key={group.key} className="mt-1">
                    <button
                      type="button"
                      onClick={()=>isExpanded&&setOpenAdminGroup(current=>current===group.key?null:group.key)}
                      className={clsx(
                        "flex items-center rounded-lg px-2.5 py-2 text-sm font-semibold transition-all duration-150 w-full",
                        hasActiveItem
                          ? "text-primary dark:text-accent"
                          : "text-muted-foreground hover:text-foreground hover:bg-muted",
                        isExpanded?"gap-2.5":"justify-center gap-0"
                      )}
                      title={!isExpanded?group.label:undefined}
                      aria-expanded={isExpanded?isOpen:undefined}
                    >
                      <GroupIcon className="w-4 h-4 flex-shrink-0"/>
                      <div className={clsx("overflow-hidden transition-all duration-200",isExpanded?"w-auto opacity-100":"w-0 opacity-0")}>
                        <span className="whitespace-nowrap">{group.label}</span>
                      </div>
                      {isExpanded&&<ChevronDown className={clsx("ml-auto w-4 h-4 transition-transform duration-200",isOpen&&"rotate-180")}/>}
                    </button>
                    {isExpanded&&isOpen&&(
                      <div className="grid grid-rows-[1fr]">
                        <div className="min-h-0 overflow-hidden">
                          <div className="ml-2 border-l border-border pl-2 pt-0.5">
                            {groupItems.map(({icon:Icon,label,key})=>{
                              const isActive=active===key;
                              return (
                                <button
                                  key={key}
                                  onClick={()=>onNav(key)}
                                  className={clsx(
                                    "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full gap-2.5",
                                    isActive
                                      ? "bg-primary/8 text-primary dark:bg-accent/15 dark:text-accent"
                                      : "text-muted-foreground hover:text-foreground hover:bg-muted"
                                  )}
                                >
                                  <Icon className={clsx("w-4 h-4 flex-shrink-0",isActive&&"text-primary dark:text-accent")}/>
                                  <span className="min-w-0 text-left leading-tight">{label}</span>
                                  {isActive&&<span className="ml-auto w-1 h-4 rounded-full bg-primary dark:bg-accent flex-shrink-0"/>}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </>
          ) : navItems.map(({ icon: Icon, label, key }) => {
            const isActive = active === key;
            return (
              <button
                key={key}
                onClick={() => onNav(key)}
                className={clsx(
                  "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full",
                  isActive
                    ? "bg-primary/8 text-primary dark:bg-accent/15 dark:text-accent"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted",
                  isExpanded ? "gap-2.5" : "justify-center gap-0"
                )}
                title={!isExpanded ? label : undefined}
              >
                <Icon className={clsx("w-4 h-4 flex-shrink-0", isActive && "text-primary dark:text-accent")} />
                <div className={clsx("overflow-hidden transition-all duration-200", isExpanded ? "w-auto opacity-100" : "w-0 opacity-0")}>
                  <span className="whitespace-nowrap">{label}</span>
                </div>
                {isExpanded && isActive && (
                  <span className="ml-auto w-1 h-4 rounded-full bg-primary dark:bg-accent flex-shrink-0" />
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-2 border-t border-border">
          {/* Vía directa con el equipo de la plataforma. Va en el pie y no en el
              menú porque no es una sección de la aplicación, sino una acción. */}
          {showSoporte&&(
            <button
              onClick={onSoporte}
              className={clsx(
                "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full mb-1",
                "text-muted-foreground hover:text-foreground hover:bg-muted",
                isExpanded ? "gap-2.5" : "justify-center gap-0",
              )}
              title={!isExpanded ? "Soporte técnico" : undefined}
            >
              <LifeBuoy className="w-4 h-4 flex-shrink-0"/>
              <div className={clsx("overflow-hidden transition-all duration-200",isExpanded?"w-auto opacity-100":"w-0 opacity-0")}>
                <span className="whitespace-nowrap">Soporte técnico</span>
              </div>
            </button>
          )}
          {/* El equipo de la plataforma no se abre tickets a sí mismo: su vía
              es el canal interno con administración y con sus compañeros. */}
          {showCanalEquipo&&(
            <button
              onClick={onCanalEquipo}
              className={clsx(
                "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full mb-1",
                "text-muted-foreground hover:text-foreground hover:bg-muted",
                isExpanded ? "gap-2.5" : "justify-center gap-0",
              )}
              title={!isExpanded ? "Canal del equipo" : undefined}
            >
              <Users className="w-4 h-4 flex-shrink-0"/>
              <div className={clsx("overflow-hidden transition-all duration-200",isExpanded?"w-auto opacity-100":"w-0 opacity-0")}>
                <span className="whitespace-nowrap">Canal del equipo</span>
              </div>
            </button>
          )}
          <button
            onClick={onLogout}
            className={clsx(
              "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full",
              "text-muted-foreground hover:text-foreground hover:bg-muted",
              isExpanded ? "gap-2.5" : "justify-center gap-0",
            )}
            title={!isExpanded ? "Cerrar sesión" : undefined}
          >
            <LogIn className="w-4 h-4 flex-shrink-0 rotate-180"/>
            <div className={clsx("overflow-hidden transition-all duration-200",isExpanded?"w-auto opacity-100":"w-0 opacity-0")}>
              <span className="whitespace-nowrap">Cerrar sesión</span>
            </div>
          </button>
          {onLogoutAll && (
            <button
              onClick={onLogoutAll}
              className={clsx(
                "flex items-center rounded-lg px-2.5 py-2 text-sm font-medium transition-all duration-150 w-full",
                "text-muted-foreground hover:text-foreground hover:bg-muted",
                isExpanded ? "gap-2.5" : "justify-center gap-0",
              )}
              title={!isExpanded ? "Cerrar todas las sesiones" : undefined}
            >
              <LogOut className="w-4 h-4 flex-shrink-0"/>
              <div className={clsx("overflow-hidden transition-all duration-200",isExpanded?"w-auto opacity-100":"w-0 opacity-0")}>
                <span className="whitespace-nowrap">Cerrar todas las sesiones</span>
              </div>
            </button>
          )}
        </div>
      </div>

      <button
        onClick={onToggle}
        className={clsx(
          "absolute top-1/2 -translate-y-1/2 right-0 translate-x-full z-[60]",
          "w-4 h-10 bg-white border border-l-0 border-border",
          "rounded-r-md flex items-center justify-center",
          "shadow-sm hover:bg-slate-50 transition-all duration-150",
          "focus-visible:outline-none",
          (!pinned && hovered) ? "opacity-0 pointer-events-none" : "opacity-100"
        )}
        title={pinned?"Contraer menú":"Fijar expandido"}
      >
        <div className={clsx("transition-transform duration-250",pinned?"":"rotate-180")}>
          <ChevronLeft className="w-2.5 h-2.5 text-muted-foreground"/>
        </div>
      </button>
    </div>
    </>
  );
}

// ----------------------------------------------------------------------------------------------------
// SOPORTE TÉCNICO ? formulario de apertura de ticket
