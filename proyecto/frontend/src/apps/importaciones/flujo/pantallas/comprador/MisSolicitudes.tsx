import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, ClipboardList, Plus, Search } from "lucide-react";

import { Button } from "@shared/ui/design-system";
import { businessService, type BackendImporter } from "@/services/business.service";
import { useMisSolicitudes, useParametros } from "@apps/importaciones/flujo/useFlujo";
import { fecha, fechaLimite } from "@apps/importaciones/flujo/formato";
import { EstadoSolicitud } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import type { SolicitudResumen } from "@apps/importaciones/flujo/tipos";
import { Caja, Cargando, ErrorCarga, Foto, Iniciales, SelloVerificada, textoCupoLibre, textoOperaciones, textoRecibidas } from "./comun";

/** C0 Inicio del comprador: «Mis solicitudes» con estados únicos y directorio secundario. */
export interface MisSolicitudesProps {
  onNueva: () => void;
  onAbrir: (cotizacionId: string) => void;
  /** Directorio de importadoras (secundario, alfabético). Abre el perfil de la empresa. */
  onVerEmpresa: (importadorId: string) => void;
  /** «Pedir a esta importadora»: abre C1 dirigida a ella. */
  onSolicitarA: (importadorId: string) => void;
}

/** Línea de avance de una solicitud según su estado. */
function detalle(s: SolicitudResumen): string[] {
  switch (s.estado_publico) {
    case "en_revision":
      return ["Zarpi la está revisando antes de publicarla"];
    case "devuelta":
      return ["Zarpi te pidió completar algunos datos"];
    case "rechazada":
      return ["No se publicó. Ábrela para ver por qué"];
    case "publicada":
    case "con_propuestas": {
      const lineas = [textoRecibidas(s.cupos)];
      const libre = textoCupoLibre(s.cupos, s.limite_propuestas_en);
      if (libre) lineas.push(libre);
      return lineas;
    }
    case "elegida_por_confirmar":
      return [`Elegida, por confirmar · la importadora confirma hasta el ${fechaLimite(s.limite_confirmacion_en)}`];
    case "conectada":
      return ["Conectada con la importadora"];
    case "cerrada_sin_eleccion":
      return ["Se cerró sin que eligieras una propuesta"];
    case "vencida_sin_propuestas":
      return ["El plazo terminó sin propuestas"];
    default:
      return [];
  }
}

