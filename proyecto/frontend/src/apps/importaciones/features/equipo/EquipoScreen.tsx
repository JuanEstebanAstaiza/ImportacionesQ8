import { useCallback, useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { toast } from "sonner";

import { PantallaPortal } from "@shared/layout/PantallaPortal";
import { nombreRol } from "@shared/permisos/permisos";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { Avatar, Button, Card } from "@shared/ui/design-system";
import { businessService, type BackendAsesor, type BackendInvitacionEquipo, type EquipoEmpresa } from "@/services/business.service";
import type { SidebarCtrl } from "@/types/portal";
import { parseBackendDate } from "@/utils/date";
import { PanelPersona, type PersonaEnPanel } from "./PanelPersona";

const mensajeDe = (error: unknown, porDefecto: string) => (error instanceof Error && error.message ? error.message : porDefecto);

const iniciales = (texto: string) => {
  const palabras = texto.trim().split(/\s+/);
  return (palabras.length > 1 ? `${palabras[0][0]}${palabras[1][0]}` : texto.slice(0, 2)).toUpperCase();
};

function fechaHora(valor: string | null | undefined): string {
  if (!valor) return "Todavía no";
  return parseBackendDate(valor).toLocaleString("es-CO", {
    timeZone: "America/Bogota", day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
  });
}

function venceEn(valor: string): string {
  const horas = Math.ceil((parseBackendDate(valor).getTime() - Date.now()) / 3_600_000);
  if (horas <= 1) return "Vence en menos de una hora";
  if (horas < 24) return `Vence en ${horas} horas`;
  const dias = Math.round(horas / 24);
  return `Vence en ${dias} ${dias === 1 ? "día" : "días"}`;
}

const CHIP = "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap";
const VERDE = "bg-[#11804A]/10 text-[#11804A] dark:text-emerald-400";
const AMBAR = "bg-[#9A5B00]/10 text-[#9A5B00] dark:text-amber-300";
const GRIS = "bg-muted text-muted-foreground";

interface Fila {
  id: string;
  nombre: string;
  correo: string;
  roles: string[];
  estado: { texto: string; clase: string; nota?: string };
  ultimoIngreso: string;
  acciones: { texto: string; alPulsar: () => void; rojo?: boolean }[];
  apagada?: boolean;
}

/** Equipo: quién entra por la importadora, con qué permisos, y qué ha hecho cada quien. */
export function EquipoScreen({ sb, miId, onEquipoCambio, onOpenInternalChat }: {
  sb: SidebarCtrl;
  miId: string;
  /** Cambió el equipo: App vuelve a leer los miembros y el propio perfil. */
  onEquipoCambio: () => Promise<void>;
  onOpenInternalChat: (personaId: string) => Promise<void>;
}) {
  const [equipo, setEquipo] = useState<EquipoEmpresa | null>(null);
  const [error, setError] = useState("");
  const [panel, setPanel] = useState<PersonaEnPanel | "nueva" | null>(null);
  const [ocupada, setOcupada] = useState("");
  const [ventana, confirmar] = useConfirmacion();

  const cargar = useCallback(async () => {
    try {
      setEquipo(await businessService.getTeam());
      setError("");
    } catch (err) {
      setError(mensajeDe(err, "No se pudo cargar el equipo."));
    }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);

  /** Hace el cambio, avisa y vuelve a leer la lista. */
  async function hacer(id: string, accion: () => Promise<unknown>, exito: string) {
    if (ocupada) return;
    setOcupada(id);
    try {
      await accion();
      toast.success(exito);
      await Promise.all([cargar(), onEquipoCambio()]);
    } catch (err) {
      toast.error(mensajeDe(err, "No se pudo guardar el cambio. Inténtalo de nuevo."));
    } finally {
      setOcupada("");
    }
  }

  async function desactivar(persona: BackendAsesor) {
    const nombre = persona.nombre || persona.email;
    if (!(await confirmar({
      titulo: `¿Desactivas a ${nombre}?`,
      descripcion: "Deja de entrar de inmediato. Lo que hizo se conserva.",
      confirmar: "Sí, desactivar",
      irreversible: false,
    }))) return;
    await hacer(persona.id, () => businessService.updateCompanyAdvisorStatus(persona.id, false), `${nombre} ya no tiene acceso.`);
  }

  const reenviar = (invitacion: BackendInvitacionEquipo) => hacer(invitacion.id, async () => {
    const nueva = await businessService.resendTeamInvitation(invitacion.id);
    if (nueva.correo_enviado === false) throw new Error("El correo no salió. Revisa la dirección e inténtalo de nuevo.");
  }, `Invitación enviada a ${invitacion.email}.`);

  const personas: Fila[] = (equipo?.personas ?? []).map((p) => ({
    id: p.id,
    nombre: `${p.nombre || p.email}${p.id === miId ? " (tú)" : ""}`,
    correo: p.email,
    roles: p.roles_equipo,
    estado: p.activo ? { texto: "Activo", clase: VERDE } : { texto: "Desactivado", clase: GRIS },
    ultimoIngreso: fechaHora(p.ultimo_login_at),
    apagada: !p.activo,
    acciones: p.activo
      ? [
        { texto: "Editar", alPulsar: () => setPanel({ id: p.id, nombre: p.nombre || p.email, email: p.email, roles: p.roles_equipo, soyYo: p.id === miId }) },
        { texto: "Desactivar", rojo: true, alPulsar: () => void desactivar(p) },
      ]
      : [{ texto: "Reactivar", alPulsar: () => void hacer(p.id, () => businessService.updateCompanyAdvisorStatus(p.id, true), `${p.nombre || p.email} ya puede entrar.`) }],
  }));
  const invitadas: Fila[] = (equipo?.invitaciones ?? []).map((i) => ({
    id: i.id,
    nombre: i.nombre || i.email,
    correo: i.email,
    roles: i.roles,
    estado: i.estado === "pendiente"
      ? { texto: "Invitación enviada", clase: AMBAR, nota: venceEn(i.expira_en) }
      : i.estado === "vencida"
        ? { texto: "Invitación vencida", clase: GRIS, nota: "Reenvíala para que pueda entrar" }
        : { texto: "El correo no salió", clase: AMBAR, nota: "Revisa la dirección o reenvíala" },
    ultimoIngreso: "—",
    acciones: [
      { texto: "Reenviar", alPulsar: () => void reenviar(i) },
      { texto: "Cancelar", rojo: true, alPulsar: () => void hacer(i.id, () => businessService.cancelTeamInvitation(i.id), `Invitación de ${i.email} cancelada.`) },
    ],
  }));
  // Activas, invitadas y, al final, las desactivadas.
  const filas = [...personas.filter((f) => !f.apagada), ...invitadas, ...personas.filter((f) => f.apagada)];
  const activas = personas.filter((f) => !f.apagada).length;

  const estado = (f: Fila) => (
    <>
      <span className={`${CHIP} ${f.estado.clase}`}>{f.estado.texto}</span>
      {f.estado.nota && <span className="mt-1 block text-xs text-muted-foreground">{f.estado.nota}</span>}
    </>
  );
  const acciones = (f: Fila) => f.acciones.map((a) => (
    <button
      key={a.texto}
      type="button"
      disabled={Boolean(ocupada)}
      onClick={a.alPulsar}
      aria-label={`${a.texto}: ${f.nombre}`}
      className={`rounded-md px-2 py-1.5 text-sm font-medium hover:bg-muted disabled:opacity-50 ${a.rojo ? "text-destructive" : "text-primary dark:text-accent"}`}
    >
      {a.texto}
    </button>
  ));
  const persona = (f: Fila) => (
    <div className="flex min-w-0 items-center gap-3">
      <Avatar initials={iniciales(f.nombre)} size="md" color={f.apagada ? "bg-slate-400" : "bg-slate-600"} />
      <div className="min-w-0">
        <p className="truncate font-medium">{f.nombre}</p>
        <p className="truncate text-xs text-muted-foreground">{f.correo}</p>
      </div>
    </div>
  );

  return (
    <PantallaPortal sb={sb} active="imp-advisors" titulo="Equipo">
      {ventana}
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">Equipo</h1>
            {equipo && (
              <p className="mt-0.5 text-sm text-muted-foreground">
                {equipo.empresa} · {filas.length} {filas.length === 1 ? "persona" : "personas"}, {activas} {activas === 1 ? "activa" : "activas"}
              </p>
            )}
          </div>
          <Button variant="primary" icon={<UserPlus className="h-4 w-4" />} onClick={() => setPanel("nueva")}>Invitar a alguien</Button>
        </div>

        {error && (
          <Card padding="md" className="flex flex-wrap items-center justify-between gap-3">
            <p role="alert" className="text-sm text-destructive">{error}</p>
            <Button variant="secondary" size="sm" onClick={() => void cargar()}>Reintentar</Button>
          </Card>
        )}
        {!equipo && !error && <Card padding="lg"><p className="text-sm text-muted-foreground">Cargando el equipo…</p></Card>}

        {equipo && (
          <>
            <Card padding="none" className="hidden overflow-hidden md:block">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="px-5 py-3 font-medium">Persona</th>
                    <th className="px-3 py-3 font-medium">Roles</th>
                    <th className="px-3 py-3 font-medium">Estado</th>
                    <th className="px-3 py-3 font-medium">Último ingreso</th>
                    <th className="px-5 py-3"><span className="sr-only">Acciones</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {filas.map((f) => (
                    <tr key={f.id} className={f.apagada ? "text-muted-foreground" : undefined}>
                      <td className="max-w-[260px] px-5 py-3">{persona(f)}</td>
                      <td className="px-3 py-3">{f.roles.map(nombreRol).join(", ")}</td>
                      <td className="px-3 py-3">{estado(f)}</td>
                      <td className="px-3 py-3 text-muted-foreground">{f.ultimoIngreso}</td>
                      <td className="whitespace-nowrap px-5 py-3 text-right">{acciones(f)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>

            <ul className="space-y-3 md:hidden">
              {filas.map((f) => (
                <li key={f.id}>
                  <Card padding="sm" className="space-y-3">
                    {persona(f)}
                    <p className="text-sm">{f.roles.map(nombreRol).join(", ")}</p>
                    <div>{estado(f)}</div>
                    {f.ultimoIngreso !== "—" && <p className="text-xs text-muted-foreground">Último ingreso: {f.ultimoIngreso}</p>}
                    <div className="-mx-2 border-t border-border pt-2">{acciones(f)}</div>
                  </Card>
                </li>
              ))}
            </ul>

            <Card padding="none">
              <h2 className="border-b border-border px-5 py-3 text-sm font-semibold">Actividad del equipo</h2>
              {equipo.actividad.length === 0
                ? <p className="px-5 py-6 text-sm text-muted-foreground">Aquí verás quién envió cada propuesta, movió cada etapa o cambió el equipo.</p>
                : (
                  <ul className="divide-y divide-border">
                    {equipo.actividad.map((a) => (
                      <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-5 py-2.5 text-sm">
                        <span><strong className="font-medium">{a.persona}</strong> {a.texto}</span>
                        <time className="text-xs text-muted-foreground" dateTime={a.fecha}>{fechaHora(a.fecha)}</time>
                      </li>
                    ))}
                  </ul>
                )}
            </Card>
          </>
        )}
      </div>

      <PanelPersona
        abierta={panel}
        onCerrar={() => setPanel(null)}
        onGuardado={async (mensaje) => { setPanel(null); toast.success(mensaje); await Promise.all([cargar(), onEquipoCambio()]); }}
        onOpenInternalChat={onOpenInternalChat}
      />
    </PantallaPortal>
  );
}
