import { useState, type ReactNode } from "react";
import { Camera, CheckCircle2, Loader2, MessageCircle } from "lucide-react";
import { toast } from "sonner";

import { toApiPath } from "@/services/api-client";
import type { BackendFotosOperacion } from "@/services/business.service";
import { pagosOrdenService } from "@/services/pagosOrden.service";
import { fechaCorta, sumarDias } from "@apps/importaciones/features/propuestas/calculo";
import { FotosDeArchivo } from "@apps/importaciones/features/propuestas/ProductoOfrecido";
import {
  CLASE_BOTON_PRIMARIO, CLASE_BOTON_SECUNDARIO, CLASE_INPUT, mensajeError,
} from "@apps/importaciones/features/tendencias/AprobacionComun";
import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { formatFechaColombia } from "@/utils/format";

const MAXIMAS = 10;

/** Una foto recién subida a los documentos de quien la sube: el servidor recibe su id. */
export interface FotoSubida { id: string; url: string }

/** Dos columnas de fotos para comparar a simple vista, también en el celular. */
export function FotosLadoALado({ izquierda, derecha }: {
  izquierda: { titulo: string; contenido: ReactNode }; derecha: { titulo: string; contenido: ReactNode };
}) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-5">
      {[izquierda, derecha].map(({ titulo, contenido }) => (
        <div key={titulo} className="min-w-0"><p className="mb-1.5 text-xs font-semibold text-muted-foreground">{titulo}</p>{contenido}</div>
      ))}
    </div>
  );
}

export function SubirFotos({ fotos, onCambio, texto = "Subir fotos" }: {
  fotos: FotoSubida[]; onCambio: (cambio: (actuales: FotoSubida[]) => FotoSubida[]) => void; texto?: string;
}) {
  return (
    <div className="space-y-2">
      {fotos.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {fotos.map((foto, i) => (
            <div key={foto.id} className="text-center">
              <ImagenArchivo src={foto.url} alt={`Foto ${i + 1}`} className="h-20 w-20 rounded-lg border border-border" />
              <button type="button" className="text-xs underline" onClick={() => onCambio((a) => a.filter((f) => f.id !== foto.id))}>Quitar</button>
            </div>
          ))}
        </div>
      )}
      <DocumentUploadButton label={fotos.length ? "Agregar fotos" : texto} origen="operacion" multiple
        accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
        maxArchivos={MAXIMAS - fotos.length} disabled={fotos.length >= MAXIMAS}
        onError={(m) => toast.error(m)}
        onUploaded={(a) => onCambio((actuales) => [...actuales, { id: a.id, url: toApiPath(a.storage_url || `/documentos/archivos/${a.id}/descargar`) }])} />
    </div>
  );
}

/**
 * «Fotos antes del despacho». La importadora sube fotos del lote real; el comprador
 * las ve al lado de las de la propuesta y tiene un plazo para decir que algo no se
 * ve igual. No tiene que aprobarlas: si el plazo pasa sin dudas, se despacha.
 */
