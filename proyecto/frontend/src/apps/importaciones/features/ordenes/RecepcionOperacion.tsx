import { useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, PackageCheck } from "lucide-react";
import { toast } from "sonner";

import {
  CLASE_BOTON_PRIMARIO,
  CLASE_BOTON_SECUNDARIO,
  CLASE_INPUT,
  mensajeError,
} from "@apps/importaciones/features/tendencias/AprobacionComun";
import { formatFechaColombia } from "@/utils/format";

/** La API manda las fechas en UTC sin zona: se leen como UTC y se muestran en hora de Colombia. */
const fechaCorta = (iso: string | null | undefined): string => (iso ? formatFechaColombia(iso) : "—");
import type { BackendFotosOperacion, BackendRecepcionOrden } from "@/services/business.service";
import { FotosDeArchivo } from "@apps/importaciones/features/propuestas/ProductoOfrecido";
import { FotosLadoALado, SubirFotos, type FotoSubida } from "./FotosOperacion";
import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { pagosOrdenService } from "@/services/pagosOrden.service";

/**
 * «¿Lo recibiste bien?» (punto 51 de la revisión del 9 dic). Desde «Entregado» el
 * comprador confirma que recibió el pedido completo o reporta una novedad, dentro
 * del plazo que fija Admin › Parámetros; sin respuesta se da por recibido. Con el
 * recibido, la importadora sube la factura y cierra (FacturaOperacion.tsx).
 *
 * Con el formato único de propuesta la pregunta es «¿Llegó lo de la foto?»: la foto
 * de la propuesta al lado de la que toma el comprador. «No coincide» abre una novedad
 * con sus fotos y cuenta en la calificación de la importadora.
 *
 * La importadora ve en qué va: esperando al comprador, novedad abierta o recibido.
 */
