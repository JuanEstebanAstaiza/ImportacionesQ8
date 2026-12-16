import { useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { CheckCircle2, FileText, Loader2, Receipt, Upload } from "lucide-react";
import { toast } from "sonner";

import {
  CLASE_BOTON_PRIMARIO,
  CLASE_BOTON_SECUNDARIO,
  CLASE_INPUT,
  mensajeError,
} from "@apps/importaciones/features/tendencias/AprobacionComun";
import { leerNumero, numeroEnCampo, pesos } from "@apps/importaciones/features/propuestas/calculo";
import { PendientesDeResena } from "@/features/resenas/PendientesDeResena";
import { businessService, type BackendFacturaOperacion } from "@/services/business.service";
import { pagosOrdenService } from "@/services/pagosOrden.service";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { ID_PAGOS } from "./PagoOrden";
import { abrirArchivoEnPestana, descargarArchivo } from "@/utils/abrir-archivo";
import { formatFechaColombia } from "@/utils/format";

const ERROR_ARCHIVO = "Sube la factura en PDF o XML, de hasta 10 MB.";
const ERROR_NUMERO = "Escribe el número de la factura.";
const ERROR_VALOR = "Escribe el valor de la factura.";
const ERROR_FECHA = "Revisa la fecha de emisión.";
const MAX_BYTES = 10 * 1024 * 1024;
/** El redondeo del IVA puede descuadrar el total en un peso (igual que en el backend). */
const TOLERANCIA_COP = 1;

/** Hoy en Colombia, como AAAA-MM-DD. */
const hoyColombia = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/Bogota" });
/** AAAA-MM-DD es un día, no una hora UTC: se lee sin pasarlo por la zona horaria. */
const diaEnTexto = (dia: string) =>
  new Date(`${dia}T12:00:00`).toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" });

/**
 * «Factura de la operación»: aparece para la importadora cuando el comprador confirma
 * el recibido. Adjuntar el archivo no cierra nada; un administrador escribe los datos,
 * los revisa y confirma el cierre. El comprador la ve con la operación ya cerrada.
 */
export function FacturaOperacion({ ordenId, codigo, estado, recibido, factura, cerradaEn, cerradaPor, esCliente, onCambio }: {
  ordenId: string;
  codigo: string;
  estado: string;
  recibido: boolean;
  factura: BackendFacturaOperacion | null | undefined;
  cerradaEn: string | null | undefined;
  cerradaPor: string | null | undefined;
  esCliente: boolean;
  onCambio: () => Promise<void> | void;
}) {
  const cerrada = estado === "cerrada";
  if (!cerrada && (estado !== "entregado" || !recibido || !factura)) return null;

  return (
    <section className="rounded-xl border border-border bg-card p-5 shadow-sm">
      <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
        {cerrada
          ? <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          : <Receipt className="h-4 w-4 text-primary dark:text-accent" />}
        Factura de la operación
      </h3>
      {cerrada ? (
        <>
          <p className="text-sm text-muted-foreground">
            Operación cerrada{cerradaEn ? ` el ${formatFechaColombia(cerradaEn)}` : ""}{cerradaPor ? ` por ${cerradaPor}` : ""}.
          </p>
          {factura?.archivo && <DatosFactura factura={factura} esCliente={esCliente} />}
          {esCliente && <PendientesDeResena ordenId={ordenId} className="mt-4" />}
        </>
      ) : factura.puede_cerrar ? (
        <FormularioCierre ordenId={ordenId} codigo={codigo} factura={factura} onCambio={onCambio} />
      ) : (
        <>
          <p className="text-sm text-muted-foreground">
            El comprador ya confirmó el recibido. Un administrador de tu empresa sube la factura y cierra la operación.
          </p>
          {factura.archivo && <DatosFactura factura={factura} esCliente={false} />}
        </>
      )}
    </section>
  );
}

async function verArchivo(archivo: NonNullable<BackendFacturaOperacion["archivo"]>, descargar = false) {
  // El XML no se abre en la página: siempre se descarga.
  const r = descargar || archivo.extension === "xml"
    ? await descargarArchivo(archivo.url, archivo.nombre)
    : await abrirArchivoEnPestana(archivo.url, archivo.nombre);
  if (!r.ok) toast.error(r.motivo);
}

function DatosFactura({ factura, esCliente }: { factura: BackendFacturaOperacion; esCliente: boolean }) {
  const datos: [string, string][] = [];
  if (factura.numero) datos.push(["Número", factura.numero]);
  if (factura.valor_cop) datos.push(["Valor", `${pesos(factura.valor_cop)} COP`]);
  if (factura.fecha_emision) datos.push(["Emitida", diaEnTexto(factura.fecha_emision)]);
  const esXml = factura.archivo.extension === "xml";
  return (
    <div className="mt-3 rounded-lg border border-border p-3">
      {datos.length > 0 && (
        <dl className="mb-3 grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-3">
          {datos.map(([k, v]) => (
            <div key={k}><dt className="text-xs text-muted-foreground">{k}</dt><dd className="break-words text-sm font-medium">{v}</dd></div>
          ))}
        </dl>
      )}
      <p className="mb-2 break-all text-xs text-muted-foreground">
        {factura.archivo.nombre}{!esCliente && factura.subida_por ? ` · Subida por ${factura.subida_por}` : ""}
      </p>
      <div className="flex flex-wrap gap-2">
        {!esXml && (
          <button type="button" className={esCliente ? CLASE_BOTON_PRIMARIO : CLASE_BOTON_SECUNDARIO} onClick={() => void verArchivo(factura.archivo)}>
            Ver factura
          </button>
        )}
        <button type="button" className={CLASE_BOTON_SECUNDARIO} onClick={() => void verArchivo(factura.archivo, true)}>
          Descargar
        </button>
      </div>
    </div>
  );
}

function FormularioCierre({ ordenId, codigo, factura, onCambio }: {
  ordenId: string;
  codigo: string;
  factura: BackendFacturaOperacion;
  onCambio: () => Promise<void> | void;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [numero, setNumero] = useState(factura.numero ?? "");
  const [valor, setValor] = useState(numeroEnCampo(factura.valor_cop));
  const [fecha, setFecha] = useState(factura.fecha_emision ?? "");
  const [trabajando, setTrabajando] = useState<"" | "archivo" | "cerrar">("");
  const [errores, setErrores] = useState<{ archivo?: string; numero?: string; valor?: string; fecha?: string; general?: string }>({});
  const [ventana, confirmar] = useConfirmacion();
  const total = factura.total_operacion_cop;
  const archivo = factura.archivo;

  const elegir = async (evento: ChangeEvent<HTMLInputElement>) => {
    const elegido = evento.target.files?.[0];
    evento.target.value = "";
    if (!elegido) return;
    if (!/\.(pdf|xml)$/i.test(elegido.name) || elegido.size > MAX_BYTES) {
      setErrores({ archivo: ERROR_ARCHIVO });
      return;
    }
    setErrores({});
    setTrabajando("archivo");
    try {
      const subido = await businessService.uploadDocumentFile(elegido, null, "factura-operacion");
      await pagosOrdenService.adjuntarFactura(ordenId, subido.id);
      await onCambio();
    } catch (err) {
      setErrores({ archivo: mensajeError(err, "No se pudo subir la factura.") });
    } finally {
      setTrabajando("");
    }
  };

  const quitar = async () => {
    setErrores({});
    setTrabajando("archivo");
    try {
      await pagosOrdenService.quitarFactura(ordenId);
      await onCambio();
    } catch (err) {
      setErrores({ archivo: mensajeError(err, "No se pudo quitar la factura.") });
    } finally {
      setTrabajando("");
    }
  };

  const revisar = async (evento: FormEvent) => {
    evento.preventDefault();
    const n = numero.trim().replace(/\s+/g, " ");
    const v = Math.round(leerNumero(valor));
    const nuevos: typeof errores = {};
    if (!archivo) nuevos.archivo = ERROR_ARCHIVO;
    if (n.length < 1 || n.length > 30) nuevos.numero = ERROR_NUMERO;
    if (!Number.isFinite(v) || v <= 0) nuevos.valor = ERROR_VALOR;
    else if (total !== null && Math.abs(v - total) > TOLERANCIA_COP) {
      nuevos.valor = `La factura dice ${pesos(v)} y la operación ${pesos(total)}. Corrige el valor o sube la factura correcta.`;
    }
    if (!fecha || fecha < factura.fecha_minima || fecha > hoyColombia()) nuevos.fecha = ERROR_FECHA;
    setErrores(nuevos);
    if (Object.keys(nuevos).length > 0) return;

    const saldo = factura.saldo_pendiente_cop ?? 0;
    const seguro = await confirmar({
      titulo: "¿Cierras la operación?",
      descripcion: (
        <>
          <dl className="mb-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-lg border border-border p-3 text-foreground">
            {[["Operación", codigo], ["Factura", n], ["Valor", `${pesos(v)} COP`]].map(([k, texto]) => (
              <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd className="break-words font-medium">{texto}</dd></div>
            ))}
          </dl>
          {saldo > 0 && (
            <p role="alert" className="mb-3 rounded-lg border border-amber-300 bg-amber-50 p-3 font-medium text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300">
              Queda un saldo de {pesos(saldo)} sin confirmar.
            </p>
          )}
          <p>El comprador recibe la factura y le pedimos que valore a tu empresa.</p>
        </>
      ),
      confirmar: saldo > 0 ? "Cerrar igual" : "Sí, cerrar",
      cancelar: saldo > 0 ? "Revisar pagos" : "Volver",
    });
    if (!seguro) {
      // La ventana bloquea el desplazamiento hasta que termina de cerrarse.
      if (saldo > 0) window.setTimeout(() => document.getElementById(ID_PAGOS)?.scrollIntoView({ behavior: "smooth", block: "start" }), 200);
      return;
    }
    setTrabajando("cerrar");
    try {
      await pagosOrdenService.cerrar(ordenId, { numero: n, valor_cop: v, fecha_emision: fecha });
      toast.success("La operación quedó cerrada. El comprador ya tiene la factura.");
      await onCambio();
    } catch (err) {
      setErrores({ general: mensajeError(err, "No se pudo cerrar la operación.") });
    } finally {
      setTrabajando("");
    }
  };

  const ocupado = trabajando !== "";
  return (
    <form onSubmit={(e) => void revisar(e)} className="space-y-4" noValidate>
      {ventana}
      <p className="text-sm text-muted-foreground">Sube la factura electrónica por el total de la operación.</p>
      <div>
        <input ref={inputRef} type="file" accept=".pdf,.xml" className="hidden" aria-label="Archivo de la factura" onChange={(e) => void elegir(e)} />
        {archivo ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3">
            <div className="flex min-w-0 items-start gap-2">
              <FileText className="mt-0.5 h-4 w-4 shrink-0 text-primary dark:text-accent" />
              <div className="min-w-0">
                <p className="break-all text-sm font-medium">{archivo.nombre}</p>
                <p className="text-xs text-emerald-700 dark:text-emerald-400">Adjunta. Todavía no se cierra nada.</p>
              </div>
            </div>
            <div className="flex gap-2">
              <button type="button" className={CLASE_BOTON_SECUNDARIO} onClick={() => void verArchivo(archivo)}>
                {archivo.extension === "xml" ? "Descargar" : "Ver"}
              </button>
              <button type="button" className={CLASE_BOTON_SECUNDARIO} disabled={ocupado} onClick={() => void quitar()}>
                {trabajando === "archivo" && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Quitar
              </button>
            </div>
          </div>
        ) : (
          <button
            type="button"
            disabled={ocupado}
            onClick={() => inputRef.current?.click()}
            className="flex w-full flex-col items-center gap-1 rounded-lg border border-dashed border-border px-4 py-5 text-center hover:bg-muted/40 disabled:opacity-60"
          >
            {trabajando === "archivo" ? <Loader2 className="h-5 w-5 animate-spin" /> : <Upload className="h-5 w-5 text-primary dark:text-accent" />}
            <span className="text-sm font-medium">Elige el PDF o XML de la factura</span>
            <span className="text-xs text-muted-foreground">Hasta 10 MB</span>
          </button>
        )}
        <MensajeCampo texto={errores.archivo} />
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <label className="block">
          <span className="mb-1 block text-xs font-medium">Número de la factura</span>
          <input value={numero} onChange={(e) => setNumero(e.target.value)} maxLength={30} placeholder="FE-1024" className={CLASE_INPUT} aria-invalid={!!errores.numero} />
          <MensajeCampo texto={errores.numero} />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium">Valor total con IVA (COP)</span>
          <input
            value={valor}
            onChange={(e) => setValor(e.target.value)}
            onBlur={() => setValor((actual) => numeroEnCampo(Math.round(leerNumero(actual))))}
            inputMode="numeric"
            className={CLASE_INPUT}
            aria-invalid={!!errores.valor}
          />
          <MensajeCampo texto={errores.valor} />
          {!errores.valor && total !== null && <span className="mt-1 block text-xs text-muted-foreground">Total de la operación: {pesos(total)}</span>}
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium">Fecha de emisión</span>
          <input type="date" value={fecha} min={factura.fecha_minima} max={hoyColombia()} onChange={(e) => setFecha(e.target.value)} className={CLASE_INPUT} aria-invalid={!!errores.fecha} />
          <MensajeCampo texto={errores.fecha} />
        </label>
      </div>
      <MensajeCampo texto={errores.general} />
      <button type="submit" disabled={ocupado} className={CLASE_BOTON_PRIMARIO}>
        {trabajando === "cerrar" && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Revisar y cerrar
      </button>
    </form>
  );
}

function MensajeCampo({ texto }: { texto?: string }) {
  return texto ? <span role="alert" className="mt-1 block text-xs text-destructive">{texto}</span> : null;
}
