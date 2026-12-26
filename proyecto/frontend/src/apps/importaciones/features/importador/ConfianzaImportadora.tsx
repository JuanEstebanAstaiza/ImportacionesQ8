import { useState } from "react";
import { BadgeCheck, CheckCircle2, Film, MessageSquareReply, Package2, Play, Star, Warehouse } from "lucide-react";

import { resolveApiUrl } from "@/services/api-client";
import type { ConfianzaImportadora } from "@/services/business.service";
import { formatFechaColombia } from "@/utils/format";
import { Avatar, Card } from "@shared/ui/design-system";

/**
 * Lo que el comprador ve para confiar en una importadora antes de elegir
 * (punto 10 de «Zarpi: lo que sigue»). La tarjeta del directorio, el perfil y
 * la cabecera de cada propuesta usan estas mismas piezas, para que digan lo mismo.
 */

const pesos = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });

/** «★ 4,6 · 12 valoraciones» desde 3; antes, «Sin valoraciones aún». */
export function textoCalificacion(c: ConfianzaImportadora | null | undefined): string {
  if (!c || c.calificacion_promedio == null) return "Sin valoraciones aún";
  return `★ ${c.calificacion_promedio.toFixed(1).replace(".", ",")} · ${c.n_calificaciones} valoraciones`;
}

export function textoRespuesta(c: ConfianzaImportadora | null | undefined): string | null {
  if (!c || c.tasa_respuesta_pct == null) return null;
  return `Responde el ${c.tasa_respuesta_pct} % de las solicitudes`;
}

export function textoOperaciones(c: ConfianzaImportadora | null | undefined): string {
  const n = c?.operaciones_entregadas ?? 0;
  if (n === 0) return "Sin operaciones todavía";
  return `${n} ${n === 1 ? "operación entregada" : "operaciones entregadas"}`;
}

export function duracionVideo(segundos?: number | null): string {
  if (!segundos) return "";
  const s = Math.round(segundos);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Fila de métricas: respuesta, operaciones y valoración. */
export function MetricasConfianza({ confianza, className = "" }: { confianza: ConfianzaImportadora | null | undefined; className?: string }) {
  const respuesta = textoRespuesta(confianza);
  return (
    <div className={`flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground ${className}`}>
      <span className="inline-flex items-center gap-1"><Star className="h-3.5 w-3.5" />{textoCalificacion(confianza)}</span>
      <span className="inline-flex items-center gap-1"><Package2 className="h-3.5 w-3.5" />{textoOperaciones(confianza)}</span>
      {respuesta && <span className="inline-flex items-center gap-1"><MessageSquareReply className="h-3.5 w-3.5" />{respuesta}</span>}
    </div>
  );
}

/** Lista de lo que Zarpi comprobó, con la fecha. */
export function QueVerificoZarpi({ confianza }: { confianza: ConfianzaImportadora | null | undefined }) {
  const lista = confianza?.verificaciones ?? [];
  return (
    <Card padding="md">
      <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold"><BadgeCheck className="h-4 w-4 text-emerald-600" />Qué verificó Zarpi</h3>
      {confianza?.verificada && lista.length > 0 ? (
        <>
          <p className="mb-3 text-xs text-muted-foreground">
            Nuestro equipo revisó estos documentos{confianza.verificada_en ? ` el ${formatFechaColombia(confianza.verificada_en)}` : ""}. Se vuelven a revisar cada año.
          </p>
          <ul className="space-y-2">
            {lista.map((v) => (
              <li key={v.tipo} className="flex items-start gap-2 text-sm">
                <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0 text-emerald-600" />
                <span>{v.nombre}</span>
              </li>
            ))}
          </ul>
        </>
      ) : confianza.verificada ? (
        // Verificada antes del expediente en línea: no hay documentos que listar, pero sí el sello.
        <p className="text-sm text-muted-foreground">
          Zarpi verificó a esta empresa{confianza.verificada_en ? ` el ${formatFechaColombia(confianza.verificada_en)}` : ""}.
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">Zarpi todavía no ha verificado a esta empresa.</p>
      )}
    </Card>
  );
}

/** Video de presentación aprobado por Zarpi. */
export function VideoEmpresa({ video, nombre }: { video: NonNullable<ConfianzaImportadora["video"]>; nombre: string }) {
  return (
    <figure className="overflow-hidden rounded-xl border border-border bg-black">
      <video src={resolveApiUrl(video.url)} controls preload="metadata" playsInline className="aspect-video w-full object-contain" aria-label={`Video de presentación de ${nombre}`}>
        Tu navegador no puede reproducir este video.
      </video>
    </figure>
  );
}

/** Fotos de la bodega y tarifa de referencia por m³: opcionales. */
export function BodegaYTarifa({ confianza }: { confianza: ConfianzaImportadora | null | undefined }) {
  const fotos = confianza?.fotos_bodega ?? [];
  const tarifa = confianza?.tarifa_m3_ref;
  if (fotos.length === 0 && !tarifa) return null;
  return (
    <Card padding="md">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold"><Warehouse className="h-4 w-4 text-primary dark:text-accent" />Bodega</h3>
      {tarifa ? (
        <p className="mb-3 text-sm">
          Tarifa de referencia: <span className="font-semibold">{pesos.format(tarifa)} por m³</span>
          <span className="block text-xs text-muted-foreground">Es una referencia. El precio de cada operación va en su propuesta.</span>
        </p>
      ) : null}
      {fotos.length > 0 && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {fotos.map((f) => (
            <img key={f.url} src={resolveApiUrl(f.url)} alt={f.titulo} loading="lazy" className="aspect-square w-full rounded-lg border border-border object-cover" />
          ))}
        </div>
      )}
    </Card>
  );
}

