import { useCallback, useEffect, useState } from "react";
import { FileUp, Landmark, Loader2, Plus, ShieldAlert } from "lucide-react";
import { toast } from "sonner";

import { irARuta } from "@/app/rutas";
import { ApiError } from "@/services/api-client";
import { businessService } from "@/services/business.service";
import { cuentasService, type CodigoEnviado, type CuentaInscrita, type DatosCuenta, type PanelCuentas } from "@/services/cuentas.service";
import type { SidebarCtrl } from "@/types/portal";
import { formatFechaColombia } from "@/utils/format";
import { CampoCodigo } from "@shared/ui/CampoCodigo";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { HistorialCuentas } from "@shared/ui/HistorialCuentas";
import { Button, Card, Input, Select } from "@shared/ui/design-system";
import { PantallaPortal } from "@shared/layout/PantallaPortal";
import { ChipEstadoCuenta, RUTA_CUENTAS, cuentaCorta } from "./cuentas";

const RUTA_NUEVA = `${RUTA_CUENTAS}/nueva`;
const EXPEDIENTE = { label: "Expediente", onClick: () => irARuta("/empresa/expediente") };
const mensajeDe = (e: unknown, si: string) => (e instanceof Error ? e.message : si);

function usePanelCuentas() {
  const [panel, setPanel] = useState<PanelCuentas | null>(null);
  const [error, setError] = useState("");
  const cargar = useCallback(() => cuentasService.panel().then(setPanel).catch((e) => setError(mensajeDe(e, "No se pudieron cargar las cuentas."))), []);
  useEffect(() => { void cargar(); }, [cargar]);
  return { panel, error, cargar };
}

/** Expediente › Cuentas inscritas: la que ven los compradores, la que espera revisión y el historial. */
export function CuentasInscritasScreen({ sb }: { sb: SidebarCtrl }) {
  const { panel, error, cargar } = usePanelCuentas();
  const [ventana, preguntar] = useConfirmacion();
  const [ocupada, setOcupada] = useState("");

  const elegir = async (cuenta: CuentaInscrita) => {
    if (!(await preguntar({
      titulo: "¿Usar esta cuenta como principal?",
      descripcion: `Las operaciones nuevas se pagarán a ${cuentaCorta(cuenta)}. Las que ya están en curso siguen con la suya.`,
      confirmar: "Sí, usarla", irreversible: false,
    }))) return;
    setOcupada(cuenta.id);
    try {
      await cuentasService.usarComoPrincipal(cuenta.id);
      await cargar();
      toast.success("Listo. Es la cuenta de tus operaciones nuevas.");
    } catch (e) {
      toast.error(mensajeDe(e, "No se pudo cambiar la cuenta principal."));
    } finally {
      setOcupada("");
    }
  };

  const enRevision = panel?.cuentas.some((c) => c.estado === "por_verificar");
  return (
    <PantallaPortal sb={sb} active="imp-expediente" titulo="Cuentas inscritas" padre={EXPEDIENTE}>
      {ventana}
      <div className="mx-auto max-w-4xl space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold">Cuentas inscritas</h1>
            <p className="text-sm text-muted-foreground">Los compradores solo ven las verificadas. Todas deben estar a nombre de tu empresa.</p>
          </div>
          <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => irARuta(RUTA_NUEVA)}>Inscribir cuenta</Button>
        </div>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {!panel && !error && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />Cargando cuentas…</p>}
        {enRevision && (
          <p role="status" className="rounded-lg border border-border bg-card p-3 text-sm">
            Recibimos tu cuenta nueva. Zarpi la revisa contra la certificación en máximo 1 día hábil.
          </p>
        )}
        {panel?.cuentas.length === 0 && (
          <Card padding="md"><p className="text-sm text-muted-foreground">Todavía no inscribes ninguna cuenta. Sin una verificada, tus compradores no pueden pagarte.</p></Card>
        )}
        {panel?.cuentas.map((cuenta) => (
          <Card key={cuenta.id} padding="md" className="space-y-2">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium">{cuentaCorta(cuenta)}</p>
                <p className="text-sm text-muted-foreground">{cuenta.titular}</p>
                <p className="text-xs text-muted-foreground">
                  {cuenta.creada_por ? `Inscrita por ${cuenta.creada_por}` : "Inscrita"}{cuenta.creada_en ? ` · ${formatFechaColombia(cuenta.creada_en)}` : ""}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {cuenta.principal && cuenta.verificada && <span className="rounded bg-secondary px-2 py-0.5 text-xs font-medium">Principal</span>}
                <ChipEstadoCuenta estado={cuenta.estado} />
              </div>
            </div>
            {cuenta.motivo_rechazo && <p className="text-sm text-destructive">{cuenta.motivo_rechazo}</p>}
            {cuenta.estado === "detenida" && <p className="text-sm text-destructive">Alguien de tu empresa marcó «No fui yo». Escríbele a Zarpi si fue un error.</p>}
            {cuenta.estado === "rechazada" && <Button variant="secondary" size="sm" onClick={() => irARuta(RUTA_NUEVA)}>Subir otra certificación</Button>}
            {cuenta.estado === "verificada" && (cuenta.principal
              ? <p className="text-xs text-muted-foreground">Es la que ven los compradores en las operaciones nuevas.</p>
              : <Button variant="secondary" size="sm" loading={ocupada === cuenta.id} disabled={Boolean(ocupada)} onClick={() => void elegir(cuenta)}>Usar como principal</Button>)}
          </Card>
        ))}
        {panel && <p className="text-xs text-muted-foreground">La operación conserva hasta el final la cuenta con la que nació. Si tienes varias verificadas, eliges cuál al crear la operación.</p>}
        {panel && <HistorialCuentas cambios={panel.historial} />}
      </div>
    </PantallaPortal>
  );
}

