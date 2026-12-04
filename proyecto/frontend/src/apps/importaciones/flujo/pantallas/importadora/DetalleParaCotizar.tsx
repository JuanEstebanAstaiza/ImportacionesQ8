import { useState, type ReactNode } from "react";
import {
  ArrowLeft, Ban, ExternalLink, FileDown, Link2, MessageCircleQuestion, PartyPopper, Pencil, Send, ShieldCheck,
} from "lucide-react";
import { toast } from "sonner";

import { RUTAS_FLUJO } from "@apps/importaciones/flujo/rutas";
import { irARuta } from "@/app/rutas";
import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, usePropuestas, useSolicitud } from "@apps/importaciones/flujo/useFlujo";
import { EstadoParaMi } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import { fecha, fechaHora, fechaLimite, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import type { Pregunta, Propuesta, Solicitud } from "@apps/importaciones/flujo/tipos";
import {
  Aviso, Bloque, Boton, CLASE_AREA, Cargando, Dialogo, ErrorCarga, EtiquetaModalidad, FotoProtegida, Plazo,
  cantidadTexto, quienPide, textoCupos,
} from "@apps/importaciones/flujo/pantallas/importadora/comunes";

/** I2 Detalle de la solicitud para la importadora (comprador anónimo, aclaraciones, no voy a cotizar). */
export interface DetalleParaCotizarProps {
  cotizacionId: string;
  onCotizar: (cotizacionId: string) => void;
  onVolver: () => void;
  onConexion: (cotizacionId: string) => void;
  onOperacion: (ordenId: string) => void;
}

const RECIBE: Solicitud["estado_publico"][] = ["publicada", "con_propuestas"];
const MIN_MOTIVO = 10;
const MIN_PREGUNTA = 5;

function Dato({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{etiqueta}</dt>
      <dd className="mt-0.5 break-words text-sm text-foreground">{children}</dd>
    </div>
  );
}

async function abrir(url: string, nombre?: string) {
  const r = await abrirArchivoEnPestana(url, nombre);
  if (!r.ok) toast.error(r.motivo ?? "No se pudo abrir el archivo");
}

// ---------- Aclaraciones ----------

function Aclaraciones({ solicitud, puedePreguntar }: { solicitud: Solicitud; puedePreguntar: boolean }) {
  const [texto, setTexto] = useState("");
  const aclaraciones = solicitud.preguntas.filter((p) => p.tipo === "aclaracion");
  const enviar = useAccion((t: string) => flujoService.pedirAclaracion(solicitud.id, t), (r) => {
    setTexto("");
    toast.success(r.plazo_pausado ? "Aclaración enviada. Tu plazo queda en pausa mientras el comprador responde." : "Aclaración enviada al comprador");
  });
  const corto = texto.trim().length < MIN_PREGUNTA;

  return (
    <Bloque
      id="aclaraciones"
      titulo="Aclaraciones"
      descripcion={
        solicitud.modalidad === "abierta"
          ? "Las respuestas del comprador las ven todas las importadoras que recibieron esta solicitud, sin decir quién preguntó."
          : "Pregunta lo que necesites para cotizar en firme. Solo tú y el comprador ven esta conversación."
      }
    >
      {aclaraciones.length === 0 ? (
        <p className="text-sm text-muted-foreground">Todavía no hay aclaraciones en esta solicitud.</p>
      ) : (
        <ul className="space-y-3">
          {aclaraciones.map((p) => (
            <li key={p.id} className="rounded-lg border border-border p-3">
              <p className="text-xs text-muted-foreground">
                {p.propia ? "Tu pregunta" : "Pregunta de otra importadora"} · {fechaHora(p.fecha)}
              </p>
              <p className="mt-1 whitespace-pre-line text-sm text-foreground">{p.pregunta}</p>
              {p.respuesta ? (
                <div className="mt-2 border-l-2 border-border pl-3">
                  <p className="text-xs text-muted-foreground">Respuesta del comprador · {fechaHora(p.respondida_en)}</p>
                  <p className="mt-0.5 whitespace-pre-line text-sm text-foreground">{p.respuesta}</p>
                </div>
              ) : (
                <p className="mt-2 text-xs text-amber-700 dark:text-amber-300">
                  Esperando la respuesta del comprador
                  {p.limite_respuesta_en ? ` (responde hasta el ${fechaLimite(p.limite_respuesta_en)})` : ""}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      {puedePreguntar && (
        <form
          className="mt-4 space-y-2 border-t border-border pt-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (corto) return;
            enviar.mutate(texto.trim(), { onError: (err) => toast.error(mensajeError(err)) });
          }}
        >
          <label htmlFor="pedir-aclaracion" className="text-sm font-medium text-foreground">Pedir aclaración</label>
          <textarea
            id="pedir-aclaracion"
            className={CLASE_AREA}
            maxLength={2000}
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="Por ejemplo: ¿el color debe ser exacto al de la foto o sirve uno parecido?"
          />
          <div className="space-y-1 text-xs text-muted-foreground">
            <p className="flex gap-1.5">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
              Los teléfonos, correos, enlaces y redes se ocultan antes de llegar al comprador: hasta la Conexión todo pasa por Zarpi.
            </p>
            {solicitud.modalidad === "dirigida" && (
              <p>En una solicitud dirigida, tu plazo para enviar la propuesta queda en pausa mientras el comprador responde.</p>
            )}
          </div>
          <div className="flex justify-end">
            <Boton type="submit" cargando={enviar.isPending} disabled={corto} icono={<Send className="h-4 w-4" />}>
              Enviar aclaración
            </Boton>
          </div>
        </form>
      )}
    </Bloque>
  );
}

// ---------- Tu propuesta ----------

function PreguntaPropuesta({ p }: { p: Pregunta }) {
  const [texto, setTexto] = useState("");
  const responder = useAccion((t: string) => flujoService.responder(p.id, t), () => {
    setTexto("");
    toast.success("Respuesta enviada al comprador");
  });
  return (
    <li className="rounded-lg border border-border p-3">
      <p className="text-xs text-muted-foreground">El comprador pregunta · {fechaHora(p.fecha)}</p>
      <p className="mt-1 whitespace-pre-line text-sm text-foreground">{p.pregunta}</p>
      {p.respuesta ? (
        <div className="mt-2 border-l-2 border-border pl-3">
          <p className="text-xs text-muted-foreground">Tu respuesta · {fechaHora(p.respondida_en)}</p>
          <p className="mt-0.5 whitespace-pre-line text-sm text-foreground">{p.respuesta}</p>
        </div>
      ) : (
        <form
          className="mt-3 space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (texto.trim().length < 2) return;
            responder.mutate(texto.trim(), { onError: (err) => toast.error(mensajeError(err)) });
          }}
        >
          <textarea
            aria-label="Tu respuesta"
            className={CLASE_AREA}
            maxLength={2000}
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="Escribe tu respuesta"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-muted-foreground">
              Responde en 1 día hábil{p.limite_respuesta_en ? `: hasta el ${fechaLimite(p.limite_respuesta_en)}` : ""}. Si la respuesta cambia el precio, envía una versión nueva de la propuesta.
            </p>
            <Boton type="submit" tamaño="sm" cargando={responder.isPending} disabled={texto.trim().length < 2}>
              Responder
            </Boton>
          </div>
        </form>
      )}
    </li>
  );
}

function TuPropuesta({
  propuesta,
  preguntas,
  puedeEditar,
  onEditar,
}: {
  propuesta: Propuesta;
  preguntas: Pregunta[];
  puedeEditar: boolean;
  onEditar: () => void;
}) {
  const f = propuesta.datos?.formulario;
  const total = propuesta.total_cop ?? 0;
  return (
    <Bloque
      titulo={`Tu propuesta · versión ${propuesta.version}`}
      descripcion={
        <>
          Enviada el {fechaHora(propuesta.enviada_en)}
          {propuesta.modificada_en ? ` · última versión el ${fechaHora(propuesta.modificada_en)}` : ""}
          {propuesta.versiones > 1 ? ` · ${propuesta.versiones} versiones guardadas` : ""}
        </>
      }
      accion={
        puedeEditar && (
          <Boton tamaño="sm" icono={<Pencil className="h-3.5 w-3.5" />} onClick={onEditar}>
            Editar propuesta
          </Boton>
        )
      }
    >
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Dato etiqueta="Total con IVA"><span className="font-semibold">{pesos(propuesta.total_cop)}</span></Dato>
        <Dato etiqueta="Subtotal (antes de IVA)">{pesos(propuesta.subtotal_cop)}</Dato>
        <Dato etiqueta="Precio por unidad + IVA">{pesos(propuesta.precio_unitario_cop)}</Dato>
        <Dato etiqueta="Cantidad">{numero(propuesta.cantidad)}</Dato>
        {f && <Dato etiqueta="Entrega">{f.dias_entrega} días desde el anticipo</Dato>}
        {f && <Dato etiqueta="Lugar de entrega">{f.lugar_entrega}</Dato>}
        <Dato etiqueta="Vigente hasta">{fecha(propuesta.vigencia_hasta)}</Dato>
      </dl>
      {f && f.hitos_pago.length > 0 && (
        <p className="mt-3 text-xs text-muted-foreground">
          Pagos: {f.hitos_pago.map((h) => `${h.nombre} ${numero(h.porcentaje)} % (${pesos(Math.round((total * h.porcentaje) / 100))})`).join(" · ")}
        </p>
      )}

      <div className="mt-4 border-t border-border pt-4">
        <h3 className="text-sm font-semibold text-foreground">Preguntas del comprador sobre tu propuesta</h3>
        {preguntas.length === 0 ? (
          <p className="mt-1 text-sm text-muted-foreground">Sin preguntas por ahora. Si el comprador pregunta algo, te avisamos y respondes aquí.</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {preguntas.map((p) => (
              <PreguntaPropuesta key={p.id} p={p} />
            ))}
          </ul>
        )}
      </div>
    </Bloque>
  );
}

// ---------- Pantalla ----------

export function DetalleParaCotizar({ cotizacionId, onCotizar, onVolver, onConexion, onOperacion }: DetalleParaCotizarProps) {
  const { data: s, isLoading, error, refetch } = useSolicitud(cotizacionId);
  const { data: propuestas } = usePropuestas(cotizacionId);
  const [noCotizar, setNoCotizar] = useState(false);
  const [motivo, setMotivo] = useState("");
  const descartar = useAccion((m: string) => flujoService.noCotizar(cotizacionId, m), () => {
    setNoCotizar(false);
    toast.success("Listo. Le avisamos al comprador que no vas a cotizar.");
    onVolver();
  });

  if (isLoading) return <Cargando />;
  if (error || !s) return <ErrorCarga error={error} onReintentar={() => void refetch()} />;

  const estado = s.estado_para_mi ?? "por_cotizar";
  const propia = propuestas?.[0] ?? null;
  const recibe = RECIBE.includes(s.estado_publico);
  const puedeCotizar = estado === "por_cotizar" || estado === "borrador";
  const puedePreguntar = recibe && (puedeCotizar || estado === "enviada");
  const preguntasPropuesta = s.preguntas.filter((p) => p.tipo === "propuesta" && p.propia);
  const mostrarPropuesta = propia && propia.estado !== "borrador" && ["enviada", "te_eligieron", "conectada", "no_elegida"].includes(estado);
  const rutaTeEligieron = RUTAS_FLUJO.find((r) => r.screen === "imf-te-eligieron")?.path;
  const motivoCorto = motivo.trim().length < MIN_MOTIVO;

  const acciones = (
    <Bloque titulo="Qué puedes hacer">
      {puedeCotizar && (
        <div className="space-y-2">
          <Boton variante="principal" className="w-full" onClick={() => onCotizar(s.id)}>
            {estado === "borrador" ? "Seguir con tu propuesta" : "Cotizar"}
          </Boton>
          {estado === "borrador" && <p className="text-xs text-muted-foreground">Tienes un borrador guardado. El cupo se ocupa solo al enviar.</p>}
          <Boton
            className="w-full"
            icono={<MessageCircleQuestion className="h-4 w-4" />}
            onClick={() => document.getElementById("pedir-aclaracion")?.focus()}
          >
            Pedir aclaración
          </Boton>
          <Boton variante="suave" className="w-full" icono={<Ban className="h-4 w-4" />} onClick={() => setNoCotizar(true)}>
            No voy a cotizar
          </Boton>
          <p className="pt-1 text-xs text-muted-foreground">Cotizar es gratis; Zarpi cobra comisión solo si cierras la venta.</p>
        </div>
      )}
      {estado === "enviada" && (
        <div className="space-y-2 text-sm text-muted-foreground">
          <p>Tu propuesta está enviada. Te avisamos por correo si el comprador te elige.</p>
          {recibe && propia && (
            <Boton className="w-full" icono={<Pencil className="h-4 w-4" />} onClick={() => onCotizar(s.id)}>
              Editar propuesta
            </Boton>
          )}
        </div>
      )}
      {estado === "te_eligieron" && (
        <p className="text-sm text-muted-foreground">El comprador eligió tu propuesta. Confírmala en «Te eligieron».</p>
      )}
      {estado === "conectada" && (
        <div className="space-y-2">
          <Boton variante="principal" className="w-full" onClick={() => onConexion(s.id)}>Ver Conexión</Boton>
          {s.operacion_id && (
            <Boton className="w-full" onClick={() => onOperacion(s.operacion_id as string)}>Ver Operación</Boton>
          )}
        </div>
      )}
      {estado === "no_elegida" && <p className="text-sm text-muted-foreground">El comprador eligió otra propuesta o cerró la solicitud sin elegir.</p>}
      {estado === "declinada" && <p className="text-sm text-muted-foreground">Indicaste que no vas a cotizar esta solicitud.</p>}
      {estado === "vencida" && (
        <p className="text-sm text-muted-foreground">Esta solicitud ya no recibe propuestas: venció el plazo o se llenaron los cupos.</p>
      )}
    </Bloque>
  );

  return (
    <div className="space-y-4">
      <button type="button" onClick={onVolver} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-4 w-4" /> Volver a solicitudes
      </button>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold text-foreground">{s.nombre_producto}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>{s.codigo}</span>
            <EtiquetaModalidad modalidad={s.modalidad} />
            <EstadoParaMi estado={estado} />
          </div>
        </div>
      </div>

      {estado === "te_eligieron" && (
        <Aviso
          tono="atencion"
          titulo="El comprador eligió tu propuesta"
          accion={
            rutaTeEligieron && (
              <Boton variante="principal" tamaño="sm" icono={<PartyPopper className="h-3.5 w-3.5" />} onClick={() => irARuta(rutaTeEligieron)}>
                Ir a confirmar
              </Boton>
            )
          }
        >
          {s.elegida ? `Eligió la versión ${s.elegida.version}. Confirma antes del ${fechaLimite(s.elegida.limite_confirmacion_en)}.` : "Confírmala antes de la fecha límite."}
        </Aviso>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="order-2 space-y-4 lg:order-1">
          <Bloque titulo="Lo que pide el comprador">
            {s.fotos.length > 0 && (
              <div className="mb-4 grid grid-cols-3 gap-2 sm:grid-cols-4">
                {s.fotos.map((foto, i) => (
                  <button
                    key={foto + i}
                    type="button"
                    onClick={() => void abrir(foto, `Foto ${i + 1}`)}
                    className="aspect-square overflow-hidden rounded-lg border border-border"
                    aria-label={`Ver foto ${i + 1} en grande`}
                  >
                    <FotoProtegida url={foto} alt={`${s.nombre_producto}, foto ${i + 1}`} className="h-full w-full" />
                  </button>
                ))}
              </div>
            )}
            <p className="whitespace-pre-line text-sm text-foreground">{s.descripcion}</p>
            <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
              <Dato etiqueta="Cantidad">{cantidadTexto(s.cantidad, s.unidad)}</Dato>
              {s.categoria && <Dato etiqueta="Categoría">{s.categoria}</Dato>}
              <Dato etiqueta="Medidas">{s.medidas || "—"}</Dato>
              <Dato etiqueta="Color">{s.color || "—"}</Dato>
              <Dato etiqueta="Lo necesita para">{s.fecha_requerida ? fecha(s.fecha_requerida) : "Sin fecha"}</Dato>
              <Dato etiqueta="Precio objetivo por unidad">{s.precio_objetivo_cop ? pesos(s.precio_objetivo_cop) : "No lo indicó"}</Dato>
              <Dato etiqueta="Ciudad de recepción">{s.ciudad_entrega || "—"}</Dato>
              <Dato etiqueta="Dónde lo recibe">{s.lugar_recepcion || "—"}</Dato>
              <Dato etiqueta="Proveedor en el exterior">
                {s.proveedor_exterior === true ? "Ya tiene proveedor" : s.proveedor_exterior === false ? "Necesita que se lo consigas" : "—"}
              </Dato>
            </dl>
            {(s.cotizacion_proveedor_url || s.link_referencia || s.notas) && (
              <div className="mt-4 space-y-2 border-t border-border pt-4">
                {s.cotizacion_proveedor_url && (
                  <Boton tamaño="sm" icono={<FileDown className="h-3.5 w-3.5" />} onClick={() => void abrir(s.cotizacion_proveedor_url as string, "Oferta del proveedor en el exterior")}>
                    Descargar la oferta de su proveedor en el exterior
                  </Boton>
                )}
                {s.link_referencia && (
                  <p className="flex items-center gap-1.5 text-sm">
                    <Link2 className="h-4 w-4 text-muted-foreground" />
                    <a href={s.link_referencia} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 break-all text-foreground underline underline-offset-2">
                      Enlace de referencia <ExternalLink className="h-3 w-3" />
                    </a>
                  </p>
                )}
                {s.notas && (
                  <div>
                    <p className="text-xs text-muted-foreground">Notas del comprador</p>
                    <p className="whitespace-pre-line text-sm text-foreground">{s.notas}</p>
                  </div>
                )}
              </div>
            )}
          </Bloque>

          {mostrarPropuesta && propia && (
            <TuPropuesta
              propuesta={propia}
              preguntas={preguntasPropuesta}
              puedeEditar={estado === "enviada" && recibe}
              onEditar={() => onCotizar(s.id)}
            />
          )}

          <Aclaraciones solicitud={s} puedePreguntar={puedePreguntar} />
        </div>

        <aside className="order-1 space-y-4 lg:order-2">
          <Bloque titulo="Plazo y cupos">
            <dl className="space-y-3">
              <Dato etiqueta="Plazo para enviar propuesta (días hábiles)">
                <Plazo limite={s.limite_propuestas_en} pausado={s.plazo_pausado} />
              </Dato>
              <Dato etiqueta="Cupos">
                {textoCupos(s.cupos.libres, s.cupos.pedidas)}
                {s.cupos.pedidas !== null && <span className="text-muted-foreground"> · {s.cupos.recibidas} recibidas</span>}
              </Dato>
              {s.publicada_en && <Dato etiqueta="Publicada">{fechaHora(s.publicada_en)}</Dato>}
            </dl>
          </Bloque>

          <Bloque titulo="Quién pide">
            <p className="text-sm text-foreground">{quienPide(s.comprador)}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              No ves su nombre ni sus datos de contacto: los dos los ven al abrir la Conexión.
            </p>
          </Bloque>

          {acciones}
        </aside>
      </div>

      <Dialogo
        abierto={noCotizar}
        titulo="No voy a cotizar"
        onCerrar={() => !descartar.isPending && setNoCotizar(false)}
        pie={
          <>
            <Boton variante="suave" onClick={() => setNoCotizar(false)} disabled={descartar.isPending}>Cancelar</Boton>
            <Boton
              variante="peligro"
              cargando={descartar.isPending}
              disabled={motivoCorto}
              onClick={() => descartar.mutate(motivo.trim(), { onError: (err) => toast.error(mensajeError(err)) })}
            >
              No voy a cotizar
            </Boton>
          </>
        }
      >
        <p className="text-sm text-muted-foreground">
          Cuéntale al comprador por qué no vas a cotizar. Le llega tu motivo, sin tus datos de contacto.
          {s.modalidad === "abierta" ? " La solicitud sigue abierta para las demás importadoras." : ""}
        </p>
        <textarea
          aria-label="Motivo"
          className={CLASE_AREA}
          maxLength={1000}
          value={motivo}
          onChange={(e) => setMotivo(e.target.value)}
          placeholder="Por ejemplo: no trabajamos este tipo de producto."
        />
        <p className="text-xs text-muted-foreground">
          {motivoCorto ? `Escribe al menos ${MIN_MOTIVO} caracteres (llevas ${motivo.trim().length}).` : "Listo para enviar."}
        </p>
      </Dialogo>
    </div>
  );
}
