import { useCallback, useEffect, useState } from "react";
import { Eye, WalletCards } from "lucide-react";
import { toast } from "sonner";

import {
  comisionesService,
  type ComisionOrden,
  type FraccionComision,
  type ObjecionComision,
} from "@/services/comisiones.service";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { EtiquetaPrueba, SelectorPrueba, pasaFiltroPrueba, type FiltroPrueba } from "@/features/admin/CuentaPrueba";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";

import { ConfiguracionComision } from "./ConfiguracionComision";
import { CuentaPagoZarpiForm } from "./CuentaPagoZarpiForm";

const COP = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });

function fechaUtc(valor: string): Date {
  return new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(valor) ? valor : `${valor}Z`);
}

function fechaCorta(valor: string): string {
  return fechaUtc(valor).toLocaleDateString("es-CO");
}

function estadoFraccion(fraccion: FraccionComision): { texto: string; clase: string } {
  if (fraccion.estado === "pagada") return { texto: "Pagada", clase: "bg-emerald-100 text-emerald-800" };
  if (fechaUtc(fraccion.vence_en).getTime() <= Date.now()) return { texto: "Vencida", clase: "bg-rose-100 text-rose-800" };
  return { texto: "Pendiente", clase: "bg-amber-100 text-amber-800" };
}

