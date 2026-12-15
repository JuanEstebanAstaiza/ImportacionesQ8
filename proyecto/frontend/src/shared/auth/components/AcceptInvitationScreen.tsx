import { useEffect, useState, type FormEvent } from "react";
import { Lock } from "lucide-react";

import { rutaDe } from "@/app/rutas";
import { authService, type InvitacionEquipo } from "@/services/auth.service";
import { nombreRol } from "@shared/permisos/permisos";
import { Button, Input, Logo } from "@shared/ui/design-system";

const mensajeDe = (error: unknown, porDefecto: string) => (error instanceof Error && error.message ? error.message : porDefecto);

/** Enlace del correo «te invitó al equipo»: la persona crea su contraseña y entra. */
export function AcceptInvitationScreen({ token, onBack, onAccepted }: {
  token: string;
  onBack: () => void;
  onAccepted: (email: string) => void;
}) {
  const [invitacion, setInvitacion] = useState<InvitacionEquipo | null>(null);
  const [noSirve, setNoSirve] = useState("");
  const [nombre, setNombre] = useState("");
  const [password, setPassword] = useState("");
  const [confirmacion, setConfirmacion] = useState("");
  const [acepta, setAcepta] = useState(false);
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let vigente = true;
    authService.getInvitation(token || "-")
      .then((datos) => { if (vigente) setInvitacion(datos); })
      .catch((err) => { if (vigente) setNoSirve(mensajeDe(err, "No pudimos abrir la invitación. Inténtalo de nuevo en un momento.")); });
    return () => { vigente = false; };
  }, [token]);

  async function unirme(evento: FormEvent) {
    evento.preventDefault();
    setError("");
    if (!invitacion) return;
    if (!invitacion.nombre && nombre.trim().length < 2) return setError("Escribe tu nombre.");
    if (password.length < 8 || !/\p{L}/u.test(password) || !/\d/.test(password)) return setError("La contraseña debe tener al menos 8 caracteres, una letra y un número.");
    if (password !== confirmacion) return setError("Las contraseñas no coinciden.");
    if (!acepta) return setError("Acepta los Términos y la Política de datos para unirte.");
    setEnviando(true);
    try {
      const { email } = await authService.acceptInvitation({
        token, password, acepta_terminos: true, ...(invitacion.nombre ? {} : { nombre: nombre.trim() }),
      });
      onAccepted(email);
    } catch (err) {
      setError(mensajeDe(err, "No se pudo aceptar la invitación."));
    } finally {
      setEnviando(false);
    }
  }

  // En otra pestaña: abrirlos aquí perdería el enlace de la invitación.
  const enlace = (pantalla: "policy-terms" | "policy-data", texto: string) => (
    <a href={rutaDe(pantalla)} target="_blank" rel="noreferrer" className="text-primary underline dark:text-accent">{texto}</a>
  );

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="flex items-center justify-between border-b border-border px-6 py-3.5">
        <Logo />
        <button type="button" onClick={onBack} className="text-sm text-muted-foreground hover:text-foreground">Iniciar sesión</button>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <section className="w-full max-w-md rounded-2xl border border-border bg-white p-6 shadow-sm sm:p-8">
          {noSirve ? (
            <div className="space-y-5 text-center">
              <p role="alert" className="text-sm">{noSirve}</p>
              <Button variant="primary" fullWidth onClick={onBack}>Ir a iniciar sesión</Button>
            </div>
          ) : !invitacion ? (
            <p className="text-center text-sm text-muted-foreground">Abriendo tu invitación…</p>
          ) : (
            <form onSubmit={(e) => void unirme(e)} noValidate className="space-y-4">
              <div>
                <h1 className="text-xl font-semibold">{invitacion.invitador} te invitó al equipo de {invitacion.empresa}</h1>
                <p className="mt-1.5 text-sm text-muted-foreground">
                  Entras con {invitacion.email}. Tu rol: {invitacion.roles.map(nombreRol).join(", ")}.
                </p>
              </div>
              {!invitacion.nombre && <Input label="Tu nombre" value={nombre} maxLength={80} autoComplete="name" onChange={(e) => setNombre(e.target.value)} />}
              <Input label="Crea tu contraseña" type="password" autoComplete="new-password" hint="Mínimo 8 caracteres, con una letra y un número." value={password} onChange={(e) => setPassword(e.target.value)} prefix={<Lock className="h-4 w-4" />} />
              <Input label="Repite la contraseña" type="password" autoComplete="new-password" value={confirmacion} onChange={(e) => setConfirmacion(e.target.value)} prefix={<Lock className="h-4 w-4" />} />
              <div className="flex items-start gap-2.5 text-sm">
                <input id="acepta-legales" type="checkbox" checked={acepta} onChange={(e) => setAcepta(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary" />
                <p>
                  <label htmlFor="acepta-legales" className="text-sm font-normal">Acepto los </label>{enlace("policy-terms", "Términos")}{" "}
                  <label htmlFor="acepta-legales" className="text-sm font-normal">y la </label>{enlace("policy-data", "Política de datos")}
                </p>
              </div>
              {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
              <Button type="submit" variant="primary" fullWidth loading={enviando}>Unirme al equipo</Button>
            </form>
          )}
        </section>
      </main>
    </div>
  );
}
