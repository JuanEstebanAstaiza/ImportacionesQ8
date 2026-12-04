import { Fragment, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { clsx } from "clsx";
import { toast } from "sonner";
import { ArrowLeft, CircleCheck, CircleX, ClipboardCheck, EyeOff, History, Hourglass, Inbox, RotateCcw, ShieldAlert } from "lucide-react";

import { Button, Select, Textarea } from "@shared/ui/design-system";
import { Modal } from "@shared/ui/kit/Modal";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { CATEGORIAS_PRODUCTO } from "@/utils/categorias";
import { cuentaRegresiva, fecha, fechaHora, fechaLimite, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useColaRevision, useHistorial, useSolicitud } from "@apps/importaciones/flujo/useFlujo";
import type { ColaRevision, Hallazgo, SolicitudEnCola } from "@apps/importaciones/flujo/tipos";
import { EstadoSolicitud, Etiqueta } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import { Aviso, BotonArchivo, Cargando, Dato, Tarjeta, abrirArchivo, avisarError, haceCuanto } from "@apps/importaciones/flujo/pantallas/comun/piezas";

/** Z1 Solicitudes por revisar: cola, detalle con contacto detectado, publicar/devolver/rechazar. */
export interface RevisionSolicitudesProps {
  cotizacionId?: string;
  onAbrir: (cotizacionId?: string) => void;
}

const TIPO_HALLAZGO: Record<string, string> = {
  telefono: "Teléfono",
  correo: "Correo",
  enlace: "Enlace",
  red: "Red social",
};

const CAMPO: Record<string, string> = {
  nombre_producto: "Producto",
  descripcion_cliente: "Descripción",
  notas_adicionales: "Notas",
  medidas: "Medidas",
  color: "Color",
};

const EVENTO: Record<string, string> = {
  solicitud_creada: "Creó la solicitud",
  solicitud_publicada: "Publicó la solicitud",
  solicitud_devuelta: "Devolvió la solicitud al comprador",
  solicitud_rechazada: "Rechazó la solicitud",
  solicitud_reenviada: "Reenvió la solicitud corregida",
  solicitud_vencida: "La solicitud venció",
  solicitud_cerrada: "Se cerró la solicitud",
  solicitud_cancelada: "Canceló la solicitud",
  propuesta_enviada: "Envió una Propuesta",
  propuesta_editada: "Editó una Propuesta",
  propuesta_elegida: "Eligió una Propuesta",
  eleccion_retirada: "Retiró la elección",
  eleccion_vencida: "La elección venció sin confirmar",
  eleccion_declinada: "La importadora no pudo cumplirla",
  conexion_confirmada: "Confirmó la Conexión",
};

const ROL: Record<string, string> = {
  admin: "Equipo Zarpi",
  soporte: "Equipo Zarpi",
  solicitante: "Comprador",
  importador: "Importadora",
  asesor: "Importadora",
};

function tipoSolicitud(s: { modalidad: string; importadora?: string | null }): string {
  return s.modalidad === "dirigida" ? `Dirigida → ${s.importadora || "importadora"}` : "Abierta";
}

/** Marca en el texto los datos de contacto detectados. */
function Resaltado({ texto, valores }: { texto: string | null | undefined; valores: string[] }) {
  if (!texto) return <span className="text-muted-foreground">—</span>;
  const limpios = valores.filter((v) => v && v.length > 1);
  if (!limpios.length) return <>{texto}</>;
  const patron = new RegExp(`(${limpios.map((v) => v.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
  return (
    <>
      {texto.split(patron).map((parte, i) =>
        limpios.includes(parte) ? (
          <mark key={i} className="rounded bg-rose-200 px-0.5 text-rose-900 dark:bg-rose-500/30 dark:text-rose-100">{parte}</mark>
        ) : (
          <Fragment key={i}>{parte}</Fragment>
        ),
      )}
    </>
  );
}

// ---------- Cola ----------

function FilaCola({ s, activa, onAbrir }: { s: SolicitudEnCola; activa: boolean; onAbrir: () => void }) {
  const regresiva = cuentaRegresiva(s.limite_revision_en);
  return (
    <button
      type="button"
      onClick={onAbrir}
      className={clsx(
        "flex w-full flex-col gap-1 rounded-lg border px-3 py-2.5 text-left transition",
        activa ? "border-foreground/30 bg-muted" : "border-transparent hover:bg-muted",
      )}
    >
      <span className="flex items-start justify-between gap-2">
        <span className="min-w-0 truncate text-sm font-medium text-foreground">{s.nombre_producto}</span>
        <span className="flex-shrink-0 text-[11px] text-muted-foreground">{haceCuanto(s.llego_en)}</span>
      </span>
      <span className="truncate text-xs text-muted-foreground">{s.comprador} · {tipoSolicitud(s)}</span>
      <span className="flex flex-wrap items-center gap-1.5">
        {s.reenviada && <Etiqueta texto="Reenviada" tono="atencion" />}
        {s.contacto_detectado > 0 && (
          <Etiqueta
            texto={`${s.contacto_detectado} ${s.contacto_detectado === 1 ? "dato de contacto" : "datos de contacto"}`}
            tono="atencion"
            className="!bg-rose-100 !text-rose-800 dark:!bg-rose-500/15 dark:!text-rose-300"
          />
        )}
        {s.limite_revision_en && (
          <span className={clsx("text-[11px]", regresiva === "Venció" || regresiva === "Vence hoy" ? "font-medium text-rose-600 dark:text-rose-400" : "text-muted-foreground")}>
            Revisar {fechaLimite(s.limite_revision_en)} · {regresiva}
          </span>
        )}
      </span>
    </button>
  );
}

function GrupoPorVencer({ titulo, children, vacio }: { titulo: string; children: ReactNode; vacio: boolean }) {
  return (
    <div>
      <p className="mb-1 text-xs font-semibold text-foreground">{titulo}</p>
      {vacio ? <p className="text-xs text-muted-foreground">Nada por vencer.</p> : <ul className="space-y-1">{children}</ul>}
    </div>
  );
}

function ItemPorVencer({ texto, detalle, limite, onClick }: { texto: string; detalle?: string; limite: string | null; onClick: () => void }) {
  return (
    <li>
      <button type="button" onClick={onClick} className="w-full rounded-lg px-2 py-1.5 text-left hover:bg-muted">
        <span className="block truncate text-sm text-foreground">{texto}</span>
        <span className="block text-[11px] text-muted-foreground">
          {[detalle, limite ? `${fechaLimite(limite)} · ${cuentaRegresiva(limite)}` : null].filter(Boolean).join(" · ")}
        </span>
      </button>
    </li>
  );
}

function PanelPorVencer({ datos, onAbrir }: { datos: ColaRevision["por_vencer"]; onAbrir: (id: string) => void }) {
  return (
    <Tarjeta titulo={<span className="flex items-center gap-2"><Hourglass className="h-4 w-4" /> Por vencer (menos de 1 día hábil)</span>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <GrupoPorVencer titulo="Revisiones" vacio={!datos.revisiones.length}>
          {datos.revisiones.map((r) => <ItemPorVencer key={r.id} texto={r.nombre_producto} limite={r.limite} onClick={() => onAbrir(r.id)} />)}
        </GrupoPorVencer>
        <GrupoPorVencer titulo="Cupos de propuestas" vacio={!datos.cupos.length}>
          {datos.cupos.map((c) => (
            <ItemPorVencer
              key={c.id}
              texto={c.nombre_producto}
              detalle={c.libres != null ? `${c.libres} ${c.libres === 1 ? "cupo libre" : "cupos libres"}` : undefined}
              limite={c.limite}
              onClick={() => onAbrir(c.id)}
            />
          ))}
        </GrupoPorVencer>
        <GrupoPorVencer titulo="Elecciones sin confirmar" vacio={!datos.elecciones.length}>
          {datos.elecciones.map((e) => <ItemPorVencer key={e.id} texto={e.nombre_producto} limite={e.limite} onClick={() => onAbrir(e.id)} />)}
        </GrupoPorVencer>
        <GrupoPorVencer titulo="Preguntas sin responder" vacio={!datos.preguntas.length}>
          {datos.preguntas.map((p) => (
            <ItemPorVencer
              key={p.id}
              texto={p.tipo === "aclaracion" ? "Aclaración pedida al comprador" : "Pregunta sobre una Propuesta"}
              limite={p.limite}
              onClick={() => onAbrir(p.cotizacion_id)}
            />
          ))}
        </GrupoPorVencer>
      </div>
    </Tarjeta>
  );
}

// ---------- Detalle ----------

function Historial({ cotizacionId }: { cotizacionId: string }) {
  const { data, isLoading } = useHistorial(cotizacionId);
  return (
    <Tarjeta titulo={<span className="flex items-center gap-2"><History className="h-4 w-4" /> Historial</span>}>
      {isLoading ? (
        <Cargando />
      ) : !data?.length ? (
        <p className="text-sm text-muted-foreground">Sin acciones registradas.</p>
      ) : (
        <ol className="space-y-3">
          {data.map((ev, i) => (
            <li key={i} className="border-l-2 border-border pl-3">
              <p className="text-sm text-foreground">{EVENTO[ev.tipo] ?? ev.tipo.replace(/_/g, " ")}</p>
              <p className="text-xs text-muted-foreground">
                {[ev.usuario || (ev.rol ? null : "Sistema"), ev.rol ? ROL[ev.rol] ?? ev.rol : null, fechaHora(ev.fecha)].filter(Boolean).join(" · ")}
              </p>
              {ev.detalle && <p className="mt-0.5 whitespace-pre-line text-xs text-muted-foreground">«{ev.detalle}»</p>}
            </li>
          ))}
        </ol>
      )}
    </Tarjeta>
  );
}

function DetalleRevision({ cotizacionId, onVolver }: { cotizacionId: string; onVolver: () => void }) {
  const { data: s, isLoading, error } = useSolicitud(cotizacionId);
  const [categoria, setCategoria] = useState("");
  const [modal, setModal] = useState<"devolver" | "rechazar" | null>(null);
  const [mensaje, setMensaje] = useState("");

  useEffect(() => {
    setCategoria(s?.categoria ?? "");
  }, [s?.id, s?.categoria]);

  const terminar = (texto: string) => {
    toast.success(texto);
    setModal(null);
    setMensaje("");
    onVolver();
  };
  const publicar = useAccion((cat: string) => flujoService.publicar(cotizacionId, cat), () => terminar("Solicitud publicada"));
  const devolver = useAccion((m: string) => flujoService.devolver(cotizacionId, m), () => terminar("Solicitud devuelta al comprador"));
  const rechazar = useAccion((m: string) => flujoService.rechazar(cotizacionId, m), () => terminar("Solicitud rechazada"));
  const ocupado = publicar.isPending || devolver.isPending || rechazar.isPending;

  if (isLoading) return <Cargando texto="Cargando la solicitud…" />;
  if (error || !s) {
    return <Tarjeta><p className="text-sm text-muted-foreground">{mensajeError(error, "No encontramos esta solicitud.")}</p></Tarjeta>;
  }

  const hallazgos: Hallazgo[] = s.contacto_detectado ?? [];
  const valores = hallazgos.map((h) => h.valor ?? "").filter(Boolean);
  const enRevision = s.estado_publico === "en_revision";
  const categorias: string[] = s.categoria && !(CATEGORIAS_PRODUCTO as readonly string[]).includes(s.categoria)
    ? [s.categoria, ...CATEGORIAS_PRODUCTO]
    : [...CATEGORIAS_PRODUCTO];
  const minimo = modal === "devolver" ? 10 : 5;
  const mensajeValido = mensaje.trim().length >= minimo;

  return (
    <div className="space-y-4">
      <Tarjeta>
        <button type="button" onClick={onVolver} className="mb-2 inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-3.5 w-3.5" /> Volver a la cola
        </button>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xs text-muted-foreground">{s.codigo} · {tipoSolicitud(s)}</p>
            <h2 className="break-words text-lg font-semibold text-foreground">
              <Resaltado texto={s.nombre_producto} valores={valores} />
            </h2>
            <p className="text-xs text-muted-foreground">
              Llegó {haceCuanto(s.fecha_creacion)} ({fechaHora(s.fecha_creacion)})
              {s.limite_revision_en ? ` · Revisar ${fechaLimite(s.limite_revision_en)} · ${cuentaRegresiva(s.limite_revision_en)}` : ""}
            </p>
          </div>
          <EstadoSolicitud estado={s.estado_publico} />
        </div>
        {s.mensaje_revision && (
          <Aviso tono="info" className="mt-3">
            {enRevision ? "Reenviada. Mensaje de la devolución anterior: " : "Mensaje para el comprador: "}«{s.mensaje_revision}»
          </Aviso>
        )}
      </Tarjeta>

      {hallazgos.length > 0 && (
        <Aviso tono="error">
          <p className="font-semibold">
            {hallazgos.length} {hallazgos.length === 1 ? "dato de contacto detectado" : "datos de contacto detectados"}: se ocultan al publicar
          </p>
          <ul className="mt-1 space-y-0.5 text-xs">
            {hallazgos.map((h, i) => (
              <li key={i} className="flex items-center gap-1.5">
                <EyeOff className="h-3 w-3 flex-shrink-0" />
                <span>{TIPO_HALLAZGO[h.tipo] ?? h.tipo}{h.campo ? ` en ${CAMPO[h.campo] ?? h.campo}` : ""}:</span>
                <span className="break-all font-mono">{h.valor}</span>
              </li>
            ))}
          </ul>
        </Aviso>
      )}

      <Tarjeta titulo="Solicitud">
        {s.fotos.length > 0 && (
          <div className="mb-4 grid grid-cols-3 gap-2 sm:grid-cols-5">
            {s.fotos.map((f, i) => (
              <button
                key={f + i}
                type="button"
                onClick={() => void abrirArchivo(f, `${s.nombre_producto} ${i + 1}`)}
                className="aspect-square overflow-hidden rounded-lg border border-border hover:border-foreground/40"
                aria-label={`Abrir foto ${i + 1}`}
              >
                <ImagenArchivo src={f} alt={`${s.nombre_producto} ${i + 1}`} className="h-full w-full" />
              </button>
            ))}
          </div>
        )}
        <p className="text-xs text-muted-foreground">Descripción</p>
        <p className="mt-0.5 whitespace-pre-line break-words text-sm text-foreground">
          <Resaltado texto={s.descripcion} valores={valores} />
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Dato etiqueta="Cantidad">{numero(s.cantidad)} {s.unidad ?? ""}</Dato>
          <Dato etiqueta="Ciudad de recepción">{s.ciudad_entrega || "—"}</Dato>
          <Dato etiqueta="Dónde lo recibe">{s.lugar_recepcion || "—"}</Dato>
          <Dato etiqueta="Proveedor en el exterior">
            {s.proveedor_exterior == null ? "—" : s.proveedor_exterior ? "Sí, ya tiene" : "No, necesita que se lo consigan"}
          </Dato>
          <Dato etiqueta="Medidas"><Resaltado texto={s.medidas} valores={valores} /></Dato>
          <Dato etiqueta="Color"><Resaltado texto={s.color} valores={valores} /></Dato>
          <Dato etiqueta="Lo necesita para">{s.fecha_requerida ? fecha(s.fecha_requerida) : "—"}</Dato>
          <Dato etiqueta="Precio objetivo">{s.precio_objetivo_cop != null ? pesos(s.precio_objetivo_cop) : "—"}</Dato>
          <Dato etiqueta="Categoría que indicó">{s.categoria || "—"}</Dato>
          {s.link_referencia && (
            <Dato etiqueta="Enlace de referencia" className="sm:col-span-2 xl:col-span-3">
              <a href={s.link_referencia} target="_blank" rel="noopener noreferrer" className="break-all text-primary underline-offset-2 hover:underline dark:text-accent">
                {s.link_referencia}
              </a>
            </Dato>
          )}
          {s.notas && (
            <Dato etiqueta="Notas" className="sm:col-span-2 xl:col-span-3">
              <span className="whitespace-pre-line"><Resaltado texto={s.notas} valores={valores} /></span>
            </Dato>
          )}
        </div>
        {s.cotizacion_proveedor_url && (
          <BotonArchivo url={s.cotizacion_proveedor_url} nombre="Cotización del proveedor" className="mt-4">
            Cotización del proveedor
          </BotonArchivo>
        )}
      </Tarjeta>

      {enRevision ? (
        <Tarjeta titulo="Decidir">
          <div className="max-w-sm">
            <Select label="Categoría *" value={categoria} onChange={(e) => setCategoria(e.target.value)}>
              <option value="">Elige la categoría</option>
              {categorias.map((c) => <option key={c} value={c}>{c}</option>)}
            </Select>
            <p className="mt-1 text-xs text-muted-foreground">Obligatoria: decide qué importadoras reciben la solicitud.</p>
          </div>
          <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
            <Button
              variant="acento"
              icon={<CircleCheck className="h-4 w-4" />}
              disabled={!categoria || ocupado}
              loading={publicar.isPending}
              onClick={() => publicar.mutate(categoria, { onError: (e) => avisarError(e) })}
            >
              Publicar
            </Button>
            <Button variant="secondary" icon={<RotateCcw className="h-4 w-4" />} disabled={ocupado} onClick={() => { setMensaje(""); setModal("devolver"); }}>
              Devolver
            </Button>
            <Button variant="danger" icon={<CircleX className="h-4 w-4" />} disabled={ocupado} onClick={() => { setMensaje(""); setModal("rechazar"); }}>
              Rechazar
            </Button>
          </div>
          {hallazgos.length > 0 && (
            <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
              <ShieldAlert className="h-3.5 w-3.5" /> Al publicar, los datos de contacto resaltados se reemplazan antes de que una importadora los vea.
            </p>
          )}
        </Tarjeta>
      ) : (
        <Aviso tono="info">Esta solicitud ya no está en revisión.</Aviso>
      )}

      <Historial cotizacionId={cotizacionId} />

      <Modal
        open={modal !== null}
        onClose={() => !ocupado && setModal(null)}
        title={modal === "devolver" ? "Devolver al comprador" : "Rechazar la solicitud"}
      >
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            {modal === "devolver"
              ? "La solicitud queda «Devuelta para completar». Zarpi no edita el contenido: el comprador la corrige y la reenvía."
              : "La solicitud no se publica y el comprador ve el motivo."}
          </p>
          <Textarea
            label={modal === "devolver" ? "Mensaje para el comprador *" : "Motivo del rechazo *"}
            rows={4}
            maxLength={2000}
            value={mensaje}
            onChange={(e) => setMensaje(e.target.value)}
            hint={`Mínimo ${minimo} caracteres. El comprador lo verá tal cual.`}
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={ocupado}>Cancelar</Button>
            {modal === "devolver" ? (
              <Button
                variant="acento"
                loading={devolver.isPending}
                disabled={!mensajeValido}
                onClick={() => devolver.mutate(mensaje.trim(), { onError: (e) => avisarError(e) })}
              >
                Devolver
              </Button>
            ) : (
              <Button
                variant="danger"
                loading={rechazar.isPending}
                disabled={!mensajeValido}
                onClick={() => rechazar.mutate(mensaje.trim(), { onError: (e) => avisarError(e) })}
              >
                Rechazar
              </Button>
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
}

// ---------- Pantalla ----------

export function RevisionSolicitudes({ cotizacionId, onAbrir }: RevisionSolicitudesProps) {
  const { data, isLoading, error } = useColaRevision();
  const solicitudes = data?.solicitudes ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-white p-4 shadow-sm">
        <p className="flex items-center gap-2 text-base font-semibold">
          <ClipboardCheck className="h-4 w-4" /> Solicitudes por revisar
        </p>
        <div className="flex gap-2">
          <div className="rounded-lg border border-border px-3 py-1.5 text-center">
            <p className="text-lg font-semibold leading-tight">{data?.contadores.por_revisar ?? "—"}</p>
            <p className="text-[11px] text-muted-foreground">Por revisar</p>
          </div>
          <div className={clsx("rounded-lg border px-3 py-1.5 text-center", (data?.contadores.por_vencer ?? 0) > 0 ? "border-rose-300 dark:border-rose-500/40" : "border-border")}>
            <p className={clsx("text-lg font-semibold leading-tight", (data?.contadores.por_vencer ?? 0) > 0 && "text-rose-600 dark:text-rose-400")}>
              {data?.contadores.por_vencer ?? "—"}
            </p>
            <p className="text-[11px] text-muted-foreground">Por vencer</p>
          </div>
        </div>
      </div>

      {isLoading ? (
        <Cargando texto="Cargando la cola…" />
      ) : error || !data ? (
        <Tarjeta><p className="text-sm text-muted-foreground">No pudimos cargar la cola. {mensajeError(error, "")}</p></Tarjeta>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[340px_minmax(0,1fr)]">
          {/* En celular, con una solicitud abierta solo se ve el detalle. */}
          <div className={clsx("space-y-4", cotizacionId && "hidden lg:block")}>
            <Tarjeta titulo="En revisión" className="lg:max-h-[calc(100vh-220px)] lg:overflow-y-auto">
              {solicitudes.length === 0 ? (
                <div className="flex flex-col items-center gap-2 py-6 text-center">
                  <Inbox className="h-7 w-7 text-muted-foreground" />
                  <p className="text-sm font-medium">No hay solicitudes por revisar</p>
                </div>
              ) : (
                <div className="-mx-1 space-y-1">
                  {solicitudes.map((s) => (
                    <FilaCola key={s.id} s={s} activa={s.id === cotizacionId} onAbrir={() => onAbrir(s.id)} />
                  ))}
                </div>
              )}
            </Tarjeta>
            {cotizacionId && <PanelPorVencer datos={data.por_vencer} onAbrir={(id) => onAbrir(id)} />}
          </div>

          <div className="min-w-0">
            {cotizacionId ? (
              <DetalleRevision key={cotizacionId} cotizacionId={cotizacionId} onVolver={() => onAbrir(undefined)} />
            ) : (
              <div className="space-y-4">
                <PanelPorVencer datos={data.por_vencer} onAbrir={(id) => onAbrir(id)} />
                <p className="hidden px-1 text-sm text-muted-foreground lg:block">Elige una solicitud de la cola para revisarla.</p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
