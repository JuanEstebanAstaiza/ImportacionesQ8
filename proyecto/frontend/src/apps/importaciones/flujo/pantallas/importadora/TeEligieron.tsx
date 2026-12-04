import { useState } from "react";
import { clsx } from "clsx";
import { Handshake, PartyPopper } from "lucide-react";
import { toast } from "sonner";

import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useTeEligieron } from "@apps/importaciones/flujo/useFlujo";
import { fechaHora, mensajeError, pesos } from "@apps/importaciones/flujo/formato";
import type { TeEligieron as Eleccion } from "@apps/importaciones/flujo/tipos";
import {
  Aviso, Bloque, Boton, CLASE_AREA, Cargando, Dialogo, Encabezado, ErrorCarga, Plazo,
} from "@apps/importaciones/flujo/pantallas/importadora/comunes";

/** I4 Te eligieron: confirmar y abrir la Conexión o no puedo cumplirla. */
export interface TeEligieronProps {
  esDueño: boolean;
  onConexion: (cotizacionId: string) => void;
  onMiCuenta: () => void;
  onVerSolicitud: (cotizacionId: string) => void;
}

const MOTIVOS = [
  { valor: "precio", texto: "Cambió el precio" },
  { valor: "disponibilidad", texto: "Sin disponibilidad" },
  { valor: "otro", texto: "Otro" },
] as const;

type Motivo = (typeof MOTIVOS)[number]["valor"];

function TarjetaEleccion({
  e,
  esDueño,
  onConexion,
  onMiCuenta,
  onVerSolicitud,
  onDeclinar,
}: { e: Eleccion; onDeclinar: () => void } & TeEligieronProps) {
  const confirmar = useAccion((propuestaId: string) => flujoService.confirmar(propuestaId), (r) => {
    toast.success("Conexión abierta: ya pueden ver sus datos de contacto y escribirse por el chat");
    onConexion(r.cotizacion_id);
  });

  return (
    <Bloque>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs text-muted-foreground">Te eligieron el {fechaHora(e.elegida_en)}</p>
          <h2 className="mt-0.5 text-base font-semibold text-foreground">{e.nombre_producto}</h2>
          <p className="mt-0.5 text-sm text-muted-foreground">
            Eligió la versión {e.version} de tu propuesta · total con IVA <span className="font-medium text-foreground">{pesos(e.total_cop)}</span>
          </p>
        </div>
        <Boton tamaño="sm" variante="suave" onClick={() => onVerSolicitud(e.cotizacion_id)}>Ver solicitud</Boton>
      </div>

      <div className="mt-3 rounded-lg bg-muted/60 px-3 py-2.5">
        <Plazo limite={e.limite_confirmacion_en} prefijo="Confirma antes del" />
        <p className="mt-1 text-xs text-muted-foreground">Si no confirmas a tiempo, la elección se cancela sola y el comprador puede elegir otra propuesta.</p>
      </div>

      {!esDueño ? (
        <p className="mt-4 text-sm text-muted-foreground">La confirma la cuenta dueña de la importadora.</p>
      ) : e.comision_bloquea ? (
        <Aviso
          tono="peligro"
          className="mt-4"
          titulo="No puedes confirmar todavía"
          accion={<Boton tamaño="sm" onClick={onMiCuenta}>Ir a Mi cuenta con Zarpi</Boton>}
        >
          Tienes una fracción de comisión vencida. Págala para poder abrir nuevas Conexiones.
        </Aviso>
      ) : (
        <div className="mt-4 space-y-3">
          <p className="text-sm text-muted-foreground">
            Confirmar no tiene un cobro inmediato: la comisión de Zarpi se paga por partes, a medida que el comprador confirma cada pago (la ves en «Mi cuenta con Zarpi»). Al confirmar, tú y el comprador ven sus datos de contacto, se abre el chat y arranca la Operación.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Boton
              variante="principal"
              icono={<Handshake className="h-4 w-4" />}
              cargando={confirmar.isPending}
              onClick={() => confirmar.mutate(e.propuesta_id, { onError: (err) => toast.error(mensajeError(err)) })}
            >
              Confirmar y abrir la Conexión
            </Boton>
            <Boton disabled={confirmar.isPending} onClick={onDeclinar}>No puedo cumplirla</Boton>
          </div>
        </div>
      )}
    </Bloque>
  );
}

