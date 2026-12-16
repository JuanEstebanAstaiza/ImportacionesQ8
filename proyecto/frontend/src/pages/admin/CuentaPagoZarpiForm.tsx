import { useEffect, useState, type FormEvent } from "react";
import { Landmark } from "lucide-react";
import { toast } from "sonner";

import { comisionesService, type CuentaPagoZarpi } from "@/services/comisiones.service";

const VACIA: CuentaPagoZarpi = { banco: "", tipo_cuenta: "corriente", titular: "", numero_cuenta: "", nit: "", instrucciones: "", link_epayco: "" };
const CLASE_INPUT = "h-9 w-full rounded-md border border-border bg-background px-2 text-sm";

/** Cuenta de Zarpi a la que las importadoras pagan su comisión (revisión 9 dic, punto 28). */
export function CuentaPagoZarpiForm() {
  const [cuenta, setCuenta] = useState<CuentaPagoZarpi>(VACIA);
  const [configurada, setConfigurada] = useState(false);
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    void comisionesService.cuentaPago()
      .then(({ cuenta: actual }) => {
        if (actual) {
          setCuenta({ ...VACIA, ...actual, nit: actual.nit ?? "", instrucciones: actual.instrucciones ?? "", link_epayco: actual.link_epayco ?? "" });
          setConfigurada(true);
        }
      })
      .catch(() => toast.error("No se pudo cargar la cuenta de pago de Zarpi."));
  }, []);

  const cambiar = (campo: keyof CuentaPagoZarpi) => (valor: string) => setCuenta((actual) => ({ ...actual, [campo]: valor }));

  const guardar = async (evento: FormEvent) => {
    evento.preventDefault();
    setGuardando(true);
    try {
      const { cuenta: guardada } = await comisionesService.guardarCuentaPago({
        ...cuenta,
        nit: cuenta.nit?.trim() || null,
        instrucciones: cuenta.instrucciones?.trim() || null,
        link_epayco: cuenta.link_epayco?.trim() || null,
      });
      setCuenta({ ...VACIA, ...guardada, nit: guardada.nit ?? "", instrucciones: guardada.instrucciones ?? "", link_epayco: guardada.link_epayco ?? "" });
      setConfigurada(true);
      toast.success("Cuenta de Zarpi guardada. Las importadoras ya la ven en «Mi cuenta con Zarpi».");
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No se pudo guardar la cuenta.");
    } finally {
      setGuardando(false);
    }
  };

  return (
    <form onSubmit={(evento) => void guardar(evento)} className="space-y-3 rounded-xl border border-border bg-card p-5">
      <div className="flex items-start gap-3">
        <Landmark className="mt-0.5 h-5 w-5 text-primary dark:text-accent" />
        <div>
          <h3 className="font-semibold">Cuenta de Zarpi para recibir comisiones</h3>
          <p className="text-xs text-muted-foreground">
            {configurada
              ? "Las importadoras la ven con la referencia de cada fracción y envían ahí su comprobante."
              : "Sin cuenta configurada, las importadoras no saben a dónde pagar su comisión."}
          </p>
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Campo etiqueta="Banco"><input className={CLASE_INPUT} value={cuenta.banco} onChange={(e) => cambiar("banco")(e.target.value)} maxLength={80} required /></Campo>
        <Campo etiqueta="Tipo de cuenta">
          <select className={CLASE_INPUT} value={cuenta.tipo_cuenta} onChange={(e) => cambiar("tipo_cuenta")(e.target.value)}>
            <option value="corriente">Corriente</option>
            <option value="ahorros">Ahorros</option>
          </select>
        </Campo>
        <Campo etiqueta="Titular"><input className={CLASE_INPUT} value={cuenta.titular} onChange={(e) => cambiar("titular")(e.target.value)} maxLength={150} required /></Campo>
        <Campo etiqueta="NIT (opcional)"><input className={CLASE_INPUT} value={cuenta.nit ?? ""} onChange={(e) => cambiar("nit")(e.target.value)} maxLength={30} /></Campo>
        <Campo etiqueta="Número de cuenta"><input className={CLASE_INPUT} value={cuenta.numero_cuenta} onChange={(e) => cambiar("numero_cuenta")(e.target.value)} inputMode="numeric" maxLength={30} required /></Campo>
        <Campo etiqueta="Link de pago de ePayco (opcional)"><input type="url" className={CLASE_INPUT} value={cuenta.link_epayco ?? ""} onChange={(e) => cambiar("link_epayco")(e.target.value)} maxLength={500} placeholder="https://payco.link/…" /></Campo>
        <Campo etiqueta="Instrucciones (opcional)"><input className={CLASE_INPUT} value={cuenta.instrucciones ?? ""} onChange={(e) => cambiar("instrucciones")(e.target.value)} maxLength={500} placeholder="Ej.: transferencia o consignación; envía el comprobante aquí." /></Campo>
      </div>
      <button type="submit" disabled={guardando} className="rounded-md bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50">
        {guardando ? "Guardando..." : "Guardar cuenta"}
      </button>
    </form>
  );
}

function Campo({ etiqueta, children }: { etiqueta: string; children: React.ReactNode }) {
  return (
    <label className="space-y-1 text-xs font-medium text-muted-foreground">
      <span>{etiqueta}</span>
      {children}
    </label>
  );
}
