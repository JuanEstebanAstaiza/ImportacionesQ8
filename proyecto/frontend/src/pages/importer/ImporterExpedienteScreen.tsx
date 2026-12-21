import { useEffect, useMemo, useState } from "react";
import { Download, FileUp, Loader2, Send } from "lucide-react";

import { businessService, type BackendExpedienteImportador } from "@/services/business.service";
import { Button, Card, Input } from "@shared/ui/design-system";
import { PantallaPortal } from "@shared/layout/PantallaPortal";
import type { SidebarCtrl } from "@/types/portal";
import { CuentaRegistradaEmpresa } from "@apps/importaciones/features/importador/CuentaRegistrada";
import { TarjetaVideo } from "@shared/videos/TarjetaVideo";
import { DatosEmpresaExpediente } from "@apps/importaciones/features/importador/DatosEmpresaExpediente";

const REQUIERE_FECHA = new Set(["camara_comercio", "certificacion_bancaria"]);

function fechaLocal(value: string | null): string {
  if (!value) return "";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "" : parsed.toISOString().slice(0, 10);
}

function etiquetaEstado(estado: string): string {
  const etiquetas: Record<string, string> = {
    por_completar: "Por completar",
    en_revision: "En revisión",
    devuelto: "Devuelto para ajustes",
    verificada: "Verificada",
    // Empresas anteriores al expediente: nadie ha revisado sus documentos (revisión 9 dic, 27).
    sin_verificar: "Sin verificar",
    rechazada: "No aprobada",
  };
  return etiquetas[estado] ?? estado;
}

