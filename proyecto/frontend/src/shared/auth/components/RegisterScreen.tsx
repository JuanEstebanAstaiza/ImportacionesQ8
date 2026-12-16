import { AvisoPrivacidad } from "@shared/legal/components/InformacionLegal";
import { useEffect, useState } from "react";
import { Building2, CheckCircle2, ChevronLeft, Lock, Mail, Moon, Sun, UserRound } from "lucide-react";
import { toast } from "sonner";

import { Button, Input, Logo, Select } from "@shared/ui/design-system";
import { PublicSicLogo } from "@/components/navigation/PublicSicLogo";
import { Modal } from "@shared/ui/kit/Modal";
import type { LegalPage } from "@shared/legal/types";
import { useBrandTheme } from "@/hooks/useBrandTheme";
import { authService } from "@/services/auth.service";
import { TarjetaReferidos, leerCodigoReferidoDeLaUrl } from "@shared/referidos/TarjetaReferidos";
import type { RegisterRequest } from "@/types/auth";

type RegUserType = "solicitante" | "importadora";
type RegPersonType = "natural" | "juridica";

export function RegisterScreen({onBack,onSuccess,onPolicy,publicarLotes=false}:{/** Llega de «Quiero publicar lotes» de Liquidaciones: solo publican las empresas. */publicarLotes?:boolean;onBack:()=>void;onSuccess:(email:string,role:"solicitante"|"importadora")=>void;onPolicy:(page:LegalPage)=>void}) {
  const [userType,setUserType]=useState<RegUserType>(publicarLotes?"importadora":"solicitante");
  const [personType,setPersonType]=useState<RegPersonType>("natural");
  const [paso,setPaso]=useState<"tipo"|"persona"|"formulario">(publicarLotes?"formulario":"tipo");
  const [acceptedTerms,setAcceptedTerms]=useState(false);
  const [acceptedData,setAcceptedData]=useState(false);
  const [acceptedPromotions,setAcceptedPromotions]=useState(false);
  const accepted=acceptedTerms&&acceptedData;
  const [loading,setLoading]=useState(false);
  const [success,setSuccess]=useState(false);
  const [registeredEmail,setRegisteredEmail]=useState("");
  // El correo con el código puede no salir (SMTP caído): se avisa y se deja reenviar.
  const [correoEnviado,setCorreoEnviado]=useState(true);
  const [enListaEspera,setEnListaEspera]=useState(false);
  const [registeredRole,setRegisteredRole]=useState<"solicitante"|"importadora">("solicitante");
  const [reenviando,setReenviando]=useState(false);
  const [esperaReenvio,setEsperaReenvio]=useState(0);
  useEffect(()=>{
    if(esperaReenvio<=0)return;
    const t=window.setTimeout(()=>setEsperaReenvio(s=>s-1),1000);
    return ()=>window.clearTimeout(t);
  },[esperaReenvio]);
  const [otpCode,setOtpCode]=useState("");
  const [otpLoading,setOtpLoading]=useState(false);
  const [otpError,setOtpError]=useState("");
  const [otpSuccess,setOtpSuccess]=useState(false);
  const [submitError,setSubmitError]=useState("");
  const { dark, toggleTheme } = useBrandTheme();
  const [form,setForm]=useState({
    email:"",docType:"CC",docNum:"",name:"",lastName:"",phone:"",country:"+57",
    nit:"",razonSocial:"",repEmail:"",repPhone:"",repCountry:"+57",password:"",confirmPassword:"",
    nombreNegocio:"",tipoNegocio:"",ciudad:"",nombreRepresentante:"",
  });

  function f(k:string,v:string){setForm(p=>({...p,[k]:v}));}

  function getErrorMessage(error: unknown){
    if(error instanceof Error&&error.message){
      return error.message;
    }
    if(typeof error==="string"&&error){
      return error;
    }
    if(typeof error==="object"&&error!==null){
      const response="response" in error?error.response:undefined;
      if(typeof response==="object"&&response!==null&&"data" in response){
        const data=response.data;
        if(typeof data==="object"&&data!==null&&"detail" in data){
          const detail=data.detail;
          if(typeof detail==="string"&&detail){
            return detail;
          }
        }
      }
    }
    return "No se pudo completar el registro";
  }

  async function submit(e:React.FormEvent){
    e.preventDefault();
    if(!accepted||loading)return;

    setSubmitError("");

    const clave = String(form.password ?? "").trim();
    if(clave.length<8){
      setSubmitError("La contraseña debe tener minimo 8 caracteres.");
      return;
    }
    if(form.password!==form.confirmPassword){
      setSubmitError("Las contraseñas no coinciden.");
      return;
    }

    const esImportadora=userType==="importadora";
    const esNatural=personType==="natural";
    const email=(esImportadora?form.repEmail:esNatural?form.email:form.repEmail).trim();
    const telefono=(esImportadora||!esNatural?form.repPhone:form.phone).trim();
    const indicativo=(esImportadora||!esNatural?form.repCountry:form.country).trim();
    const codigoReferido=leerCodigoReferidoDeLaUrl();

    try{
      setLoading(true);
      const respuesta=esImportadora
        ?await authService.registerImporter({
          email,
          password:clave,
          nombre_empresa:String(form.razonSocial??"").trim(),
          nit:String(form.nit??"").trim(),
          nombre_representante:String(form.nombreRepresentante??"").trim(),
          indicativo_pais_telefono:indicativo,
          telefono,
          acepto_terminos:acceptedTerms,
          acepto_politica_datos:acceptedData,
          acepto_promociones:acceptedPromotions,
        })
        :await authService.register({
          email,
          password:clave,
          rol:"solicitante",
          tipo_persona:personType,
          ...(esNatural
            ? {
              tipo_documento:String(form.docType??"").trim()||undefined,
              numero_documento:String(form.docNum??"").trim()||undefined,
              nombre:String(form.name??"").trim(),
              apellido:String(form.lastName??"").trim(),
            }
            : { nit:String(form.nit??"").trim(),razon_social:String(form.razonSocial??"").trim() }),
          indicativo_pais_telefono:indicativo,
          telefono,
          nombre_negocio:String(form.nombreNegocio??"").trim()||undefined,
          tipo_negocio:String(form.tipoNegocio??"").trim()||undefined,
          ciudad:String(form.ciudad??"").trim()||undefined,
          acepto_terminos:acceptedTerms,
          acepto_politica_datos:acceptedData,
          acepto_promociones:acceptedPromotions,
          ...(codigoReferido?{codigo_referido:codigoReferido}:{}),
        });
      setRegisteredEmail(email);
      setRegisteredRole(esImportadora?"importadora":"solicitante");
      setCorreoEnviado(respuesta.correo_enviado!==false);
      setEnListaEspera(respuesta.en_lista_espera===true);
      setEsperaReenvio(respuesta.correo_enviado===false?0:60);
      setSuccess(true);
    }catch(error){
      setSubmitError(getErrorMessage(error));
    }finally{
      setLoading(false);
    }
  }

  async function reenviarCodigo(){
    if(!registeredEmail||reenviando||esperaReenvio>0)return;
    try{
      setReenviando(true);
      setOtpError("");
      await authService.resendOtp({ email: registeredEmail, proposito: "verificacion_email" });
      setCorreoEnviado(true);
      setEsperaReenvio(60);
      toast.success("Te enviamos un código nuevo. Revisa también la carpeta de spam.");
    }catch(error){
      setOtpError(getErrorMessage(error));
    }finally{
      setReenviando(false);
    }
  }

  async function verifyOtp(e:React.FormEvent){
    e.preventDefault();
    if(otpLoading)return;

    const normalizedOtp=String(otpCode ?? "").trim();
    if(normalizedOtp.length!==6){
      setOtpError("Ingresa un codigo OTP valido de 6 digitos.");
      return;
    }

    if(!registeredEmail){
      setOtpError("No se encontro el correo de registro para verificar la cuenta.");
      return;
    }

    try{
      setOtpLoading(true);
      setOtpError("");
      await authService.verifyEmail({ email: registeredEmail, otp: normalizedOtp });
      setOtpSuccess(true);
      setTimeout(()=>onSuccess(registeredEmail,registeredRole),1200);
    }catch(error){
      setOtpError(getErrorMessage(error));
    }finally{
      setOtpLoading(false);
    }
  }

  const countryPhones=["+57","+1","+52","+34","+44","+49","+55","+54","+56","+51"];
  if(success)return(
    <div className="min-h-screen flex flex-col bg-background items-center justify-center px-4">
      <div className="bg-white rounded-2xl border border-border shadow-sm p-8 max-w-sm w-full text-center relative z-10">
        {!otpSuccess?(
          <>
            <CheckCircle2 className="w-12 h-12 text-emerald-500 mx-auto mb-4"/>
            <h2 className="text-lg font-semibold mb-2">¡Registro exitoso!</h2>
            {enListaEspera&&<p className="text-sm font-medium text-amber-700 dark:text-amber-300 mb-3">Tu cuenta quedó en la lista de espera de apertura: ya puedes entrar y conocer Zarpi, y te avisaremos por correo cuando puedas publicar solicitudes.</p>}
            {correoEnviado?(
              <p className="text-sm text-muted-foreground mb-4">Te enviamos un código de 6 dígitos a <span className="font-medium text-foreground">{registeredEmail||"tu correo"}</span>. Si no llega en un par de minutos, revisa la carpeta de spam.</p>
            ):(
              <p className="text-sm text-amber-700 dark:text-amber-300 mb-4">Creamos tu cuenta, pero no pudimos enviarte el código a <span className="font-medium">{registeredEmail||"tu correo"}</span>. Pide uno nuevo abajo.</p>
            )}

            <form onSubmit={verifyOtp} className="space-y-3 text-left">
              <Input
                label="Codigo OTP"
                value={otpCode}
                onChange={e=>setOtpCode(e.target.value)}
                placeholder="123456"
                inputMode="numeric"
                maxLength={6}
                required
              />
              {otpError&&<p className="text-xs text-destructive text-left">{otpError}</p>}
              <Button type="submit" variant="primary" fullWidth loading={otpLoading}>
                {!otpLoading&&"Activar cuenta"}
              </Button>
            </form>

            <button
              type="button"
              onClick={()=>{void reenviarCodigo();}}
              disabled={reenviando||esperaReenvio>0}
              className="mt-3 text-xs font-medium text-primary hover:underline disabled:cursor-not-allowed disabled:text-muted-foreground disabled:no-underline dark:text-accent"
            >
              {reenviando?"Enviando...":esperaReenvio>0?`Reenviar código en ${esperaReenvio} s`:"Reenviar código"}
            </button>

            <button type="button" onClick={onBack} className="mt-4 text-xs text-muted-foreground hover:text-foreground">Volver al inicio</button>
          </>
        ):(
          <>
            <CheckCircle2 className="w-12 h-12 text-emerald-500 mx-auto mb-4"/>
            <h2 className="text-lg font-semibold mb-2">¡Cuenta activada con Éxito!</h2>
            <p className="text-sm text-muted-foreground">Redirigiendo al inicio de sesión…</p>
          </>
        )}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <header className="flex items-center justify-between border-b border-border bg-background px-4 py-3.5 relative z-10 sm:px-6">
        <Logo/>
        <div className="flex items-center gap-1.5 w-fit">
          <button
            onClick={toggleTheme}
            title={dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}
            aria-label={dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}
            className="w-8 h-8 flex items-center justify-center rounded-lg text-muted-foreground hover:bg-primary hover:text-primary-foreground dark:hover:bg-accent dark:hover:text-accent-foreground transition-colors"
          >
            {dark ? <Sun className="w-4 h-4"/> : <Moon className="w-4 h-4"/>}
          </button>
          <Button variant="ghost" size="sm" icon={<ChevronLeft className="w-3.5 h-3.5"/>} onClick={onBack}>Volver</Button>
        </div>
      </header>

      <main className="relative flex flex-1 items-start justify-center overflow-hidden px-4 py-6 sm:items-center sm:py-10">
        {/* Fondo con z-0 */}
        <div className="absolute inset-0 z-0 pointer-events-none">
          <img
            src={dark ? "/brand/fondo-1.png" : "/brand/fondo-4.png"}
            alt="Fondo de registro"
            className="auth-background w-full h-full object-cover object-center transition-all duration-300"
          />
        </div>

        {/* Card principal con z-10 por encima de la imagen */}
        <div className="relative z-10 w-full max-w-[480px]">
          <div className="bg-white rounded-2xl border border-border shadow-sm">
            <div className="px-5 pt-6 pb-2 sm:px-8 sm:pt-8">
              {paso === "tipo" && (
                <>
                  <h1 className="text-xl font-semibold tracking-tight mb-1">¿Cómo vas a usar Zarpi?</h1>
                  <p className="text-sm text-muted-foreground mb-6">Puedes cambiarlo después escribiéndonos.</p>
                  <div className="flex flex-col gap-3 mb-6">
                    {(["solicitante", "importadora"] as const).map(t => (
                      <button
                        type="button"
                        key={t}
                        onClick={() => { setUserType(t); setPaso(t === "solicitante" ? "persona" : "formulario"); }}
                        className="w-full text-left p-4 flex items-start gap-3 border border-border rounded-xl transition-all hover:border-primary/40 dark:hover:border-accent/40"
                      >
                        {t === "solicitante" ? <UserRound className="w-5 h-5 mt-0.5 text-primary dark:text-accent" /> : <Building2 className="w-5 h-5 mt-0.5 text-primary dark:text-accent" />}
                        <span className="block">
                          <span className="block text-sm font-semibold">{t === "solicitante" ? "Quiero importar" : "Soy empresa importadora"}</span>
                          <span className="block text-xs text-muted-foreground mt-0.5">
                            {t === "solicitante"
                              ? "Pide propuestas de empresas importadoras verificadas y elige la que más te sirva."
                              : "Recibe solicitudes de comerciantes y envía tus propuestas. Primero verificamos tu empresa."}
                          </span>
                          {t === "solicitante" && <span className="inline-block mt-2 rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-semibold text-primary dark:bg-accent/15 dark:text-accent">Gratis durante el lanzamiento</span>}
                        </span>
                      </button>
                    ))}
                  </div>
                </>
              )}

              {paso === "persona" && (
                <>
                  <h1 className="text-xl font-semibold tracking-tight mb-1">¿Quién va a importar?</h1>
                  <p className="text-sm text-muted-foreground mb-6">Elige cómo vas a registrarte.</p>
                  <div className="flex gap-2 mb-4">
                    {(["natural", "juridica"] as const).map(t => (
                      <button
                        type="button"
                        key={t}
                        onClick={() => { setPersonType(t); setPaso("formulario"); }}
                        className="flex-1 py-4 flex flex-col items-center gap-1.5 border border-border rounded-xl text-xs font-semibold transition-all hover:border-primary/40 dark:hover:border-accent/40"
                      >
                        {t === "natural" ? <UserRound className="w-5 h-5" /> : <Building2 className="w-5 h-5" />}
                        {t === "natural" ? "Persona natural" : "Persona jurídica"}
                      </button>
                    ))}
                  </div>
                  <button type="button" onClick={() => setPaso("tipo")} className="mb-4 text-xs text-muted-foreground hover:underline">← Cambiar tipo de cuenta</button>
                </>
              )}

              {paso === "formulario" && (
                <>
                  <h1 className="text-xl font-semibold tracking-tight mb-1">{publicarLotes && userType === "importadora" ? "Publica tus lotes en Liquidaciones" : "Crear cuenta"}</h1>
                  <p className="text-sm text-muted-foreground mb-6">
                    {publicarLotes && userType === "importadora" ? "Cuenta de empresa" : userType === "importadora" ? "Empresa importadora" : personType === "natural" ? "Quiero importar · Persona natural" : "Quiero importar · Persona jurídica"}
                    {" · "}
                    <button type="button" onClick={() => setPaso(userType === "importadora" ? "tipo" : "persona")} className="[font-size:inherit] underline">Cambiar</button>
                  </p>
                </>
              )}
            </div>

            {paso === "formulario" && <div className="px-5 pb-6 sm:px-8 sm:pb-8">
              {userType === "importadora" ? (
                <form onSubmit={submit} noValidate className="space-y-4">
                  <p className="text-sm text-muted-foreground">
                    {publicarLotes
                      ? <>Crea la cuenta de tu empresa y, al entrar, abres «Publicar liquidación». Si ya tienes cuenta, <button type="button" onClick={onBack} className="[font-size:inherit] font-medium text-primary underline dark:text-accent">inicia sesión</button>.</>
                      : "Crea la cuenta de tu empresa. La ficha quedará inactiva hasta que el equipo revise el expediente."}
                  </p>
                  <Input label="Nombre de la empresa" value={form.razonSocial} onChange={e=>f("razonSocial",e.target.value)} required/>
                  <Input label="NIT" value={form.nit} onChange={e=>f("nit",e.target.value)} required/>
                  <Input label="Nombre del representante" value={form.nombreRepresentante} onChange={e=>f("nombreRepresentante",e.target.value)} required/>
                  <Input label="Correo del representante" type="email" value={form.repEmail} onChange={e=>f("repEmail",e.target.value)} prefix={<Mail className="w-4 h-4"/>} required/>
                  <Input label="Contraseña" type="password" placeholder="Mínimo 8 caracteres" value={form.password} onChange={e=>f("password",e.target.value)} prefix={<Lock className="w-4 h-4"/>} required/>
                  <Input label="Confirmar contraseña" type="password" value={form.confirmPassword} onChange={e=>f("confirmPassword",e.target.value)} prefix={<Lock className="w-4 h-4"/>} required/>
                  <div className="flex gap-2">
                    <Select label="País" value={form.repCountry} onChange={e=>f("repCountry",e.target.value)} className="w-24">{countryPhones.map(c=><option key={c}>{c}</option>)}</Select>
                    <div className="flex-1"><Input label="Teléfono" placeholder="300 123 4567" value={form.repPhone} onChange={e=>f("repPhone",e.target.value)} required/></div>
                  </div>
                  {submitError&&<p className="text-xs text-destructive">{submitError}</p>}
                  <div className="space-y-3">
                    <label className="flex items-start gap-2.5 text-xs text-muted-foreground">
                      <input type="checkbox" checked={acceptedTerms} onChange={e=>setAcceptedTerms(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary"/>
                      <span>Acepto los <button type="button" onClick={()=>onPolicy("terms")} className="[font-size:inherit] underline">Términos y Condiciones</button>.</span>
                    </label>
                    <label className="flex items-start gap-2.5 text-xs text-muted-foreground">
                      <input type="checkbox" checked={acceptedData} onChange={e=>setAcceptedData(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary"/>
                      <span>Autorizo el tratamiento de mis datos según la <button type="button" onClick={()=>onPolicy("data")} className="[font-size:inherit] underline">Política de Tratamiento de Datos</button>.</span>
                    </label>
                    <label className="flex items-start gap-2.5 text-xs text-muted-foreground">
                      <input type="checkbox" checked={acceptedPromotions} onChange={e=>setAcceptedPromotions(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary"/>
                      <span>Quiero recibir novedades y comunicaciones promocionales (opcional).</span>
                    </label>
                    <AvisoPrivacidad finalidad="crear tu cuenta, verificarla y prestarte el servicio" onPolicy={()=>onPolicy("data")}/>
                  </div>
                  <Button type="submit" variant="primary" fullWidth loading={loading} disabled={!accepted} className="h-10 uppercase tracking-wide text-[13px]">
                    {!loading&&"Crear cuenta de empresa"}
                  </Button>
                  <p className="text-center text-xs text-muted-foreground">¿Ya tienes cuenta? <button type="button" onClick={onBack} className="[font-size:inherit] text-primary hover:underline font-medium">Iniciar sesión</button></p>
                </form>
              ):(
                <form onSubmit={submit} noValidate>
                  <div className="space-y-4">
                    {personType==="natural"?(
                      <>
                        <Input label="Correo electrónico" type="email" placeholder="correo@ejemplo.com" value={form.email} onChange={e=>f("email",e.target.value)} prefix={<Mail className="w-4 h-4"/>} required/>
                        <Input label="Contrasena" type="password" placeholder="Minimo 8 caracteres" value={form.password} onChange={e=>f("password",e.target.value)} prefix={<Lock className="w-4 h-4"/>} required/>
                        <Input label="Confirmar contrasena" type="password" placeholder="Repite tu contraseña" value={form.confirmPassword} onChange={e=>f("confirmPassword",e.target.value)} prefix={<Lock className="w-4 h-4"/>} required/>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <Input label="Nombre(s)" placeholder="Ana" value={form.name} onChange={e=>f("name",e.target.value)} required/>
                          <Input label="Apellidos" placeholder="García" value={form.lastName} onChange={e=>f("lastName",e.target.value)} required/>
                        </div>
                        <div className="flex gap-2">
                          <Select label="País" value={form.country} onChange={e=>f("country",e.target.value)} className="w-24">{countryPhones.map(c=><option key={c}>{c}</option>)}</Select>
                          <div className="flex-1"><Input label="Teléfono" placeholder="310 123 4567" value={form.phone} onChange={e=>f("phone",e.target.value)} required/></div>
                        </div>
                      </>
                    ):(
                      <>
                        <Input label="Correo del representante" type="email" placeholder="representante@empresa.com" value={form.repEmail} onChange={e=>f("repEmail",e.target.value)} prefix={<Mail className="w-4 h-4"/>} required/>
                        <Input label="Contrasena" type="password" placeholder="Minimo 8 caracteres" value={form.password} onChange={e=>f("password",e.target.value)} prefix={<Lock className="w-4 h-4"/>} required/>
                        <Input label="Confirmar contrasena" type="password" placeholder="Repite tu contraseña" value={form.confirmPassword} onChange={e=>f("confirmPassword",e.target.value)} prefix={<Lock className="w-4 h-4"/>} required/>
                        <Input label="NIT" placeholder="900.123.456-7" value={form.nit} onChange={e=>f("nit",e.target.value)} required/>
                        <Input label="Razón social" placeholder="Mi Empresa S.A.S." value={form.razonSocial} onChange={e=>f("razonSocial",e.target.value)} required/>
                        <div className="flex gap-2">
                          <Select label="País" value={form.repCountry} onChange={e=>f("repCountry",e.target.value)} className="w-24">{countryPhones.map(c=><option key={c}>{c}</option>)}</Select>
                          <div className="flex-1"><Input label="Teléfono" placeholder="310 123 4567" value={form.repPhone} onChange={e=>f("repPhone",e.target.value)} required/></div>
                        </div>
                      </>
                    )}
                    <div className="border-t border-border pt-4 space-y-4">
                      <p className="text-sm font-medium">Información del negocio (opcional)</p>
                      <Input label="Nombre del negocio" value={form.nombreNegocio} onChange={e=>f("nombreNegocio",e.target.value)}/>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <Input label="Tipo de negocio" placeholder="Comercio, industria..." value={form.tipoNegocio} onChange={e=>f("tipoNegocio",e.target.value)}/>
                        <Input label="Ciudad" value={form.ciudad} onChange={e=>f("ciudad",e.target.value)}/>
                      </div>
                    </div>
                    {submitError&&<p className="text-xs text-destructive">{submitError}</p>}
                    <div className="space-y-3 mt-1">
                      <label className="flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer">
                        <input type="checkbox" checked={acceptedTerms} onChange={e=>setAcceptedTerms(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary"/>
                        <span>Acepto los <button type="button" onClick={()=>onPolicy("terms")} className="[font-size:inherit] underline">Términos y Condiciones</button>.</span>
                      </label>
                      <label className="flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer">
                        <input type="checkbox" checked={acceptedData} onChange={e=>setAcceptedData(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary"/>
                        <span>Autorizo el tratamiento de mis datos según la <button type="button" onClick={()=>onPolicy("data")} className="[font-size:inherit] underline">Política de Tratamiento de Datos</button>.</span>
                      </label>
                      <label className="flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer">
                        <input type="checkbox" checked={acceptedPromotions} onChange={e=>setAcceptedPromotions(e.target.checked)} className="mt-0.5 h-4 w-4 accent-primary"/>
                        <span>Quiero recibir novedades y comunicaciones promocionales (opcional).</span>
                      </label>
                      <AvisoPrivacidad finalidad="crear tu cuenta, verificarla y prestarte el servicio" onPolicy={()=>onPolicy("data")}/>
                    </div>
                    <Button
                      type="submit"
                      variant="primary"
                      fullWidth loading={loading}
                      disabled={!accepted}
                      className="mt-1 h-10 uppercase tracking-wide text-[13px] dark:bg-accent dark:hover:bg-accent dark:text-black">
                        {!loading&&"Crear cuenta"}
                    </Button>
                    <p className="text-center text-xs text-muted-foreground">¿Ya tienes cuenta <button type="button" onClick={onBack} className="[font-size:inherit] text-purple-600 dark:text-green-500 hover:underline font-medium">Iniciar sesión</button></p>
                  </div>
                </form>
              )}
            </div>}
          </div>
        </div>
      </main>

      <footer className="flex flex-wrap items-center justify-center gap-4 border-t border-border bg-background py-4 text-center text-xs text-muted-foreground relative z-10">
        <span>® 2026 Zarpi</span>
        <button onClick={() => onPolicy("data")} className="transition-colors hover:text-foreground">
          Tratamiento de Datos
        </button>
        <button onClick={() => onPolicy("terms")} className="transition-colors hover:text-foreground">
          Términos
        </button>
        <button onClick={() => onPolicy("payments")} className="transition-colors hover:text-foreground">
          Pagos y Reembolsos
        </button>
        <PublicSicLogo />
      </footer>
    </div>
  );
}
