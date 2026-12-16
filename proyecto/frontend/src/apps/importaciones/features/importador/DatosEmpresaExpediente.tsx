import { useEffect, useState } from "react";
import { Building2 } from "lucide-react";

import { businessService, type BackendImporter } from "@/services/business.service";
import { Button, Card, Input } from "@shared/ui/design-system";

const texto = (empresa: BackendImporter, clave: string): string => {
  const valor = (empresa.perfil_publico as Record<string, unknown> | null | undefined)?.[clave];
  return typeof valor === "string" ? valor : "";
};

/**
 * Expediente: NIT, teléfono y dirección de la empresa. Sin NIT no se aprueba; el de una
 * empresa ya verificada solo lo cambia soporte.
 */
export function DatosEmpresaExpediente({ importadorId, nitVerificado, onGuardado }: {
  importadorId: string;
  nitVerificado: boolean;
  onGuardado: () => Promise<void> | void;
}) {
  const [empresa, setEmpresa] = useState<BackendImporter | null>(null);
  const [form, setForm] = useState({ nit: "", telefono: "", direccion: "" });
  const [guardando, setGuardando] = useState(false);
  const [guardado, setGuardado] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    businessService.getImporterById(importadorId)
      .then((actual) => {
        setEmpresa(actual);
        setForm({ nit: actual.nit ?? "", telefono: texto(actual, "phone"), direccion: texto(actual, "address") });
      })
      .catch((e) => setError(e instanceof Error ? e.message : "No se pudieron cargar los datos de la empresa."));
  }, [importadorId]);

  const cambiar = (campo: keyof typeof form) => (valor: string) => {
    setGuardado(false);
    setForm((actual) => ({ ...actual, [campo]: valor }));
  };
  const sinCambios = !empresa || (form.nit.trim() === (empresa.nit ?? "")
    && form.telefono.trim() === texto(empresa, "phone") && form.direccion.trim() === texto(empresa, "address"));

  const guardar = async () => {
    if (!form.nit.trim()) return setError("Escribe el NIT de la empresa.");
    setGuardando(true);
    setError("");
    try {
      // El perfil se reemplaza entero al guardar: se parte del que hay ahora en el servidor.
      const actual = await businessService.getImporterById(importadorId);
      const nueva = await businessService.updateImporterById(importadorId, {
        ...(form.nit.trim() !== (actual.nit ?? "") ? { nit: form.nit.trim() } : {}),
        perfil_publico: { ...(actual.perfil_publico ?? {}), phone: form.telefono.trim(), address: form.direccion.trim() },
      });
      setEmpresa(nueva);
      setForm({ nit: nueva.nit ?? "", telefono: texto(nueva, "phone"), direccion: texto(nueva, "address") });
      setGuardado(true);
      await onGuardado();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudieron guardar los datos.");
    } finally {
      setGuardando(false);
    }
  };

  const nitFijo = nitVerificado && Boolean(empresa?.nit);
  return (
    <Card padding="md" className="space-y-3">
      <div>
        <p className="flex items-center gap-2 font-medium"><Building2 className="h-4 w-4 text-primary dark:text-accent" />Datos de la empresa</p>
        <p className="text-xs text-muted-foreground">Como aparecen en la Cámara de comercio y el RUT.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="NIT *" placeholder="900123456-1" value={form.nit} maxLength={50} disabled={!empresa || nitFijo} onChange={(e) => cambiar("nit")(e.target.value)} />
        <Input label="Teléfono" type="tel" value={form.telefono} maxLength={30} disabled={!empresa} onChange={(e) => cambiar("telefono")(e.target.value)} />
        <Input label="Dirección" value={form.direccion} maxLength={200} disabled={!empresa} onChange={(e) => cambiar("direccion")(e.target.value)} />
      </div>
      {nitFijo && <p className="text-xs text-muted-foreground">Tu empresa ya está verificada: el NIT solo lo cambia soporte.</p>}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex items-center justify-end gap-3">
        {guardado && sinCambios && <p role="status" className="text-xs text-emerald-700 dark:text-emerald-400">Datos guardados</p>}
        <Button variant="secondary" size="sm" loading={guardando} disabled={sinCambios || guardando} onClick={() => void guardar()}>Guardar datos</Button>
      </div>
    </Card>
  );
}