type Formulario = DatosCuenta & { otro_banco: string };
const VACIO: Formulario = {
  banco: "", otro_banco: "", tipo_cuenta: "ahorros", titular: "", nit_titular: "", numero_cuenta: "", numero_cuenta_repetido: "",
  certificacion_archivo_id: "", certificacion_fecha: "", reemplaza: true,
};
const soloDigitos = (valor: string) => valor.replace(/\D/g, "");

function problema(f: Formulario, hayArchivo: boolean): string {
  if (!f.banco) return "Elige el banco.";
  if (f.banco === "Otro" && f.otro_banco.trim().length < 2) return "Escribe el nombre del banco.";
  if (soloDigitos(f.numero_cuenta).length < 6) return "El número de cuenta debe tener al menos 6 dígitos.";
  if (soloDigitos(f.numero_cuenta) !== soloDigitos(f.numero_cuenta_repetido)) return "Los dos números de cuenta no coinciden.";
  if (f.titular.trim().length < 2) return "Escribe el titular de la cuenta.";
  if (!f.nit_titular.trim()) return "Escribe el NIT del titular.";
  if (!hayArchivo) return "Adjunta la certificación bancaria en PDF.";
  if (!f.certificacion_fecha) return "Indica la fecha de la certificación.";
  return "";
}

