import { useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { clsx } from "clsx";
import { CircleAlert, CircleCheck, ImageOff, Info, Loader2, OctagonAlert, RotateCw } from "lucide-react";

import { Modal } from "@shared/ui/kit/Modal";
import { obtenerUrlLocalArchivo } from "@/utils/abrir-archivo";
import { cuentaRegresiva, fechaLimite, mensajeError, numero } from "@apps/importaciones/flujo/formato";
import type { CompradorAnonimo, Modalidad } from "@apps/importaciones/flujo/tipos";

/**
 * Piezas compartidas por las pantallas de la importadora (I1 a I5). Aspecto
 * Zarpi: radio de 8 px, bordes del tema y amarillo solo en la acción principal
 * (`variante="principal"`).
 */

// ---------- Campos ----------

export const CLASE_CAMPO =
  "h-10 w-full rounded-lg border border-border bg-background px-3 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring/40 disabled:cursor-not-allowed disabled:opacity-60";

export const CLASE_AREA =
  "min-h-[88px] w-full resize-y rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring/40 disabled:cursor-not-allowed disabled:opacity-60";

export function Campo({
  etiqueta,
  ayuda,
  error,
  opcional,
  children,
  className,
}: {
  etiqueta: string;
  ayuda?: ReactNode;
  error?: string | null;
  opcional?: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={clsx("flex flex-col gap-1.5", className)}>
      <span className="text-sm font-medium text-foreground">
        {etiqueta}
        {opcional && <span className="font-normal text-muted-foreground"> (opcional)</span>}
      </span>
      {children}
      {error ? (
        <span className="flex items-center gap-1 text-xs text-destructive">
          <CircleAlert className="h-3 w-3 flex-shrink-0" />
          {error}
        </span>
      ) : ayuda ? (
        <span className="text-xs text-muted-foreground">{ayuda}</span>
      ) : null}
    </label>
  );
}

// ---------- Botones ----------

type Variante = "principal" | "secundario" | "peligro" | "suave";

const VARIANTES: Record<Variante, string> = {
  principal: "bg-accent font-semibold text-accent-foreground hover:brightness-95 active:brightness-90",
  secundario: "border border-border bg-card text-foreground hover:bg-muted",
  peligro: "border border-destructive/40 bg-card text-destructive hover:bg-destructive/10",
  suave: "text-muted-foreground hover:bg-muted hover:text-foreground",
};

export function Boton({
  variante = "secundario",
  tamaño = "md",
  cargando,
  icono,
  className,
  children,
  disabled,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: Variante;
  tamaño?: "sm" | "md";
  cargando?: boolean;
  icono?: ReactNode;
}) {
  return (
    <button
      type={type}
      disabled={disabled || cargando}
      className={clsx(
        "inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50",
        tamaño === "sm" ? "h-8 px-3 text-xs" : "h-10 px-4 text-sm",
        VARIANTES[variante],
        className,
      )}
      {...props}
    >
      {cargando ? <Loader2 className="h-4 w-4 animate-spin" /> : icono}
      {children}
    </button>
  );
}

// ---------- Contenedores ----------

export function Bloque({
  titulo,
  descripcion,
  accion,
  children,
  className,
  id,
}: {
  titulo?: ReactNode;
  descripcion?: ReactNode;
  accion?: ReactNode;
  children?: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <section id={id} className={clsx("rounded-lg border border-border bg-card p-4 sm:p-5", className)}>
      {(titulo || accion) && (
        <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            {titulo && <h2 className="text-base font-semibold text-foreground">{titulo}</h2>}
            {descripcion && <p className="mt-0.5 text-sm text-muted-foreground">{descripcion}</p>}
          </div>
          {accion}
        </div>
      )}
      {children}
    </section>
  );
}

export function Encabezado({ titulo, descripcion, acciones }: { titulo: ReactNode; descripcion?: ReactNode; acciones?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold text-foreground">{titulo}</h1>
        {descripcion && <div className="mt-1 text-sm text-muted-foreground">{descripcion}</div>}
      </div>
      {acciones && <div className="flex flex-wrap gap-2">{acciones}</div>}
    </div>
  );
}

type TonoAviso = "info" | "atencion" | "peligro" | "exito";

const AVISO: Record<TonoAviso, { clase: string; icono: ReactNode }> = {
  info: { clase: "border-border bg-muted/60 text-foreground", icono: <Info className="h-4 w-4" /> },
  atencion: {
    clase: "border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-100",
    icono: <CircleAlert className="h-4 w-4" />,
  },
  peligro: {
    clase: "border-red-300 bg-red-50 text-red-950 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-100",
    icono: <OctagonAlert className="h-4 w-4" />,
  },
  exito: {
    clase: "border-emerald-300 bg-emerald-50 text-emerald-950 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-100",
    icono: <CircleCheck className="h-4 w-4" />,
  },
};

export function Aviso({
  tono = "info",
  titulo,
  children,
  accion,
  className,
}: {
  tono?: TonoAviso;
  titulo?: ReactNode;
  children?: ReactNode;
  accion?: ReactNode;
  className?: string;
}) {
  const a = AVISO[tono];
  return (
    <div role={tono === "peligro" ? "alert" : undefined} className={clsx("flex flex-col gap-3 rounded-lg border px-4 py-3 sm:flex-row sm:items-center", a.clase, className)}>
      <div className="flex min-w-0 flex-1 gap-2.5">
        <span className="mt-0.5 flex-shrink-0">{a.icono}</span>
        <div className="min-w-0 text-sm">
          {titulo && <p className="font-semibold">{titulo}</p>}
          {children && <div className={clsx(titulo && "mt-0.5", "opacity-90")}>{children}</div>}
        </div>
      </div>
      {accion && <div className="flex-shrink-0">{accion}</div>}
    </div>
  );
}

export function Cargando({ texto = "Cargando…" }: { texto?: string }) {
  return (
    <div className="flex items-center justify-center py-16 text-sm text-muted-foreground">
      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
      {texto}
    </div>
  );
}

export function ErrorCarga({ error, onReintentar }: { error: unknown; onReintentar?: () => void }) {
  return (
    <Aviso
      tono="peligro"
      titulo="No pudimos cargar esta información"
      accion={onReintentar && <Boton tamaño="sm" icono={<RotateCw className="h-3.5 w-3.5" />} onClick={onReintentar}>Reintentar</Boton>}
    >
      {mensajeError(error)}
    </Aviso>
  );
}

/** Diálogo con pie de botones (sobre el Modal del kit). */
export function Dialogo({
  abierto,
  titulo,
  onCerrar,
  children,
  pie,
}: {
  abierto: boolean;
  titulo: string;
  onCerrar: () => void;
  children: ReactNode;
  pie: ReactNode;
}) {
  return (
    <Modal open={abierto} onClose={onCerrar} title={titulo}>
      <div className="space-y-4">
        {children}
        <div className="flex flex-col-reverse gap-2 border-t border-border pt-4 sm:flex-row sm:justify-end">{pie}</div>
      </div>
    </Modal>
  );
}

// ---------- Datos de la solicitud ----------

export const MODALIDAD_TEXTO: Record<Modalidad, string> = { abierta: "Abierta", dirigida: "Dirigida" };

export function EtiquetaModalidad({ modalidad }: { modalidad: Modalidad }) {
  return (
    <span className="inline-flex items-center whitespace-nowrap rounded-full border border-border px-2 py-0.5 text-xs font-medium text-muted-foreground">
      {MODALIDAD_TEXTO[modalidad] ?? modalidad}
    </span>
  );
}

/** «Empresa · Medellín · ha importado antes». Nunca nombre ni contacto. */
export function quienPide(c: CompradorAnonimo | undefined | null): string {
  if (!c) return "Comprador";
  return [c.tipo_negocio || "Comprador", c.ciudad, c.ha_importado ? "ha importado antes" : "primera importación"]
    .filter(Boolean)
    .join(" · ");
}

export function cantidadTexto(cantidad: number | null | undefined, unidad?: string | null): string {
  if (cantidad === null || cantidad === undefined) return "—";
  return `${numero(cantidad)} ${unidad || "unidades"}`;
}

/** «1 de 2 cupos libres». */
export function textoCupos(libres: number | null | undefined, pedidas: number | null | undefined): string {
  if (pedidas === null || pedidas === undefined) return "Sin tope de propuestas";
  const l = libres ?? 0;
  return `${l} de ${pedidas} ${pedidas === 1 ? "cupo libre" : "cupos libres"}`;
}

/** Cuenta regresiva con color según lo cerca que esté. */
export function Regresiva({ limite }: { limite: string | null | undefined }) {
  const texto = cuentaRegresiva(limite);
  if (!texto) return null;
  const urgente = texto === "Vence hoy" || texto === "Vence mañana";
  return (
    <span
      className={clsx(
        "inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium",
        texto === "Venció"
          ? "bg-muted text-muted-foreground"
          : urgente
            ? "bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300"
            : "bg-muted text-foreground",
      )}
    >
      {texto}
    </span>
  );
}

/** Plazo de una solicitud: «hasta el miércoles 9 dic, fin del día» o la pausa. */
export function Plazo({
  limite,
  pausado,
  prefijo = "Hasta el",
  compacto,
}: {
  limite: string | null | undefined;
  pausado?: boolean;
  prefijo?: string;
  compacto?: boolean;
}) {
  if (pausado) {
    return (
      <p className={clsx("text-amber-700 dark:text-amber-300", compacto ? "text-xs" : "text-sm")}>
        Plazo en pausa: esperando la respuesta del comprador
      </p>
    );
  }
  if (!limite) return <p className={clsx("text-muted-foreground", compacto ? "text-xs" : "text-sm")}>Sin fecha límite</p>;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className={clsx("text-foreground", compacto ? "text-xs" : "text-sm")}>
        {prefijo} {fechaLimite(limite)}
      </span>
      <Regresiva limite={limite} />
    </div>
  );
}

