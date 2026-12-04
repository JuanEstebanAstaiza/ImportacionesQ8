import { useState } from "react";
import { CircleAlert, Clock, FileText, Hourglass, MessageCircleQuestion, PauseCircle, Plus } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@shared/ui/design-system";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@shared/ui/kit/dialog";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useParametros, usePropuestas, useSolicitud, useVersiones } from "@apps/importaciones/flujo/useFlujo";
import { aFecha, fecha, fechaHora, fechaLimite, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import { EstadoSolicitud } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import type { EdicionSolicitud, Parametros, Pregunta, Propuesta, Solicitud } from "@apps/importaciones/flujo/tipos";
import { CamposProducto, faltantes, type DatosProducto } from "./CamposProducto";
import { DialogoElegir } from "./DialogoElegir";
import { BotonComparar, TarjetaPropuesta } from "./Propuestas";
import { Aviso, Caja, Cargando, Dato, ErrorCarga, Foto, TituloCaja, leerPropuesta, textoCupoLibre, textoEntrega } from "./comun";

/** C2 Solicitud publicada + C3 Propuestas + C5 Elegir (y completar si fue devuelta). */
export interface DetalleSolicitudProps {
  cotizacionId: string;
  onVerPropuesta: (propuestaId: string) => void;
  onConexion: (cotizacionId: string) => void;
  onOperacion: (ordenId: string) => void;
  onNueva: () => void;
}

const CON_PROPUESTAS = new Set(["publicada", "con_propuestas", "elegida_por_confirmar", "conectada", "cerrada_sin_eleccion"]);

export function DetalleSolicitud({ cotizacionId, onVerPropuesta, onConexion, onOperacion, onNueva }: DetalleSolicitudProps) {
  const { data: s, isLoading, error } = useSolicitud(cotizacionId);
  const { data: parametros } = useParametros();
  const verPropuestas = Boolean(s && CON_PROPUESTAS.has(s.estado_publico));
  const { data: propuestas, isLoading: cargandoPropuestas } = usePropuestas(cotizacionId, verPropuestas);
  const [aElegir, setAElegir] = useState<Propuesta | null>(null);

  if (isLoading) return <Cargando />;
  if (error || !s) return <ErrorCarga error={error} texto="No se pudo cargar la solicitud." />;

  const elegible = s.estado_publico === "publicada" || s.estado_publico === "con_propuestas";
  const lista = propuestas ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <Cabecera s={s} />
      <PanelEstado s={s} parametros={parametros} propuestas={lista} onConexion={onConexion} onOperacion={onOperacion} onNueva={onNueva} />
      <Aclaraciones preguntas={s.preguntas} />

      {verPropuestas && (
        <Caja>
          <TituloCaja extra={<BotonComparar propuestas={lista.filter((p) => p.estado !== "rechazada")} parametros={parametros} />}>
            Propuestas {lista.length > 0 && <span className="font-normal text-muted-foreground">· en orden de llegada</span>}
          </TituloCaja>
          {cargandoPropuestas ? (
            <Cargando texto="Cargando propuestas…" />
          ) : !lista.length ? (
            <p className="py-4 text-sm text-muted-foreground">
              {s.estado_publico === "publicada"
                ? `Todavía no llegan propuestas. Te avisamos por correo cuando llegue cada una${s.limite_propuestas_en ? `; el plazo va hasta el ${fechaLimite(s.limite_propuestas_en)}` : ""}.`
                : "No llegaron propuestas."}
            </p>
          ) : (
            <>
              <p className="mb-3 text-xs text-muted-foreground">
                Antes de elegir, las importadoras no ven tus datos ni tú los de ellas. Si tienes dudas, abre la propuesta y haz tu pregunta ahí.
              </p>
              <div className="grid gap-3 md:grid-cols-2">
                {lista.map((p, i) => {
                  const vencida = p.estado === "rechazada" || (aFecha(p.vigencia_hasta)?.getTime() ?? Infinity) < Date.now();
                  const marca = s.elegida ? (s.elegida.propuesta_id === p.id ? "elegida" : "en_espera") : null;
                  return (
                    <div key={p.id} className={vencida && s.elegida?.propuesta_id !== p.id ? "opacity-70" : undefined}>
                      <TarjetaPropuesta
                        propuesta={p}
                        orden={i + 1}
                        parametros={parametros}
                        marca={s.estado_publico === "elegida_por_confirmar" ? marca : s.estado_publico === "conectada" && marca === "elegida" ? "elegida" : null}
                        puedeElegir={elegible && !vencida}
                        onVer={() => onVerPropuesta(p.id)}
                        onElegir={() => setAElegir(p)}
                      />
                      {vencida && s.elegida?.propuesta_id !== p.id && (
                        <p className="mt-1 px-1 text-xs text-muted-foreground">Esta propuesta ya no está vigente.</p>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </Caja>
      )}

      <DatosSolicitud s={s} />

      <DialogoElegir propuesta={aElegir} abierto={Boolean(aElegir)} onCambiar={(v) => !v && setAElegir(null)} />
    </div>
  );
}

// ---------- Cabecera ----------

function Cabecera({ s }: { s: Solicitud }) {
  return (
    <Caja className="flex gap-3">
      <Foto src={s.fotos[0]} alt={s.nombre_producto} className="h-16 w-16 flex-shrink-0 rounded-lg border border-border sm:h-20 sm:w-20" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h1 className="text-lg font-semibold leading-tight">{s.nombre_producto}</h1>
          <EstadoSolicitud estado={s.estado_publico} />
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          {s.codigo} · {s.modalidad === "dirigida" ? `Dirigida${s.importadora ? ` a ${s.importadora}` : ""}` : "Abierta"} · {numero(s.cantidad)} {s.unidad === "m3" ? "m³" : "unidades"}
        </p>
      </div>
    </Caja>
  );
}

// ---------- Estado ----------

function PanelEstado({
  s, parametros, propuestas, onConexion, onOperacion, onNueva,
}: {
  s: Solicitud;
  parametros?: Parametros;
  propuestas: Propuesta[];
  onConexion: (id: string) => void;
  onOperacion: (id: string) => void;
  onNueva: () => void;
}) {
  const diasRevision = parametros?.dias_revision ?? 1;
  switch (s.estado_publico) {
    case "en_revision":
      return (
        <Aviso icono={<Hourglass className="h-4 w-4" />}>
          <p className="font-medium">Zarpi está revisando tu solicitud</p>
          <p className="mt-1 text-muted-foreground">
            El equipo la revisa en {diasRevision} {diasRevision === 1 ? "día hábil" : "días hábiles"}. Cuando se publique te avisamos por correo y las importadoras empiezan a enviarte propuestas.
            Tus datos de contacto no se comparten.
          </p>
        </Aviso>
      );
    case "devuelta":
      return <FormularioCompletar s={s} parametros={parametros} />;
    case "rechazada":
      return (
        <Caja className="space-y-3">
          <p className="text-sm font-semibold">Esta solicitud no se publicó</p>
          {s.mensaje_revision && <MensajeEquipo texto={s.mensaje_revision} />}
          <Button variant="acento" icon={<Plus className="h-4 w-4" />} onClick={onNueva}>Crear una nueva</Button>
        </Caja>
      );
    case "publicada":
    case "con_propuestas":
      return <Plazos s={s} />;
    case "elegida_por_confirmar":
      return <Elegida s={s} propuestas={propuestas} />;
    case "conectada":
      return (
        <Caja className="space-y-3">
          <p className="text-sm font-semibold">
            {s.importadora || propuestas.find((p) => p.id === s.elegida?.propuesta_id)?.empresa.nombre || "La importadora"} confirmó: la Conexión está abierta
          </p>
          <p className="text-sm text-muted-foreground">
            Desde el {fechaHora(s.conexion_en)} los dos ven sus datos de contacto. Pagas directo a la importadora, por etapas; el dinero nunca pasa por Zarpi.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button variant="acento" onClick={() => onConexion(s.id)}>Ver Conexión</Button>
            {s.operacion_id && <Button variant="secondary" onClick={() => onOperacion(s.operacion_id as string)}>Ver Operación</Button>}
          </div>
        </Caja>
      );
    case "cerrada_sin_eleccion":
    case "vencida_sin_propuestas":
      return (
        <Caja className="space-y-3">
          <p className="text-sm font-semibold">
            {s.estado_publico === "vencida_sin_propuestas" ? "El plazo terminó sin propuestas" : "La solicitud se cerró sin que eligieras una propuesta"}
          </p>
          <p className="text-sm text-muted-foreground">
            {s.cerrada_en ? `Se cerró el ${fecha(s.cerrada_en)}. ` : ""}
            {s.motivo_cierre ? `${s.motivo_cierre}. ` : ""}
            Puedes crear una nueva solicitud con los mismos datos o con cambios.
          </p>
          <Button variant="acento" icon={<Plus className="h-4 w-4" />} onClick={onNueva}>Crear una nueva</Button>
        </Caja>
      );
    default:
      return null;
  }
}

function MensajeEquipo({ texto }: { texto: string }) {
  return (
    <div className="rounded-lg border border-border bg-muted/50 p-3 text-sm">
      <p className="text-xs font-medium text-muted-foreground">Mensaje del equipo de Zarpi</p>
      <p className="mt-1 whitespace-pre-line">{texto}</p>
    </div>
  );
}

function Plazos({ s }: { s: Solicitud }) {
  const { cupos } = s;
  const libre = textoCupoLibre(cupos, s.limite_propuestas_en);
  return (
    <Caja>
      <TituloCaja>Plazo y cupos</TituloCaja>
      <dl className="divide-y divide-border">
        <Dato etiqueta="Publicada">{fechaHora(s.publicada_en)}</Dato>
        <Dato etiqueta="Propuestas hasta el">{fechaLimite(s.limite_propuestas_en)}</Dato>
        <Dato etiqueta="Propuestas recibidas">
          {cupos.pedidas ? `${cupos.recibidas} de ${cupos.pedidas}` : cupos.recibidas}
          {cupos.llegadas.length > 0 && (
            <ul className="mt-1 space-y-0.5 text-xs text-muted-foreground">
              {cupos.llegadas.map((l, i) => <li key={`${l}-${i}`}>Propuesta {i + 1}: llegó el {fechaHora(l)}</li>)}
            </ul>
          )}
        </Dato>
        {libre && <Dato etiqueta="Cupo">{libre}</Dato>}
      </dl>
      {s.plazo_pausado && (
        <div className="mt-3">
          <Aviso tono="atencion" icono={<PauseCircle className="h-4 w-4" />}>
            El plazo está en pausa mientras respondes la pregunta de la importadora. Se reanuda cuando respondas.
          </Aviso>
        </div>
      )}
    </Caja>
  );
}

function Elegida({ s, propuestas }: { s: Solicitud; propuestas: Propuesta[] }) {
  const { data: parametros } = useParametros();
  const elegida = s.elegida;
  const propuesta = propuestas.find((p) => p.id === elegida?.propuesta_id) ?? null;
  const { data: versiones } = useVersiones(elegida?.propuesta_id ?? "", Boolean(elegida));
  const [confirmarRetiro, setConfirmarRetiro] = useState(false);
  const retirar = useAccion(
    () => flujoService.retirarEleccion(s.id),
    () => {
      setConfirmarRetiro(false);
      toast.success("Retiraste tu elección. Puedes elegir otra propuesta vigente.");
    },
  );
  if (!elegida) return null;

  // Resumen de la versión exacta que se eligió (si la importadora la cambió después, manda la elegida).
  const version = versiones?.find((v) => v.version === elegida.version);
  const lectura = version ? leerPropuesta({ datos: version.datos, total_cop: version.total_cop }, parametros) : propuesta ? leerPropuesta(propuesta, parametros) : null;
  const nombre = propuesta?.empresa.nombre ?? "La importadora";

  return (
    <Caja className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <EstadoSolicitud estado="elegida_por_confirmar" />
        <span className="text-sm font-semibold">{nombre} confirma hasta el {fechaLimite(elegida.limite_confirmacion_en)}</span>
      </div>
      <p className="text-sm text-muted-foreground">
        Elegiste esta propuesta el {fechaHora(elegida.elegida_en)}. Cuando {nombre} confirme se abre la Conexión y los dos ven sus datos de contacto.
        Si no confirma a tiempo, la elección se cancela sola y tu solicitud sigue activa.
      </p>
      <dl className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-muted/40 p-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-xs text-muted-foreground">Total con IVA</dt>
          <dd className="font-semibold">{pesos(lectura?.total ?? null)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Entrega</dt>
          <dd>{textoEntrega(lectura?.f ?? null)}</dd>
          {lectura?.f?.lugar_entrega && <dd className="text-xs text-muted-foreground">{lectura.f.lugar_entrega}</dd>}
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Versión elegida</dt>
          <dd>Versión {elegida.version}</dd>
        </div>
      </dl>
      <Button variant="ghost" size="sm" onClick={() => setConfirmarRetiro(true)} className="border border-border">Retirar mi elección</Button>

      <Dialog open={confirmarRetiro} onOpenChange={(v) => !retirar.isPending && setConfirmarRetiro(v)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>¿Retirar tu elección?</DialogTitle>
            <DialogDescription>
              {nombre} ya no tendrá que confirmarla y su propuesta sigue vigente. Podrás elegir esta u otra propuesta mientras estén vigentes.
            </DialogDescription>
          </DialogHeader>
          {retirar.error && <p className="text-sm text-destructive">{mensajeError(retirar.error)}</p>}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button variant="secondary" onClick={() => setConfirmarRetiro(false)} disabled={retirar.isPending}>No, mantenerla</Button>
            <Button variant="danger" loading={retirar.isPending} onClick={() => retirar.mutate(undefined)}>Retirar mi elección</Button>
          </div>
        </DialogContent>
      </Dialog>
    </Caja>
  );
}

// ---------- Devuelta: completar y reenviar ----------

function aDatos(s: Solicitud): DatosProducto {
  return {
    nombre: s.nombre_producto ?? "",
    cantidad: s.cantidad ? String(s.cantidad) : "",
    unidad: s.unidad === "m3" ? "m3" : "unidades",
    descripcion: s.descripcion ?? "",
    fotos: s.fotos ?? [],
    proveedor: s.proveedor_exterior,
    cotizacionProveedorUrl: s.cotizacion_proveedor_url ?? "",
    cotizacionProveedorNombre: s.cotizacion_proveedor_url ? "Cotización adjunta" : "",
    ciudad: s.ciudad_entrega ?? "",
    lugar: s.lugar_recepcion ?? "",
    categoria: s.categoria ?? "",
    pais: "",
    link: s.link_referencia ?? "",
    medidas: s.medidas ?? "",
    color: s.color ?? "",
    fecha: s.fecha_requerida ? s.fecha_requerida.slice(0, 10) : "",
    precio: s.precio_objetivo_cop != null ? String(s.precio_objetivo_cop) : "",
    notas: s.notas ?? "",
  };
}

function FormularioCompletar({ s, parametros }: { s: Solicitud; parametros?: Parametros }) {
  const [datos, setDatos] = useState<DatosProducto>(() => aDatos(s));
  const [mostrarErrores, setMostrarErrores] = useState(false);
  const reenviar = useAccion(
    (cambios: EdicionSolicitud) => flujoService.completarSolicitud(s.id, cambios),
    () => toast.success("Reenviaste tu solicitud. Zarpi la revisa de nuevo."),
  );
  const falta = faltantes(datos, false);

  function enviar() {
    if (falta.length) {
      setMostrarErrores(true);
      return;
    }
    const precio = Number(datos.precio);
    reenviar.mutate({
      nombre_producto: datos.nombre.trim(),
      descripcion_cliente: datos.descripcion.trim(),
      cantidad_minima: Number(datos.cantidad),
      fotos_producto: datos.fotos,
      ciudad_entrega: datos.ciudad.trim(),
      lugar_recepcion: datos.lugar,
      proveedor_exterior: Boolean(datos.proveedor),
      cotizacion_proveedor_url: datos.proveedor ? datos.cotizacionProveedorUrl : undefined,
      link_referencia: datos.link.trim(),
      medidas: datos.medidas.trim(),
      color: datos.color.trim(),
      fecha_requerida: datos.fecha || undefined,
      precio_objetivo_cop: datos.precio && precio >= 0 ? precio : undefined,
      notas_adicionales: datos.notas.trim(),
    });
  }

  return (
    <Caja className="space-y-4">
      <div className="flex items-start gap-2">
        <CircleAlert className="mt-0.5 h-4 w-4 flex-shrink-0 text-orange-600 dark:text-orange-300" />
        <div>
          <p className="text-sm font-semibold">Zarpi te pide completar tu solicitud</p>
          <p className="text-sm text-muted-foreground">Corrige lo que te piden y reenvíala. El equipo la revisa de nuevo antes de publicarla.</p>
        </div>
      </div>
      {s.mensaje_revision && <MensajeEquipo texto={s.mensaje_revision} />}
      <CamposProducto
        datos={datos}
        cambiar={(c) => setDatos((d) => ({ ...d, ...c }))}
        lugares={parametros?.lugares_recepcion ?? []}
        conClasificacion={false}
        mostrarErrores={mostrarErrores}
      />
      {mostrarErrores && falta.length > 0 && <Aviso tono="atencion">Para reenviarla falta: {falta.join(", ")}.</Aviso>}
      {reenviar.error && <Aviso tono="atencion">{mensajeError(reenviar.error)}</Aviso>}
      <div className="flex justify-end">
        <Button variant="acento" className="w-full sm:w-auto" loading={reenviar.isPending} onClick={enviar}>Reenviar a revisión</Button>
      </div>
    </Caja>
  );
}

// ---------- Aclaraciones ----------

function Aclaraciones({ preguntas }: { preguntas: Pregunta[] }) {
  const aclaraciones = preguntas.filter((p) => p.tipo === "aclaracion");
  if (!aclaraciones.length) return null;
  const pendientes = aclaraciones.filter((p) => !p.respuesta);
  return (
    <Caja className={pendientes.length ? "border-orange-300 dark:border-orange-500/40" : undefined}>
      <TituloCaja>
        <span className="inline-flex items-center gap-2">
          <MessageCircleQuestion className="h-4 w-4" />
          {pendientes.length ? `Te pidieron ${pendientes.length === 1 ? "una aclaración" : `${pendientes.length} aclaraciones`}` : "Aclaraciones"}
        </span>
      </TituloCaja>
      <ul className="space-y-3">
        {aclaraciones.map((p) => <Aclaracion key={p.id} pregunta={p} />)}
      </ul>
    </Caja>
  );
}

function Aclaracion({ pregunta }: { pregunta: Pregunta }) {
  const [texto, setTexto] = useState("");
  const responder = useAccion(
    (t: string) => flujoService.responder(pregunta.id, t),
    () => {
      setTexto("");
      toast.success("Enviaste tu respuesta.");
    },
  );
  return (
    <li className="rounded-lg border border-border p-3 text-sm">
      <p className="text-xs text-muted-foreground">Una importadora pregunta · {fechaHora(pregunta.fecha)}</p>
      <p className="mt-1 whitespace-pre-line">{pregunta.pregunta}</p>
      {pregunta.respuesta ? (
        <div className="mt-2 border-l-2 border-border pl-3">
          <p className="text-xs text-muted-foreground">Tu respuesta · {fechaHora(pregunta.respondida_en)}</p>
          <p className="whitespace-pre-line">{pregunta.respuesta}</p>
        </div>
      ) : (
        <div className="mt-2 space-y-2">
          {pregunta.limite_respuesta_en && (
            <p className="flex items-center gap-1 text-xs text-muted-foreground">
              <Clock className="h-3.5 w-3.5" /> Responde hasta el {fechaLimite(pregunta.limite_respuesta_en)}
            </p>
          )}
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            rows={3}
            maxLength={2000}
            placeholder="Escribe tu respuesta"
            className="w-full resize-none rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
          />
          <p className="text-xs text-muted-foreground">No escribas teléfonos, correos ni enlaces: Zarpi los oculta hasta la Conexión.</p>
          {responder.error && <p className="text-xs text-destructive">{mensajeError(responder.error)}</p>}
          <Button size="sm" variant="secondary" disabled={!texto.trim()} loading={responder.isPending} onClick={() => responder.mutate(texto.trim())}>
            Enviar respuesta
          </Button>
        </div>
      )}
    </li>
  );
}

// ---------- Datos de la solicitud ----------

function DatosSolicitud({ s }: { s: Solicitud }) {
  return (
    <Caja>
      <TituloCaja>Tu solicitud</TituloCaja>
      {s.fotos.length > 0 && (
        <div className="mb-3 flex gap-2 overflow-x-auto pb-1">
          {s.fotos.map((url) => (
            <Foto key={url} src={url} alt={s.nombre_producto} className="h-24 w-24 flex-shrink-0 rounded-lg border border-border" />
          ))}
        </div>
      )}
      <dl className="divide-y divide-border">
        <Dato etiqueta="Creada">{fechaHora(s.fecha_creacion)}</Dato>
        {s.publicada_en && <Dato etiqueta="Publicada">{fechaHora(s.publicada_en)}</Dato>}
        <Dato etiqueta="Para qué sirve y cómo es"><span className="whitespace-pre-line">{s.descripcion}</span></Dato>
        {s.categoria && <Dato etiqueta="Categoría">{s.categoria}</Dato>}
        <Dato etiqueta={s.unidad === "m3" ? "Metros cúbicos" : "Unidades"}>{numero(s.cantidad)}</Dato>
        <Dato etiqueta="Proveedor en el exterior">
          {s.proveedor_exterior === null ? "—" : s.proveedor_exterior ? "Sí" : "No, necesito que me lo consigan"}
          {s.proveedor_exterior && s.cotizacion_proveedor_url && (
            <button
              type="button"
              onClick={() => void abrirArchivoEnPestana(s.cotizacion_proveedor_url as string).then((r) => { if (!r.ok) toast.error(r.motivo ?? "No se pudo abrir el archivo"); })}
              className="ml-2 inline-flex items-center gap-1 text-xs font-medium underline underline-offset-4"
            >
              <FileText className="h-3.5 w-3.5" /> Ver cotización adjunta
            </button>
          )}
        </Dato>
        <Dato etiqueta="Dónde lo recibes">{[s.ciudad_entrega, s.lugar_recepcion].filter(Boolean).join(" · ") || "—"}</Dato>
        {s.link_referencia && <Dato etiqueta="Enlace de referencia"><span className="break-all">{s.link_referencia}</span></Dato>}
        {s.medidas && <Dato etiqueta="Medidas">{s.medidas}</Dato>}
        {s.color && <Dato etiqueta="Color">{s.color}</Dato>}
        {s.fecha_requerida && <Dato etiqueta="Lo necesitas para">{fecha(s.fecha_requerida)}</Dato>}
        {s.precio_objetivo_cop != null && <Dato etiqueta="Precio objetivo por unidad">{pesos(s.precio_objetivo_cop)}</Dato>}
        {s.notas && <Dato etiqueta="Algo más">{s.notas}</Dato>}
      </dl>
    </Caja>
  );
}
