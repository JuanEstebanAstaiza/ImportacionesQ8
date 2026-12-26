import { rutaEntrar } from "@/app/rutas";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  ArrowLeft,
  BadgeCheck,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Flame,
  Images,
  Loader2,
  PackageX,
  Play,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Users,
  Video,
  X,
} from "lucide-react";

import { ApiError, resolveApiUrl } from "@/services/api-client";
import {
  ETIQUETA_PLATAFORMA,
  tendenciasService,
  type EmpresaTendencia,
  type FichaBloqueada,
  type FichaTendencia,
  type MercadoTendencia,
} from "@/services/tendencias.service";

import { MarcoPin } from "./MarcoPin";
import { MuroPago } from "./MuroPago";
import type { PrefillSolicitud } from "./prefill";
import {
  ImagenPublica,
  iniciales,
  prefillDesdeFicha,
  puedeCotizar,
  textoBotonCotizar,
  textoCotizaciones,
  textoOrigen,
  type RolTendencias,
} from "./piezas";

/**
 * Ficha pública de un producto de Tendencias. Aquí sí se carga el reproductor
 * oficial de la plataforma (iframe). Sin precio: la única acción es pedir propuestas.
 */

type Props = {
  id: string;
  rol: RolTendencias;
  onVolver: () => void;
  onPedirPropuestas: (p: PrefillSolicitud) => void;
  /** Muro de pago: sin estos, se navega a /entrar y se vuelve aquí. */
  onRegistrarse?: () => void;
  onIniciarSesion?: () => void;
  /** Muro de pago sin pasarela: a Pagos, para subir el comprobante de la suscripción. */
  onIrAPagos?: () => void;
};

/** El 402 del muro de pago trae la vista previa del producto en `detail`. */
function fichaBloqueada(e: unknown): FichaBloqueada | null {
  if (!(e instanceof ApiError) || e.status !== 402) return null;
  const d = e.detail as Partial<FichaBloqueada> | null;
  if (d && typeof d === "object" && d.producto && typeof d.producto === "object") return d as FichaBloqueada;
  return { codigo: "requiere_suscripcion", mensaje: e.message, producto: { id: "", nombre: null, categoria: null, portada_url: null } };
}

const CLASE_CTA =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-primary px-4 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40";

function BotonVolver({ onVolver }: { onVolver: () => void }) {
  return (
    <button type="button" onClick={onVolver} className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground">
      <ArrowLeft className="h-4 w-4" /> Volver a Tendencias
    </button>
  );
}

/**
 * El video es de otra plataforma: al cargarlo, ella recibe la IP y el navegador de
 * quien mira. Por eso se carga solo cuando la persona lo pide (Política de
 * cookies, numeral 10).
 */
function Reproductor({ ficha }: { ficha: FichaTendencia }) {
  const vertical = ficha.plataforma !== "youtube";
  const [cargar, setCargar] = useState(false);
  if (ficha.embed_url && !cargar) {
    return (
      <button
        type="button"
        onClick={() => setCargar(true)}
        className="group relative mx-auto block w-full overflow-hidden rounded-2xl bg-neutral-900 text-white shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/60"
        style={vertical ? { aspectRatio: "9 / 16", maxHeight: "80vh", maxWidth: "min(100%, calc(80vh * 9 / 16))" } : { aspectRatio: "16 / 9" }}
      >
        <ImagenPublica src={ficha.portada_url} alt="" className="h-full w-full" />
        <span className="absolute inset-0 flex flex-col items-center justify-center gap-4 bg-black/50 px-6">
          <span className="inline-flex items-center gap-2 rounded-full bg-white px-5 py-2.5 text-sm font-semibold text-black transition-transform group-hover:scale-105">
            <Play className="h-4 w-4 fill-current" /> Ver en {ficha.plataforma_nombre}
          </span>
          <span className="max-w-xs text-xs leading-relaxed text-white/80">
            El contenido es de {ficha.plataforma_nombre}. Al abrirlo, esa plataforma recibe tu dirección IP y datos de tu navegador, y puede usar sus cookies.
          </span>
        </span>
      </button>
    );
  }
  if (ficha.embed_url && ficha.plataforma === "pinterest") {
    return (
      <MarcoPin
        src={ficha.embed_url}
        titulo={`Pin de ${ficha.nombre} en Pinterest`}
        proporcion={ficha.proporcion_pin}
        className="shadow-sm"
      />
    );
  }
  if (!ficha.embed_url) {
    return (
      <a
        href={ficha.url_video}
        target="_blank"
        rel="noopener noreferrer"
        className="group relative mx-auto block w-full max-w-sm overflow-hidden rounded-2xl bg-neutral-900"
        style={{ aspectRatio: "4 / 5" }}
      >
        <ImagenPublica src={ficha.portada_url} alt={ficha.nombre} className="h-full w-full" />
        <span className="absolute inset-0 flex items-center justify-center bg-black/40 text-sm font-semibold text-white">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-black/60 px-3 py-1.5">
            <ExternalLink className="h-4 w-4" /> Ver en {ficha.plataforma_nombre}
          </span>
        </span>
      </a>
    );
  }
  return (
    <div
      className="mx-auto w-full overflow-hidden rounded-2xl bg-black shadow-sm"
      style={
        vertical
          ? { aspectRatio: "9 / 16", maxHeight: "80vh", maxWidth: "min(100%, calc(80vh * 9 / 16))" }
          : { aspectRatio: "16 / 9" }
      }
    >
      <iframe
        src={ficha.embed_url}
        title={`Video de ${ficha.nombre} en ${ficha.plataforma_nombre}`}
        className="h-full w-full border-0"
        allow="autoplay; encrypted-media; picture-in-picture; clipboard-write"
        allowFullScreen
        loading="lazy"
        referrerPolicy="strict-origin-when-cross-origin"
      />
    </div>
  );
}