/** Datos → código → enviada a revisión. Sin el código no se guarda nada. */
export function NuevaCuentaScreen({ sb }: { sb: SidebarCtrl }) {
  const { panel, error: errorPanel } = usePanelCuentas();
  const [form, setForm] = useState<Formulario>(VACIO);
  const [archivo, setArchivo] = useState<File | null>(null);
  const [codigo, setCodigo] = useState<CodigoEnviado | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");
  const [bloqueo, setBloqueo] = useState("");

  const activa = panel?.cuentas.find((c) => c.principal && c.estado === "verificada");
  const sinNit = Boolean(panel && !panel.nit);

  useEffect(() => {
    if (panel) setForm((f) => ({ ...f, titular: f.titular || panel.titular, nit_titular: f.nit_titular || panel.nit || "" }));
  }, [panel]);

  const poner = <K extends keyof Formulario>(campo: K, valor: Formulario[K]) => {
    setError("");
    setForm((f) => ({ ...f, [campo]: valor }));
  };
  const fallo = (e: unknown) => {
    const texto = mensajeDe(e, "No se pudo completar. Inténtalo otra vez.");
    if (e instanceof ApiError && e.status === 423) setBloqueo(texto);
    else setError(texto);
  };

  const pedirCodigo = async () => {
    const falta = problema(form, Boolean(archivo || form.certificacion_archivo_id));
    setError(falta);
    if (falta) return;
    setOcupado(true);
    try {
      let datos = form;
      if (archivo) {
        const subido = await businessService.uploadDocumentFile(archivo, null, "expediente-importador");
        datos = { ...form, certificacion_archivo_id: subido.id };
        setForm(datos);
        setArchivo(null);
      }
      setCodigo(await cuentasService.pedirCodigo(datos));
    } catch (e) {
      fallo(e);
    } finally {
      setOcupado(false);
    }
  };

  const confirmar = async (digitos: string) => {
    setOcupado(true);
    setError("");
    try {
      await cuentasService.inscribir(form, digitos);
      toast.success("Recibimos tu cuenta nueva. Zarpi la revisa antes de mostrarla.");
      irARuta(RUTA_CUENTAS);
    } catch (e) {
      fallo(e);
    } finally {
      setOcupado(false);
    }
  };

  const sigueActiva = activa && (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-sm">
      <span><span className="block text-xs text-muted-foreground">Cuenta que sigue activa</span>{cuentaCorta(activa)}</span>
      <ChipEstadoCuenta estado={activa.estado} />
    </div>
  );

  let contenido;
  if (bloqueo) {
    contenido = (
      <Card padding="md" className="space-y-4">
        <h1 className="flex items-center gap-2 text-lg font-semibold"><ShieldAlert className="h-5 w-5 text-destructive" />Cambio bloqueado</h1>
        <p role="alert" className="text-sm">{bloqueo}</p>
        {sigueActiva}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => irARuta("/ayuda")}>Hablar con soporte</Button>
          <Button variant="ghost" onClick={() => irARuta(RUTA_CUENTAS)}>Ver mis cuentas</Button>
        </div>
      </Card>
    );
  } else if (codigo) {
    contenido = (
      <Card padding="md" className="space-y-5">
        <div className="text-center">
          <h1 className="text-lg font-semibold">Confirma que eres tú</h1>
          <p className="text-sm text-muted-foreground">
            Te enviamos un código de 6 dígitos a {codigo.correo}{codigo.whatsapp ? ` y por WhatsApp al ${codigo.whatsapp}` : ""}.
          </p>
        </div>
        <CampoCodigo venceEn={codigo.vence_en} esperaReenvio={codigo.reenviar_en_segundos} error={error} ocupado={ocupado}
          textoBoton="Confirmar cambio" onConfirmar={(c) => void confirmar(c)} onReenviar={() => void pedirCodigo()}
          onVolver={() => { setError(""); setCodigo(null); }}>
          <p className="rounded-lg bg-secondary p-3 text-sm">
            Vas a inscribir {cuentaCorta({ banco: form.banco === "Otro" ? form.otro_banco : form.banco, tipo_cuenta: form.tipo_cuenta, ultimos_digitos: soloDigitos(form.numero_cuenta).slice(-4) })}.
            {" "}Las operaciones que ya están en curso siguen pagándose a la cuenta con la que nacieron.
          </p>
        </CampoCodigo>
      </Card>
    );
  } else {
    contenido = (
      <Card padding="md" className="space-y-4">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold"><Landmark className="h-5 w-5 text-primary dark:text-accent" />{activa ? "Cambiar o agregar una cuenta" : "Inscribir cuenta"}</h1>
          <p className="text-sm text-muted-foreground">La cuenta a la que te pagan los compradores.</p>
        </div>
        {sigueActiva}
        {sinNit && <p role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Primero registra el NIT en el <a className="font-semibold underline" href="/empresa/expediente">Expediente</a>: la cuenta debe estar a nombre de ese mismo NIT.</p>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Select label="Banco" value={form.banco} onChange={(e) => poner("banco", e.target.value)}>
            <option value="">Elige el banco</option>
            {panel?.bancos.map((b) => <option key={b} value={b}>{b}</option>)}
          </Select>
          <Select label="Tipo de cuenta" value={form.tipo_cuenta} onChange={(e) => poner("tipo_cuenta", e.target.value)}>
            <option value="ahorros">Ahorros</option>
            <option value="corriente">Corriente</option>
          </Select>
          {form.banco === "Otro" && (
            <div className="sm:col-span-2"><Input label="Nombre del banco" value={form.otro_banco} maxLength={80} onChange={(e) => poner("otro_banco", e.target.value)} /></div>
          )}
          <Input label="Número de cuenta" inputMode="numeric" autoComplete="off" value={form.numero_cuenta} maxLength={30} onChange={(e) => poner("numero_cuenta", e.target.value)} />
          <Input label="Repite el número" inputMode="numeric" autoComplete="off" value={form.numero_cuenta_repetido} maxLength={30}
            onPaste={(e) => e.preventDefault()} onChange={(e) => poner("numero_cuenta_repetido", e.target.value)} />
          <Input label="Titular, como aparece en la certificación" value={form.titular} maxLength={150} onChange={(e) => poner("titular", e.target.value)} />
          <Input label="NIT del titular" value={form.nit_titular} maxLength={30} hint="El mismo NIT de tu expediente." onChange={(e) => poner("nit_titular", e.target.value)} />
          <div className="space-y-1.5">
            <p className="text-sm font-medium">Certificación bancaria (PDF)</p>
            <label className="flex min-h-10 cursor-pointer items-center gap-2 rounded-lg border border-dashed border-border px-3 text-sm focus-within:ring-2 focus-within:ring-primary/30">
              <FileUp className="h-4 w-4 shrink-0" />
              <span className="min-w-0 truncate">{archivo?.name ?? (form.certificacion_archivo_id ? "PDF adjunto. Toca para cambiarlo" : "Adjuntar PDF")}</span>
              <input type="file" accept="application/pdf,.pdf" aria-label="Certificación bancaria" className="sr-only" onChange={(e) => { setError(""); setArchivo(e.target.files?.[0] ?? null); }} />
            </label>
          </div>
          <Input label="Fecha de la certificación" type="date" hint="De menos de 30 días." value={form.certificacion_fecha} max={new Date().toISOString().slice(0, 10)} onChange={(e) => poner("certificacion_fecha", e.target.value)} />
        </div>
        {activa && (
          <fieldset className="space-y-2 text-sm">
            <legend className="mb-1 font-medium">Cuando Zarpi la apruebe</legend>
            <label className="flex items-start gap-2"><input type="radio" name="reemplaza" className="mt-1" checked={form.reemplaza} onChange={() => poner("reemplaza", true)} />Reemplaza a {cuentaCorta(activa)}</label>
            <label className="flex items-start gap-2"><input type="radio" name="reemplaza" className="mt-1" checked={!form.reemplaza} onChange={() => poner("reemplaza", false)} />Quedan las dos y elijo cuál usar en cada operación</label>
          </fieldset>
        )}
        {(error || errorPanel) && <p role="alert" className="text-sm text-destructive">{error || errorPanel}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => irARuta(RUTA_CUENTAS)}>Cancelar</Button>
          <Button variant="primary" loading={ocupado} disabled={ocupado || !panel || sinNit} onClick={() => void pedirCodigo()}>Continuar</Button>
        </div>
      </Card>
    );
  }

  return (
    <PantallaPortal sb={sb} active="imp-expediente" titulo="Inscribir cuenta" padre={{ label: "Cuentas inscritas", onClick: () => irARuta(RUTA_CUENTAS) }}>
      <div className="mx-auto max-w-2xl">{contenido}</div>
    </PantallaPortal>
  );
}
