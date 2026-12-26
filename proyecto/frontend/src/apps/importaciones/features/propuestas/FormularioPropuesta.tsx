import { useEffect, useRef, useState, type FocusEvent } from "react";
import { AlertTriangle, Eye, Loader2, Save, Send } from "lucide-react";

import { businessService } from "@/services/business.service";
import { Modal } from "@shared/ui/kit/Modal";
import { CondicionesEmpresa } from "@apps/importaciones/features/propuestas/CondicionesEmpresa";

import {
  ANTICIPO_MAXIMO_PCT,
  CONCEPTOS_INCLUIDOS,
  ESCALONES_MAXIMOS,
  FACTOR_ULTIMO_ESCALON,
  calcular,
  escalarLineas,
  escalonParaPresupuesto,
  CONDICIONES_POR_DEFECTO,
  VARIACION_MAXIMA_PCT,
  fechaCorta,
  leerNumero,
  lineasCondiciones,
  mismaCiudad,
  numeroCorto,
  numeroEnCampo,
  sonPagosDelAnticipo,
  sumarDias,
  textoDias,
  textoEmpaque,
  vistaPrevia,
  type ConceptoIncluido,
  type CondicionesPropuesta,
  type DatosPropuesta,
  type FormularioPropuesta as Formulario,
  type IvaPct,
  type Via,
} from "./calculo";
import { Aviso, CLASE_INPUT, Etiqueta, Opcion, Seccion } from "./campos";
import { DetalleDeDatos, TotalesDeDatos } from "./DetallePropuesta";
import { EtapasDePago, errorEtapas, type EtapaEscrita } from "./EtapasDePago";
import { GuiaPropuesta } from "./GuiaPropuesta";
import { DesglosePrecio, PrecioEnBodega, QueIncluye } from "./PrecioBodega";
import type { ReferenciaSolicitud } from "./ProductoOfrecido";
import { SeccionEmpaque, empaqueInicial, leerEmpaque } from "./SeccionEmpaque";
import { SeccionReferencias, leerReferencias, referenciasIniciales } from "./SeccionReferencias";
import type { ReferenciaExtra } from "@/types/quote";
import {
  SeccionEscalones, errorEscalones, escalonesIniciales, escalonesParaEnviar, filasDeEscalones, type Presupuesto,
} from "./SeccionEscalones";
import { SeccionPrecio, leerLineas, lineasIniciales } from "./SeccionPrecio";
import { SeccionProducto, especificacionesLlenas, faltaDelProducto, productoInicial } from "./SeccionProducto";

/**
 * «Nueva propuesta»: el formato único de Zarpi, igual para todas las importadoras.
 *
 * El producto que ofrece con fotos reales, cinco líneas de precio por unidad
 * hasta la bodega del comprador, el empaque, los días y el anticipo. No hay
 * campos libres de precio: la suma es el precio. A la derecha, lo que verá el
 * comprador; «Revisar y enviar» la muestra completa antes de mandarla.
 */

export interface CotizacionDePropuesta {
  codigo: string;
  producto: string;
  cantidad: number;
  cantidadTexto: string;
  cliente?: string;
  ciudad?: string | null;
  referencia: ReferenciaSolicitud;
  /** Si el comprador cotiza por presupuesto: el rango, en pesos con IVA. */
  presupuesto?: Presupuesto | null;
  /** Cantidad para la que el comprador pidió precio, fuera de los escalones. */
  cantidadPedida?: number | null;
  /** Las otras referencias de la solicitud: cada una se cotiza o se marca «No la trabajo». */
  referenciasExtra?: ReferenciaExtra[];
}

type Props = {
  cotizacion: CotizacionDePropuesta;
  empresa: string;
  /** Propuesta ya guardada (borrador o enviada), para editarla. */
  inicial: DatosPropuesta | null;
  textoEnviar: string;
  guardando: boolean;
  error?: string;
  onEnviar: (formulario: Formulario) => void;
  onCancelar: () => void;
  /** Solo la cuenta dueña puede editar las condiciones; se abren en una ventana sin salir del formulario. */
  onEditarCondiciones?: () => void;
  /** La cuenta dueña también guarda borradores sin enviarlos (revisión 9 dic, 39). */
  onGuardarBorrador?: (formulario: Formulario) => void;
};

