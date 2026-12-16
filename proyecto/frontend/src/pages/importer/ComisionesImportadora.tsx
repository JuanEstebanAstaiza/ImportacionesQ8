import { useCallback, useEffect, useState } from "react";
import { Check, Eye, WalletCards } from "lucide-react";
import { toast } from "sonner";

import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { PantallaPortal } from "@shared/layout/PantallaPortal";
import { ORIGEN_COMPROBANTE } from "@/services/comprobantes.service";
import type { BackendArchivoItem } from "@/services/business.service";
import {
  comisionesService,
  type ComisionOrden,
  type CuentaPagoZarpi,
  type FraccionComision,
} from "@/services/comisiones.service";
import type { SidebarCtrl } from "@/types/portal";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { safeHttpUrl } from "@/utils/safe-url";

const COP = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const ACEPTA_SOPORTE = ".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp";

function fechaUtc(valor: string): Date {
  return new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(valor) ? valor : `${valor}Z`);
}

function fechaCorta(valor: string): string {
  return fechaUtc(valor).toLocaleDateString("es-CO");
}

function estadoFraccion(fraccion: FraccionComision): { texto: string; clase: string } {
  if (fraccion.estado === "pagada") {
    return { texto: "Pagada", clase: "bg-emerald-100 text-emerald-800" };
  }
  if (fechaUtc(fraccion.vence_en).getTime() <= Date.now()) {
    return { texto: "Vencida", clase: "bg-rose-100 text-rose-800" };
  }
  return { texto: "Pendiente", clase: "bg-amber-100 text-amber-800" };
}