export function ImporterExpedienteScreen({ sb, onEmpresaCambio }: { sb: SidebarCtrl; onEmpresaCambio?: () => Promise<void> | void }) {
  const [expediente, setExpediente] = useState<BackendExpedienteImportador | null>(null);
  const [fechas, setFechas] = useState<Record<string, string>>({});
  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");

  async function cargar() {
    try {
      setCargando(true);
      setError("");
      const resultado = await businessService.getImporterExpediente();
      setExpediente(resultado);
      setFechas(Object.fromEntries(resultado.documentos.map((doc) => [doc.tipo, fechaLocal(doc.fecha_emision)])));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo cargar el expediente.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    void cargar();
  }, []);

  /** Tras guardar los datos o la cuenta: cambia lo que falta, sin volver a pintar «Cargando». */
  const refrescar = () => businessService.getImporterExpediente().then(setExpediente).catch(() => undefined);

  const revisionVencida = useMemo(
    () => Boolean(expediente?.proxima_verificacion_en && new Date(expediente.proxima_verificacion_en).getTime() <= Date.now()),
    [expediente?.proxima_verificacion_en],
  );
  const bloqueado = !expediente || expediente.estado === "en_revision" || expediente.estado === "rechazada"
    || (expediente.estado === "verificada" && !revisionVencida);

  async function guardarDocumento(tipo: string, archivo: File | undefined) {
    if (!archivo) return;
    const fecha = fechas[tipo];
    if (REQUIERE_FECHA.has(tipo) && !fecha) {
      setError("Indica la fecha de emisión antes de subir este documento.");
      return;
    }
    try {
      setGuardando(tipo);
      setError("");
      setAviso("");
      const subido = await businessService.uploadDocumentFile(archivo, null, "expediente-importador");
      const resultado = await businessService.saveImporterExpedienteDocument({
        tipo,
        archivo_id: subido.id,
        ...(fecha ? { fecha_emision: fecha } : {}),
      });
      setExpediente(resultado);
      setAviso("Documento guardado de forma privada.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo guardar el documento.");
    } finally {
      setGuardando(null);
    }
  }

  async function enviarRevision() {
    try {
      setEnviando(true);
      setError("");
      const resultado = await businessService.submitImporterExpediente();
      setExpediente(resultado);
      setAviso("Expediente enviado al equipo para revisión.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No se pudo enviar el expediente.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <PantallaPortal sb={sb} active="imp-expediente" titulo="Expediente de empresa">
      {cargando ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />Cargando expediente…</div>
      ) : expediente ? (
        <div className="mx-auto max-w-4xl space-y-5">
          {expediente.faltantes.length > 0 && <TarjetaVideo lugar="dashboard_importadora" />}
          <Card padding="md" className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="text-lg font-semibold">{expediente.nombre_empresa}</h1>
                <p className="text-sm text-muted-foreground">Estado: {etiquetaEstado(expediente.estado)}</p>
              </div>
              {expediente.plazo_revision_hasta && <p className="text-xs text-muted-foreground">Plazo de revisión: {new Date(expediente.plazo_revision_hasta).toLocaleDateString("es-CO")}</p>}
            </div>
            {expediente.motivo_devolucion && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">{expediente.motivo_devolucion}</p>}
            {expediente.proxima_verificacion_en && <p className="text-xs text-muted-foreground">Próxima revisión anual: {new Date(expediente.proxima_verificacion_en).toLocaleDateString("es-CO")}</p>}
            {expediente.faltantes.length > 0 && <p className="text-sm text-amber-700">Faltan o vencieron: {expediente.faltantes.join(", ")}</p>}
            {expediente.estado === "sin_verificar" && <p className="text-sm text-amber-700">Tu empresa todavía no tiene el sello de verificación de Zarpi. Completa los documentos y envía el expediente para que el equipo lo revise.</p>}
            {expediente.estado === "en_revision" && <p className="text-sm text-blue-700">El equipo está revisando los documentos. Mientras tanto, la empresa no aparece en el directorio ni recibe solicitudes.</p>}
            {expediente.documentos.some((doc) => doc.por_confirmar) && <p className="text-xs text-muted-foreground">Los documentos señalados «Por confirmar» se pueden adjuntar, pero no bloquean el envío hasta que se definan los criterios pendientes.</p>}
          </Card>

          {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
          {aviso && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{aviso}</p>}

          <DatosEmpresaExpediente
            importadorId={expediente.importador_id}
            nitVerificado={expediente.estado === "verificada"}
            onGuardado={async () => { await refrescar(); await onEmpresaCambio?.(); }}
          />

          <div className="grid gap-3">
            {expediente.documentos.map((doc) => (
              <Card key={doc.tipo} padding="md" className="space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">{doc.titulo}{doc.obligatorio ? " *" : ""}</p>
                    <p className="text-xs text-muted-foreground">
                      {doc.por_confirmar ? "Por confirmar · no bloquea el envío" : doc.obligatorio ? "Requerido" : "Opcional"}
                      {" · "}{etiquetaEstado(doc.estado)}
                    </p>
                    {doc.nota_revision && <p className="mt-1 text-xs text-amber-700">{doc.nota_revision}</p>}
                  </div>
                  {doc.archivo_id && <Button variant="secondary" size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={() => void businessService.downloadPrivateDocument(doc.archivo_id!).catch((e) => setError(e instanceof Error ? e.message : "No se pudo descargar el documento."))}>Descargar</Button>}
                </div>
                {REQUIERE_FECHA.has(doc.tipo) && (
                  <Input
                    label="Fecha de emisión"
                    type="date"
                    value={fechas[doc.tipo] ?? ""}
                    onChange={(event) => setFechas((prev) => ({ ...prev, [doc.tipo]: event.target.value }))}
                    disabled={bloqueado}
                  />
                )}
                {!bloqueado && (
                  <label className="flex cursor-pointer items-center gap-2 text-sm text-primary">
                    <FileUp className="h-4 w-4" />
                    {guardando === doc.tipo ? "Subiendo documento…" : "Adjuntar o reemplazar documento"}
                    <input
                      type="file"
                      className="sr-only"
                      accept=".pdf,.png,.jpg,.jpeg,.webp"
                      disabled={guardando !== null}
                      onChange={(event) => {
                        void guardarDocumento(doc.tipo, event.target.files?.[0]);
                        event.currentTarget.value = "";
                      }}
                    />
                  </label>
                )}
                {doc.vence_en && <p className="text-xs text-muted-foreground">Vence: {new Date(doc.vence_en).toLocaleDateString("es-CO")}</p>}
              </Card>
            ))}
          </div>

          <CuentaRegistradaEmpresa />

          <div className="flex justify-end">
            <Button
              variant="primary"
              icon={<Send className="h-4 w-4" />}
              loading={enviando}
              disabled={bloqueado || guardando !== null || expediente.faltantes.length > 0}
              onClick={() => void enviarRevision()}
            >
              {!enviando && "Enviar expediente a revisión"}
            </Button>
          </div>
        </div>
      ) : null}
    </PantallaPortal>
  );
}
