import { useState, type FormEvent } from "react";

import { entradaService } from "@/services/entrada.service";
import { Modal } from "@shared/ui/kit/Modal";
import { Button, Input } from "@shared/ui/design-system";

/** Se pide una vez, al enviar la primera solicitud: hace falta para cotizar y facturar. */
export function DatosNegocioModal({ ciudadInicial = "", onCerrar, onGuardado }: {
  ciudadInicial?: string;
  onCerrar: () => void;
  onGuardado: () => Promise<void> | void;
}) {
  const [tipo, setTipo] = useState<"natural" | "juridica" | null>(null);
  const [form, setForm] = useState({ nit: "", documento: "", nombre: "", ciudad: ciudadInicial });
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const set = (cambios: Partial<typeof form>) => setForm((f) => ({ ...f, ...cambios }));

  async function guardar(e: FormEvent) {
    e.preventDefault();
    if (!tipo) return setError("Elige si compras como persona o como empresa.");
    if (tipo === "juridica" && (form.nit.replace(/\D/g, "").length < 6 || !form.nombre.trim())) return setError("Escribe el NIT y el nombre de la empresa.");
    if (form.ciudad.trim().length < 2) return setError("Escribe la ciudad.");
    setOcupado(true);
    setError("");
    try {
      await entradaService.guardarDatosNegocio({
        tipo_persona: tipo, ciudad: form.ciudad.trim(), nombre_negocio: form.nombre.trim() || undefined,
        ...(tipo === "juridica" ? { nit: form.nit.trim() } : { numero_documento: form.documento.trim() || undefined }),
      });
      await onGuardado();
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No pudimos guardar tus datos.");
      setOcupado(false);
    }
  }

  return (
    <Modal open onClose={onCerrar} title="Antes de enviarla, ¿cómo compras?" width="max-w-md">
      <form onSubmit={(e) => void guardar(e)} noValidate className="space-y-4">
        <p className="text-sm text-muted-foreground">Lo necesitan para cotizarte y facturarte. Solo te lo pedimos esta vez.</p>
        <div role="radiogroup" aria-label="Cómo compras" className="grid grid-cols-2 gap-2">
          {([["natural", "Como persona"], ["juridica", "Como empresa"]] as const).map(([valor, texto]) => (
            <button key={valor} type="button" role="radio" aria-checked={tipo === valor} onClick={() => { setTipo(valor); setError(""); }}
              className={`rounded-lg border px-3 py-2.5 text-sm font-medium transition-colors ${tipo === valor
                ? "border-primary bg-primary/10 text-primary dark:border-accent dark:bg-accent/10 dark:text-accent" : "border-border hover:border-primary/40"}`}>
              {texto}
            </button>
          ))}
        </div>
        {tipo === "juridica" && (
          <>
            <Input label="NIT" inputMode="numeric" placeholder="900.123.456-7" value={form.nit} onChange={(e) => set({ nit: e.target.value })} required />
            <Input label="Nombre de la empresa" autoComplete="organization" value={form.nombre} onChange={(e) => set({ nombre: e.target.value })} required />
          </>
        )}
        {tipo === "natural" && (
          <>
            <Input label="Cédula (opcional)" inputMode="numeric" value={form.documento} onChange={(e) => set({ documento: e.target.value })} />
            <Input label="Nombre del negocio (opcional)" value={form.nombre} onChange={(e) => set({ nombre: e.target.value })} />
          </>
        )}
        {tipo && <Input label="Ciudad" autoComplete="address-level2" value={form.ciudad} onChange={(e) => set({ ciudad: e.target.value })} required />}
        {error && <p role="alert" className="text-sm font-medium text-destructive">{error}</p>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" onClick={onCerrar} disabled={ocupado}>Volver</Button>
          <Button type="submit" loading={ocupado}>Guardar y enviar</Button>
        </div>
      </form>
    </Modal>
  );
}
