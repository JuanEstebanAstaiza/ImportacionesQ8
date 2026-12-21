import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Building2, KeyRound, Mail, Tag } from "lucide-react";

import type { Screen } from "@/app/rutas";
import { registroAbierto } from "@/app/registro";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, AVISO_SESION_KEY } from "@/services/api-client";
import { authService } from "@/services/auth.service";
import { entradaService } from "@/services/entrada.service";
import type { LoginResponse } from "@/types/auth";
import { mapBackendRoleToAppRole, type AppUserRole } from "@/utils/auth-roles";
import type { LegalPage } from "@shared/legal/types";
import { leerCodigoReferidoDeLaUrl } from "@shared/referidos/TarjetaReferidos";
import { CampoCodigo } from "@shared/ui/CampoCodigo";
import { Button, Input } from "@shared/ui/design-system";
import { BotonGoogle } from "./BotonGoogle";
import { Aceptaciones, CampoCelular, CampoContrasena, claveValida, MENSAJE_CLAVE, telefonoValido } from "./campos";
import { CLASE_ENLACE, MarcoEntrada, TituloEntrada } from "./MarcoEntrada";

export type PasoEntrada = Extract<Screen, "login" | "entrar-codigo" | "crear-cuenta">;
type Vista = "correo" | "clave" | "olvide" | "olvide-enviado" | "codigo" | "nueva" | "google";
/** Para qué es el código: entrar sin contraseña, confirmar un equipo nuevo o activar la cuenta. */
type Codigo = { motivo: "entrar" | "equipo" | "activar"; reto: string; venceEn: string; espera: number; aviso?: string };

const MINUTOS_CODIGO = 10;
const VACIO = { nombre: "", apellido: "", indicativo: "+57", telefono: "", terminos: false, datos: false };
const texto = (error: unknown, defecto: string) => (error instanceof Error && error.message ? error.message : defecto);

function leerAvisoSesion(): string {
  try { return sessionStorage.getItem(AVISO_SESION_KEY) ?? ""; } catch { return ""; }
}

/**
 * La puerta única de Zarpi: solo el correo. Si tiene cuenta, contraseña o código; si no, cuatro datos.
 * El rol sale de la cuenta, así que aquí nadie lo elige.
 */
