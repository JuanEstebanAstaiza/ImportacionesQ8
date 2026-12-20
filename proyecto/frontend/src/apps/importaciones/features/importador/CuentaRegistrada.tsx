import { useEffect, useState } from "react";
import { BadgeCheck, Landmark, ShieldAlert } from "lucide-react";

import { irARuta } from "@/app/rutas";
import type { CuentaRegistrada } from "@/services/business.service";
import { cuentasService, type PanelCuentas } from "@/services/cuentas.service";
import { Button, Card } from "@shared/ui/design-system";
import { ChipEstadoCuenta, RUTA_CUENTAS, TIPOS_CUENTA, cuentaCorta } from "./cuentas";

/** Enlace directo a donde se inscribe la cuenta. */
export function EnlaceExpediente({ children = "Expediente" }: { children?: string }) {
  return (
    <a href={RUTA_CUENTAS} className="font-semibold underline underline-offset-2" onClick={(e) => { e.preventDefault(); irARuta(RUTA_CUENTAS); }}>
      {children}
    </a>
  );
}

function Datos({ cuenta }: { cuenta: CuentaRegistrada }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-4">
      <div><dt className="text-xs text-muted-foreground">Banco</dt><dd className="font-medium">{cuenta.banco}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Tipo</dt><dd className="font-medium">{TIPOS_CUENTA[cuenta.tipo_cuenta] ?? cuenta.tipo_cuenta}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Titular</dt><dd className="font-medium">{cuenta.titular}</dd></div>
      <div><dt className="text-xs text-muted-foreground">Número</dt><dd className="font-mono font-medium">{cuenta.numero_cuenta ?? `•••• ${cuenta.ultimos_digitos}`}</dd></div>
    </dl>
  );
}

function Verificada() {
  return <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 dark:text-emerald-400"><BadgeCheck className="h-3.5 w-3.5" />Verificada por Zarpi</span>;
}

/** La cuenta de esta operación: al comprador solo le llega si Zarpi ya la verificó. */
export function CuentaRegistradaPago({ cuenta, empresa, esCliente = true }: {
  cuenta: CuentaRegistrada | null | undefined;
  empresa?: string | null;
  esCliente?: boolean;
}) {
  if (!cuenta) {
    return (
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
        {esCliente
          ? "La importadora todavía no tiene una cuenta verificada por Zarpi. No pagues hasta verla aquí."
          : <>Todavía no tienes una cuenta verificada, así que el cliente no puede pagarte. Inscríbela en <EnlaceExpediente />.</>}
      </div>
    );
  }
  return (
    <div className="space-y-3 rounded-lg border border-border p-3">
      {esCliente && (
        <p role="note" className="flex gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm font-medium text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          Paga solo a esta cuenta. Si alguien te da otra por chat, WhatsApp o llamada, no pagues y avísale a Zarpi.
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold"><Landmark className="h-4 w-4 text-primary dark:text-accent" />{esCliente ? `Cuenta inscrita${empresa ? ` de ${empresa}` : ""}` : "La cuenta de esta operación"}</p>
        <Verificada />
      </div>
      <Datos cuenta={cuenta} />
      <p className="text-xs text-muted-foreground">
        {esCliente
          ? "Zarpi no recibe el dinero de la mercancía. Esta operación conserva esta cuenta hasta el final."
          : <>Esta operación la conserva hasta el final. Para inscribir otra, ve a <EnlaceExpediente />.</>}
      </p>
    </div>
  );
}

/** Expediente: resumen de las cuentas, con el paso a inscribir una. */
export function CuentaRegistradaEmpresa() {
  const [panel, setPanel] = useState<PanelCuentas | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    cuentasService.panel().then(setPanel).catch((e) => setError(e instanceof Error ? e.message : "No se pudo cargar la cuenta."));
  }, []);
  const activas = panel?.cuentas.filter((c) => c.estado === "verificada" || c.estado === "por_verificar") ?? [];
  const hay = Boolean(panel?.cuentas.length);

  return (
    <Card padding="md" className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <p className="flex items-center gap-2 font-medium"><Landmark className="h-4 w-4 text-primary dark:text-accent" />Cuenta Registrada *</p>
          <p className="text-xs text-muted-foreground">La única cuenta a la que los compradores te pagan. Cada cambio pide un código, avisa a todos los administradores y lo revisa Zarpi.</p>
        </div>
        {panel && <Button variant="secondary" size="sm" onClick={() => irARuta(hay ? RUTA_CUENTAS : `${RUTA_CUENTAS}/nueva`)}>{hay ? "Ver o cambiar cuentas" : "Inscribir cuenta"}</Button>}
      </div>
      {activas.map((c) => (
        <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-sm">
          <span className="min-w-0"><span className="font-medium">{cuentaCorta(c)}</span><span className="block text-xs text-muted-foreground">{c.titular}</span></span>
          <ChipEstadoCuenta estado={c.estado} />
        </div>
      ))}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </Card>
  );
}

/** Admin, en la cola de altas: datos completos para compararlos con la certificación bancaria. */
export function CuentaRegistradaAdmin({ cuenta, onVerificar, verificando }: { cuenta: CuentaRegistrada | null | undefined; onVerificar: () => void; verificando: boolean }) {
  if (!cuenta) return <p className="text-sm text-amber-700">La empresa todavía no registra su cuenta de pagos.</p>;
  return (
    <div className="space-y-2 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">Cuenta Registrada</p>
        {cuenta.verificada ? <Verificada /> : <ChipEstadoCuenta estado="por_verificar" />}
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
