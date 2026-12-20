import { useEffect, useState } from "react";
import { Landmark } from "lucide-react";
import { toast } from "sonner";

import { ApiError } from "@/services/api-client";
import { cuentasService, type CodigoEnviado, type DatosCuentaZarpi, type PanelCuentaZarpi } from "@/services/cuentas.service";
import { CampoCodigo } from "@shared/ui/CampoCodigo";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { HistorialCuentas } from "@shared/ui/HistorialCuentas";
import { Button, Card, Input, Select } from "@shared/ui/design-system";

const VACIA: DatosCuentaZarpi = {
  banco: "", otro_banco: "", tipo_cuenta: "corriente", titular: "", nit: "", numero_cuenta: "", numero_cuenta_repetido: "",
  instrucciones: "", link_epayco: "", password: "",
};
const corta = (c: { banco: string; numero_cuenta: string }) => `${c.banco} · ****${c.numero_cuenta.replace(/\D/g, "").slice(-4)}`;
const fechaHora = (valor: string) => new Date(valor).toLocaleString("es-CO", { timeZone: "America/Bogota", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" });
const limpiar = (f: DatosCuentaZarpi): DatosCuentaZarpi => ({
  ...f, nit: f.nit?.trim() || null, instrucciones: f.instrucciones?.trim() || null,
  link_epayco: f.link_epayco?.trim() || null, otro_banco: f.otro_banco?.trim() || null,
});

/** Cuenta de Zarpi a la que las importadoras pagan su comisión: contraseña, código, nota y 24 horas de espera. */
export function CuentaPagoZarpiForm() {
  const [panel, setPanel] = useState<PanelCuentaZarpi | null>(null);
  const [form, setForm] = useState<DatosCuentaZarpi | null>(null);
  const [codigo, setCodigo] = useState<CodigoEnviado | null>(null);
  const [nota, setNota] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState("");
  const [ventana, preguntar] = useConfirmacion();

  useEffect(() => {
    void cuentasService.panelZarpi().then(setPanel).catch(() => toast.error("No se pudo cargar la cuenta de pago de Zarpi."));
  }, []);

  const poner = (campo: keyof DatosCuentaZarpi) => (e: { target: { value: string } }) => {
    const valor = e.target.value;
    setError("");
    setForm((f) => f && { ...f, [campo]: valor });
  };
  const editar = () => {
    const actual = panel?.cuenta;
    setError("");
    // El banco y el número se escriben de nuevo: es lo que se está cambiando.
    setForm({
      ...VACIA, titular: actual?.titular ?? "", nit: actual?.nit ?? "", tipo_cuenta: actual?.tipo_cuenta ?? "corriente",
      instrucciones: actual?.instrucciones ?? "", link_epayco: actual?.link_epayco ?? "",
    });
  };
  const cerrar = () => { setForm(null); setCodigo(null); setNota(""); setError(""); };
  const intentar = async (accion: () => Promise<void>) => {
    setOcupado(true);
    setError("");
    try {
      await accion();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar.");
      // Cinco códigos malos frenan el cambio: se vuelve al formulario con el motivo.
      if (e instanceof ApiError && e.status === 423) setCodigo(null);
    } finally {
      setOcupado(false);
    }
  };
  const pedir = () => intentar(async () => { if (form) setCodigo(await cuentasService.codigoZarpi(limpiar(form))); });
  const confirmar = (digitos: string) => intentar(async () => {
    if (!form) return;
    setPanel(await cuentasService.cambiarZarpi(limpiar(form), digitos, nota.trim()));
    cerrar();
    toast.success("Cambio programado. Empieza a regir en 24 horas.");
  });
  const cancelar = async () => {
    if (!panel?.pendiente || !(await preguntar({
      titulo: "¿Cancelas el cambio?", descripcion: `${corta(panel.pendiente)} no llegará a verse.`,
      confirmar: "Sí, cancelar el cambio", irreversible: false,
    }))) return;
    await intentar(async () => setPanel(await cuentasService.cancelarZarpi()));
  };

  return (
    <div className="space-y-4">
      {ventana}
      <Card padding="md" className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 flex-1 basis-64 items-start gap-3">
            <Landmark className="mt-0.5 h-5 w-5 shrink-0 text-primary dark:text-accent" />
            <div>
              <h3 className="font-semibold">Cuenta de Zarpi para recibir comisiones</h3>
              <p className="text-xs text-muted-foreground">Las importadoras ven esta cuenta para pagar su comisión. Cada cambio pide tu contraseña y un código, y empieza a regir a las 24 horas.</p>
            </div>
          </div>
          {panel && !form && <Button variant="secondary" size="sm" onClick={editar}>{panel.cuenta ? "Cambiar cuenta" : "Configurar cuenta"}</Button>}
        </div>

        {panel && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-sm">
            <span><span className="block text-xs text-muted-foreground">Cuenta activa</span>{panel.cuenta ? `${corta(panel.cuenta)} · ${panel.cuenta.titular}` : "Sin cuenta: las importadoras no saben a dónde pagar su comisión."}</span>
            {panel.cuenta && <span className="text-xs font-medium text-emerald-700 dark:text-emerald-400">Activa</span>}
          </div>
        )}
        {panel?.pendiente && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
            <span>{corta(panel.pendiente)} empieza a regir el {fechaHora(panel.pendiente.activa_desde)}.</span>
            <Button variant="secondary" size="sm" disabled={ocupado} onClick={() => void cancelar()}>Cancelar el cambio</Button>
          </div>
        )}

        {form && !codigo && (
          <form className="space-y-3 border-t border-border pt-4" onSubmit={(e) => { e.preventDefault(); void pedir(); }}>
            <div className="grid gap-3 sm:grid-cols-2">
              <Select label="Banco" value={form.banco} required onChange={poner("banco")}>
                <option value="">Elige el banco</option>
                {panel?.bancos.map((b) => <option key={b} value={b}>{b}</option>)}
              </Select>
              <Select label="Tipo de cuenta" value={form.tipo_cuenta} onChange={poner("tipo_cuenta")}>
                <option value="corriente">Corriente</option>
                <option value="ahorros">Ahorros</option>
              </Select>
              {form.banco === "Otro" && <div className="sm:col-span-2"><Input label="Nombre del banco" value={form.otro_banco ?? ""} required maxLength={80} onChange={poner("otro_banco")} /></div>}
              <Input label="Número de cuenta" value={form.numero_cuenta} required inputMode="numeric" autoComplete="off" maxLength={30} onChange={poner("numero_cuenta")} />
              <Input label="Repite el número" value={form.numero_cuenta_repetido} required inputMode="numeric" autoComplete="off" maxLength={30} onPaste={(e) => e.preventDefault()} onChange={poner("numero_cuenta_repetido")} />
              <Input label="Titular" value={form.titular} required maxLength={150} onChange={poner("titular")} />
              <Input label="NIT (opcional)" value={form.nit ?? ""} maxLength={30} onChange={poner("nit")} />
              <Input label="Link de pago de ePayco (opcional)" type="url" value={form.link_epayco ?? ""} maxLength={500} placeholder="https://payco.link/…" onChange={poner("link_epayco")} />
              <Input label="Instrucciones (opcional)" value={form.instrucciones ?? ""} maxLength={500} placeholder="Ej.: transferencia o consignación." onChange={poner("instrucciones")} />
              <Input label="Tu contraseña" type="password" value={form.password} required autoComplete="current-password" onChange={poner("password")} />
            </div>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={cerrar}>Cancelar</Button>
              <Button type="submit" variant="primary" loading={ocupado} disabled={ocupado}>Continuar</Button>
            </div>
          </form>
        )}
        {form && codigo && (
          <div className="mx-auto max-w-md space-y-4 border-t border-border pt-4">
            <div className="text-center">
              <p className="font-semibold">¿Cambias la cuenta de Zarpi?</p>
              <p className="text-sm text-muted-foreground">{panel?.cuenta ? `${corta(panel.cuenta)} → ` : ""}{corta({ ...form, banco: form.banco === "Otro" ? form.otro_banco ?? "" : form.banco })}. Enviamos un código a {codigo.correo}{codigo.whatsapp ? ` y por WhatsApp al ${codigo.whatsapp}` : ""}.</p>
            </div>
            <CampoCodigo venceEn={codigo.vence_en} esperaReenvio={codigo.reenviar_en_segundos} error={error} ocupado={ocupado} bloqueado={nota.trim().length < 5}
              textoBoton="Confirmar" onConfirmar={(c) => void confirmar(c)} onReenviar={() => void pedir()} onVolver={() => { setCodigo(null); setError(""); }}>
              <Input label="Nota del cambio" value={nota} maxLength={500} placeholder="Por qué cambia" hint="Se avisa a todos los administradores de Zarpi." onChange={(e) => setNota(e.target.value)} />
            </CampoCodigo>
          </div>
        )}
        {!form && error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      </Card>
      {panel && <HistorialCuentas cambios={panel.historial} titulo="Historial de la cuenta de Zarpi" />}
    </div>
  );
}