export function ComisionesAdminTab() {
  const [comisiones, setComisiones] = useState<ComisionOrden[]>([]);
  const [filtroPrueba, setFiltroPrueba] = useState<FiltroPrueba>("reales");
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [referencias, setReferencias] = useState<Record<string, string>>({});
  const [resoluciones, setResoluciones] = useState<Record<string, string>>({});
  const [enviando, setEnviando] = useState<string | null>(null);
  const [ventana, confirmar] = useConfirmacion();

  const cargar = useCallback(async () => {
    setCargando(true);
    setError("");
    try {
      setComisiones(await comisionesService.paraAdmin());
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No se pudo cargar el panel de comisiones.");
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => { void cargar(); }, [cargar]);

  const registrarPago = async (fraccion: FraccionComision) => {
    const seguro = await confirmar({
      titulo: `¿Registras el pago de ${fraccion.referencia ?? "esta fracción"} por ${COP.format(fraccion.total_cop)}?`,
      descripcion: "Hazlo solo si el dinero ya llegó a la cuenta de Zarpi. La fracción queda «Pagada» para la importadora.",
      confirmar: "Sí, registrar pago",
    });
    if (!seguro) return;
    setEnviando(fraccion.id);
    try {
      await comisionesService.registrarPago(fraccion.id, referencias[fraccion.id]?.trim() || undefined);
      toast.success("El pago de la fracción quedó registrado.");
      await cargar();
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No se pudo registrar el pago.");
    } finally {
      setEnviando(null);
    }
  };

  const resolver = async (objecion: ObjecionComision) => {
    const texto = (resoluciones[objecion.id] ?? "").trim();
    if (texto.length < 5) {
      toast.error("Escribe una resolución antes de cerrar la objeción.");
      return;
    }
    setEnviando(objecion.id);
    try {
      await comisionesService.resolverObjecion(objecion.id, texto);
      toast.success("La resolución quedó registrada.");
      setResoluciones((actuales) => ({ ...actuales, [objecion.id]: "" }));
      await cargar();
    } catch (fallo) {
      toast.error(fallo instanceof Error ? fallo.message : "No se pudo resolver la objeción.");
    } finally {
      setEnviando(null);
    }
  };

  const visibles = comisiones.filter((c) => pasaFiltroPrueba(filtroPrueba, c.es_prueba));

  return (
    <div className="space-y-4">
      {ventana}
      <div className="flex items-start gap-3 rounded-xl border border-border bg-card p-4">
        <WalletCards className="mt-1 h-5 w-5 text-primary" />
        <div>
          <h2 className="font-semibold">Comisiones de Zarpi</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Registro por operación, recaudos confirmados, vencimientos, objeciones y estado de pago.
          </p>
          <p className="mt-2 text-sm text-amber-800">
            La factura fiscal y el tratamiento del IVA siguen condicionados a la revisión jurídica; no se emiten desde este panel.
          </p>
        </div>
      </div>

      <ConfiguracionComision />
      <CuentaPagoZarpiForm />

      {error ? <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div> : null}
      {cargando ? <p className="rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground">Cargando...</p> : null}
      {comisiones.some((c) => c.es_prueba) ? <SelectorPrueba valor={filtroPrueba} onChange={setFiltroPrueba} /> : null}
      {!cargando && visibles.length === 0 ? (
        <p className="rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground">Todavía no hay comisiones registradas.</p>
      ) : null}

      {visibles.map((comision) => (
        <article key={comision.id} className="space-y-4 rounded-xl border border-border bg-card p-5">
          <header className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-semibold">{comision.importador?.nombre ?? "Importadora"} · Operación {comision.orden_id.slice(0, 8).toUpperCase()} {comision.es_prueba ? <EtiquetaPrueba /> : null}</h3>
              <p className="text-xs text-muted-foreground">
                Causada el {fechaCorta(comision.fecha_causacion)}{comision.estado_orden ? ` · Orden: ${comision.estado_orden}` : ""}
              </p>
            </div>
            <span className="rounded-full bg-sky-100 px-3 py-1 text-xs text-sky-800">
              {comision.fracciones.length} {comision.fracciones.length === 1 ? "fracción" : "fracciones"}
            </span>
          </header>

          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <Dato titulo="Subtotal" valor={COP.format(comision.subtotal_cop)} />
            <Dato titulo="Base de comisión" valor={COP.format(comision.base_comision_cop)} />
            <Dato titulo={`IVA de referencia (${comision.iva_porcentaje} %)`} valor={COP.format(comision.iva_total_cop)} />
            <Dato titulo="Total calculado" valor={COP.format(comision.total_cop)} />
          </div>

          <div className="grid gap-2 sm:grid-cols-3">
            {comision.tramos.map((tramo) => (
              <div key={tramo.tramo} className="rounded-md bg-muted/50 p-3 text-xs">
                <p className="font-medium">{tramo.tasa_pct} % · {tramo.tramo.replace(/_/g, " ")}</p>
                <p className="mt-1 text-muted-foreground">Base: {COP.format(tramo.base_cop)}</p>
                <p className="text-muted-foreground">Comisión: {COP.format(tramo.comision_cop)}</p>
              </div>
            ))}
          </div>

          {comision.fracciones.map((fraccion) => {
            const estado = estadoFraccion(fraccion);
            return (
              <section key={fraccion.id} className="space-y-3 rounded-lg border border-border p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${estado.clase}`}>{estado.texto}</span>
                    <p className="mt-2 text-sm">
                      {fraccion.etapa ? "Pago acordado (sin comprobante)" : "Recaudo"} {COP.format(fraccion.monto_recaudado_cop)} · Comisión {COP.format(fraccion.base_comision_cop)} · IVA {COP.format(fraccion.iva_cop)}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Total {COP.format(fraccion.total_cop)} · vence {fechaCorta(fraccion.vence_en)} · factura pendiente de revisión jurídica
                    </p>
                    {fraccion.referencia ? <p className="mt-1 text-xs text-muted-foreground">Referencia esperada: {fraccion.referencia}</p> : null}
                    {fraccion.referencia_pago ? <p className="mt-1 text-xs text-muted-foreground">Referencia registrada: {fraccion.referencia_pago}</p> : null}
                    {fraccion.comprobante_enviado ? (
                      <button
                        type="button"
                        className="mt-1 inline-flex items-center gap-1 text-xs text-primary underline"
                        onClick={async () => {
                          const archivo = fraccion.comprobante_enviado!.archivo;
                          const resultado = await abrirArchivoEnPestana(archivo.url, archivo.nombre ?? "Comprobante de comisión");
                          if (!resultado.ok) toast.error(resultado.motivo ?? "No se pudo abrir el comprobante.");
                        }}
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Comprobante enviado el {fechaCorta(fraccion.comprobante_enviado.fecha)}
                      </button>
                    ) : null}
                  </div>
                  {fraccion.estado !== "pagada" ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        className="h-9 rounded-md border border-border bg-background px-2 text-xs"
                        value={referencias[fraccion.id] ?? ""}
                        onChange={(event) => setReferencias((actuales) => ({ ...actuales, [fraccion.id]: event.target.value }))}
                        maxLength={120}
                        placeholder="Referencia (opcional)"
                      />
                      <button
                        type="button"
                        disabled={enviando === fraccion.id}
                        className="rounded-md bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
                        onClick={() => void registrarPago(fraccion)}
                      >
                        {enviando === fraccion.id ? "Guardando..." : "Registrar pago"}
                      </button>
                    </div>
                  ) : <p className="text-xs text-muted-foreground">Pago registrado el {fraccion.pagada_en ? fechaCorta(fraccion.pagada_en) : "—"}</p>}
                </div>

                {fraccion.objeciones.map((objecion) => (
                  <div key={objecion.id} className="rounded-lg bg-muted/40 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-medium">
                        Objeción {objecion.estado === "resuelta" ? "resuelta" : "pendiente"} · {fechaCorta(objecion.creada_en)}
                      </p>
                      <button
                        type="button"
                        className="inline-flex items-center gap-1 text-xs text-primary underline"
                        onClick={async () => {
                          const resultado = await abrirArchivoEnPestana(objecion.soporte.url, objecion.soporte.nombre ?? "Soporte de objeción");
                          if (!resultado.ok) toast.error(resultado.motivo ?? "No se pudo abrir el soporte.");
                        }}
                      >
                        <Eye className="h-3.5 w-3.5" /> Ver soporte
                      </button>
                    </div>
                    <p className="mt-1 text-sm">{objecion.motivo}</p>
                    {objecion.estado === "resuelta" ? (
                      <p className="mt-2 text-sm text-muted-foreground">Resolución: {objecion.resolucion}</p>
                    ) : (
                      <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                        <textarea
                          className="min-h-16 flex-1 rounded-md border border-border bg-background p-2 text-sm"
                          value={resoluciones[objecion.id] ?? ""}
                          onChange={(event) => setResoluciones((actuales) => ({ ...actuales, [objecion.id]: event.target.value }))}
                          maxLength={2000}
                          placeholder="Deja constancia de la revisión realizada."
                        />
                        <button
                          type="button"
                          disabled={enviando === objecion.id}
                          className="h-fit rounded-md bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
                          onClick={() => void resolver(objecion)}
                        >
                          {enviando === objecion.id ? "Guardando..." : "Resolver objeción"}
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </section>
            );
          })}

          {comision.eventos.length > 0 ? (
            <details className="rounded-lg border border-border px-3 py-2">
              <summary className="cursor-pointer text-xs font-medium">Historial de auditoría ({comision.eventos.length})</summary>
              <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
                {comision.eventos.map((evento, indice) => (
                  <li key={`${evento.tipo}-${evento.fecha}-${indice}`}>
                    {fechaCorta(evento.fecha)} · {evento.tipo.replace(/_/g, " ")} · usuario {evento.actor_user_id}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </article>
      ))}
    </div>
  );
}

function Dato({ titulo, valor }: { titulo: string; valor: string }) {
  return (
    <div className="rounded-lg bg-muted/50 p-3">
      <p className="text-xs text-muted-foreground">{titulo}</p>
      <p className="mt-1 font-semibold">{valor}</p>
    </div>
  );
}