export function FotosOperacion({ ordenId, fotos, esCliente, onCambio }: {
  ordenId: string; fotos: BackendFotosOperacion | null | undefined; esCliente: boolean; onCambio: () => Promise<void> | void;
}) {
  const [nuevas, setNuevas] = useState<FotoSubida[]>([]);
  const [tomadaEl, setTomadaEl] = useState(sumarDias(0));
  const [cambiando, setCambiando] = useState(false);
  const [escribiendo, setEscribiendo] = useState(false);
  const [texto, setTexto] = useState("");
  const [trabajando, setTrabajando] = useState(false);

  if (!fotos || (!fotos.enviadas_en && !fotos.puede_subir)) return null;

  const hacer = async (accion: () => Promise<unknown>, listo: string) => {
    setTrabajando(true);
    try {
      await accion();
      toast.success(listo);
      setNuevas([]);
      setTexto("");
      setCambiando(false);
      setEscribiendo(false);
      await onCambio();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo guardar. Intenta de nuevo."));
    } finally {
      setTrabajando(false);
    }
  };
  const enviarTexto = () => {
    if (texto.trim().length < 5) { toast.error(esCliente ? "Cuéntanos qué no se ve igual." : "Escribe la respuesta."); return; }
    void hacer(() => (esCliente ? pagosOrdenService.objetarFotos : pagosOrdenService.responderFotos)(ordenId, texto.trim()),
      esCliente ? "Enviamos tu duda. La importadora te responde aquí mismo." : "Enviamos tu respuesta al comprador.");
  };

  const subiendo = fotos.puede_subir && (!fotos.enviadas_en || cambiando);
  const tomada = fotos.del_lote[0]?.tomada_el;
  const limite = fotos.objetar_hasta ? formatFechaColombia(fotos.objetar_hasta) : "";
  const dudaAbierta = Boolean(fotos.duda && !fotos.respondida_en);
  const espera = trabajando && <Loader2 className="h-3.5 w-3.5 animate-spin" />;

  return (
    <div className="space-y-3 rounded-xl border border-border bg-card p-5 shadow-sm">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <Camera className="h-4 w-4 text-primary dark:text-accent" />Fotos antes del despacho
      </h3>

      {fotos.del_lote.length > 0 && !subiendo && (
        <>
          <FotosLadoALado
            izquierda={{ titulo: "Propuesta", contenido: <FotosDeArchivo fotos={fotos.de_la_propuesta} alt="Foto de la propuesta" /> }}
            derecha={{ titulo: esCliente ? "Tu pedido" : "El lote", contenido: <FotosDeArchivo fotos={fotos.del_lote.map((f) => f.url)} alt="Foto del lote" /> }}
          />
          {tomada && <p className="text-xs text-muted-foreground">Tomadas en la fábrica el {fechaCorta(tomada, false)}.</p>}
        </>
      )}

      {subiendo && (
        <>
          <p className="text-sm text-muted-foreground">
            Sube fotos del lote real. El comprador las compara con la propuesta y tiene unos días para decir si algo no se ve igual; sin
            estas fotos no se puede marcar el despacho.
          </p>
          <SubirFotos fotos={nuevas} onCambio={setNuevas} texto="Subir fotos del lote" />
          <label className="block sm:w-56">
            <span className="mb-1 block text-xs font-medium text-muted-foreground">¿Cuándo se tomaron?</span>
            <input type="date" className={CLASE_INPUT} value={tomadaEl} max={sumarDias(0)} onChange={(e) => setTomadaEl(e.target.value)} />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={CLASE_BOTON_PRIMARIO} disabled={trabajando || !nuevas.length}
              onClick={() => void hacer(() => pagosOrdenService.subirFotosLote(ordenId, { fotos: nuevas.map((f) => f.id), tomada_el: tomadaEl || null }),
                "Listo: el comprador ya puede ver las fotos del lote.")}>
              {espera} Enviar al comprador
            </button>
            {cambiando && <button type="button" className={CLASE_BOTON_SECUNDARIO} disabled={trabajando} onClick={() => setCambiando(false)}>Cancelar</button>}
          </div>
        </>
      )}

      {fotos.duda && (
        <div className="space-y-1 rounded-lg border border-yellow-300 bg-yellow-50 px-3 py-2.5 text-sm text-yellow-900 dark:border-yellow-500/40 dark:bg-yellow-500/10 dark:text-yellow-200">
          <p><strong>{esCliente ? "Tu duda" : "Duda del comprador"}:</strong> {fotos.duda}</p>
          {fotos.respuesta && <p><strong>{esCliente ? "Respuesta de la importadora" : "Tu respuesta"}:</strong> {fotos.respuesta}</p>}
          {dudaAbierta && esCliente && <p>La importadora debe responderte antes de despachar.</p>}
        </div>
      )}

      {fotos.aceptadas_en ? (
        <p className="flex items-center gap-1.5 text-sm text-green-700 dark:text-green-300">
          <CheckCircle2 className="h-4 w-4 flex-shrink-0" />{esCliente ? "Dijiste que se ve como la propuesta." : "El comprador dice que se ve como la propuesta."}
        </p>
      ) : !subiendo && !dudaAbierta && limite && (fotos.puede_objetar || !esCliente) && fotos.bloqueo && (
        <p className="text-sm text-muted-foreground">
          {esCliente
            ? `Si algo no se ve como la propuesta, dilo antes del final del ${limite}. No tienes que aprobarlas.`
            : `El comprador las puede revisar hasta el final del ${limite}. Si no tiene dudas, después marcas el despacho.`}
        </p>
      )}

      {escribiendo ? (
        <div className="space-y-2">
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-muted-foreground">{esCliente ? "¿Qué no se ve como la propuesta?" : "Tu respuesta"}</span>
            <textarea className={CLASE_INPUT} rows={3} maxLength={1000} value={texto} onChange={(e) => setTexto(e.target.value)} />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={CLASE_BOTON_PRIMARIO} disabled={trabajando} onClick={enviarTexto}>{espera} Enviar</button>
            <button type="button" className={CLASE_BOTON_SECUNDARIO} disabled={trabajando} onClick={() => setEscribiendo(false)}>Cancelar</button>
          </div>
        </div>
      ) : !subiendo && (
        <div className="flex flex-wrap gap-2">
          {fotos.puede_aceptar && (
            <button type="button" className={CLASE_BOTON_PRIMARIO} disabled={trabajando}
              onClick={() => void hacer(() => pagosOrdenService.aceptarFotos(ordenId), "Gracias. La importadora ya puede despachar.")}>
              {espera} Se ve como la propuesta
            </button>
          )}
          {(fotos.puede_objetar || fotos.puede_responder) && (
            <button type="button" className={fotos.puede_responder ? CLASE_BOTON_PRIMARIO : CLASE_BOTON_SECUNDARIO} disabled={trabajando} onClick={() => setEscribiendo(true)}>
              <MessageCircle className="h-3.5 w-3.5" /> {fotos.puede_responder ? "Responder la duda" : "Tengo una duda"}
            </button>
          )}
          {fotos.puede_subir && (
            <button type="button" className={CLASE_BOTON_SECUNDARIO} disabled={trabajando} onClick={() => setCambiando(true)}>Subir fotos nuevas</button>
          )}
        </div>
      )}
    </div>
  );
}