export function RecepcionOperacion({ ordenId, estado, recepcion, fotos, esCliente, onCambio }: {
  ordenId: string;
  estado: string;
  recepcion: BackendRecepcionOrden | null | undefined;
  fotos?: BackendFotosOperacion | null;
  esCliente: boolean;
  onCambio: () => Promise<void> | void;
}) {
  const [modo, setModo] = useState<"nada" | "confirmar" | "novedad" | "no-coincide">("nada");
  const [mias, setMias] = useState<FotoSubida[]>([]);
  const [video, setVideo] = useState<{ id: string; nombre: string } | null>(null);
  const [motivo, setMotivo] = useState("");
  const [trabajando, setTrabajando] = useState(false);

  if (!recepcion || (estado !== "entregado" && estado !== "cerrada")) return null;
  const limite = recepcion.confirmar_hasta ? fechaCorta(recepcion.confirmar_hasta) : null;

  const confirmar = async () => {
    setTrabajando(true);
    try {
      await pagosOrdenService.confirmarRecibido(ordenId, mias.map((f) => f.id));
      toast.success("Gracias por confirmar. La importadora te enviará la factura al cerrar la operación.");
      setModo("nada");
      await onCambio();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo confirmar el recibido."));
    } finally {
      setTrabajando(false);
    }
  };

  const noCoincide = modo === "no-coincide";
  const reportar = async () => {
    if (noCoincide && !mias.length) {
      toast.error("Sube al menos una foto de lo que te llegó.");
      return;
    }
    if (motivo.trim().length < 10) {
      toast.error("Cuéntanos qué llegó distinto, incompleto o dañado (mínimo 10 caracteres).");
      return;
    }
    setTrabajando(true);
    try {
      await pagosOrdenService.reportarNovedad(ordenId, { motivo: motivo.trim(), fotos: mias.map((f) => f.id), video: video?.id ?? null, no_coincide: noCoincide });
      toast.success("Reportamos la novedad. El equipo de Zarpi la revisa con la importadora.");
      setModo("nada");
      setMotivo("");
      setMias([]);
      setVideo(null);
      await onCambio();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo reportar la novedad."));
    } finally {
      setTrabajando(false);
    }
  };

  const confirmado = recepcion.recibido_confirmado_en;
  const recibidas = fotos?.recibidas.map((f) => f.url) ?? [];
  const compara = Boolean(fotos && recepcion.puede_confirmar && esCliente && !recepcion.novedad_abierta);
  let titulo: string;
  let texto: string;
  if (confirmado) {
    titulo = recepcion.recibido_automatico ? "Recibido (sin novedades en el plazo)" : "Recibido completo";
    texto = recepcion.recibido_automatico
      ? `Pasó el plazo sin novedades y se dio por recibido el ${fechaCorta(confirmado)}.`
      : `${esCliente ? "Confirmaste" : "El comprador confirmó"} el recibido el ${fechaCorta(confirmado)}.`;
    if (esCliente && estado === "entregado") texto += " La importadora te enviará la factura al cerrar la operación.";
  } else if (recepcion.novedad_abierta) {
    titulo = "Novedad en revisión";
    texto = esCliente
      ? "Reportaste una novedad en la entrega. El equipo de Zarpi la revisa con la importadora; cuando quede resuelta podrás confirmar el recibido."
      : "El comprador reportó una novedad en la entrega. El equipo de Zarpi la revisa con ustedes.";
  } else if (esCliente) {
    titulo = compara ? "¿Llegó lo de la foto?" : "Entregado · ¿lo recibiste bien?";
    texto = limite
      ? `Tienes hasta el ${limite} para confirmar o reportar una novedad. Si no respondes, se da por recibido.`
      : "Confirma que lo recibiste completo o reporta una novedad.";
  } else {
    titulo = "Esperando la confirmación del comprador";
    texto = limite
      ? `El comprador tiene hasta el ${limite} para confirmar el recibido o reportar una novedad; sin respuesta, se da por recibido.`
      : "El comprador debe confirmar el recibido o reportar una novedad.";
  }

  return (
    <div className="rounded-xl border border-border bg-card p-5 shadow-sm">
      <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
        {confirmado ? <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          : recepcion.novedad_abierta ? <AlertTriangle className="h-4 w-4 text-amber-600" />
          : <PackageCheck className="h-4 w-4 text-primary dark:text-accent" />}
        {titulo}
      </h3>
      <p className="text-sm text-muted-foreground">{texto}</p>
      {recepcion.novedad && (
        <p className="mt-2 rounded-lg bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
          Novedad reportada{recepcion.novedad_reportada_en ? ` el ${fechaCorta(recepcion.novedad_reportada_en)}` : ""}: «{recepcion.novedad}»
        </p>
      )}

      {fotos && (compara || recibidas.length > 0) && (
        <div className="mt-3">
          <FotosLadoALado
            izquierda={{ titulo: "Propuesta", contenido: <FotosDeArchivo fotos={fotos.de_la_propuesta} alt="Foto de la propuesta" /> }}
            derecha={{
              titulo: "Lo que llegó",
              contenido: <>
                {recibidas.length > 0 && <FotosDeArchivo fotos={recibidas} alt="Foto de lo recibido" />}
                {compara && <SubirFotos fotos={mias} onCambio={setMias} texto="Subir tus fotos" />}
              </>,
            }}
          />
        </div>
      )}

      {recepcion.puede_confirmar && modo === "nada" && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className={CLASE_BOTON_PRIMARIO} onClick={() => setModo("confirmar")}>
            <CheckCircle2 className="h-3.5 w-3.5" /> {compara ? "Sí, es lo mismo" : "Sí, lo recibí completo"}
          </button>
          {recepcion.puede_reportar && compara && (
            <button type="button" className={CLASE_BOTON_SECUNDARIO} onClick={() => setModo("no-coincide")}>
              <AlertTriangle className="h-3.5 w-3.5" /> No coincide
            </button>
          )}
          {recepcion.puede_reportar && (
            <button type="button" className={CLASE_BOTON_SECUNDARIO} onClick={() => setModo("novedad")}>
              <AlertTriangle className="h-3.5 w-3.5" /> {compara ? "Llegó incompleto o dañado" : "Reportar una novedad"}
            </button>
          )}
        </div>
      )}

      {modo === "confirmar" && (
        <div className="mt-3 space-y-2 rounded-lg border border-border p-3">
          <p className="text-sm">
            ¿Confirmas que recibiste el pedido completo y en buen estado? Después ya no podrás reportar una novedad desde aquí.
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={CLASE_BOTON_PRIMARIO} disabled={trabajando} onClick={() => void confirmar()}>
              {trabajando && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Sí, confirmar el recibido
            </button>
            <button type="button" className={CLASE_BOTON_SECUNDARIO} disabled={trabajando} onClick={() => setModo("nada")}>
              Volver
            </button>
          </div>
        </div>
      )}

      {(modo === "novedad" || noCoincide) && (
        <div className="mt-3 space-y-2 rounded-lg border border-border p-3">
          {noCoincide && <p className="text-sm">Abre una novedad con tus fotos. Zarpi la revisa con la importadora y cuenta en su calificación.</p>}
          {noCoincide && !mias.length && <p className="text-xs text-destructive">Sube arriba al menos una foto de lo que te llegó.</p>}
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-muted-foreground">{noCoincide ? "¿En qué es distinto a la foto de la propuesta?" : "¿Qué llegó distinto, incompleto o dañado?"}</span>
            <textarea
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
              maxLength={1000}
              rows={3}
              placeholder={noCoincide ? "Ej.: la tapa es de plástico y en la propuesta era de bambú." : "Ej.: llegaron 480 de 500 unidades y 20 cajas estaban mojadas."}
              className={CLASE_INPUT}
            />
          </label>
          {/* Fotos y un video de lo que llegó: son la prueba (revisión 9 dic). */}
          {!compara && <SubirFotos fotos={mias} onCambio={setMias} texto="Adjuntar fotos" />}
          <div className="flex flex-wrap items-center gap-2">
            {video
              ? <span className="text-xs text-muted-foreground">Video: {video.nombre} · <button type="button" className="underline" onClick={() => setVideo(null)}>Quitar</button></span>
              : <DocumentUploadButton label="Adjuntar un video" origen="operacion" accept=".mp4,.webm,.mov,video/mp4,video/webm,video/quicktime"
                  onError={(m) => toast.error(m)} onUploaded={(a) => setVideo({ id: a.id, nombre: a.nombre })} />}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={CLASE_BOTON_PRIMARIO} disabled={trabajando} onClick={() => void reportar()}>
              {trabajando && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Enviar la novedad
            </button>
            <button type="button" className={CLASE_BOTON_SECUNDARIO} disabled={trabajando} onClick={() => setModo("nada")}>
              Cancelar
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