function Dato({ icono: Icono, texto, tono = "neutro" }: { icono: typeof Users; texto: string; tono?: "neutro" | "aviso" }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
        tono === "aviso"
          ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-400/40 dark:bg-amber-500/15 dark:text-amber-200"
          : "border-border bg-muted/40 text-foreground"
      }`}
    >
      <Icono className="h-3.5 w-3.5 shrink-0" />
      {texto}
    </span>
  );
}

const PESOS = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });

/** Precios, mínimo, requisitos y embarque que cargó el equipo (revisión 9 dic, 52). */
function BloqueMercado({ mercado }: { mercado: MercadoTendencia }) {
  const filas: [string, string][] = [];
  if (mercado.precio_fob_usd) filas.push(["Precio FOB de referencia", `USD ${mercado.precio_fob_usd.toLocaleString("es-CO", { maximumFractionDigits: 2 })} por unidad`]);
  if (mercado.precio_venta_cop) filas.push(["Se vende en Colombia a", `${PESOS.format(mercado.precio_venta_cop)} por unidad`]);
  if (mercado.margen_fob_pct !== null && mercado.margen_fob_pct !== undefined) filas.push(["Margen sobre FOB", `${mercado.margen_fob_pct.toLocaleString("es-CO")} %`]);
  if (mercado.cantidad_minima) filas.push(["Cantidad mínima habitual", `${mercado.cantidad_minima.toLocaleString("es-CO")} ${mercado.cantidad_unidad || "unidades"}`]);
  if (mercado.tiempo_embarque) filas.push(["Tiempo de embarque", mercado.tiempo_embarque]);
  return (
    <div className="rounded-xl border border-border bg-white p-4 shadow-sm">
      <p className="flex items-center gap-1.5 text-sm font-semibold"><FileText className="h-4 w-4 text-primary dark:text-violet-300" /> Antes de pedir</p>
      {filas.length > 0 && (
        <dl className="mt-2 grid gap-x-4 gap-y-1.5 text-sm sm:grid-cols-[auto_1fr]">
          {filas.map(([k, v]) => (
            <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd className="font-medium">{v}</dd></div>
          ))}
        </dl>
      )}
      {mercado.requisitos.length > 0 && (
        <p className="mt-2 text-sm"><span className="text-muted-foreground">Requisitos para importarlo: </span><span className="font-medium">{mercado.requisitos.join(" · ")}</span></p>
      )}
      <p className="mt-2 text-xs text-muted-foreground">
        Cifras de referencia del equipo de Zarpi, no una cotización.
        {mercado.margen_fob_pct !== null && mercado.margen_fob_pct !== undefined && " El margen no incluye flete, aranceles ni IVA: la propuesta de la importadora trae el costo puesto en Colombia."}
      </p>
    </div>
  );
}

function BloqueEmpresa({ empresa }: { empresa: EmpresaTendencia }) {
  const especialidades = empresa.especialidades ?? [];
  return (
    <div className="rounded-xl border border-border bg-white p-4 shadow-sm">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">Lo recomienda</p>
      <div className="mt-2 flex items-center gap-3">
        {empresa.logo_url ? (
          <ImagenPublica src={empresa.logo_url} alt={`Logo de ${empresa.nombre}`} className="h-12 w-12 shrink-0 rounded-lg border border-border bg-slate-200" />
        ) : (
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-white">
            {iniciales(empresa.nombre)}
          </span>
        )}
        <div className="min-w-0">
          <p className="truncate font-semibold">{empresa.nombre}</p>
          <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            {empresa.verificado ? (
              <span className="inline-flex items-center gap-0.5 font-medium text-emerald-700 dark:text-emerald-300">
                <BadgeCheck className="h-3.5 w-3.5" /> Verificada
              </span>
            ) : null}
          </div>
        </div>
      </div>
      {especialidades.length > 0 ? (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {especialidades.slice(0, 6).map((e) => (
            <span key={e} className="rounded-full bg-primary/5 px-2 py-0.5 text-[11px] font-medium text-primary dark:bg-primary/15 dark:text-violet-200">{e}</span>
          ))}
        </div>
      ) : null}
      <p className="mt-3 text-xs text-muted-foreground">La solicitud que crees desde aquí le llega solo a esta importadora.</p>
    </div>
  );
}

// ── Galería ──────────────────────────────────────────────────────────────────

const CLASE_BOTON_VISOR =
  "inline-flex h-10 w-10 items-center justify-center rounded-full bg-white/10 text-white transition-colors hover:bg-white/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white";

/** Visor a pantalla completa: flechas para moverse, Esc para cerrar; el foco no sale del diálogo. */
function VisorImagenes({
  imagenes,
  indice,
  nombre,
  onIndice,
  onCerrar,
}: {
  imagenes: string[];
  indice: number;
  nombre: string;
  onIndice: (i: number) => void;
  onCerrar: () => void;
}) {
  const dialogoRef = useRef<HTMLDivElement>(null);
  const cerrarRef = useRef<HTMLButtonElement>(null);
  const total = imagenes.length;

  useEffect(() => {
    // Al cerrar, el foco vuelve a la miniatura que lo abrió.
    const previo = document.activeElement as HTMLElement | null;
    cerrarRef.current?.focus();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = overflow;
      previo?.focus();
    };
  }, []);

  const ir = (delta: number) => onIndice((indice + delta + total) % total);

  const alTeclear = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onCerrar();
    } else if (e.key === "ArrowLeft" && total > 1) {
      ir(-1);
    } else if (e.key === "ArrowRight" && total > 1) {
      ir(1);
    } else if (e.key === "Tab") {
      const focos = Array.from(dialogoRef.current?.querySelectorAll<HTMLElement>("button") ?? []);
      if (focos.length === 0) return;
      const primero = focos[0];
      const ultimo = focos[focos.length - 1];
      if (e.shiftKey && document.activeElement === primero) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && document.activeElement === ultimo) {
        e.preventDefault();
        primero.focus();
      }
    }
  };

  return createPortal(
    <div
      ref={dialogoRef}
      role="dialog"
      aria-modal="true"
      aria-label={`Fotos de ${nombre}`}
      onKeyDown={alTeclear}
      onClick={(e) => { if (e.target === e.currentTarget) onCerrar(); }}
      className="fixed inset-0 z-50 flex items-center justify-center gap-2 bg-black/90 p-4 sm:gap-4"
    >
      <button ref={cerrarRef} type="button" onClick={onCerrar} aria-label="Cerrar" className={`${CLASE_BOTON_VISOR} absolute right-3 top-3`}>
        <X className="h-5 w-5" />
      </button>
      {total > 1 ? (
        <button type="button" onClick={() => ir(-1)} aria-label="Foto anterior" className={`${CLASE_BOTON_VISOR} shrink-0`}>
          <ChevronLeft className="h-5 w-5" />
        </button>
      ) : null}
      <img
        src={resolveApiUrl(imagenes[indice])}
        alt={`${nombre}, foto ${indice + 1} de ${total}`}
        className="max-h-[85vh] min-w-0 max-w-full rounded-lg object-contain"
      />
      {total > 1 ? (
        <button type="button" onClick={() => ir(1)} aria-label="Foto siguiente" className={`${CLASE_BOTON_VISOR} shrink-0`}>
          <ChevronRight className="h-5 w-5" />
        </button>
      ) : null}
      <p aria-live="polite" className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full bg-black/60 px-3 py-1 text-xs tabular-nums text-white">
        {indice + 1} / {total}
      </p>
    </div>,
    document.body,
  );
}

function GaleriaImagenes({ imagenes, nombre }: { imagenes: string[]; nombre: string }) {
  const [abierta, setAbierta] = useState<number | null>(null);
  return (
    <div>
      <p className="flex items-center gap-1.5 text-sm font-semibold">
        <Images className="h-4 w-4 text-primary dark:text-violet-300" /> Fotos del producto
      </p>
      <ul className="mt-2 grid grid-cols-4 gap-2">
        {imagenes.map((ruta, i) => (
          <li key={ruta}>
            <button
              type="button"
              onClick={() => setAbierta(i)}
              aria-label={`Ver foto ${i + 1} de ${imagenes.length}`}
              className="block aspect-square w-full overflow-hidden rounded-lg border border-border bg-muted transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/60"
            >
              <ImagenPublica src={ruta} alt="" className="h-full w-full" />
            </button>
          </li>
        ))}
      </ul>
      {abierta !== null ? (
        <VisorImagenes imagenes={imagenes} indice={abierta} nombre={nombre} onIndice={setAbierta} onCerrar={() => setAbierta(null)} />
      ) : null}
    </div>
  );
}

export function TendenciaFicha({ id, rol, onVolver, onPedirPropuestas, onRegistrarse, onIniciarSesion, onIrAPagos }: Props) {
  const [ficha, setFicha] = useState<FichaTendencia | null>(null);
  const [bloqueada, setBloqueada] = useState<FichaBloqueada | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [noExiste, setNoExiste] = useState(false);
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setError(null);
    setNoExiste(false);
    setBloqueada(null);
    tendenciasService
      .ficha(id)
      .then((f) => { if (vigente) setFicha(f); })
      .catch((e: unknown) => {
        if (!vigente) return;
        const muro = fichaBloqueada(e);
        if (muro) {
          setBloqueada(muro);
          return;
        }
        const mensaje = e instanceof Error ? e.message : "";
        if (/no encontrado/i.test(mensaje)) setNoExiste(true);
        else setError(mensaje || "No pudimos cargar este producto.");
      })
      .finally(() => { if (vigente) setCargando(false); });
    return () => { vigente = false; };
  }, [id, intento]);

  if (cargando) {
    return (
      <div className="flex items-center justify-center gap-2 py-24 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" /> Cargando producto…
      </div>
    );
  }

  if (noExiste) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-center gap-3 rounded-xl border border-border bg-white px-6 py-12 text-center shadow-sm">
        <PackageX className="h-8 w-8 text-muted-foreground" />
        <p className="text-base font-semibold">Este producto ya no está disponible</p>
        <p className="text-sm text-muted-foreground">Puede que el video se haya eliminado o que lo hayamos retirado de Tendencias.</p>
        <BotonVolver onVolver={onVolver} />
      </div>
    );
  }

  if (bloqueada) {
    const { producto } = bloqueada;
    return (
      <div className="mx-auto max-w-4xl space-y-5 pb-4">
        <BotonVolver onVolver={onVolver} />
        {producto.nombre ? (
          <div>
            {producto.categoria ? (
              <p className="text-xs font-semibold uppercase tracking-wide text-primary dark:text-violet-300">{producto.categoria}</p>
            ) : null}
            <h1 className="mt-1 text-2xl font-bold leading-tight sm:text-3xl">{producto.nombre}</h1>
          </div>
        ) : null}
        <MuroPago
          autenticado={rol !== null}
          rol={rol}
          producto={producto}
          onRegistrarse={onRegistrarse ?? (() => window.location.assign(rutaEntrar()))}
          onIniciarSesion={onIniciarSesion ?? (() => window.location.assign(rutaEntrar()))}
          onAccesoConcedido={() => setIntento((n) => n + 1)}
            onPagarConTransferencia={onIrAPagos}
        />
      </div>
    );
  }

  if (error || !ficha) {
    return (
      <div className="mx-auto flex max-w-md flex-col items-center gap-3 rounded-xl border border-border bg-white px-6 py-12 text-center shadow-sm">
        <AlertTriangle className="h-6 w-6 text-rose-500" />
        <p className="text-sm text-muted-foreground">{error ?? "No pudimos cargar este producto."}</p>
        <div className="flex gap-3">
          <button type="button" onClick={() => setIntento((n) => n + 1)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-sm font-medium hover:bg-muted">
            <RefreshCw className="h-3.5 w-3.5" /> Reintentar
          </button>
          <BotonVolver onVolver={onVolver} />
        </div>
      </div>
    );
  }

  const mostrarBoton = puedeCotizar(rol);
  const plataforma = ficha.plataforma_nombre || ETIQUETA_PLATAFORMA[ficha.plataforma];
  const cotizaron = textoCotizaciones(ficha.cotizaciones_semana, ficha.cotizaciones_total);
  const pedir = () => onPedirPropuestas(prefillDesdeFicha(ficha));

  return (
    <div className="mx-auto max-w-6xl space-y-5 pb-4">
      <BotonVolver onVolver={onVolver} />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:items-start">
        <div className="space-y-3 lg:sticky lg:top-4">
          <Reproductor key={ficha.id} ficha={ficha} />
          <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm">
            <a href={ficha.url_video} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-primary hover:underline dark:text-violet-300">
              Abrir en {plataforma} <ExternalLink className="h-3.5 w-3.5" />
            </a>
            {ficha.autor_plataforma ? <span className="text-muted-foreground">Video de {ficha.autor_plataforma}</span> : null}
          </div>
        </div>

        <div className="space-y-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-primary dark:text-violet-300">{ficha.categoria}</p>
            <h1 className="mt-1 text-2xl font-bold leading-tight sm:text-3xl">{ficha.nombre}</h1>
            <p className="mt-1 text-sm text-muted-foreground">{textoOrigen(ficha)}</p>
          </div>

          <div className="flex flex-wrap gap-2">
            <Dato icono={Users} texto={cotizaron} />
            {ficha.regulado ? (
              <Dato icono={ShieldAlert} texto="Puede ser regulado" tono="aviso" />
            ) : (
              <Dato icono={ShieldCheck} texto="Sin requisitos especiales marcados" />
            )}
            <Dato icono={Video} texto={ficha.autor_plataforma ? `${plataforma} · ${ficha.autor_plataforma}` : plataforma} />
          </div>

          {ficha.descripcion?.trim() ? (
            <div className="rounded-xl border border-border bg-white p-4 shadow-sm">
              <p className="flex items-center gap-1.5 text-sm font-semibold"><FileText className="h-4 w-4 text-primary dark:text-violet-300" /> Descripción</p>
              <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed">{ficha.descripcion}</p>
            </div>
          ) : null}

          {(ficha.imagenes ?? []).length > 0 ? <GaleriaImagenes imagenes={ficha.imagenes} nombre={ficha.nombre} /> : null}

          {ficha.por_que_tendencia ? (
            <div className="rounded-xl border border-border bg-white p-4 shadow-sm">
              <p className="flex items-center gap-1.5 text-sm font-semibold"><Flame className="h-4 w-4 text-primary dark:text-violet-300" /> Por qué está en tendencia</p>
              <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed">{ficha.por_que_tendencia}</p>
            </div>
          ) : null}

          {ficha.mercado ? <BloqueMercado mercado={ficha.mercado} /> : null}

          {ficha.ojo_antes ? (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-400/40 dark:bg-amber-500/10">
              <p className="flex items-center gap-1.5 text-sm font-semibold text-amber-900 dark:text-amber-200"><AlertTriangle className="h-4 w-4" /> Ojo antes de traerlo</p>
              <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed text-amber-900 dark:text-amber-100">{ficha.ojo_antes}</p>
            </div>
          ) : null}

          {ficha.empresa ? <BloqueEmpresa empresa={ficha.empresa} /> : null}

          {mostrarBoton ? (
            <div className="hidden space-y-2 lg:block">
              <button type="button" onClick={pedir} className={`${CLASE_CTA} w-full`}>
                <Send className="h-4 w-4" /> {textoBotonCotizar(ficha)}
              </button>
              <p className="text-center text-xs text-muted-foreground">Recibes propuestas con precio y tiempos. Sin compromiso.</p>
            </div>
          ) : null}
        </div>
      </div>

      <footer className="rounded-xl border border-border bg-muted/40 px-4 py-3 text-center text-xs leading-relaxed text-muted-foreground">
        {ficha.pie}
      </footer>

      {mostrarBoton ? (
        // En móvil el botón queda siempre a la vista.
        <div className="sticky bottom-0 border-t border-border bg-background/95 py-3 backdrop-blur lg:hidden">
          <button type="button" onClick={pedir} className={`${CLASE_CTA} w-full`}>
            <Send className="h-4 w-4 shrink-0" /> <span className="truncate">{textoBotonCotizar(ficha)}</span>
          </button>
        </div>
      ) : null}
    </div>
  );
}
