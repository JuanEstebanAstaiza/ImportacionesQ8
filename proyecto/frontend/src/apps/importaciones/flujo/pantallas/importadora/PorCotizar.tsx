import { useMemo, useState } from "react";
import { clsx } from "clsx";
import { ChevronRight, Clock3, FileCheck2, Inbox, PartyPopper } from "lucide-react";

import { usePorCotizar } from "@apps/importaciones/flujo/useFlujo";
import { EstadoParaMi } from "@apps/importaciones/flujo/componentes/EtiquetaEstado";
import type { EstadoParaEmpresa, SolicitudPorCotizar } from "@apps/importaciones/flujo/tipos";
import {
  Aviso, Boton, Cargando, Encabezado, ErrorCarga, EtiquetaModalidad, Plazo, cantidadTexto, quienPide, textoCupos,
} from "@apps/importaciones/flujo/pantallas/importadora/comunes";

/** I1 Por cotizar: lista por plazo con contadores. */
export interface PorCotizarProps {
  onAbrir: (cotizacionId: string) => void;
  onCotizar: (cotizacionId: string) => void;
  onTeEligieron: () => void;
}

type Filtro = "todas" | "por_cotizar" | "enviadas" | "te_eligieron" | "conectadas" | "vencidas" | "cerradas";

const FILTROS: { valor: Filtro; texto: string; estados: EstadoParaEmpresa[] | null }[] = [
  { valor: "todas", texto: "Todas", estados: null },
  { valor: "por_cotizar", texto: "Por cotizar", estados: ["por_cotizar", "borrador"] },
  { valor: "enviadas", texto: "Propuestas enviadas", estados: ["enviada"] },
  { valor: "te_eligieron", texto: "Te eligieron", estados: ["te_eligieron"] },
  { valor: "conectadas", texto: "Conectadas", estados: ["conectada"] },
  { valor: "vencidas", texto: "Vencidas", estados: ["vencida"] },
  { valor: "cerradas", texto: "No elegidas o descartadas", estados: ["no_elegida", "declinada"] },
];

const POR_COTIZAR: EstadoParaEmpresa[] = ["por_cotizar", "borrador"];

function Contador({
  valor,
  etiqueta,
  icono,
  activo,
  onClick,
}: {
  valor: number;
  etiqueta: string;
  icono: React.ReactNode;
  activo: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={activo}
      className={clsx(
        "flex items-center gap-3 rounded-lg border bg-card p-3 text-left transition hover:bg-muted/60 sm:p-4",
        activo ? "border-foreground/60" : "border-border",
      )}
    >
      <span className="hidden h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-muted text-foreground sm:flex">{icono}</span>
      <span className="min-w-0">
        <span className="block text-xl font-semibold leading-none text-foreground">{valor}</span>
        <span className="mt-1 block text-xs text-muted-foreground">{etiqueta}</span>
      </span>
    </button>
  );
}

function PlazoFila({ s }: { s: SolicitudPorCotizar }) {
  switch (s.estado_para_mi) {
    case "te_eligieron":
      return <Plazo limite={s.limite_confirmacion_en} prefijo="Confirma hasta el" compacto />;
    case "por_cotizar":
    case "borrador":
      return (
        <div className="space-y-0.5">
          <Plazo limite={s.limite_propuestas_en} pausado={s.plazo_pausado} compacto />
          <p className="text-[11px] text-muted-foreground">{textoCupos(s.cupos.libres, s.cupos.pedidas)}</p>
        </div>
      );
    case "enviada":
      return s.plazo_pausado ? (
        <Plazo limite={null} pausado compacto />
      ) : (
        <p className="text-xs text-muted-foreground">Esperando la elección del comprador</p>
      );
    case "conectada":
      return <p className="text-xs text-muted-foreground">Conexión abierta</p>;
    default:
      return <p className="text-xs text-muted-foreground">Plazo cerrado</p>;
  }
}

function AccionFila({ s, onAbrir, onCotizar, onTeEligieron }: { s: SolicitudPorCotizar } & PorCotizarProps) {
  if (POR_COTIZAR.includes(s.estado_para_mi)) {
    return (
      <Boton variante="principal" tamaño="sm" onClick={() => onCotizar(s.id)}>
        {s.estado_para_mi === "borrador" ? "Seguir cotizando" : "Cotizar"}
      </Boton>
    );
  }
  if (s.estado_para_mi === "te_eligieron") {
    return <Boton tamaño="sm" onClick={onTeEligieron}>Confirmar</Boton>;
  }
  return (
    <Boton tamaño="sm" variante="suave" onClick={() => onAbrir(s.id)} icono={<ChevronRight className="h-3.5 w-3.5" />}>
      Ver
    </Boton>
  );
}

