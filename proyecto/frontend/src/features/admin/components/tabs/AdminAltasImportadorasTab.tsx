import { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";

import { adminService, type AdminAltaImportador } from "@/services/admin.service";
import { businessService } from "@/services/business.service";
import { Button, Card, Input, Select } from "@shared/ui/design-system";
import { CuentaRegistradaAdmin } from "@apps/importaciones/features/importador/CuentaRegistrada";

const FILTROS = [
  ["en_revision", "En revisión"],
  ["por_completar", "Por completar"],
  ["devuelto", "Devueltos"],
  ["rechazada", "No aprobados"],
  ["reverificacion", "Revisión anual vencida"],
] as const;

function fecha(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString("es-CO");
}

export function AdminAltasImportadorasTab() {
  const [estado, setEstado] = useState<string>("en_revision");
  const [altas, setAltas] = useState<AdminAltaImportador[]>([]);
  const [motivos, setMotivos] = useState<Record<string, string>>({});
  const [cargando, setCargando] = useState(false);
  const [procesando, setProcesando] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");

  async function cargar() {
    try {
      setCargando(true);
      setError("");
      setAltas(await adminService.listImporterApplications(estado));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo cargar la cola de altas.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    void cargar();
  }, [estado]);

  async function verificarCuenta(alta: AdminAltaImportador) {
    try {
      setProcesando(alta.importador_id);
      setError("");
      const cuenta = await adminService.verifyRegisteredAccount(alta.importador_id);
      setAltas((prev) => prev.map((a) => a.importador_id === alta.importador_id ? { ...a, cuenta_registrada: cuenta } : a));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo verificar la cuenta.");
    } finally {
      setProcesando(null);
    }
  }

  async function decidir(alta: AdminAltaImportador, decision: "aprobar" | "devolver" | "rechazar") {
    const motivo = (motivos[alta.importador_id] ?? "").trim();
    if (decision !== "aprobar" && !motivo) {
      setError("Escribe el motivo que verá la empresa antes de devolver o rechazar.");
      return;
    }
    try {
      setProcesando(alta.importador_id);
      setError("");
      await adminService.resolveImporterApplication(alta.importador_id, {
        decision,
        ...(motivo ? { motivo } : {}),
      });
      setAviso(decision === "aprobar" ? "Empresa verificada y habilitada." : "Decisión guardada y motivo notificado a la empresa.");
      await cargar();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo guardar la decisión.");
    } finally {
      setProcesando(null);
    }
  }

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Altas y expedientes</h2>
          <p className="text-sm text-muted-foreground">Revisa documentos privados, devuelve con motivo o aprueba la empresa.</p>
        </div>
        <div className="flex items-end gap-2">
          <Select label="Cola" value={estado} onChange={(event) => setEstado(event.target.value)}>
            {FILTROS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
          <Button variant="secondary" icon={<RefreshCw className="h-4 w-4" />} onClick={() => void cargar()} disabled={cargando}>Actualizar</Button>
        </div>
      </div>
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {aviso && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{aviso}</p>}
      {cargando && <p className="text-sm text-muted-foreground">Cargando…</p>}
      {!cargando && altas.length === 0 && <Card padding="md"><p className="text-sm text-muted-foreground">No hay empresas en esta cola.</p></Card>}
      {altas.map((alta) => (
        <Card key={alta.importador_id} padding="md" className="space-y-4">
          <div className="flex flex-wrap justify-between gap-3">
            <div>
              <h3 className="font-semibold">{alta.nombre_empresa}</h3>
              <p className="text-xs text-muted-foreground">{alta.email_representante || "Correo no disponible"} · NIT {alta.nit || "—"}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                Estado: {alta.estado.replace("_", " ")} · Enviado: {fecha(alta.enviado_a_revision_en)} · Plazo de revisión: {fecha(alta.plazo_revision_hasta)}
              </p>
            </div>
            {alta.faltantes.length > 0 && <p className="text-sm text-amber-700">Faltantes/vencidos: {alta.faltantes.join(", ")}</p>}
          </div>
          {alta.estado === "reverificacion" && <p className="text-sm text-amber-700">La revisión anual venció; la empresa debe enviar su expediente actualizado antes de volver a aparecer en el directorio.</p>}
          <div className="grid gap-2">
            {alta.documentos.map((doc) => (
              <div key={doc.tipo} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-sm">
                <div>
                  <p className="font-medium">{doc.titulo}{doc.obligatorio ? " *" : ""} <span className="font-normal text-muted-foreground">· {doc.estado.replace("_", " ")}</span></p>
                  {doc.por_confirmar && <p className="text-xs text-muted-foreground">Criterio pendiente de confirmación; no bloquea la aprobación.</p>}
                  {doc.nota_revision && <p className="text-xs text-amber-700">{doc.nota_revision}</p>}
                </div>
                {doc.archivo_id && <Button variant="secondary" size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => void businessService.downloadPrivateDocument(doc.archivo_id!).catch((e) => setError(e instanceof Error ? e.message : "No se pudo descargar el documento."))}>Descargar privado</Button>}
              </div>
            ))}
          </div>
          <CuentaRegistradaAdmin cuenta={alta.cuenta_registrada} verificando={procesando === alta.importador_id} onVerificar={() => void verificarCuenta(alta)} />
          {alta.estado === "en_revision" && alta.cuenta_registrada && !alta.cuenta_registrada.verificada && (
            <p className="text-xs text-muted-foreground">Al aprobar la empresa, la Cuenta Registrada queda verificada: compárala antes con la certificación bancaria.</p>
          )}
          {alta.estado === "en_revision" && (
            <div className="space-y-3 border-t border-border pt-3">
              <Input
                label="Motivo obligatorio para devolver o rechazar"
                value={motivos[alta.importador_id] ?? ""}
                onChange={(event) => setMotivos((prev) => ({ ...prev, [alta.importador_id]: event.target.value }))}
              />
              <div className="flex flex-wrap justify-end gap-2">
                <Button variant="secondary" disabled={procesando !== null} onClick={() => void decidir(alta, "devolver")}>Devolver con motivo</Button>
                <Button variant="secondary" disabled={procesando !== null} onClick={() => void decidir(alta, "rechazar")}>Rechazar con motivo</Button>
                <Button variant="primary" loading={procesando === alta.importador_id} disabled={procesando !== null || alta.faltantes.length > 0} onClick={() => void decidir(alta, "aprobar")}>Aprobar empresa</Button>
              </div>
            </div>
          )}
        </Card>
      ))}
    </section>
  );
}