export function ComisionesImportadora({ sb }: { sb: SidebarCtrl }) {
  const [comisiones, setComisiones] = useState<ComisionOrden[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [motivos, setMotivos] = useState<Record<string, string>>({});
  const [soportes, setSoportes] = useState<Record<string, BackendArchivoItem | undefined>>({});
  const [enviando, setEnviando] = useState<string | null>(null);
  const [cuentaZarpi, setCuentaZarpi] = useState<CuentaPagoZarpi | null>(null);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError("");
    try {
      const [lista, cuenta] = await Promise.all([
        comisionesService.miCuenta(),
        comisionesService.cuentaPago().catch(() => ({ cuenta: null })),
      ]);
      setComisiones(lista);
      setCuentaZarpi(cuenta.cuenta);
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No se pudo cargar la cuenta con Zarpi.");
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { void cargar(); }, [cargar]);

  const enviarObjecion = async (fraccion: FraccionComision) => {
    const motivo = (motivos[fraccion.id] ?? "").trim();
    const soporte = soportes[fraccion.id];
    if (motivo.length < 5 || !soporte) {
      toast.error("Escribe el motivo y adjunta un soporte para continuar.");
      return;
    }
    setEnviando(fraccion.id);
    try {
      await comisionesService.objetar(fraccion.id, { motivo, archivo_id: soporte.id });
      toast.success("La objeción quedó registrada para revisión.");
      setMotivos((actuales) => ({ ...actuales, [fraccion.id]: "" }));
      setSoportes((actuales) => ({ ...actuales, [fraccion.id]: undefined }));
      await cargar();
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No se pudo registrar la objeción.");
    } finally {
      setEnviando(null);
    }
  };

  const enviarComprobante = async (fraccion: FraccionComision, archivo: BackendArchivoItem) => {
    setEnviando(fraccion.id);
    try {
      await comisionesService.enviarComprobante(fraccion.id, archivo.id);
      toast.success("Soporte enviado. Zarpi lo revisa y registra el pago.");
      await cargar();
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No se pudo enviar el soporte.");
    } finally {
      setEnviando(null);
    }
  };

  const referenciaEjemplo = comisiones.flatMap((c) => c.fracciones).find((f) => f.estado !== "pagada" && f.referencia)?.referencia;

  return (
    <PantallaPortal sb={sb} active="imp-zarpi-account" titulo="Mi cuenta con Zarpi">
      <div className="mx-auto max-w-6xl space-y-5">
        <section className="rounded-2xl border border-border bg-card p-5 shadow-sm">
          <div className="flex items-start gap-3">
            <WalletCards className="mt-1 h-5 w-5 shrink-0 text-primary dark:text-accent" />
            <div>
              <h1 className="text-xl font-semibold text-foreground">Comisión por operaciones</h1>
              <p className="mt-1 text-sm text-muted-foreground">
                La comisión se calcula sobre el subtotal antes de IVA y se fracciona cuando se confirman los pagos de cada operación.
              </p>
              <p className="mt-2 text-sm text-muted-foreground">
                Cálculo marginal: 5 % hasta COP 20 millones, 3 % sobre la parte entre COP 20 y 100 millones, y 2 % sobre el excedente.
              </p>
              <p className="mt-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">
                El IVA mostrado usa la tarifa de referencia del 19 %. La facturación y el tratamiento final del IVA siguen sujetos a revisión jurídica; esta pantalla no emite factura fiscal.
              </p>
            </div>
          </div>
        </section>

        <ComoPagar cuenta={cuentaZarpi} referencia={referenciaEjemplo} />

        {error ? <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div> : null}
        {cargando ? (
          <div className="rounded-xl border border-border bg-card p-6 text-sm text-muted-foreground">Cargando...</div>
        ) : comisiones.length === 0 ? (
          <div className="rounded-xl border border-border bg-card p-6 text-sm text-muted-foreground">
            Aún no hay comisiones registradas. Aquí aparecerán las operaciones aceptadas y sus pagos confirmados.
          </div>
        ) : null}

        {comisiones.map((comision) => (
          <article key={comision.id} className="space-y-4 rounded-2xl border border-border bg-card p-5 shadow-sm">
            <header className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-semibold text-foreground">Operación {comision.orden_id.slice(0, 8).toUpperCase()}</h2>
                <p className="text-xs text-muted-foreground">Conexión registrada el {fechaCorta(comision.fecha_causacion)}</p>
              </div>
              <span className="rounded-full bg-sky-100 px-3 py-1 text-xs font-medium text-sky-800">
                {comision.fracciones.length} {comision.fracciones.length === 1 ? "fracción" : "fracciones"}
              </span>
            </header>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Dato titulo="Subtotal acordado" valor={COP.format(comision.subtotal_cop)} />
              <Dato titulo="Base de comisión" valor={COP.format(comision.base_comision_cop)} />
              <Dato titulo={`IVA de referencia (${comision.iva_porcentaje} %)`} valor={COP.format(comision.iva_total_cop)} />
              <Dato titulo="Total calculado" valor={COP.format(comision.total_cop)} />
            </div>

            <div className="rounded-lg border border-border p-3">
              <h3 className="mb-2 text-sm font-medium">Desglose marginal</h3>
              <div className="grid gap-2 sm:grid-cols-3">
                {comision.tramos.map((tramo) => (
                  <div key={tramo.tramo} className="rounded-md bg-muted/50 p-3 text-xs">
                    <p className="font-medium">{tramo.tasa_pct} % · {tramo.tramo.replace(/_/g, " ")}</p>
                    <p className="mt-1 text-muted-foreground">Base: {COP.format(tramo.base_cop)}</p>
                    <p className="text-muted-foreground">Comisión: {COP.format(tramo.comision_cop)}</p>
                  </div>
                ))}
              </div>
            </div>

            {comision.fracciones.length === 0 ? (
              <p className="rounded-lg bg-muted/50 p-3 text-sm text-muted-foreground">
                No hay fracciones cobrables hasta que se confirme un recaudo de esta operación.
              </p>
            ) : (
              <div className="space-y-3">
                <h3 className="text-sm font-semibold">Fracciones por recaudo confirmado</h3>
                {comision.fracciones.map((fraccion) => {
                  const estado = estadoFraccion(fraccion);
                  return (
                    <section key={fraccion.id} className="rounded-xl border border-border p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${estado.clase}`}>{estado.texto}</span>
                          <p className="mt-2 text-sm text-foreground">
                            {fraccion.etapa ? "Pago acordado (sin comprobante)" : "Recaudo"} {COP.format(fraccion.monto_recaudado_cop)} · vence {fechaCorta(fraccion.vence_en)}
                          </p>
                          <p className="mt-1 text-xs text-muted-foreground">
                            Comisión {COP.format(fraccion.base_comision_cop)} + IVA {COP.format(fraccion.iva_cop)} = {COP.format(fraccion.total_cop)}
                          </p>
                        </div>
                        <div className="text-right text-xs text-muted-foreground">
                          <p>Factura: pendiente de revisión jurídica</p>
                          {fraccion.pagada_en ? <p>Pago registrado el {fechaCorta(fraccion.pagada_en)}</p> : null}
                        </div>
                      </div>

                      {fraccion.estado !== "pagada" && fraccion.referencia ? (
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-muted/50 p-3 text-sm">
                          <p>
                            Paga {COP.format(fraccion.total_cop)} con la referencia <span className="font-semibold text-foreground">{fraccion.referencia}</span>.
                            {fraccion.comprobante_enviado ? ` Soporte enviado el ${fechaCorta(fraccion.comprobante_enviado.fecha)}: Zarpi lo está revisando.` : ""}
                          </p>
                          <DocumentUploadButton
                            label={enviando === fraccion.id ? "Enviando..." : fraccion.comprobante_enviado ? "Subir otro soporte" : "Subir soporte de pago"}
                            accept={ACEPTA_SOPORTE}
                            origen={ORIGEN_COMPROBANTE}
                            onUploaded={(archivo) => void enviarComprobante(fraccion, archivo)}
                            onError={(mensaje) => toast.error(mensaje)}
                          />
                        </div>
                      ) : null}

                      {fraccion.objeciones.length > 0 ? (
                        <div className="mt-3 space-y-2 border-t border-border pt-3">
                          {fraccion.objeciones.map((objecion) => (
                            <div key={objecion.id} className="rounded-lg bg-muted/50 p-3 text-sm">
                              <p className="font-medium">Objeción {objecion.estado === "resuelta" ? "resuelta" : "en revisión"}</p>
                              <p className="mt-1 text-muted-foreground">{objecion.motivo}</p>
                              {objecion.resolucion ? <p className="mt-1">Respuesta: {objecion.resolucion}</p> : null}
                              <button
                                type="button"
                                className="mt-2 inline-flex items-center gap-1 text-primary underline"
                                onClick={async () => {
                                  const resultado = await abrirArchivoEnPestana(objecion.soporte.url, objecion.soporte.nombre ?? "Soporte de objeción");
                                  if (!resultado.ok) toast.error(resultado.motivo ?? "No se pudo abrir el soporte.");
                                }}
                              >
                                <Eye className="h-3.5 w-3.5" />
                                Ver soporte: {objecion.soporte.nombre ?? "archivo"}
                              </button>
                            </div>
                          ))}
                        </div>
                      ) : null}

                      {fraccion.estado !== "pagada" ? (
                        <div className="mt-4 grid gap-3 border-t border-border pt-4 md:grid-cols-[1fr_auto]">
                          <label className="space-y-1 text-xs font-medium text-muted-foreground">
                            Motivo de la objeción
                            <textarea
                              className="min-h-20 w-full rounded-md border border-border bg-background p-2 text-sm text-foreground"
                              value={motivos[fraccion.id] ?? ""}
                              onChange={(event) => setMotivos((actuales) => ({ ...actuales, [fraccion.id]: event.target.value }))}
                              maxLength={2000}
                              placeholder="Explica qué valor o registro necesitas que revisemos."
                            />
                          </label>
                          <div className="flex flex-col items-start gap-2 md:justify-end">
                            {soportes[fraccion.id] ? (
                              <span className="inline-flex items-center gap-1 text-xs text-emerald-700">
                                <Check className="h-3.5 w-3.5" /> Soporte cargado
                              </span>
                            ) : (
                              <DocumentUploadButton
                                label="Adjuntar soporte"
                                accept={ACEPTA_SOPORTE}
                                origen={ORIGEN_COMPROBANTE}
                                onUploaded={(archivo) => setSoportes((actuales) => ({ ...actuales, [fraccion.id]: archivo }))}
                                onError={(mensaje) => toast.error(mensaje)}
                              />
                            )}
                            <button
                              type="button"
                              disabled={enviando === fraccion.id}
                              className="rounded-md bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
                              onClick={() => void enviarObjecion(fraccion)}
                            >
                              {enviando === fraccion.id ? "Enviando..." : "Enviar objeción"}
                            </button>
                          </div>
                        </div>
                      ) : null}
                    </section>
                  );
                })}
              </div>
            )}
          </article>
        ))}
      </div>
    </PantallaPortal>
  );
}

/** Dónde y cómo pagarle a Zarpi la comisión. */
function ComoPagar({ cuenta, referencia }: { cuenta: CuentaPagoZarpi | null; referencia?: string }) {
  const linkEpayco = safeHttpUrl(cuenta?.link_epayco);
  return (
    <section className="rounded-2xl border border-border bg-card p-5 shadow-sm">
      <h2 className="font-semibold text-foreground">Cómo pagar tu comisión</h2>
      {cuenta ? (
        <>
          <p className="mt-1 text-sm text-muted-foreground">
            Usa la referencia de cada fracción{referencia ? `, por ejemplo ${referencia}` : " (COM-…)"}, y paga antes de su vencimiento. Después sube el soporte; cuando Zarpi lo confirme, la fracción pasa a «Pagada».
          </p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Dato titulo="Banco" valor={cuenta.banco} />
            <Dato titulo={`Cuenta ${cuenta.tipo_cuenta === "ahorros" ? "de ahorros" : "corriente"}`} valor={cuenta.numero_cuenta} />
            <Dato titulo="Titular" valor={cuenta.titular} />
            {cuenta.nit ? <Dato titulo="NIT" valor={cuenta.nit} /> : null}
          </div>
          {linkEpayco ? (
            <a href={linkEpayco} target="_blank" rel="noopener noreferrer" className="mt-3 inline-flex rounded-md bg-primary px-3 py-2 text-xs font-medium text-white hover:bg-primary/90">
              Pagar con ePayco
            </a>
          ) : null}
          {cuenta.instrucciones ? <p className="mt-3 text-sm text-muted-foreground">{cuenta.instrucciones}</p> : null}
        </>
      ) : (
        <p className="mt-1 text-sm text-muted-foreground">
          Zarpi todavía no publica su cuenta para recibir comisiones. Cuando la publique aparecerá aquí.
        </p>
      )}
    </section>
  );
}

function Dato({ titulo, valor }: { titulo: string; valor: string }) {
  return (
    <div className="rounded-lg bg-muted/50 p-3">
      <p className="text-xs text-muted-foreground">{titulo}</p>
      <p className="mt-1 font-semibold text-foreground">{valor}</p>
    </div>
  );
}