// ---------- Archivos ----------

/** Foto alojada en el backend (un `<img src>` no manda el token: se baja como blob). */
export function FotoProtegida({ url, alt, className }: { url: string; alt: string; className?: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [fallo, setFallo] = useState(false);

  useEffect(() => {
    let vivo = true;
    let local: string | null = null;
    obtenerUrlLocalArchivo(url)
      .then((u) => {
        if (u.startsWith("blob:")) local = u;
        if (vivo) setSrc(u);
        else if (local) URL.revokeObjectURL(local);
      })
      .catch(() => vivo && setFallo(true));
    return () => {
      vivo = false;
      if (local) URL.revokeObjectURL(local);
    };
  }, [url]);

  if (fallo) {
    return (
      <div className={clsx("flex items-center justify-center bg-muted text-muted-foreground", className)}>
        <ImageOff className="h-5 w-5" />
      </div>
    );
  }
  if (!src) return <div className={clsx("animate-pulse bg-muted", className)} />;
  return <img src={src} alt={alt} className={clsx("object-cover", className)} />;
}

/** Texto de un número para un campo (vacío si no hay valor). */
export function aTexto(valor: number | null | undefined): string {
  return valor === null || valor === undefined || Number.isNaN(valor) ? "" : String(valor);
}

/** Número de un campo («1.250.000» o «2,5» → número). Vacío → NaN. */
export function aNumero(texto: string): number {
  const limpio = texto.trim();
  if (!limpio) return Number.NaN;
  return Number(limpio.replace(/\s/g, "").replace(",", "."));
}

/** Solo dígitos (pesos sin decimales). */
export function soloDigitos(texto: string): string {
  return texto.replace(/\D/g, "");
}

/** «1250000» → «1.250.000» para mostrar dentro del campo. */
export function conPuntos(digitos: string): string {
  return digitos ? Number(digitos).toLocaleString("es-CO") : "";
}
