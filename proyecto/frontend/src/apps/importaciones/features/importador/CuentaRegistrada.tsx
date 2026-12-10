import { useEffect, useState } from "react";
import { BadgeCheck, Landmark, ShieldAlert } from "lucide-react";
import { Button, Card, Input, Select } from "@shared/ui/design-system";
import { businessService, type CuentaRegistrada } from "@/services/business.service";
import { formatFechaColombia } from "@/utils/format";

const TIPOS: Record<string, string> = { ahorros: "Ahorros", corriente: "Corriente" };

function Estado({ cuenta }: { cuenta: CuentaRegistrada }) {
  return cuenta.verificada
    ? <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 dark:text-emerald-400"><BadgeCheck className="h-3.5 w-3.5" />Verificada por Zarpi{cuenta.verificada_en ? ` el ${formatFechaColombia(cuenta.verificada_en)}` : ""}</span>
    : <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-700 dark:text-amber-400"><ShieldAlert className="h-3.5 w-3.5" />Por verificar</span>;
}

function Datos({ cuenta }: { cuenta: CuentaRegistrada }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
      <div><dt className="text-xs text-muted-foreground">Banco</dt><dd className="font-medium">{cuenta.banco}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Tipo</dt><dd className="font-medium">{TIPOS[cuenta.tipo_cuenta] ?? cuenta.tipo_cuenta}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Titular</dt><dd className="font-medium">{cuenta.titular}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Número</dt><dd className="font-mono font-medium">{cuenta.numero_cuenta ?? `•••• ${cuenta.ultimos_digitos}`}</dd></div>
    </dl>
  );
}

/** «Paga solo a esta cuenta»: en la operación, para el comprador y la empresa. */
export function CuentaRegistradaPago({ cuenta, esCliente = true }: { cuenta: CuentaRegistrada | null | undefined; esCliente?: boolean }) {
  if (!cuenta) {
    return (
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
        {esCliente
          ? "La importadora todavía no registra su cuenta en Zarpi. No pagues hasta ver aquí la Cuenta Registrada."
          : "Todavía no registras la cuenta donde el cliente te paga. Regístrala en Mi empresa: mientras no esté, el cliente ve el aviso de no pagar."}
      </div>
    );
  }
  if (!esCliente) {
    return (
      <div className="space-y-2 rounded-lg border border-border p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="flex items-center gap-2 text-sm font-semibold"><Landmark className="h-4 w-4 text-primary dark:text-accent" />Tu Cuenta Registrada</p>
          <Estado cuenta={cuenta} />
        </div>
        <Datos cuenta={cuenta} />
        <p className="text-xs text-muted-foreground">Es la única cuenta que el cliente ve para pagarte. Para cambiarla, ve a Mi empresa.</p>
      </div>
    );
  }
  return (
    <div className="space-y-2 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold"><Landmark className="h-4 w-4 text-primary dark:text-accent" />Paga solo a esta cuenta</p>
        <Estado cuenta={cuenta} />
      </div>
      <Datos cuenta={cuenta} />
      <p className="text-xs text-muted-foreground">
        Es la Cuenta Registrada de la importadora. Un cambio de cuenta nunca se hace por chat: si te piden pagar a otra, no lo hagas y avísanos.
        {!cuenta.verificada && " Zarpi todavía no la compara con la certificación bancaria de la empresa."}
      </p>
    </div>
  );
}

/** Mi empresa: la cuenta dueña registra o cambia la cuenta; un cambio vuelve a «Por verificar». */
export function CuentaRegistradaEmpresa() {
  const [cuenta, setCuenta] = useState<CuentaRegistrada | null>(null);
  const [form, setForm] = useState({ banco: "", tipo_cuenta: "ahorros", titular: "", numero_cuenta: "" });
  const [editando, setEditando] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    businessService.getRegisteredAccount()
      .then((actual) => {
        setCuenta(actual);
        setEditando(!actual);
        if (actual) setForm({ banco: actual.banco, tipo_cuenta: actual.tipo_cuenta, titular: actual.titular, numero_cuenta: actual.numero_cuenta ?? "" });
      })
      .catch((e) => setError(e instanceof Error ? e.message : "No se pudo cargar la cuenta."))
      .finally(() => setCargando(false));
  }, []);

  const completo = form.banco.trim().length >= 2 && form.titular.trim().length >= 2 && form.numero_cuenta.replace(/\D/g, "").length >= 6;
  const guardar = async () => {
    setGuardando(true);
    setError("");
    try {
      const nueva = await businessService.saveRegisteredAccount(form);
      setCuenta(nueva);
      setEditando(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo guardar la cuenta.");
    } finally {
      setGuardando(false);
    }
  };

  return (
    <Card padding="md" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="flex items-center gap-2 font-medium"><Landmark className="h-4 w-4 text-primary dark:text-accent" />Cuenta Registrada *</p>
          <p className="text-xs text-muted-foreground">La única cuenta a la que los compradores te pagan. Zarpi la compara con tu certificación bancaria; si la cambias, vuelve a quedar por verificar.</p>
        </div>
        {cuenta && <Estado cuenta={cuenta} />}
      </div>
      {cargando ? null : cuenta && !editando ? (
        <>
          <Datos cuenta={cuenta} />
          <div className="flex justify-end"><Button variant="secondary" size="sm" onClick={() => setEditando(true)}>Cambiar cuenta</Button></div>
        </>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Banco" value={form.banco} maxLength={80} onChange={(e) => setForm({ ...form, banco: e.target.value })} />
          <Select label="Tipo de cuenta" value={form.tipo_cuenta} onChange={(e) => setForm({ ...form, tipo_cuenta: e.target.value })}>
            <option value="ahorros">Ahorros</option>
            <option value="corriente">Corriente</option>
          </Select>
          <Input label="Titular (como aparece en la certificación)" value={form.titular} maxLength={150} onChange={(e) => setForm({ ...form, titular: e.target.value })} />
          <Input label="Número de cuenta" inputMode="numeric" value={form.numero_cuenta} maxLength={30} onChange={(e) => setForm({ ...form, numero_cuenta: e.target.value })} />
          <div className="flex justify-end gap-2 sm:col-span-2">
            {cuenta && <Button variant="ghost" size="sm" onClick={() => setEditando(false)}>Cancelar</Button>}
            <Button variant="primary" size="sm" loading={guardando} disabled={!completo || guardando} onClick={() => void guardar()}>Guardar cuenta</Button>
          </div>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </Card>
  );
}

/** Admin: datos completos para compararlos con la certificación bancaria. */
export function CuentaRegistradaAdmin({ cuenta, onVerificar, verificando }: { cuenta: CuentaRegistrada | null | undefined; onVerificar: () => void; verificando: boolean }) {
  if (!cuenta) return <p className="text-sm text-amber-700">La empresa todavía no registra su cuenta de pagos.</p>;
  return (
    <div className="space-y-2 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">Cuenta Registrada</p>
        <Estado cuenta={cuenta} />
      </div>
      <Datos cuenta={cuenta} />
      {!cuenta.verificada && (
        <div className="flex justify-end">
          <Button variant="secondary" size="sm" loading={verificando} onClick={onVerificar}>Coincide con la certificación</Button>
        </div>
      )}
    </div>
  );
}
