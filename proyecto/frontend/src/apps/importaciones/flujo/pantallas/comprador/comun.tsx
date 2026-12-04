import type { ReactNode } from "react";
import { BadgeCheck, ImageIcon, Loader2 } from "lucide-react";
import { clsx } from "clsx";

import { Popover, PopoverContent, PopoverTrigger } from "@shared/ui/kit/popover";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { fecha, fechaHora, fechaLimite, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import type {
  Cupos, DatosPropuesta, FichaEmpresa, FormularioPropuesta, HitoPago, Parametros, Propuesta,
} from "@apps/importaciones/flujo/tipos";

/**
 * Piezas compartidas por las pantallas del comprador (C0 a C5). Viven aquí y no
 * en `flujo/componentes` para no pisar el trabajo de las otras pantallas.
 */

// ---------- Estados de carga ----------

export function Cargando({ texto = "Cargando…" }: { texto?: string }) {
  return (
    <div className="flex items-center justify-center py-16 text-sm text-muted-foreground">
      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
      {texto}
    </div>
  );
}

export function ErrorCarga({ error, texto }: { error: unknown; texto?: string }) {
  return (
    <div className="rounded-lg border border-border bg-card px-4 py-8 text-center text-sm text-muted-foreground">
      {mensajeError(error, texto ?? "No se pudo cargar. Intenta de nuevo.")}
    </div>
  );
}

// ---------- Bloques ----------

/** Caja con borde, radio de 8 px y fondo de tarjeta. */
export function Caja({ children, className }: { children: ReactNode; className?: string }) {
  return <section className={clsx("rounded-lg border border-border bg-card p-4 text-card-foreground sm:p-5", className)}>{children}</section>;
}

export function TituloCaja({ children, extra }: { children: ReactNode; extra?: ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-sm font-semibold">{children}</h2>
      {extra}
    </div>
  );
}

/** Fila etiqueta / valor para listas de datos. */
export function Dato({ etiqueta, children }: { etiqueta: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 py-2 sm:flex-row sm:items-baseline sm:gap-4">
      <dt className="text-xs text-muted-foreground sm:w-48 sm:flex-shrink-0">{etiqueta}</dt>
      <dd className="min-w-0 break-words text-sm">{children}</dd>
    </div>
  );
}

export function Aviso({ children, tono = "info", icono }: { children: ReactNode; tono?: "info" | "atencion" | "exito"; icono?: ReactNode }) {
  const clases = {
    info: "border-border bg-muted/50",
    atencion: "border-orange-300 bg-orange-50 text-orange-900 dark:border-orange-500/30 dark:bg-orange-500/10 dark:text-orange-200",
    exito: "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200",
  }[tono];
  return (
    <div className={clsx("flex gap-2.5 rounded-lg border px-3.5 py-3 text-sm", clases)}>
      {icono && <span className="mt-0.5 flex-shrink-0">{icono}</span>}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

// ---------- Fotos ----------

export function Foto({ src, alt, className }: { src: string | null | undefined; alt: string; className?: string }) {
  if (!src) {
    return (
      <div className={clsx("flex items-center justify-center bg-muted text-muted-foreground", className)}>
        <ImageIcon className="h-5 w-5" />
      </div>
    );
  }
  return <ImagenArchivo src={src} alt={alt} className={className} />;
}

// ---------- Importadora ----------

/** Sello «Verificada»: al tocarlo explica qué se verificó. */
export function SelloVerificada() {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 hover:brightness-95 dark:bg-emerald-500/15 dark:text-emerald-300"
          onClick={(e) => e.stopPropagation()}
        >
          <BadgeCheck className="h-3.5 w-3.5" />
          Verificada
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-72 text-sm" onClick={(e) => e.stopPropagation()}>
        <p className="font-semibold">Qué verificó Zarpi</p>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-muted-foreground">
          <li>La identidad legal de la empresa.</li>
          <li>Su RUT y su certificado de cámara de comercio.</li>
          <li>La cuenta bancaria registrada a nombre de la empresa.</li>
        </ul>
        <p className="mt-2 text-xs text-muted-foreground">
          La verificación confirma quién es la empresa. Las condiciones de cada Operación las acuerdas tú con ella.
        </p>
      </PopoverContent>
    </Popover>
  );
}

export function Iniciales({ nombre, logo, className }: { nombre: string; logo?: string | null; className?: string }) {
  if (logo) return <Foto src={logo} alt={nombre} className={clsx("rounded-lg border border-border", className)} />;
  const letras = nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
  return (
    <div className={clsx("flex items-center justify-center rounded-lg border border-border bg-muted text-sm font-semibold", className)}>
      {letras || "?"}
    </div>
  );
}

/** Cabecera de la importadora en tarjetas de propuesta: nombre, ciudad, antigüedad, sello y operaciones. */
export function CabeceraEmpresa({ empresa }: { empresa: FichaEmpresa }) {
  return (
    <div className="flex min-w-0 items-start gap-3">
      <Iniciales nombre={empresa.nombre} logo={empresa.logo_url} className="h-10 w-10 flex-shrink-0" />
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <p className="truncate text-sm font-semibold">{empresa.nombre}</p>
          {empresa.verificada && <SelloVerificada />}
        </div>
        <p className="text-xs text-muted-foreground">
          {[empresa.ciudad, empresa.en_zarpi_desde ? `En Zarpi desde ${fecha(empresa.en_zarpi_desde)}` : null].filter(Boolean).join(" · ")}
        </p>
        <p className="text-xs text-muted-foreground">{textoOperaciones(empresa.operaciones_entregadas)}</p>
      </div>
    </div>
  );
}

export function textoOperaciones(n: number | null | undefined): string {
  if (!n) return "Sin operaciones todavía";
  return n === 1 ? "1 operación entregada" : `${numero(n)} operaciones entregadas`;
}

// ---------- Cupos ----------

/** «1 de 2 propuestas · llegó el 3 dic, 10:20 a. m.» */
export function textoRecibidas(cupos: Cupos): string {
  const { pedidas, recibidas, llegadas } = cupos;
  const base = pedidas ? `${recibidas} de ${pedidas} ${pedidas === 1 ? "propuesta" : "propuestas"}` : `${recibidas} ${recibidas === 1 ? "propuesta" : "propuestas"}`;
  if (!llegadas?.length) return base;
  const fechas = llegadas.map((l) => `el ${fechaHora(l)}`);
  const unidas = fechas.length === 1 ? fechas[0] : `${fechas.slice(0, -1).join(", ")} y ${fechas[fechas.length - 1]}`;
  return `${base} · ${llegadas.length === 1 ? "llegó" : "llegaron"} ${unidas}`;
}

/** «Cupo libre hasta el miércoles 9 dic, fin del día» (o null si no queda cupo). */
export function textoCupoLibre(cupos: Cupos, limite: string | null): string | null {
  const fin = cupos.limite ?? limite;
  if (cupos.libres === 0 || !fin) return null;
  if (cupos.libres && cupos.libres > 1) return `${cupos.libres} cupos libres hasta el ${fechaLimite(fin)}`;
  return `Cupo libre hasta el ${fechaLimite(fin)}`;
}

// ---------- Propuesta ----------

type Calculo = DatosPropuesta["totales"];

export interface LecturaPropuesta {
  f: FormularioPropuesta | null;
  c: Calculo | null;
  total: number | null;
  unitario: number | null;
  incluye: string[];
  noIncluye: string[];
  hitos: (HitoPago & { monto_cop?: number })[];
}

/**
 * Lee lo comparable de una propuesta. El backend guarda los totales en
 * `datos.totales`.
 * Si `datos` es null (propuesta antigua), solo quedan los totales de columna.
 */
export function leerPropuesta(p: { datos: unknown; total_cop?: number | null; precio_unitario_cop?: number | null }, parametros?: Parametros): LecturaPropuesta {
  const d = (p.datos ?? null) as (Partial<DatosPropuesta> & { totales?: Calculo; incluye?: unknown; no_incluye?: unknown }) | null;
  const f = (d?.formulario as FormularioPropuesta | undefined) ?? null;
  const c = (d?.totales ?? null) as Calculo | null;
  const opciones = parametros?.incluye_opciones ?? {};
  let incluye: string[] = [];
  let noIncluye: string[] = [];
  if (f && Object.keys(opciones).length) {
    incluye = (f.incluye ?? []).map((k) => opciones[k] ?? k);
    noIncluye = Object.entries(opciones).filter(([k]) => !(f.incluye ?? []).includes(k)).map(([, v]) => v);
    if (f.no_incluye_otros) noIncluye.push(f.no_incluye_otros);
  } else {
    if (Array.isArray(d?.incluye)) incluye = d.incluye as string[];
    if (Array.isArray(d?.no_incluye)) noIncluye = d.no_incluye as string[];
  }
  return {
    f,
    c,
    total: c?.total_cop ?? p.total_cop ?? null,
    unitario: c?.precio_unitario_cop ?? p.precio_unitario_cop ?? f?.precio_unitario_cop ?? null,
    incluye,
    noIncluye,
    hitos: c?.hitos ?? f?.hitos_pago ?? [],
  };
}

export function textoPagos(hitos: LecturaPropuesta["hitos"], parametros?: Parametros, conMonto = false): string {
  if (!hitos.length) return "—";
  const momentos = parametros?.momentos_pago;
  return hitos
    .map((h) => {
      const cuando = (momentos?.[h.momento] ?? h.nombre).toLowerCase();
      const monto = conMonto && h.monto_cop != null ? ` (${pesos(h.monto_cop)})` : "";
      return `${numero(h.porcentaje)} % ${cuando}${monto}`;
    })
    .join(" · ");
}

export function textoEntrega(f: FormularioPropuesta | null): string {
  if (!f?.dias_entrega) return "—";
  return `${f.dias_entrega} días desde el anticipo`;
}

/** Filas comparables: las mismas en la tarjeta (C3) y en «Comparar». */
export function filasPropuesta(p: Propuesta, parametros?: Parametros): { clave: string; etiqueta: string; valor: ReactNode }[] {
  const l = leerPropuesta(p, parametros);
  return [
    { clave: "total", etiqueta: "Total con IVA", valor: <span className="font-semibold">{pesos(l.total)}</span> },
    { clave: "unitario", etiqueta: "Precio por unidad antes de IVA", valor: pesos(l.unitario) },
    { clave: "cantidad", etiqueta: "Cantidad", valor: numero(l.f?.cantidad ?? p.cantidad) },
    { clave: "lugar", etiqueta: "Lugar de entrega", valor: l.f?.lugar_entrega || "—" },
    { clave: "tiempo", etiqueta: "Tiempo de entrega", valor: textoEntrega(l.f) },
    { clave: "pagos", etiqueta: "Pagos por etapas", valor: textoPagos(l.hitos, parametros) },
    { clave: "no_incluye", etiqueta: "No incluye", valor: l.f || l.noIncluye.length ? (l.noIncluye.length ? l.noIncluye.join(", ") : "Incluye todo") : "—" },
    { clave: "descargue", etiqueta: "Descargue", valor: l.f?.descargue || "—" },
    { clave: "vigencia", etiqueta: "Vigente hasta", valor: p.vigencia_hasta ? fecha(p.vigencia_hasta) : "—" },
  ];
}
