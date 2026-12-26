import { EtiquetaPrueba } from "@/features/admin/CuentaPrueba";
import { ListaReferencias } from "@apps/importaciones/features/quotes/ListaReferencias";
import { useCallback, useEffect, useState } from "react";
import { businessService, type BackendCotizacion, type ContextoRevision, type PendienteVencimiento } from "@/services/business.service";
import type { SidebarCtrl } from "@/types/portal";
import { Sidebar } from "@shared/layout/Sidebar";
import { AppHeader, USER } from "@shared/layout/AppHeader";
import { Button, Card, Input, Textarea } from "@shared/ui/design-system";
import { EnlaceReferencia } from "@apps/importaciones/features/propuestas/ProductoOfrecido";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { formatFechaColombia } from "@/utils/format";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { textoCantidadPedida } from "@/utils/formatos";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";

/** «hace 3 h», «hace 2 días»: cuánto lleva esperando la solicitud. */
function haceCuanto(iso: string | null | undefined): string {
  if (!iso) return "";
  const fecha = Date.parse(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
  if (Number.isNaN(fecha)) return "";
  const minutos = Math.max(0, Math.round((Date.now() - fecha) / 60000));
  if (minutos < 60) return `hace ${minutos} min`;
  const horas = Math.round(minutos / 60);
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.round(horas / 24);
  return `hace ${dias} día${dias === 1 ? "" : "s"}`;
}

const ETIQUETA_EVENTO: Record<string, string> = {
  solicitud_creada: "Creada",
  solicitud_publicar: "Publicada",
  solicitud_devolver: "Devuelta para completar",
  solicitud_rechazar: "Rechazada",
  solicitud_reenviada: "Reenviada por el comprador",
  solicitud_asignada: "Asignada a una importadora",
  solicitud_vista: "Vista por una importadora",
  aclaracion_solicitada: "Aclaración pedida",
  aclaracion_respondida: "Aclaración respondida",
};

export function SolicitudesRevision({ sb }: { sb: SidebarCtrl }) {
  const [ventanaConfirmacion, pedirConfirmacion] = useConfirmacion();
  const [solicitudes, setSolicitudes] = useState<BackendCotizacion[]>([]);
  const [seleccion, setSeleccion] = useState<string | null>(null);
  const [vencimientos, setVencimientos] = useState<PendienteVencimiento[]>([]);
  const [tab, setTab] = useState<"revision" | "vencimientos">("revision");
  const [categoria, setCategoria] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [aviso, setAviso] = useState("");
  const [proveedorRevisado, setProveedorRevisado] = useState(false);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState(false);

  const cargar = useCallback(async () => {
    setCargando(true);
    setError("");
    try {
      const [pendientes, plazos] = await Promise.all([businessService.listQuotesForReview(), businessService.listDeadlinesForReview()]);
      setSolicitudes(pendientes);
      setVencimientos(plazos);
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudieron cargar las solicitudes.");
    } finally {
      setCargando(false);
    }
  }, []);
  useEffect(() => { void cargar(); }, [cargar]);
  const actual = solicitudes.find((s) => s.id === seleccion);
  const [contexto, setContexto] = useState<ContextoRevision | null>(null);
  useEffect(() => {
    setContexto(null);
    if (!seleccion) return;
    let vigente = true;
    businessService.getReviewContext(seleccion)
      .then((datos) => { if (vigente) setContexto(datos); })
      .catch(() => { if (vigente) setContexto(null); });
    return () => { vigente = false; };
  }, [seleccion]);

  async function revisar(accion: "publicar" | "devolver" | "rechazar") {
    if (!actual) return;
    if (accion === "publicar" && !categoria.trim()) { setError("Indica la categoría."); return; }
    if (accion !== "publicar" && !mensaje.trim()) { setError("Escribe un mensaje para el comprador."); return; }
    setError("");
    // Publicar llega a las importadoras: se confirma con un resumen, como las demás ventanas.
    if (accion === "publicar" && !(await pedirConfirmacion({
      titulo: "¿Publicas esta solicitud?",
      descripcion: <ul className="space-y-1">
        <li><span className="font-medium text-foreground">{actual.nombre_producto || "Solicitud"}</span> · {categoria.trim()}</li>
        <li>{actual.modalidad === "abierta" ? "Abierta: les llega a las importadoras que encajan." : `Dirigida a ${actual.importador_destino_nombre || "una importadora"}.`}</li>
        <li>El plazo para recibir propuestas empieza a correr.</li>
      </ul>,
      confirmar: "Publicar",
      cancelar: "Volver",
    }))) return;
    setGuardando(true);
    try {
      await businessService.reviewQuote(actual.id, accion, categoria.trim(), mensaje.trim(), proveedorRevisado);
      const nombre = actual.nombre_producto || "La solicitud";
      setAviso(accion === "publicar" ? `Publicada: ${nombre}. El plazo para recibir propuestas ya corre.`
        : accion === "devolver" ? `Devuelta al comprador: ${nombre}.` : `Rechazada: ${nombre}.`);
      setSeleccion(null);
      setMensaje("");
      await cargar();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo revisar la solicitud.");
    } finally {
      setGuardando(false);
    }
  }

  return <div className="flex h-screen bg-background overflow-hidden">
    {ventanaConfirmacion}
    <Sidebar {...sb} active="admin-solicitudes" />
    <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
      <AppHeader user={USER} sb={sb} />
      <main className="flex-1 overflow-y-auto p-6 space-y-4">
        <h1 className="text-xl font-semibold">Solicitudes por revisar</h1>
        <p className="text-sm text-muted-foreground">El plazo para recibir propuestas empieza al publicar.</p>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {aviso && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:border-accent/40 dark:bg-accent/10 dark:text-accent">{aviso}</p>}
        <div className="flex gap-2">
          <Button variant={tab === "revision" ? "primary" : "secondary"} onClick={() => setTab("revision")}>Por revisar · {solicitudes.length}</Button>
          <Button variant={tab === "vencimientos" ? "primary" : "secondary"} onClick={() => setTab("vencimientos")}>Por vencer · {vencimientos.length}</Button>
        </div>
        {tab === "vencimientos" ? <Card padding="md">
          {cargando ? <p>Cargando plazos...</p> : vencimientos.length === 0 ? <p>No hay plazos próximos.</p> :
            <ul className="space-y-3">{vencimientos.map((v) => <li key={`${v.tipo}-${v.id}`} className="border-b border-border pb-2">
              <strong>{v.producto}</strong>
              <p className="text-sm text-muted-foreground">{v.tipo === "recepcion" ? "Recepción de propuestas" : v.tipo === "eleccion" ? "Elección sin confirmar" : "Pregunta sin responder"} · hasta el {formatFechaColombia(v.fecha_limite)}, al final del día en Colombia</p>
            </li>)}</ul>}
        </Card> : <div className="grid gap-4 lg:grid-cols-2">
          <Card padding="md">
            {cargando ? <p>Cargando solicitudes...</p> : solicitudes.length === 0 ? <p>No hay solicitudes pendientes.</p> :
              <ul className="space-y-2">{solicitudes.map((s) => <li key={s.id}>
                <button type="button" className="w-full text-left rounded border border-border p-3 hover:bg-muted" onClick={() => { setSeleccion(s.id); setCategoria(s.linea_producto); setMensaje(""); setProveedorRevisado(false); setError(""); }}>
                  <strong>{s.nombre_producto}</strong> {s.es_prueba ? <EtiquetaPrueba /> : null}<br />
                  <span className="text-sm text-muted-foreground">{s.solicitante_nombre || "Comprador"} · {s.modalidad === "abierta" ? "Abierta" : `Dirigida a ${s.importador_destino_nombre || "una importadora"}`} · {haceCuanto(s.fecha_creacion)}</span>
                </button>
              </li>)}</ul>}
          </Card>
          {actual && <Card padding="md" className="space-y-3">
            <h2 className="font-semibold">{actual.nombre_producto}</h2>
            {contexto && <p className="text-sm text-muted-foreground">
              Pide {contexto.comprador.nombre || "el comprador"}{contexto.comprador.email ? ` (${contexto.comprador.email})` : ""}
              {contexto.comprador.ciudad ? ` · ${contexto.comprador.ciudad}` : ""} · llegó {haceCuanto(contexto.llego_en)}
            </p>}
            {contexto && contexto.contactos_detectados.length > 0 && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
              <p className="font-medium">Datos de contacto detectados: se ocultan al publicar</p>
              <ul className="mt-1 list-disc pl-5">{contexto.contactos_detectados.map((c, i) => <li key={i}>{c.campo}: {c.valor}</li>)}</ul>
            </div>}
            <p className="text-sm">{textoCantidadPedida({ minQuantity: actual.cantidad_minima, unit: actual.unidad_cantidad, modoCantidad: actual.modo_cantidad, presupuestoMin: actual.presupuesto_min_cop, presupuestoMax: actual.presupuesto_max_cop }, true)} · {actual.pais_importacion} · {actual.ciudad_entrega || "Ciudad no indicada"}</p>
            <ListaReferencias referencias={actual.referencias_extra} primera={actual.nombre_producto} />
            <p className="text-sm">Dónde lo recibe: {actual.lugar_recepcion || <span className="text-destructive">sin indicar (no se puede publicar)</span>}</p>
            {(actual.medidas || actual.color || actual.fecha_requerida) && <p className="text-sm text-muted-foreground">
              {[actual.medidas && `Medidas: ${actual.medidas}`, actual.color && `Color: ${actual.color}`,
                actual.fecha_requerida && `Lo necesita para: ${actual.fecha_requerida}`].filter(Boolean).join(" · ")}
            </p>}
            <p className="text-sm whitespace-pre-wrap">{actual.descripcion_cliente}</p>
            {actual.no_puede_cambiar && <p className="text-sm">No puede cambiar: {actual.no_puede_cambiar}</p>}
            <EnlaceReferencia url={actual.link_referencia} />
            {actual.notas_adicionales && <p className="text-sm whitespace-pre-wrap">{actual.notas_adicionales}</p>}
            <p className="text-sm">Proveedor: {actual.tiene_proveedor == null ? "Sin indicar" : actual.tiene_proveedor ? "Sí" : "No"}</p>
            {actual.tiene_proveedor && actual.cotizacion_proveedor_archivo_id && <div className="space-y-2">
              <Button variant="secondary" size="sm" onClick={() => { void abrirArchivoEnPestana(`/documentos/archivos/${actual.cotizacion_proveedor_archivo_id}/descargar`).then((r) => { if (!r.ok) setError(r.motivo || "No se pudo abrir el archivo."); }).catch((e) => setError(e instanceof Error ? e.message : "No se pudo abrir el archivo.")); }}>Revisar cotización del proveedor</Button>
              <label className="flex gap-2 text-sm"><input type="checkbox" checked={proveedorRevisado} onChange={(e) => setProveedorRevisado(e.target.checked)} />Revisé el archivo y no contiene datos de contacto.</label>
            </div>}
            <div className="flex gap-2 flex-wrap">{actual.fotos_producto?.map((foto) => <ImagenArchivo key={foto} src={foto} alt="Foto del producto" className="w-24 h-24 rounded" />)}</div>
            <Input label="Categoría obligatoria" value={categoria} onChange={(e) => setCategoria(e.target.value)} />
            <Textarea label="Mensaje al comprador (obligatorio para devolver o rechazar)" value={mensaje} onChange={(e) => setMensaje(e.target.value)} rows={3} />
            {contexto && contexto.historial.length > 0 && <details className="text-sm">
              <summary className="cursor-pointer text-muted-foreground">Historial de la solicitud ({contexto.historial.length})</summary>
              <ol className="mt-2 space-y-1">{contexto.historial.map((h, i) => <li key={i} className="text-xs text-muted-foreground">
                {formatFechaColombia(h.fecha)} · {ETIQUETA_EVENTO[h.tipo] ?? h.tipo.replace(/_/g, " ")} · {h.quien || "—"}{h.detalle ? ` · «${h.detalle}»` : ""}
              </li>)}</ol>
            </details>}
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" loading={guardando} onClick={() => { void revisar("publicar"); }}>Publicar</Button>
              <Button variant="secondary" disabled={guardando} onClick={() => { void revisar("devolver"); }}>Devolver para completar</Button>
              <Button variant="danger" disabled={guardando} onClick={() => { void revisar("rechazar"); }}>Rechazar</Button>
            </div>
          </Card>}
        </div>}
      </main>
    </div>
  </div>;
}