export function MisSolicitudes({ onNueva, onAbrir, onVerEmpresa, onSolicitarA }: MisSolicitudesProps) {
  const { data, isLoading, error } = useMisSolicitudes();
  const { data: parametros } = useParametros();
  const enLimite = Boolean(data && data.max_en_curso > 0 && data.en_curso >= data.max_en_curso);

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <section className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-xl font-semibold">Tus solicitudes</h1>
            <p className="text-sm text-muted-foreground">
              Aquí ves en qué va cada pedido.
              {parametros && !parametros.cobro_activo && " Pedir propuestas es gratis."}
            </p>
          </div>
          <Button variant="acento" icon={<Plus className="h-4 w-4" />} onClick={onNueva} disabled={enLimite || isLoading} className="w-full sm:w-auto">
            Nueva solicitud
          </Button>
        </div>

        {enLimite && data && (
          <p className="rounded-lg border border-border bg-muted/50 px-3.5 py-2.5 text-sm text-muted-foreground">
            Tienes {data.en_curso} {data.en_curso === 1 ? "solicitud" : "solicitudes"} en curso, el máximo por ahora. Cuando una se cierre o se conecte podrás crear otra.
          </p>
        )}

        {isLoading ? (
          <Cargando />
        ) : error ? (
          <ErrorCarga error={error} texto="No se pudieron cargar tus solicitudes." />
        ) : !data?.solicitudes.length ? (
          <Caja className="py-10 text-center">
            <ClipboardList className="mx-auto h-8 w-8 text-muted-foreground" />
            <p className="mt-3 text-sm font-medium">Aún no tienes solicitudes</p>
            <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">
              Cuéntanos qué producto quieres traer. Zarpi revisa tu solicitud, la publica y las importadoras verificadas te envían propuestas en pesos.
            </p>
            <Button variant="acento" className="mt-4" onClick={onNueva} disabled={enLimite}>Crear mi primera solicitud</Button>
          </Caja>
        ) : (
          <ul className="grid gap-3 md:grid-cols-2">
            {data.solicitudes.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  onClick={() => onAbrir(s.id)}
                  className="flex w-full gap-3 rounded-lg border border-border bg-card p-3 text-left transition-colors hover:bg-muted/40"
                >
                  <Foto src={s.foto} alt={s.nombre_producto} className="h-16 w-16 flex-shrink-0 rounded-lg border border-border" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <p className="line-clamp-2 text-sm font-semibold">{s.nombre_producto}</p>
                      <ChevronRight className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {s.codigo} · {s.modalidad === "dirigida" ? "Dirigida" : "Abierta"} · {fecha(s.fecha_creacion)}
                    </p>
                    <div className="mt-1.5">
                      <EstadoSolicitud estado={s.estado_publico} />
                    </div>
                    {detalle(s).map((linea) => (
                      <p key={linea} className="mt-1 text-xs text-muted-foreground">{linea}</p>
                    ))}
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Directorio onVerEmpresa={onVerEmpresa} onSolicitarA={onSolicitarA} />
    </div>
  );
}

function ciudadDe(i: BackendImporter): string | null {
  const p = i.perfil_publico as Record<string, unknown> | null | undefined;
  const c = p?.ciudad ?? p?.city;
  return typeof c === "string" && c.trim() ? c.trim() : null;
}

/** Directorio secundario: todas con el mismo formato, en orden alfabético, sin contacto. */
function Directorio({ onVerEmpresa, onSolicitarA }: Pick<MisSolicitudesProps, "onVerEmpresa" | "onSolicitarA">) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["importacion-flujo-directorio"],
    queryFn: () => businessService.listImporters(),
    staleTime: 5 * 60_000,
  });
  const [busqueda, setBusqueda] = useState("");

  const lista = useMemo(() => {
    const q = busqueda.trim().toLowerCase();
    return [...(data ?? [])]
      .filter((i) => !q || i.nombre_empresa.toLowerCase().includes(q) || (i.especialidad_producto ?? []).some((e) => e.toLowerCase().includes(q)))
      .sort((a, b) => a.nombre_empresa.localeCompare(b.nombre_empresa, "es", { sensitivity: "base" }));
  }, [data, busqueda]);

  return (
    <section className="space-y-3 border-t border-border pt-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Importadoras en Zarpi</h2>
          <p className="text-sm text-muted-foreground">Si ya sabes con cuál quieres trabajar, pídele una propuesta solo a ella.</p>
        </div>
        {(data?.length ?? 0) > 6 && (
          <label className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <input
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              placeholder="Buscar por nombre o categoría"
              className="h-9 w-full rounded-lg border border-border bg-background pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
            />
          </label>
        )}
      </div>

      {isLoading ? (
        <Cargando texto="Cargando importadoras…" />
      ) : error ? (
        <ErrorCarga error={error} texto="No se pudo cargar el directorio." />
      ) : !lista.length ? (
        <p className="py-6 text-center text-sm text-muted-foreground">{busqueda ? "Ninguna importadora coincide con tu búsqueda." : "Todavía no hay importadoras en el directorio."}</p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {lista.map((i) => {
            const ciudad = ciudadDe(i);
            return (
              <li key={i.id} className="flex flex-col rounded-lg border border-border bg-card p-3">
                <div className="flex items-start gap-3">
                  <Iniciales nombre={i.nombre_empresa} logo={i.logo_url} className="h-10 w-10 flex-shrink-0" />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{i.nombre_empresa}</p>
                    <p className="text-xs text-muted-foreground">
                      {[ciudad, i.fecha_registro ? `En Zarpi desde ${fecha(i.fecha_registro)}` : null].filter(Boolean).join(" · ")}
                    </p>
                    <p className="text-xs text-muted-foreground">{textoOperaciones(i.proyectos_completados)}</p>
                    {i.verificado && <div className="mt-1"><SelloVerificada /></div>}
                  </div>
                </div>
                {(i.especialidad_producto ?? []).length > 0 && (
                  <p className="mt-2 line-clamp-2 text-xs text-muted-foreground">{i.especialidad_producto.join(" · ")}</p>
                )}
                <div className="mt-3 flex gap-2 pt-1">
                  <Button size="sm" variant="ghost" className="flex-1 border border-border" onClick={() => onVerEmpresa(i.id)}>Ver perfil</Button>
                  <Button size="sm" variant="secondary" className="flex-1" onClick={() => onSolicitarA(i.id)}>Pedirle una propuesta</Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

