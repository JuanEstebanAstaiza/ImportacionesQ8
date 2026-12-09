import { zodResolver } from "@hookform/resolvers/zod";
import { Building2, Eye, EyeOff, Factory, Info, Loader2, LogIn, Mail, Lock, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@shared/ui/kit/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@shared/ui/kit/card";
import { Input } from "@shared/ui/kit/input";
import { Label } from "@shared/ui/kit/label";
import { cn } from "@shared/ui/kit/utils";
import type { BackendAuthRole } from "@/types/auth";
import { AVISO_SESION_KEY } from "@/services/api-client";
import { registroAbierto } from "@/app/registro";

const loginSchema = z.object({
  email: z.string().email("Ingresa un correo valido."),
  password: z.string().min(1, "La contraseña es requerida."),
});

export type LoginFormValues = z.infer<typeof loginSchema> & { rol?: BackendAuthRole };
export type PortalRole = "solicitante" | "importadora" | "asesor" | "maquiladora";

interface LoginFormProps {
  onSubmit: (values: LoginFormValues) => void;
  onForgotPassword: () => void;
  onRegister: () => void;
  onLanding: () => void;
  isPending: boolean;
  errorMessage?: string;
  initialEmail?: string;
  /** Rol preseleccionado (p. ej. «Maquila» al venir del registro de maquilas). */
  initialRole?: PortalRole;
}

// El backend guarda "importador", no "importadora": este selector es la única
// pantalla donde ese desajuste de nombres tiene que traducirse antes de viajar.
// El equipo de la importadora (rol `asesor`) entra por «Importadora».
const ROLE_OPTIONS: Array<{ role: PortalRole; backendRole: BackendAuthRole; label: string; icon: React.ReactNode }> = [
  { role: "solicitante", backendRole: "solicitante", label: "Comprador", icon: <UserRound className="h-4 w-4" /> },
  { role: "importadora", backendRole: "importador", label: "Importadora", icon: <Building2 className="h-4 w-4" /> },
  { role: "maquiladora", backendRole: "maquiladora", label: "Maquila", icon: <Factory className="h-4 w-4" /> },
];

export function LoginForm({
  onSubmit,
  onForgotPassword,
  onRegister,
  onLanding,
  isPending,
  errorMessage,
  initialEmail,
  initialRole,
}: LoginFormProps) {
  const [showPassword, setShowPassword] = useState(false);
  const [selectedRole, setSelectedRole] = useState<PortalRole>(initialRole ?? "solicitante");
  // Viene de una sesión que venció (services/api-client). Se borra al volver a
  // entrar (AuthContext), no aquí: App lo lee después para elegir el login.
  const [avisoSesion] = useState(() => {
    try {
      return sessionStorage.getItem(AVISO_SESION_KEY) ?? "";
    } catch {
      return "";
    }
  });

  const form = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  useEffect(() => {
    if (!initialEmail) {
      return;
    }

    form.setValue("email", initialEmail, { shouldDirty: true, shouldValidate: true });
  }, [initialEmail, form]);

  function handleSubmit(values: LoginFormValues) {
    const backendRole = ROLE_OPTIONS.find((option) => option.role === selectedRole)?.backendRole;
    onSubmit({
      email: String(values.email ?? "").trim(),
      password: String(values.password ?? ""),
      rol: backendRole,
    });
  }

  return (
    <Card className="border-border shadow-sm">
      <CardHeader className="space-y-2 text-center">
        <CardTitle className="text-xl font-semibold tracking-tight">Iniciar sesión</CardTitle>
        <CardDescription>Selecciona tu rol y accede a tu portal</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {avisoSesion && (
          <p role="status" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
            {avisoSesion}
          </p>
        )}
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Acceder como</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {ROLE_OPTIONS.map((option) => (
              <button
                key={option.role}
                type="button"
                onClick={() => setSelectedRole(option.role)}
                className={cn(
                  "flex flex-col items-center gap-1 rounded-lg border px-2 py-2 text-xs font-medium transition-colors",
                  selectedRole === option.role
                    ? "border-primary bg-primary/20 text-primary dark:border-accent dark:bg-accent/10 dark:text-accent"
                    : "border-border text-muted-foreground hover:border-primary/40 dark:hover:border-accent/40"
                )}
              >
                {option.icon}
                <span>{option.label}</span>
              </button>
            ))}
          </div>
        </div>

        <form className="space-y-4" noValidate onSubmit={form.handleSubmit(handleSubmit)}>
          <div className="space-y-2">
            <Label htmlFor="login-email">Correo electrónico</Label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                id="login-email"
                type="email"
                autoComplete="username"
                className="pl-9"
                placeholder="correo@empresa.com"
                aria-invalid={Boolean(form.formState.errors.email)}
                {...form.register("email")}
              />
            </div>
            {form.formState.errors.email && (
              <p className="text-xs text-destructive">{form.formState.errors.email.message}</p>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label htmlFor="login-password">Contraseña</Label>
              <button
                type="button"
                onClick={onForgotPassword}
                className="text-xs font-medium text-primary dark:text-accent hover:underline"
              >
                ¿Olvidaste tu contraseña?
              </button>
            </div>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                id="login-password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                className="pl-9 pr-9"
                placeholder="••••••••"
                aria-invalid={Boolean(form.formState.errors.password)}
                {...form.register("password")}
              />
              <button
                type="button"
                onClick={() => setShowPassword((value) => !value)}
                className="absolute right-3 top-2.5 text-muted-foreground"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {form.formState.errors.password && (
              <p className="text-xs text-destructive">{form.formState.errors.password.message}</p>
            )}
          </div>

          {errorMessage && <p className="text-xs text-destructive">{errorMessage}</p>}

          <Button
            type="submit"
            disabled={isPending}
            className="w-full bg-primary text-white hover:bg-primary dark:bg-accent dark:text-black dark:hover:bg-accent/70 transition-colors"
          >
            {isPending ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Validando...
              </>
            ) : (
              <>
                <LogIn className="h-4 w-4" />
                Ingresar
              </>
            )}
          </Button>
        </form>

        <div className="space-y-1 text-center text-xs text-muted-foreground">
          {registroAbierto() ? (
            <p>
              No tienes cuenta?{"  "}
              <button type="button" onClick={onRegister} className="text-primary dark:text-accent hover:underline">
                Crear cuenta
              </button>
            </p>
          ) : (
            <p>
              ¿No tienes cuenta?{"  "}
              <button type="button" onClick={onRegister} className="text-primary dark:text-accent hover:underline">
                Crear cuenta y quedar en lista de espera
              </button>
            </p>
          )}
          <button type="button" onClick={onLanding} className="hover:text-foreground">
            Volver a la página principal
          </button>
        </div>
      </CardContent>
    </Card>
  );
}