export function TeEligieron(props: TeEligieronProps) {
  const { data, isLoading, error, refetch } = useTeEligieron();
  const [declinando, setDeclinando] = useState<Eleccion | null>(null);
  const [motivo, setMotivo] = useState<Motivo | null>(null);
  const [detalle, setDetalle] = useState("");

  const declinar = useAccion(
    ({ propuestaId, texto }: { propuestaId: string; texto: string }) => flujoService.declinar(propuestaId, texto),
    () => {
      toast.success("Le avisamos al comprador. Su solicitud no se pierde.");
      cerrar();
    },
  );

  function cerrar() {
    setDeclinando(null);
    setMotivo(null);
    setDetalle("");
  }

  const textoMotivo = (() => {
    if (!motivo) return "";
    const base = MOTIVOS.find((m) => m.valor === motivo)?.texto ?? "";
    const extra = detalle.trim();
    if (motivo === "otro") return extra;
    return extra ? `${base}: ${extra}` : base;
  })();
  const motivoValido = motivo !== null && (motivo !== "otro" || detalle.trim().length >= 5);

  return (
    <div className="space-y-4">
      <Encabezado
        titulo="Te eligieron"
        descripcion="Solicitudes en las que el comprador eligió tu propuesta. Confírmalas antes de la fecha límite (fin del día)."
      />

      <Aviso tono="info">
        Tres elecciones sin confirmar en 12 meses (vencidas o con «No puedo cumplirla») te sacan de la rotación de solicitudes abiertas por 30 días. Te avisamos antes.
      </Aviso>

      {isLoading ? (
        <Cargando />
      ) : error ? (
        <ErrorCarga error={error} onReintentar={() => void refetch()} />
      ) : !data || data.length === 0 ? (
        <div className="rounded-lg border border-dashed border-border px-4 py-12 text-center">
          <PartyPopper className="mx-auto h-6 w-6 text-muted-foreground" />
          <p className="mt-2 text-sm font-medium text-foreground">Por ahora ningún comprador te ha elegido</p>
          <p className="mt-1 text-sm text-muted-foreground">Cuando pase, te avisamos por correo y aparece aquí con su fecha límite para confirmar.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {data.map((e) => (
            <TarjetaEleccion key={e.propuesta_id} e={e} {...props} onDeclinar={() => setDeclinando(e)} />
          ))}
        </div>
      )}

      <Dialogo
        abierto={declinando !== null}
        titulo="No puedo cumplirla"
        onCerrar={() => !declinar.isPending && cerrar()}
        pie={
          <>
            <Boton variante="suave" onClick={cerrar} disabled={declinar.isPending}>Cancelar</Boton>
            <Boton
              variante="peligro"
              disabled={!motivoValido}
              cargando={declinar.isPending}
              onClick={() =>
                declinando &&
                declinar.mutate({ propuestaId: declinando.propuesta_id, texto: textoMotivo }, { onError: (err) => toast.error(mensajeError(err)) })
              }
            >
              Enviar y no confirmar
            </Boton>
          </>
        }
      >
        <p className="text-sm text-muted-foreground">
          {declinando ? `«${declinando.nombre_producto}». ` : ""}Dile al comprador por qué no puedes cumplirla. Su solicitud no se pierde: puede elegir otra propuesta vigente.
        </p>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-foreground">Motivo</legend>
          {MOTIVOS.map((m) => (
            <label
              key={m.valor}
              className={clsx("flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2.5 text-sm", motivo === m.valor ? "border-foreground/60" : "border-border")}
            >
              <input type="radio" name="motivo-declinar" className="h-4 w-4" checked={motivo === m.valor} onChange={() => setMotivo(m.valor)} />
              {m.texto}
            </label>
          ))}
        </fieldset>
        <label className="flex flex-col gap-1.5">
          <span className="text-sm font-medium text-foreground">
            {motivo === "otro" ? "Cuéntale qué pasó" : "Detalle"}
            {motivo !== "otro" && <span className="font-normal text-muted-foreground"> (opcional)</span>}
          </span>
          <textarea className={CLASE_AREA} maxLength={400} value={detalle} onChange={(ev) => setDetalle(ev.target.value)} />
        </label>
        <p className="text-xs text-muted-foreground">Esto cuenta como una elección sin confirmar.</p>
      </Dialogo>
    </div>
  );
}