export function PorCotizar(props: PorCotizarProps) {
  const { onAbrir, onTeEligieron } = props;
  const { data, isLoading, error, refetch } = usePorCotizar();
  const [filtro, setFiltro] = useState<Filtro>("todas");

  const lista = useMemo(() => {
    const estados = FILTROS.find((f) => f.valor === filtro)?.estados;
    const todas = data?.solicitudes ?? [];
    return estados ? todas.filter((s) => estados.includes(s.estado_para_mi)) : todas;
  }, [data, filtro]);

  const alternar = (f: Filtro) => setFiltro((actual) => (actual === f ? "todas" : f));
  const contadores = data?.contadores;

  return (
    <div className="space-y-4">
      <Encabezado
        titulo="Solicitudes por cotizar"
        descripcion={
          <>
            Ordenadas por el plazo más cercano. Los plazos corren en días hábiles de Colombia, sin festivos.
            <span className="mt-0.5 block">Cotizar es gratis; Zarpi cobra comisión solo si cierras la venta.</span>
          </>
        }
      />

      {contadores && contadores.te_eligieron > 0 && (
        <Aviso
          tono="atencion"
          titulo={contadores.te_eligieron === 1 ? "Te eligieron en una solicitud" : `Te eligieron en ${contadores.te_eligieron} solicitudes`}
          accion={<Boton tamaño="sm" icono={<PartyPopper className="h-3.5 w-3.5" />} onClick={onTeEligieron}>Ver y confirmar</Boton>}
        >
          Confirma antes de la fecha límite para abrir la Conexión con el comprador.
        </Aviso>
      )}

      <div className="grid grid-cols-3 gap-2 sm:gap-3">
        <Contador valor={contadores?.por_cotizar ?? 0} etiqueta="Por cotizar" icono={<Inbox className="h-4 w-4" />} activo={filtro === "por_cotizar"} onClick={() => alternar("por_cotizar")} />
        <Contador valor={contadores?.enviadas ?? 0} etiqueta="Propuestas enviadas" icono={<FileCheck2 className="h-4 w-4" />} activo={filtro === "enviadas"} onClick={() => alternar("enviadas")} />
        <Contador valor={contadores?.vencidas ?? 0} etiqueta="Vencidas" icono={<Clock3 className="h-4 w-4" />} activo={filtro === "vencidas"} onClick={() => alternar("vencidas")} />
      </div>

      <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="group" aria-label="Filtrar por estado">
        {FILTROS.map((f) => (
          <button
            key={f.valor}
            type="button"
            onClick={() => setFiltro(f.valor)}
            aria-pressed={filtro === f.valor}
            className={clsx(
              "whitespace-nowrap rounded-lg border px-3 py-1.5 text-xs font-medium transition",
              filtro === f.valor ? "border-foreground bg-foreground text-background" : "border-border text-muted-foreground hover:text-foreground",
            )}
          >
            {f.texto}
          </button>
        ))}
      </div>

      {isLoading ? (
        <Cargando />
      ) : error ? (
        <ErrorCarga error={error} onReintentar={() => void refetch()} />
      ) : lista.length === 0 ? (
        <div className="rounded-lg border border-dashed border-border px-4 py-12 text-center">
          <p className="text-sm font-medium text-foreground">
            {filtro === "todas" ? "No tienes solicitudes por ahora" : "No hay solicitudes con este estado"}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            {filtro === "todas"
              ? "Cuando un comprador publique una solicitud de tu categoría o te elija para una dirigida, aparece aquí y te avisamos por correo."
              : "Prueba con otro filtro."}
          </p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border border-border bg-card">
          <div className="hidden grid-cols-[minmax(0,2.2fr)_90px_minmax(0,1.6fr)_minmax(0,1.8fr)_130px_120px] gap-3 border-b border-border px-4 py-2.5 text-xs font-medium text-muted-foreground lg:grid">
            <span>Producto</span>
            <span>Tipo</span>
            <span>Quién pide</span>
            <span>Plazo</span>
            <span>Estado</span>
            <span className="sr-only">Acción</span>
          </div>
          <ul className="divide-y divide-border">
            {lista.map((s) => (
              <li
                key={s.id}
                className="grid grid-cols-1 gap-2 px-4 py-3 lg:grid-cols-[minmax(0,2.2fr)_90px_minmax(0,1.6fr)_minmax(0,1.8fr)_130px_120px] lg:items-center lg:gap-3"
              >
                <div className="flex min-w-0 items-start justify-between gap-2">
                  <button type="button" onClick={() => onAbrir(s.id)} className="min-w-0 text-left">
                    <span className="block truncate text-sm font-medium text-foreground hover:underline">{s.nombre_producto}</span>
                    <span className="block text-xs text-muted-foreground">
                      {s.codigo} · {cantidadTexto(s.cantidad, s.unidad)}
                    </span>
                  </button>
                  <span className="flex flex-shrink-0 items-center gap-1.5 lg:hidden">
                    <EtiquetaModalidad modalidad={s.modalidad} />
                  </span>
                </div>
                <span className="hidden lg:block">
                  <EtiquetaModalidad modalidad={s.modalidad} />
                </span>
                <p className="text-xs text-muted-foreground lg:text-sm lg:text-foreground">
                  <span className="lg:hidden">Pide: </span>
                  {quienPide(s.comprador)}
                </p>
                <PlazoFila s={s} />
                <div className="flex items-center justify-between gap-2 lg:contents">
                  <span>
                    <EstadoParaMi estado={s.estado_para_mi} />
                  </span>
                  <span className="lg:justify-self-end">
                    <AccionFila s={s} {...props} />
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