export function PuertaEntrada({ paso, onPaso, onEntrar, onInicio, onPolicy, onEmpresa, onLotes, googleClientId, correoInicial = "" }: {
  paso: PasoEntrada;
  onPaso: (paso: PasoEntrada) => void;
  onEntrar: (rol: AppUserRole, sesion: LoginResponse) => void;
  onInicio: () => void;
  onPolicy: (page: LegalPage) => void;
  onEmpresa: () => void;
  /** Sin él, Liquidaciones está apagado y no se ofrece. */
  onLotes?: () => void;
  googleClientId: string;
  correoInicial?: string;
}) {
  const { signIn, verifyLoginOtp, iniciarSesionCon } = useAuth();
  const accesoDesconocido = new URLSearchParams(window.location.search).get("security") === "unknown";
  const [vista, setVista] = useState<Vista>(accesoDesconocido ? "olvide" : "correo");
  const [correo, setCorreo] = useState(correoInicial);
  const [nombreCuenta, setNombreCuenta] = useState<string | null>(null);
  const [clave, setClave] = useState("");
  const [claveMala, setClaveMala] = useState(false);
  const [codigo, setCodigo] = useState<Codigo | null>(null);
  const [credencial, setCredencial] = useState("");
  const [datos, setDatos] = useState(VACIO);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [avisoSesion] = useState(leerAvisoSesion);
  const [referido] = useState(leerCodigoReferidoDeLaUrl);
  const set = (cambios: Partial<typeof VACIO>) => setDatos((d) => ({ ...d, ...cambios }));

  // La dirección acompaña a lo que se ve; al volver atrás o recargar sin lo que hace falta, se empieza por el correo.
  const pasoDeVista: PasoEntrada = vista === "codigo" ? "entrar-codigo" : vista === "nueva" || vista === "google" ? "crear-cuenta" : "login";
  useEffect(() => { if (pasoDeVista !== paso) onPaso(pasoDeVista); }, [vista]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (pasoDeVista === paso) return;
    if (paso === "login") setVista("correo");
    else onPaso("login");
  }, [paso]); // eslint-disable-line react-hooks/exhaustive-deps

  function ir(destino: Vista) {
    setError("");
    setClaveMala(false);
    setVista(destino);
  }

  async function intentar(accion: () => Promise<void>, defecto: string) {
    if (ocupado) return;
    setOcupado(true);
    setError("");
    try { await accion(); } catch (fallo) { setError(texto(fallo, defecto)); } finally { setOcupado(false); }
  }

  function entrar(sesion: LoginResponse) {
    const rol = sesion.rol ? mapBackendRoleToAppRole(sesion.rol) : null;
    if (!rol) throw new Error("No reconocemos el tipo de esta cuenta. Escríbenos por Soporte.");
    onEntrar(rol, sesion);
  }

  function mostrarCodigo(nuevo: Omit<Codigo, "venceEn" | "espera"> & { espera?: number }) {
    setCodigo({ espera: 30, ...nuevo, venceEn: new Date(Date.now() + MINUTOS_CODIGO * 60_000).toISOString() });
    ir("codigo");
  }

  const continuar = (e: FormEvent) => {
    e.preventDefault();
    const limpio = correo.trim().toLowerCase();
    if (!/^\S+@\S+\.\S+$/.test(limpio)) return setError("Escribe un correo válido, como laura@tienda.co.");
    setCorreo(limpio);
    void intentar(async () => {
      const cuenta = await entradaService.consultar(limpio);
      setNombreCuenta(cuenta.nombre);
      setClave("");
      ir(cuenta.existe ? "clave" : "nueva");
    }, "No pudimos revisar el correo. Inténtalo otra vez.");
  };

  const conClave = (e: FormEvent) => {
    e.preventDefault();
    if (!clave) return setError("Escribe tu contraseña.");
    setClaveMala(false);
    void intentar(async () => {
      try {
        const sesion = await signIn({ email: correo, password: clave });
        if (!sesion.requiere_otp) return entrar(sesion);
        mostrarCodigo({ motivo: "equipo", reto: sesion.challenge_token ?? "", aviso: sesion.mensaje?.split(". ")[0] });
      } catch (fallo) {
        if (!(fallo instanceof ApiError)) throw fallo;
        // La contraseña está bien, pero nunca activó la cuenta: ya le enviamos el código.
        if (fallo.status === 403) return mostrarCodigo({ motivo: "activar", reto: "", aviso: "Falta activar tu cuenta" });
        if (fallo.status === 401 && /credenciales/i.test(fallo.message)) return setClaveMala(true);
        throw fallo;
      }
    }, "No pudimos iniciar sesión. Inténtalo otra vez.");
  };

  const pedirCodigo = () => void intentar(async () => {
    const r = await entradaService.pedirCodigo(correo);
    mostrarCodigo({ motivo: "entrar", reto: r.challenge_token, espera: r.reenviar_en_segundos });
  }, "No pudimos enviar el código. Inténtalo en un minuto.");

  const confirmarCodigo = (otp: string) => void intentar(async () => {
    if (!codigo) return;
    if (codigo.motivo !== "activar") return entrar(await verifyLoginOtp({ challenge_token: codigo.reto, otp }, correo));
    const sesion = await authService.verifyEmail({ email: correo, otp });
    await iniciarSesionCon(sesion, correo);
    entrar(sesion);
  }, "No pudimos revisar el código.");

  const reenviar = () => {
    if (!codigo) return;
    if (codigo.motivo === "entrar") return pedirCodigo();
    void intentar(async () => {
      const r = await authService.resendOtp(codigo.motivo === "activar"
        ? { email: correo, proposito: "verificacion_email" }
        : { email: correo, proposito: "login_tardio", challenge_token: codigo.reto });
      mostrarCodigo({ ...codigo, reto: r.challenge_token ?? codigo.reto, espera: 30 });
    }, "No pudimos enviar el código. Inténtalo en un minuto.");
  };

  function revisarDatos(): string {
    if (!datos.nombre.trim() || !datos.apellido.trim()) return "Escribe tu nombre y tu apellido.";
    if (!telefonoValido(datos.telefono)) return "Revisa el celular: te faltan números.";
    if (vista === "nueva" && !claveValida(clave)) return MENSAJE_CLAVE;
    if (!datos.terminos || !datos.datos) return "Para crear la cuenta acepta los Términos y autoriza el tratamiento de datos.";
    return "";
  }

  const crear = (e: FormEvent) => {
    e.preventDefault();
    const falta = revisarDatos();
    if (falta) return setError(falta);
    const persona = {
      nombre: datos.nombre.trim(), apellido: datos.apellido.trim(), indicativo_pais_telefono: datos.indicativo,
      telefono: datos.telefono.trim(), acepto_terminos: datos.terminos, acepto_politica_datos: datos.datos,
    };
    void intentar(async () => {
      if (vista === "google") {
        const sesion = await entradaService.crearConGoogle(credencial, persona);
        await iniciarSesionCon(sesion, correo);
        return entrar(sesion);
      }
      const r = await entradaService.crearCuenta({ ...persona, email: correo, password: clave, ...(referido ? { codigo_referido: referido } : {}) });
      mostrarCodigo({ motivo: "activar", reto: "", espera: r.correo_enviado === false ? 0 : 30, aviso: r.correo_enviado === false ? r.mensaje : undefined });
    }, "No pudimos crear la cuenta. Inténtalo otra vez.");
  };

  const conGoogle = (nueva: string) => void intentar(async () => {
    const r = await entradaService.conGoogle(nueva);
    if (r.nuevo === true) {
      setCredencial(nueva);
      setCorreo(r.email);
      set({ nombre: r.nombre, apellido: r.apellido });
      return ir("google");
    }
    await iniciarSesionCon(r.sesion, "");
    entrar(r.sesion);
  }, "No pudimos entrar con Google. Usa tu correo.");

  const recuperar = (e: FormEvent) => {
    e.preventDefault();
    void intentar(async () => {
      await authService.forgotPassword({ email: correo.trim() });
      setVista("olvide-enviado");
    }, "No pudimos enviar el enlace. Inténtalo otra vez.");
  };

  const alerta = error && <p role="alert" className="text-sm font-medium text-destructive">{error}</p>;
  const correoElegido = (
    <p className="text-sm text-muted-foreground">
      <span className="[overflow-wrap:anywhere] font-medium text-foreground">{correo}</span> ·{" "}
      <button type="button" onClick={() => ir("correo")} className={CLASE_ENLACE}>Cambiar</button>
    </p>
  );
  const campoCorreo = (
    <Input label="Correo" type="email" inputMode="email" autoComplete="username" autoFocus placeholder="laura@tienda.co" value={correo}
      onChange={(e) => setCorreo(e.target.value)} prefix={<Mail className="h-4 w-4" />} required />
  );
  const saludo = nombreCuenta ? `Hola de nuevo, ${nombreCuenta}` : "Hola de nuevo";

  const vistas: Record<Vista, () => ReactNode> = {
    correo: () => (
      <>
        <TituloEntrada titulo="Entra a Zarpi">Con tu correo. Si no tienes cuenta, la creamos en un minuto.</TituloEntrada>
        {avisoSesion && <p role="status" className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">{avisoSesion}</p>}
        <div className="space-y-4">
          <form onSubmit={continuar} noValidate className="space-y-4">
            {campoCorreo}
            {alerta}
            <Button type="submit" size="lg" fullWidth loading={ocupado}>Continuar</Button>
          </form>
          <BotonGoogle clientId={googleClientId} onCredencial={conGoogle} />
        </div>
        <div className="mt-8 border-t border-border pt-5">
          <p className="mb-3 text-center text-sm text-muted-foreground">¿Eres empresa?</p>
          <div className={`grid gap-2 ${onLotes ? "grid-cols-2" : ""}`}>
            <Button variant="secondary" icon={<Building2 className="h-4 w-4" />} onClick={onEmpresa}>Soy importadora</Button>
            {onLotes && <Button variant="secondary" icon={<Tag className="h-4 w-4" />} onClick={onLotes}>Tengo inventario</Button>}
          </div>
        </div>
      </>
    ),
    clave: () => (
      <form onSubmit={conClave} noValidate className="space-y-4">
        <TituloEntrada titulo={saludo}>{correoElegido}</TituloEntrada>
        <input type="hidden" name="username" autoComplete="username" value={correo} readOnly />
        <CampoContrasena valor={clave} onCambio={setClave} />
        {claveMala && (
          <p role="alert" className="text-sm font-medium text-destructive">
            Contraseña incorrecta. <button type="button" onClick={pedirCodigo} className="[font-size:inherit] font-semibold underline underline-offset-2">¿Te enviamos un código?</button>
          </p>
        )}
        {alerta}
        <Button type="submit" size="lg" fullWidth loading={ocupado}>Ingresar</Button>
        <Button type="button" variant="secondary" size="lg" fullWidth disabled={ocupado} icon={<KeyRound className="h-4 w-4" />} onClick={pedirCodigo}>Mejor envíame un código</Button>
        <p className="text-center text-sm"><button type="button" onClick={() => ir("olvide")} className={CLASE_ENLACE}>¿Olvidaste tu contraseña?</button></p>
      </form>
    ),
    codigo: () => codigo && (
      <>
        <TituloEntrada titulo="Revisa tu correo">
          {codigo.aviso && <p className="mb-1 font-medium text-foreground">{codigo.aviso}.</p>}
          Te enviamos un código de 6 números a <span className="[overflow-wrap:anywhere] font-medium text-foreground">{correo}</span>. Si no llega, mira en spam.
        </TituloEntrada>
        <CampoCodigo venceEn={codigo.venceEn} esperaReenvio={codigo.espera} error={error} ocupado={ocupado} textoBoton="Entrar"
          onConfirmar={confirmarCodigo} onReenviar={reenviar} onVolver={() => ir("correo")} />
      </>
    ),
    nueva: () => (
      <form onSubmit={crear} noValidate className="space-y-4">
        <TituloEntrada titulo="Crea tu cuenta">
          {correoElegido}
          {!registroAbierto() && <p className="mt-2">Estamos abriendo por turnos: entras ya y te avisamos por correo cuando puedas enviar solicitudes.</p>}
        </TituloEntrada>
        {camposPersona("Celular")}
        <input type="hidden" name="username" autoComplete="username" value={correo} readOnly />
        <CampoContrasena valor={clave} onCambio={setClave} nueva />
        {aceptaciones}
        {alerta}
        <Button type="submit" size="lg" fullWidth loading={ocupado}>Crear cuenta gratis</Button>
      </form>
    ),
    google: () => (
      <form onSubmit={crear} noValidate className="space-y-4">
        <TituloEntrada titulo={datos.nombre ? `Un paso más, ${datos.nombre.split(" ")[0]}` : "Un paso más"}>
          Entraste con Google · <span className="[overflow-wrap:anywhere] font-medium text-foreground">{correo}</span>
        </TituloEntrada>
        {camposPersona("Celular (para avisos por WhatsApp)")}
        {aceptaciones}
        {alerta}
        <Button type="submit" size="lg" fullWidth loading={ocupado}>Entrar</Button>
      </form>
    ),
    olvide: () => (
      <form onSubmit={recuperar} noValidate className="space-y-4">
        <TituloEntrada titulo={accesoDesconocido ? "Protege tu cuenta" : "Recupera tu contraseña"}>
          {accesoDesconocido ? "Alguien entró desde un equipo nuevo. Si no fuiste tú, cambia tu contraseña ahora." : "Te enviamos un enlace y un código para poner una nueva."}
        </TituloEntrada>
        {campoCorreo}
        {alerta}
        <Button type="submit" size="lg" fullWidth loading={ocupado}>Enviar enlace</Button>
        <p className="text-center text-sm"><button type="button" onClick={() => ir(nombreCuenta ? "clave" : "correo")} className={CLASE_ENLACE}>Volver</button></p>
      </form>
    ),
    "olvide-enviado": () => (
      <div className="space-y-4">
        <TituloEntrada titulo="Revisa tu correo">
          Si <span className="[overflow-wrap:anywhere] font-medium text-foreground">{correo}</span> tiene cuenta, en un momento llega el enlace para cambiar la contraseña.
        </TituloEntrada>
        <Button variant="secondary" size="lg" fullWidth onClick={() => ir("correo")}>Volver a entrar</Button>
      </div>
    ),
  };

  function camposPersona(etiquetaCelular: string) {
    return (
      <>
        <div className="grid grid-cols-2 gap-3">
          <Input label="Nombre" autoComplete="given-name" value={datos.nombre} onChange={(e) => set({ nombre: e.target.value })} maxLength={120} required />
          <Input label="Apellido" autoComplete="family-name" value={datos.apellido} onChange={(e) => set({ apellido: e.target.value })} maxLength={120} required />
        </div>
        <CampoCelular label={etiquetaCelular} indicativo={datos.indicativo} telefono={datos.telefono}
          onIndicativo={(indicativo) => set({ indicativo })} onTelefono={(telefono) => set({ telefono })} />
      </>
    );
  }
  const aceptaciones = (
    <Aceptaciones terminos={datos.terminos} datos={datos.datos} onTerminos={(terminos) => set({ terminos })} onDatos={(d) => set({ datos: d })} />
  );

  return <MarcoEntrada onInicio={onInicio} onPolicy={onPolicy}>{vistas[vista]()}</MarcoEntrada>;
}
