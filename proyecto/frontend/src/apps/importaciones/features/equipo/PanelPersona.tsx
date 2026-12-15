import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { authService } from "@/services/auth.service";
import { businessService } from "@/services/business.service";
import { CasillasRoles } from "@shared/permisos/CasillasRoles";
import type { RolEquipo } from "@shared/permisos/permisos";
import { Button, Input } from "@shared/ui/design-system";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@shared/ui/kit/sheet";

export interface PersonaEnPanel {
  id: string;
  nombre: string;
  email: string;
  roles: string[];
  soyYo: boolean;
}

const CORREO = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/** «Invitar a alguien» y «Editar»: panel a la derecha; en celular ocupa la pantalla. */
export function PanelPersona({ abierta, onCerrar, onGuardado, onOpenInternalChat }: {
  abierta: PersonaEnPanel | "nueva" | null;
  onCerrar: () => void;
  onGuardado: (mensaje: string) => Promise<void>;
  onOpenInternalChat: (personaId: string) => Promise<void>;
}) {
  const editando = abierta && abierta !== "nueva" ? abierta : null;
  const [nombre, setNombre] = useState("");
  const [correo, setCorreo] = useState("");
  const [roles, setRoles] = useState<RolEquipo[]>([]);
  const [errores, setErrores] = useState<{ nombre?: string; correo?: string; roles?: string; general?: string }>({});
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    if (!abierta) return;
    setNombre("");
    setCorreo("");
    setRoles(abierta === "nueva" ? [] : (abierta.roles as RolEquipo[]));
    setErrores({});
  }, [abierta]);

  async function guardar(evento: FormEvent) {
    evento.preventDefault();
    const faltan: typeof errores = {};
    const limpio = nombre.trim();
    if (!editando && (limpio.length < 2 || limpio.length > 80)) faltan.nombre = "Escribe el nombre de la persona.";
    if (!editando && !CORREO.test(correo.trim())) faltan.correo = "Escribe un correo válido.";
    if (!roles.length) faltan.roles = "Elige al menos un rol.";
    setErrores(faltan);
    if (Object.keys(faltan).length) return;

    setGuardando(true);
    try {
      if (editando) {
        await businessService.updateTeamMemberRoles(editando.id, roles);
        await onGuardado(`Roles de ${editando.nombre} actualizados.`);
      } else {
        const invitacion = await businessService.inviteTeamMember({ nombre: limpio, email: correo.trim(), roles });
        if (invitacion.correo_enviado === false) {
          setErrores({ general: "La invitación quedó creada, pero el correo no salió. Revisa la dirección y reenvíala desde la lista." });
          return;
        }
        await onGuardado(`Invitación enviada a ${invitacion.email}.`);
      }
    } catch (err) {
      const mensaje = err instanceof Error && err.message ? err.message : "No se pudo guardar. Inténtalo de nuevo.";
      setErrores(mensaje.startsWith("Est") && !editando ? { correo: mensaje } : { general: mensaje });
    } finally {
      setGuardando(false);
    }
  }

  async function enviarClave() {
    if (!editando) return;
    try {
      await authService.forgotPassword({ email: editando.email });
      toast.success(`Enviamos a ${editando.email} un enlace para cambiar su contraseña.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo enviar el correo.");
    }
  }

  return (
    <Sheet open={abierta !== null} onOpenChange={(abrir) => { if (!abrir) onCerrar(); }}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-md">
        <form onSubmit={(e) => void guardar(e)} noValidate className="flex min-h-full flex-col">
          <div className="border-b border-border px-6 py-5 pr-12">
            <SheetTitle className="text-lg font-semibold">{editando ? `Editar a ${editando.nombre}` : "Invitar a alguien"}</SheetTitle>
            <SheetDescription className="mt-1 text-sm text-muted-foreground">
              {editando ? editando.email : "Le llega un correo para crear su contraseña."}
            </SheetDescription>
          </div>
          <div className="flex-1 space-y-5 px-6 py-5">
            {!editando && (
              <>
                <Input label="Nombre" value={nombre} maxLength={80} autoComplete="off" error={errores.nombre} onChange={(e) => setNombre(e.target.value)} />
                <Input label="Correo" type="email" value={correo} autoComplete="off" error={errores.correo} onChange={(e) => setCorreo(e.target.value)} />
              </>
            )}
            <CasillasRoles roles={roles} onCambiar={setRoles} error={errores.roles} />
            {editando && !editando.soyYo && (
              <div className="space-y-2 border-t border-border pt-4 text-sm">
                {!editando.roles.includes("administrador") && (
                  <button type="button" className="block text-primary hover:underline dark:text-accent" onClick={() => { onCerrar(); void onOpenInternalChat(editando.id); }}>
                    Escribirle por el canal interno
                  </button>
                )}
                <button type="button" className="block text-primary hover:underline dark:text-accent" onClick={() => void enviarClave()}>
                  Enviarle un enlace para cambiar su contraseña
                </button>
              </div>
            )}
            {errores.general && <p role="alert" className="text-sm text-destructive">{errores.general}</p>}
          </div>
          <div className="sticky bottom-0 flex justify-end gap-2 border-t border-border bg-background px-6 py-4">
            <Button type="button" variant="secondary" onClick={onCerrar}>Cancelar</Button>
            <Button type="submit" variant="primary" loading={guardando}>{editando ? "Guardar cambios" : "Enviar invitación"}</Button>
          </div>
        </form>
      </SheetContent>
    </Sheet>
  );
}
