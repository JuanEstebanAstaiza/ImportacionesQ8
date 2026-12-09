import { useState } from "react";
import { Building2, Lock, Mail } from "lucide-react";

import { Button, Input, Logo } from "@shared/ui/design-system";
import { authService } from "@/services/auth.service";

export function AcceptInvitationScreen({
  token,
  onBack,
  onAccepted,
}: {
  token: string;
  onBack: () => void;
  onAccepted: (email: string) => void;
}) {
  const [nombre, setNombre] = useState("");
  const [password, setPassword] = useState("");
  const [confirmacion, setConfirmacion] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);

  async function aceptar(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!token) {
      setError("El enlace de invitación no incluye un token.");
      return;
    }
    if (password !== confirmacion) {
      setError("Las contraseñas no coinciden.");
      return;
    }
    try {
      setLoading(true);
      const resultado = await authService.acceptInvitation({ token, nombre: nombre.trim(), password });
      setEmail(resultado.email);
      setSuccess(true);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo aceptar la invitación.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <header className="flex items-center justify-between border-b border-border bg-background px-6 py-3.5">
        <Logo />
        <button type="button" onClick={onBack} className="text-sm text-muted-foreground hover:text-foreground">Volver a iniciar sesión</button>
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <section className="w-full max-w-md rounded-2xl border border-border bg-white p-8 shadow-sm">
          {success ? (
            <div className="space-y-4 text-center">
              <Building2 className="mx-auto h-10 w-10 text-emerald-600" />
              <h1 className="text-xl font-semibold">Invitación aceptada</h1>
              <p className="text-sm text-muted-foreground">{email} ya puede iniciar sesión con su contraseña.</p>
              <Button variant="primary" fullWidth onClick={() => onAccepted(email)}>Ir a iniciar sesión</Button>
            </div>
          ) : (
            <form onSubmit={aceptar} className="space-y-4">
              <div>
                <h1 className="text-xl font-semibold">Únete al equipo</h1>
                <p className="mt-1 text-sm text-muted-foreground">Escribe tu nombre y crea una contraseña personal.</p>
              </div>
              <Input label="Tu nombre" value={nombre} onChange={(event) => setNombre(event.target.value)} required minLength={2} />
              <Input label="Contraseña" type="password" value={password} onChange={(event) => setPassword(event.target.value)} prefix={<Lock className="h-4 w-4" />} required minLength={9} />
              <Input label="Confirmar contraseña" type="password" value={confirmacion} onChange={(event) => setConfirmacion(event.target.value)} prefix={<Lock className="h-4 w-4" />} required minLength={9} />
              {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
              <Button type="submit" variant="primary" fullWidth loading={loading} icon={<Mail className="h-4 w-4" />}>
                {!loading && "Aceptar invitación"}
              </Button>
            </form>
          )}
        </section>
      </main>
    </div>
  );
}