/**
 * Cabecera de la importadora encima de cada propuesta: la misma información
 * que el perfil, en corto, con el video a un toque.
 */
export function CabeceraImportadora({ nombre, logoUrl, iniciales, color, confianza, onVerPerfil, children }: {
  nombre: string; logoUrl?: string; iniciales?: string; color?: string;
  confianza: ConfianzaImportadora | null | undefined;
  onVerPerfil?: () => void;
  children?: React.ReactNode;
}) {
  const [verVideo, setVerVideo] = useState(false);
  const video = confianza?.video ?? null;
  const verificaciones = confianza?.verificada ? confianza.verificaciones : [];
  return (
    <div>
      <div className="flex items-start gap-4">
        <Avatar initials={iniciales || nombre.slice(0, 2).toUpperCase()} size="2xl" color={color || "bg-slate-600"} src={logoUrl ? resolveApiUrl(logoUrl) : undefined} variant="logo" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold">{nombre}</h1>
            {confianza?.verificada && <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"><BadgeCheck className="h-3 w-3" />Verificada por Zarpi</span>}
          </div>
          <MetricasConfianza confianza={confianza} className="mt-1" />
          {verificaciones.length > 0 && (
            <p className="mt-1 text-xs text-muted-foreground">
              Zarpi verificó: {verificaciones.slice(0, 3).map((v) => v.nombre.split(" (")[0].toLowerCase()).join(", ")}
              {verificaciones.length > 3 ? ` y ${verificaciones.length - 3} más` : ""}.
            </p>
          )}
          <div className="mt-1 flex flex-wrap gap-3">
            {video && (
              <button type="button" onClick={() => setVerVideo((v) => !v)} className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline dark:text-accent">
                {verVideo ? <Film className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                {verVideo ? "Ocultar video" : `Ver video${video.duracion_segundos ? ` (${duracionVideo(video.duracion_segundos)})` : ""}`}
              </button>
            )}
            {onVerPerfil && (
              <button type="button" onClick={onVerPerfil} className="text-xs font-medium text-primary hover:underline dark:text-accent">Ver perfil</button>
            )}
          </div>
          {children}
        </div>
      </div>
      {video && verVideo && <div className="mt-3"><VideoEmpresa video={video} nombre={nombre} /></div>}
    </div>
  );
}