/** Los campos que vienen llenos se reemplazan al escribir, sin borrar a mano. */
const seleccionar = (e: FocusEvent<HTMLInputElement>) => e.currentTarget.select();
const TODO_INCLUIDO = CONCEPTOS_INCLUIDOS.map((c) => c.clave);

export function FormularioPropuesta({
  cotizacion, empresa, inicial, textoEnviar, guardando, error, onEnviar, onCancelar, onEditarCondiciones, onGuardarBorrador,
}: Props) {
  const previa = inicial?.formulario;
  const [condiciones, setCondiciones] = useState<CondicionesPropuesta | null>(null);
  const [sinCondiciones, setSinCondiciones] = useState(false);
  const [condicionesAbiertas, setCondicionesAbiertas] = useState(false);
  const [verCondiciones, setVerCondiciones] = useState(false);

  // Campos como texto: se escriben a la colombiana («7.200», «60,5»).
  const [producto, setProducto] = useState(() => productoInicial(previa));
  // Con escalones, la cantidad y las líneas de arriba son las del primero.
  const primero = previa?.escalones?.length ? [...previa.escalones].sort((a, b) => a.cantidad - b.cantidad)[0] : null;
  const [cantidad, setCantidad] = useState(() => numeroEnCampo(primero?.cantidad ?? previa?.cantidad ?? (cotizacion.cantidad > 0 ? cotizacion.cantidad : null)));
  const [lineas, setLineas] = useState(() => lineasIniciales(primero?.lineas ?? previa?.lineas));
  const [extras, setExtras] = useState(() => escalonesIniciales(previa));
  const [otras, setOtras] = useState(() => referenciasIniciales(cotizacion.referenciasExtra, previa?.referencias));
  const conReferencias = otras.length > 0;
  const [incluye, setIncluye] = useState<ConceptoIncluido[]>(previa?.incluye ?? TODO_INCLUIDO);
  const [iva, setIva] = useState<IvaPct>(previa?.iva_pct ?? 19);
  const [destino, setDestino] = useState(previa?.ciudad_destino ?? cotizacion.ciudad ?? "");
  const [bodega, setBodega] = useState({
    ciudad: previa?.bodega_ciudad ?? "", direccion: previa?.bodega_direccion ?? "", flete: numeroEnCampo(previa?.flete_aprox_cop),
  });
  const [empaque, setEmpaque] = useState(() => empaqueInicial(previa));
  const [via, setVia] = useState<Via>(previa?.via ?? "maritimo");
  const [dias, setDias] = useState(previa?.dias_max ? String(previa.dias_max) : "");
  const [anticipo, setAnticipo] = useState(previa?.anticipo_pct != null ? String(previa.anticipo_pct) : "");
  // Null: anticipo y saldo, lo normal. Con etapas propias manda esta lista.
  const [etapas, setEtapas] = useState<EtapaEscrita[] | null>(() =>
    previa && !sonPagosDelAnticipo(previa.hitos_pago, previa.anticipo_pct)
      ? (previa.hitos_pago ?? []).map((h) => ({ ...h, porcentaje: numeroEnCampo(h.porcentaje) })) : null);
  const [permisos, setPermisos] = useState<"si" | "no" | null>(previa && previa.requiere_permisos != null ? (previa.requiere_permisos ? "si" : "no") : null);
  const [permisoCual, setPermisoCual] = useState(previa?.permiso_cual ?? "");
  const [permisoGestiona, setPermisoGestiona] = useState<"importadora" | "cliente">(previa?.permiso_gestiona ?? "importadora");
  const [descargue, setDescargue] = useState(previa?.descargue ?? "");
  const [responsableOperativo, setResponsableOperativo] = useState(previa?.responsable_operativo ?? "");
  const [agencia, setAgencia] = useState(previa?.agencia ?? "");
  const [conNota, setConNota] = useState(Boolean(previa?.nota));
  const [nota, setNota] = useState(previa?.nota ?? "");
  const notaRef = useRef<HTMLTextAreaElement>(null);
  const raizRef = useRef<HTMLDivElement>(null);

  const [errorArchivo, setErrorArchivo] = useState("");
  // Los mensajes salen al intentar enviar, no mientras se llena por primera vez.
  const [revisar, setRevisar] = useState(false);
  const [avisoBorrador, setAvisoBorrador] = useState("");
  const [vistaCompleta, setVistaCompleta] = useState(false);

  // Las condiciones de la empresa; una propuesta guardada manda.
  useEffect(() => {
    let cancelado = false;
    void businessService.getProposalConditions().catch(() => null).then((guardadas) => {
      if (cancelado) return;
      const c = guardadas ?? { ...CONDICIONES_POR_DEFECTO, configuradas: false };
      setCondiciones(c);
      setSinCondiciones(!c.configuradas);
      if (previa) return;
      setIva(c.iva_pct);
      setBodega((b) => ({ ...b, ciudad: c.bodega_ciudad, direccion: c.bodega_direccion }));
      setDias((d) => d || String(c.tiempo_maritimo.maximo));
    });
    return () => { cancelado = true; };
    // Solo al abrir: después manda lo que escriba la empresa.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!condiciones) {
    return (
      <div className="flex items-center justify-center py-20 text-muted-foreground">
        <Loader2 className="h-5 w-5 animate-spin" />
      </div>
    );
  }

  const ciudadDestino = destino.trim();
  const entrega = incluye.includes("entrega");
  const nCantidad = leerNumero(cantidad);
  const nDias = Number(dias);
  const diasValidos = nDias >= 1 && nDias <= 730 ? nDias : null;
  const nAnticipo = anticipo !== "" && Number(anticipo) <= ANTICIPO_MAXIMO_PCT ? Number(anticipo) : null;
  const nFlete = leerNumero(bodega.flete);
  const leidas = leerLineas(lineas, incluye);
  const { campos: camposEmpaque, falta: faltaEmpaque } = leerEmpaque(empaque);
  const { referencias, falta: faltaReferencias } = leerReferencias(otras);
  const malEtapas = etapas ? errorEtapas(etapas, nAnticipo) : null;

  // Escalones: el primero es la cantidad y las líneas de arriba.
  const base = { cantidad: nCantidad > 0 ? nCantidad : 0, lineas: leidas };
  const malEscalones = extras.length ? errorEscalones(base.cantidad, extras) : null;
  const filas = filasDeEscalones(base, extras, incluye, iva, camposEmpaque, cotizacion.presupuesto ?? null);
  const pedida = cotizacion.cantidadPedida ?? null;
  const ultima = Math.max(...filas.map((f) => f.cantidad));
  // La que ve primero el comprador: la que pidió, la que cabe en su presupuesto o la primera.
  const mostrada = malEscalones || !extras.length || conReferencias ? base.cantidad
    : pedida && pedida >= base.cantidad && pedida <= ultima * FACTOR_ULTIMO_ESCALON ? pedida
    : cotizacion.presupuesto ? escalonParaPresupuesto(filas.filter((f) => f.total > 0), cotizacion.presupuesto.hasta)?.cantidad ?? base.cantidad
    : base.cantidad;
  const filaMostrada = [...filas].reverse().find((f) => f.cantidad <= mostrada);
  const lineasMostradas = filaMostrada && filaMostrada !== filas[0] && filaMostrada.precio > 0 ? escalarLineas(leidas, filaMostrada.precio) : leidas;

  function cotizarLaPedida() {
    if (!pedida) return;
    if (pedida < base.cantidad) {
      // Pasa a ser el primero; el que estaba sigue como escalón con su precio.
      const anterior = { cantidad: numeroEnCampo(base.cantidad), precio: numeroEnCampo(filas[0].precio || null) };
      setExtras([anterior, ...extras].slice(0, ESCALONES_MAXIMOS - 1));
      setCantidad(numeroEnCampo(pedida));
    } else if (filas.length < ESCALONES_MAXIMOS) {
      setExtras([...extras, { cantidad: numeroEnCampo(pedida), precio: "" }]);
    } else {
      setExtras(extras.map((e, i) => (i === extras.length - 1 ? { cantidad: numeroEnCampo(pedida), precio: "" } : e)));
    }
  }

  const formulario: Formulario = {
    cantidad: mostrada,
    escalones: malEscalones || conReferencias ? [] : escalonesParaEnviar(base, extras),
    referencias,
    nombre_principal: conReferencias ? cotizacion.producto : null,
    iva_pct: iva,
    lineas: lineasMostradas,
    incluye,
    anticipo_pct: nAnticipo,
    fotos: producto.fotos,
    video: producto.video,
    es_alternativa: producto.esAlternativa,
    que_cambia: producto.esAlternativa ? producto.queCambia.trim() || null : null,
    especificaciones: especificacionesLlenas(producto.especificaciones),
    ...camposEmpaque,
    // Con entrega en su bodega, la ciudad de la nuestra no importa: basta que haya una.
    bodega_ciudad: bodega.ciudad.trim() || (entrega ? ciudadDestino : ""),
    bodega_direccion: bodega.direccion.trim() || null,
    ciudad_destino: ciudadDestino,
    descargue: descargue.trim(),
    responsable_operativo: responsableOperativo.trim() || null,
    agencia: agencia.trim() || null,
    entrega_modo: entrega ? "incluida" : "cliente",
    entrega_valor_cop: null,
    flete_aprox_cop: !entrega && !mismaCiudad(bodega.ciudad, destino) && nFlete > 0 ? nFlete : null,
    via,
    dias_min: diasValidos,
    dias_max: diasValidos,
    requiere_permisos: permisos === null ? null : permisos === "si",
    permiso_cual: permisos === "si" ? permisoCual.trim() || null : null,
    permiso_gestiona: permisoGestiona,
    nota: conNota ? nota.trim() || null : null,
    compartir_desglose_zarpi: false,
    // Vacío: el servidor arma el anticipo y el saldo.
    hitos_pago: (etapas && !malEtapas ? etapas : []).map((h) => ({
      nombre: h.nombre.trim(), porcentaje: leerNumero(h.porcentaje), estado_condicion: h.estado_condicion, condicion: h.condicion.trim(),
    })),
  };
  const datos = vistaPrevia(formulario, condiciones);

  // Sin esto no se puede ni guardar el borrador.
  const faltaBase = [
    !(nCantidad > 0) && "Indica la cantidad.",
    ciudadDestino.length < 2 && "Escribe la ciudad de entrega del comprador.",
    !entrega && bodega.ciudad.trim().length < 2 && "Escribe en qué ciudad queda el producto.",
    permisos === "si" && permisoCual.trim().length < 2 && "Escribe cuál permiso necesita.",
    malEtapas,
    malEscalones,
  ].filter((x): x is string => Boolean(x));
  const falta = [
    ...Object.values(faltaDelProducto(producto)),
    ...(Object.values(leidas).some((v) => v === null) || !leidas.producto ? ["Completa todas las líneas del precio."] : []),
    ...(faltaEmpaque.length ? [`Completa el empaque: ${faltaEmpaque.join(", ")}.`] : []),
    ...(diasValidos ? [] : ["Indica en cuántos días llega a la bodega."]),
    ...(nAnticipo === null ? [`Indica el anticipo, entre 0 y ${ANTICIPO_MAXIMO_PCT} %.`] : []),
    ...(faltaReferencias ? [faltaReferencias] : []),
    ...(permisos === null ? ["Indica si el producto necesita registros o permisos."] : []),
    ...faltaBase,
  ];

  function revisarYEnviar() {
    setAvisoBorrador("");
    if (!falta.length) {
      setVistaCompleta(true);
      return;
    }
    setRevisar(true);
    setTimeout(() => raizRef.current?.querySelector('[role="alert"]')?.scrollIntoView({ behavior: "smooth", block: "center" }), 0);
  }

  function guardarBorrador() {
    setAvisoBorrador(faltaBase.length ? `Para guardar el borrador: ${faltaBase.join(" ")}` : "");
    if (!faltaBase.length) onGuardarBorrador?.(formulario);
  }

  const elegirVia = (v: Via) => {
    setVia(v);
    setDias(String((v === "aereo" ? condiciones.tiempo_aereo : condiciones.tiempo_maritimo).maximo));
  };

  async function cerrarCondiciones() {
    setCondicionesAbiertas(false);
    // Lo que se guardó en la ventana entra al formulario sin perder lo escrito.
    const c = await businessService.getProposalConditions().catch(() => null);
    if (!c) return;
    setCondiciones(c);
    setSinCondiciones(!c.configuradas);
    setBodega((b) => (b.ciudad ? b : { ...b, ciudad: c.bodega_ciudad, direccion: c.bodega_direccion }));
  }

  return (
    <div ref={raizRef} className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(320px,380px)] lg:items-start">
      <Modal open={condicionesAbiertas} onClose={() => { void cerrarCondiciones(); }} title="Condiciones de tus propuestas" width="max-w-3xl">
        <CondicionesEmpresa puedeEditar />
      </Modal>
      <Modal open={vistaCompleta} onClose={() => setVistaCompleta(false)} title="Así la recibe el comprador" width="max-w-4xl">
        <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_260px] md:items-start">
          <div className="order-2 min-w-0 md:order-1"><DetalleDeDatos datos={datos} empresa={empresa} referencia={cotizacion.referencia} /></div>
          <div className="order-1 space-y-3 rounded-xl border border-border p-4 md:sticky md:top-0 md:order-2">
            <TotalesDeDatos datos={datos} />
            {error && <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>}
            <button type="button" disabled={guardando} onClick={() => onEnviar(formulario)}
              className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-primary text-sm font-semibold text-white hover:bg-primary/90 disabled:opacity-50 dark:bg-accent dark:text-accent-foreground">
              {guardando ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}{textoEnviar}
            </button>
            <button type="button" onClick={() => setVistaCompleta(false)} className="h-10 w-full rounded-lg border border-border text-sm font-medium hover:bg-muted">Volver a editar</button>
          </div>
        </div>
      </Modal>

      <div className="min-w-0 space-y-4">
        {sinCondiciones && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
            <span>
              Tu empresa todavía no llenó sus condiciones de propuesta: se usan las de por defecto.
              {onEditarCondiciones && (
                <> <button type="button" onClick={() => setCondicionesAbiertas(true)} className="font-semibold underline">Llenarlas ahora</button> (no pierdes lo que llevas escrito).</>
              )}
            </span>
          </div>
        )}

        <div className="lg:hidden"><GuiaPropuesta /></div>

        <SeccionProducto valor={producto} onCambio={(cambio) => { setErrorArchivo(""); setProducto(cambio); }}
          referencia={cotizacion.referencia} revisar={revisar} errorArchivo={errorArchivo} onError={setErrorArchivo} />

        {!cotizacion.ciudad && (
          <div>
            <Etiqueta texto="Ciudad de entrega del comprador" ayuda="Esta solicitud no la trae: escríbela.">
              <input className={CLASE_INPUT} value={destino} maxLength={100} onChange={(e) => setDestino(e.target.value)} placeholder="Medellín" />
            </Etiqueta>
            {revisar && ciudadDestino.length < 2 && <Aviso>Escribe la ciudad de entrega del comprador.</Aviso>}
          </div>
        )}

        <SeccionPrecio
          cantidad={cantidad} onCantidad={setCantidad}
          etiquetaCantidad={extras.length ? "Cantidad del primer escalón" : undefined}
          lineas={lineas} onLinea={(linea, valor) => setLineas((l) => ({ ...l, [linea]: valor }))}
          incluye={incluye} onIncluye={setIncluye} iva={iva} onIva={setIva}
          totales={calcular({ lineas: leidas, incluye, iva_pct: iva, cantidad: base.cantidad || 1 })} ciudadDestino={ciudadDestino}
          bodega={bodega} onBodega={(cambio) => setBodega((b) => ({ ...b, ...cambio }))} revisar={revisar}
        />

        {/* Escalones solo con una referencia (decisión del 20 dic). */}
        {conReferencias ? (
          <SeccionReferencias solicitud={cotizacion.referenciasExtra ?? []} valor={otras} onCambio={setOtras}
            incluye={incluye} iva={iva} totales={datos.totales} principal={{ nombre: cotizacion.producto, cantidad: base.cantidad }}
            revisar={revisar} falta={faltaReferencias} />
        ) : (
          <SeccionEscalones filas={filas} extras={extras} onExtras={setExtras} presupuesto={cotizacion.presupuesto ?? null}
            cantidadPedida={pedida} onCantidadPedida={cotizarLaPedida} error={malEscalones} revisar={revisar} />
        )}

        <SeccionEmpaque
          valor={empaque}
          onCambio={setEmpaque}
          cantidad={nCantidad}
          onCotizarMinimo={(minimo) => setCantidad(numeroEnCampo(minimo))}
          onExplicar={() => { setConNota(true); setTimeout(() => notaRef.current?.focus(), 0); }}
          revisar={revisar}
        />

        <Seccion numero={4} titulo="Tiempo y anticipo">
          <div className="flex gap-2 sm:w-64" role="radiogroup" aria-label="Vía">
            <Opcion activa={via === "maritimo"} onClick={() => elegirVia("maritimo")} titulo="Marítimo" />
            <Opcion activa={via === "aereo"} onClick={() => elegirVia("aereo")} titulo="Aéreo" />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Etiqueta texto={entrega ? "Llega a la bodega del comprador en" : `Llega a ${bodega.ciudad.trim() || "tu bodega"} en`} ayuda="Días calendario hasta la bodega, no hasta el puerto. Tu cumplimiento se mide contra este número.">
                <span className="flex items-center gap-2 text-sm">
                  <input className={`${CLASE_INPUT} !w-24`} inputMode="numeric" value={dias} maxLength={3} onFocus={seleccionar} onChange={(e) => setDias(e.target.value.replace(/\D/g, ""))} placeholder="45" />días
                </span>
              </Etiqueta>
              {revisar && !diasValidos && <Aviso>Indica en cuántos días llega a la bodega.</Aviso>}
            </div>
            <div>
              <Etiqueta texto="Anticipo" ayuda={`Entre 0 y ${ANTICIPO_MAXIMO_PCT} %. El saldo se paga al llegar a la bodega, antes de la entrega.`}>
                <span className="flex items-center gap-2 text-sm">
                  <input className={`${CLASE_INPUT} !w-24`} inputMode="numeric" value={anticipo} maxLength={2} onFocus={seleccionar} onChange={(e) => setAnticipo(e.target.value.replace(/\D/g, ""))} placeholder="50" />%
                </span>
              </Etiqueta>
              {nAnticipo === null && (revisar || anticipo !== "") && <Aviso>El anticipo va de 0 a {ANTICIPO_MAXIMO_PCT} %.</Aviso>}
            </div>
          </div>
          <EtapasDePago etapas={etapas} onCambio={setEtapas} anticipo={nAnticipo} error={malEtapas} revisar={revisar} />
        </Seccion>

        <Seccion numero={5} titulo="Registros y permisos">
          <p className="text-sm">¿El producto necesita registros, permisos o vistos buenos (INVIMA, ICA, reglamentos técnicos)?</p>
          <div>
            <div className="flex gap-2 sm:w-64" role="radiogroup" aria-label="Requiere permisos">
              <Opcion activa={permisos === "no"} onClick={() => setPermisos("no")} titulo="No" />
              <Opcion activa={permisos === "si"} onClick={() => setPermisos("si")} titulo="Sí" />
            </div>
            {revisar && permisos === null && <Aviso>Indica si el producto necesita registros o permisos.</Aviso>}
          </div>
          {permisos === "si" && (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Etiqueta texto="¿Cuál?">
                  <input className={CLASE_INPUT} value={permisoCual} onChange={(e) => setPermisoCual(e.target.value)} maxLength={200} placeholder="Notificación sanitaria INVIMA" />
                </Etiqueta>
                {revisar && permisoCual.trim().length < 2 && <Aviso>Escribe cuál permiso necesita.</Aviso>}
              </div>
              <Etiqueta texto="¿Quién lo gestiona?">
                <select className={CLASE_INPUT} value={permisoGestiona} onChange={(e) => setPermisoGestiona(e.target.value as "importadora" | "cliente")}>
                  <option value="importadora">Yo, incluido en el precio</option>
                  <option value="cliente">El comprador, por su cuenta</option>
                </select>
              </Etiqueta>
            </div>
          )}
          <p className="text-xs text-muted-foreground">Lo que no se declare aquí no se le puede cobrar después al comprador.</p>
        </Seccion>

        <details className="rounded-xl border border-border bg-card p-5" open={Boolean(previa?.descargue || previa?.responsable_operativo || previa?.agencia)}>
          <summary className="cursor-pointer text-sm font-semibold">Datos de la entrega <span className="font-normal text-muted-foreground">(opcional)</span></summary>
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <Etiqueta texto="Condiciones de descargue">
              <input className={CLASE_INPUT} value={descargue} onChange={(e) => setDescargue(e.target.value)} maxLength={300} placeholder="Quién y cómo descarga" />
            </Etiqueta>
            <Etiqueta texto="Responsable, sin contacto">
              <input className={CLASE_INPUT} value={responsableOperativo} onChange={(e) => setResponsableOperativo(e.target.value)} maxLength={200} placeholder="Nombre o cargo" />
            </Etiqueta>
            <Etiqueta texto="Agencia">
              <input className={CLASE_INPUT} value={agencia} onChange={(e) => setAgencia(e.target.value)} maxLength={200} placeholder="Nombre de la agencia" />
            </Etiqueta>
          </div>
        </details>

        <section className="rounded-xl border border-border bg-card p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="text-sm font-semibold">Condiciones de {empresa}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {[condiciones.seguro_incluido ? "Seguro incluido" : "Sin seguro", `válida ${condiciones.vigencia_dias} días`, "cancelación por etapa"].join(" · ")}
              </p>
            </div>
            <button type="button" onClick={() => setVerCondiciones((v) => !v)} className="text-xs font-semibold text-primary hover:underline dark:text-accent">
              {verCondiciones ? "Ocultar" : "Ver todas"}
            </button>
          </div>
          {verCondiciones && (
            <div className="mt-3 border-t border-border pt-3">
              {/* La primera línea es la forma de pago, que en cada propuesta sale del anticipo. */}
              <ul className="space-y-1.5 text-sm">{lineasCondiciones(condiciones, empresa).slice(1).map((linea) => <li key={linea}>{linea}</li>)}</ul>
              <p className="mt-3 text-xs text-muted-foreground">
                Vienen de tu perfil.
                {onEditarCondiciones && <> <button type="button" onClick={() => setCondicionesAbiertas(true)} className="font-semibold text-primary hover:underline dark:text-accent">Editarlas</button></>}
              </p>
            </div>
          )}
        </section>

        {conNota ? (
          <Etiqueta texto="Nota para el comprador (opcional)">
            <textarea ref={notaRef} className={`${CLASE_INPUT} h-auto min-h-[80px] py-2`} value={nota} onChange={(e) => setNota(e.target.value)} maxLength={1000} />
          </Etiqueta>
        ) : (
          <button type="button" onClick={() => setConNota(true)} className="text-sm font-medium text-primary hover:underline dark:text-accent">
            + Agregar una nota para el comprador
          </button>
        )}
      </div>

      <aside className="min-w-0 space-y-4 lg:sticky lg:top-0">
        <div className="rounded-xl border border-border bg-card p-5 shadow-sm">
          <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Así lo verá el comprador</p>
          <PrecioEnBodega datos={datos} conDias={false} />
          <div className="mt-3 space-y-2 border-t border-border pt-3">
            <QueIncluye datos={datos} deQuien="su" />
            <p className="text-sm">{diasValidos ? `Llega en ${textoDias(formulario)}` : "Falta en cuántos días llega."}</p>
            {datos.empaque && <p className="text-sm">{textoEmpaque(datos.empaque)}</p>}
            <p className="text-xs text-muted-foreground">
              {camposEmpaque.cantidad_minima ? `El proveedor vende desde ${numeroCorto(camposEmpaque.cantidad_minima)} unidades. ` : ""}
              Válida {condiciones.vigencia_dias} días, hasta el {fechaCorta(sumarDias(condiciones.vigencia_dias))}.
            </p>
            <DesglosePrecio datos={datos} />
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            El comprador ve estas mismas líneas en todas las propuestas. Una vez aceptada, solo puede variar hasta {VARIACION_MAXIMA_PCT} % por los
            supuestos declarados y con su aprobación.
          </p>

          {revisar && falta.length > 0 && (
            <div className="mt-3 rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
              <p className="font-semibold">Antes de enviarla:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">{falta.map((m) => <li key={m}>{m}</li>)}</ul>
            </div>
          )}
          {avisoBorrador && <p role="alert" className="mt-3 text-sm text-destructive">{avisoBorrador}</p>}
          {error && !vistaCompleta && <p role="alert" className="mt-3 rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>}

          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" onClick={revisarYEnviar} disabled={guardando}
              className="inline-flex h-10 basis-full items-center justify-center gap-2 rounded-lg bg-primary text-sm font-semibold text-white transition-colors hover:bg-primary/90 disabled:opacity-50 dark:bg-accent dark:text-accent-foreground">
              <Eye className="h-4 w-4" />Revisar y enviar
            </button>
            {onGuardarBorrador && (
              <button type="button" disabled={guardando} onClick={guardarBorrador}
                className="inline-flex h-10 flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-lg border border-border text-sm font-medium hover:bg-muted disabled:opacity-50">
                <Save className="h-4 w-4" />Guardar borrador
              </button>
            )}
            <button type="button" onClick={onCancelar} className="h-10 flex-1 rounded-lg border border-border text-sm font-medium hover:bg-muted">Cancelar</button>
          </div>
        </div>
        <div className="hidden lg:block"><GuiaPropuesta /></div>
      </aside>
    </div>
  );
}
