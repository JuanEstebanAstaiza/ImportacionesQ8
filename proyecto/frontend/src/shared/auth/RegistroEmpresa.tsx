import { useState, type FormEvent } from "react";

import { useAuth } from "@/hooks/useAuth";
import { authService } from "@/services/auth.service";
import { entradaService } from "@/services/entrada.service";
import type { LoginResponse } from "@/types/auth";
import type { LegalPage } from "@shared/legal/types";
import { CampoCodigo } from "@shared/ui/CampoCodigo";
import { Button, Input } from "@shared/ui/design-system";
import { Aceptaciones, CampoCelular, CampoContrasena, claveValida, MENSAJE_CLAVE, telefonoValido } from "./campos";
import { CLASE_ENLACE, MarcoEntrada, TituloEntrada } from "./MarcoEntrada";

const en10Minutos = () => new Date(Date.now() + 10 * 60_000).toISOString();

/** Cuenta de empresa: importadora o vendedora de lotes. El expediente y la aprobación vienen después, adentro. */
export function RegistroEmpresa({ vendeLotes = false, onEntrar, onYaTengoCuenta, onInicio, onPolicy }: {
  vendeLotes?: boolean;
  onEntrar: (sesion: LoginResponse) => void;
  onYaTengoCuenta: (correo: string) => void;
  onInicio: () => void;
  onPolicy: (page: LegalPage) => void;
}) {
  const { iniciarSesionCon } = useAuth();
  const [form, setForm] = useState({ empresa: "", nit: "", representante: "", correo: "", clave: "", indicativo: "+57", telefono: "", terminos: false, datos: false, promociones: false });
  const [codigo, setCodigo] = useState<{ venceEn: string; espera: number } | null>(null);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const set = (cambios: Partial<typeof form>) => setForm((f) => ({ ...f, ...cambios }));
  const correo = form.correo.trim().toLowerCase();

  async function intentar(accion: () => Promise<void>) {
    if (ocupado) return;
    setOcupado(true);
    setError("");
    try { await accion(); } catch (fallo) { setError(fallo instanceof Error ? fallo.message : "No pudimos completar el registro."); } finally { setOcupado(false); }
  }

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (form.empresa.trim().length < 2 || form.representante.trim().length < 2) return setError("Escribe el nombre de la empresa y el de quien la representa.");
    if (form.nit.replace(/\D/g, "").length < 6) return setError("Revisa el NIT: te faltan números.");
    if (!/^\S+@\S+\.\S+$/.test(correo)) return setError("Escribe un correo válido.");
    if (!telefonoValido(form.telefono)) return setError("Revisa el celular: te faltan números.");
    if (!claveValida(form.clave)) return setError(MENSAJE_CLAVE);
    if (!form.terminos || !form.datos) return setError("Para crear la cuenta acepta los Términos y autoriza el tratamiento de datos.");
    void intentar(async () => {
      const r = await authService.registerImporter({
        email: correo, password: form.clave, nombre_empresa: form.empresa.trim(), nit: form.nit.trim(), nombre_representante: form.representante.trim(),
        indicativo_pais_telefono: form.indicativo, telefono: form.telefono.trim(), vende_lotes: vendeLotes,
        acepto_terminos: form.terminos, acepto_politica_datos: form.datos, acepto_promociones: form.promociones,
      });
      if (r.requiere_verificacion) return setCodigo({ venceEn: en10Minutos(), espera: r.correo_enviado === false ? 0 : 30 });
      // Ese correo ya compraba en Zarpi: la empresa queda como su segundo perfil.
      const entrada = await authService.login({ email: correo, password: form.clave });
      if (!entrada.access_token) return onYaTengoCuenta(correo);
      const sesion = await entradaService.elegirPerfil("empresa", undefined, entrada.access_token);
      await iniciarSesionCon(sesion, correo);
      onEntrar(sesion);
    });
  };

  const activar = (otp: string) => void intentar(async () => {
    const sesion = await authService.verifyEmail({ email: correo, otp });
    await iniciarSesionCon(sesion, correo);
    onEntrar(sesion);
  });
  const reenviar = () => void intentar(async () => {
    await authService.resendOtp({ email: correo, proposito: "verificacion_email" });
    setCodigo({ venceEn: en10Minutos(), espera: 30 });
  });

  return (
    <MarcoEntrada onInicio={onInicio} onPolicy={onPolicy}>
      {codigo ? (
        <>
          <TituloEntrada titulo="Revisa tu correo">
            Te enviamos un código de 6 números a <span className="[overflow-wrap:anywhere] font-medium text-foreground">{correo}</span>. Si no llega, mira en spam.
          </TituloEntrada>
          <CampoCodigo venceEn={codigo.venceEn} esperaReenvio={codigo.espera} error={error} ocupado={ocupado} textoBoton="Entrar"
            onConfirmar={activar} onReenviar={reenviar} />
        </>
      ) : (
        <form onSubmit={enviar} noValidate className="space-y-4">
          <TituloEntrada titulo={vendeLotes ? "Publica tus lotes en Liquidaciones" : "Registra tu importadora"}>
            {vendeLotes
              ? "Crea la cuenta de tu empresa. Al entrar te pedimos los datos para publicar."
              : "Crea la cuenta y completa el expediente adentro. Verificamos tu empresa antes de que aparezca."}
          </TituloEntrada>
          <Input label="Nombre de la empresa" autoComplete="organization" value={form.empresa} onChange={(e) => set({ empresa: e.target.value })} required />
          <Input label="NIT" inputMode="numeric" placeholder="900.123.456-7" value={form.nit} onChange={(e) => set({ nit: e.target.value })} required />
          <Input label="Nombre de quien la representa" autoComplete="name" value={form.representante} onChange={(e) => set({ representante: e.target.value })} required />
          <Input label="Correo" type="email" autoComplete="username" value={form.correo} onChange={(e) => set({ correo: e.target.value })} required />
          <CampoCelular indicativo={form.indicativo} telefono={form.telefono} onIndicativo={(indicativo) => set({ indicativo })} onTelefono={(telefono) => set({ telefono })} />
          <CampoContrasena valor={form.clave} onCambio={(clave) => set({ clave })} nueva />
          <Aceptaciones terminos={form.terminos} datos={form.datos} onTerminos={(terminos) => set({ terminos })} onDatos={(datos) => set({ datos })} />
          <label className="flex items-start gap-2.5 text-sm">
            <input type="checkbox" checked={form.promociones} onChange={(e) => set({ promociones: e.target.checked })} className="mt-0.5 h-4 w-4 shrink-0 accent-primary dark:accent-accent" />
            <span>Quiero recibir novedades y promociones (opcional)</span>
          </label>
          {error && <p role="alert" className="text-sm font-medium text-destructive">{error}</p>}
          <Button type="submit" size="lg" fullWidth loading={ocupado}>Crear cuenta de empresa</Button>
          <p className="text-center text-sm text-muted-foreground">
            ¿Ya tienes cuenta? <button type="button" onClick={() => onYaTengoCuenta(correo)} className={CLASE_ENLACE}>Entra aquí</button>
          </p>
        </form>
      )}
    </MarcoEntrada>
  );
}
