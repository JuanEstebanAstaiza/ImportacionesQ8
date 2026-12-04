import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building2, Check, ChevronLeft, Info, ShieldCheck, Users } from "lucide-react";
import { clsx } from "clsx";
import { toast } from "sonner";

import { Button } from "@shared/ui/design-system";
import { businessService } from "@/services/business.service";
import type { PrefillSolicitud } from "@apps/importaciones/features/tendencias/prefill";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useMisSolicitudes, useParametros } from "@apps/importaciones/flujo/useFlujo";
import { fecha, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import type { Modalidad, NuevaSolicitudEntrada } from "@apps/importaciones/flujo/tipos";
import { CamposProducto, PAISES_ORIGEN, faltantes, productoVacio, type DatosProducto } from "./CamposProducto";
import { Aviso, Caja, Cargando, Dato, ErrorCarga, Foto } from "./comun";

/** C1 Nueva solicitud: wizard de 3 pasos. */
export interface NuevaSolicitudProps {
  /** Si viene de «Pedir a esta importadora», la solicitud es dirigida a ella. */
  importadorId?: string;
  /** Producto de Tendencias o de un catálogo: nombre, descripción, fotos, país, línea, cantidad. */
  prefill?: PrefillSolicitud;
  onCreada: (cotizacionId: string) => void;
  onCancelar: () => void;
}

const PASOS = ["Cómo recibir propuestas", "El producto", "Confirmar"];

function desdePrefill(prefill?: PrefillSolicitud): DatosProducto {
  const base = productoVacio();
  if (!prefill) return base;
  return {
    ...base,
    nombre: prefill.nombre ?? "",
    descripcion: prefill.descripcion ?? "",
    fotos: (prefill.fotos ?? []).filter(Boolean).slice(0, 10),
    pais: prefill.pais && prefill.pais !== "Colombia" ? prefill.pais : "China",
    categoria: prefill.lineaProducto ?? "",
    cantidad: prefill.cantidadMinima ? String(prefill.cantidadMinima) : "",
    unidad: prefill.unidad ?? "unidades",
    link: prefill.urlVideo ?? "",
  };
}

export function NuevaSolicitud({ importadorId, prefill, onCreada, onCancelar }: NuevaSolicitudProps) {
  const destinoId = importadorId || prefill?.importadorId || "";
  const { data: parametros, isLoading: cargandoParametros, error: errorParametros } = useParametros();
  const { data: mias, isLoading: cargandoMias } = useMisSolicitudes();
  const { data: importadora } = useQuery({
    queryKey: ["importacion-flujo-importadora", destinoId],
    queryFn: () => businessService.getImporterById(destinoId),
    enabled: Boolean(destinoId),
    staleTime: 5 * 60_000,
  });

  const [paso, setPaso] = useState(0);
  const [modalidad, setModalidad] = useState<Modalidad>(destinoId ? "dirigida" : "abierta");
  const [datos, setDatos] = useState<DatosProducto>(() => desdePrefill(prefill));
  const [mostrarErrores, setMostrarErrores] = useState(false);

  const cambiar = (cambios: Partial<DatosProducto>) => setDatos((d) => ({ ...d, ...cambios }));
  const dirigida = modalidad === "dirigida" && Boolean(destinoId);
  const especialidades = dirigida ? importadora?.especialidad_producto ?? [] : [];
  const falta = useMemo(() => faltantes(datos, true), [datos]);
  // En una dirigida la categoría tiene que estar entre las especialidades de la importadora.
  const categoriaFuera = dirigida && especialidades.length > 0 && datos.categoria && !especialidades.includes(datos.categoria);

  const crear = useAccion(
    (entrada: NuevaSolicitudEntrada & { origen?: "directa" | "tendencias" | "catalogo" }) => flujoService.crearSolicitud(entrada),
    (r) => {
      toast.success(parametros?.revision_activa === false ? "Tu solicitud quedó publicada." : "Enviaste tu solicitud. Zarpi la revisa antes de publicarla.");
      onCreada(r.id);
    },
  );

  if (cargandoParametros || cargandoMias) return <Cargando />;
  if (errorParametros || !parametros) return <ErrorCarga error={errorParametros} />;

  const propuestasAbierta = parametros.propuestas_abierta;
  const diasRevision = parametros.dias_revision;
  const conRevision = parametros.revision_activa !== false;
  const nombreImportadora = importadora?.nombre_empresa ?? "la importadora";

  // Límite de solicitudes en curso: se explica antes de llenar el formulario.
  if (mias && mias.max_en_curso > 0 && mias.en_curso >= mias.max_en_curso) {
    return (
      <div className="mx-auto max-w-xl space-y-4">
        <Caja>
          <h2 className="text-base font-semibold">Por ahora no puedes crear otra solicitud</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Tienes {mias.en_curso} {mias.en_curso === 1 ? "solicitud" : "solicitudes"} en curso y el máximo por ahora es {mias.max_en_curso}.
            Cuando una se cierre o se conecte con una importadora podrás crear otra.
          </p>
          <div className="mt-4">
            <Button variant="secondary" onClick={onCancelar}>Ver mis solicitudes</Button>
          </div>
        </Caja>
      </div>
    );
  }

  function continuar() {
    if (paso === 1) {
      if (falta.length || categoriaFuera) {
        setMostrarErrores(true);
        return;
      }
    }
    setPaso((p) => Math.min(p + 1, 2));
    document.querySelector("main")?.scrollTo({ top: 0, behavior: "smooth" });
  }

  function enviar() {
    const texto = (v: string) => v.trim() || undefined;
    const precio = Number(datos.precio);
    crear.mutate({
      modalidad: dirigida ? "dirigida" : "abierta",
      importador_id: dirigida ? destinoId : undefined,
      pais_importacion: datos.pais && datos.pais !== "Colombia" ? datos.pais : PAISES_ORIGEN[0],
      nombre_producto: datos.nombre.trim(),
      descripcion_cliente: datos.descripcion.trim(),
      linea_producto: datos.categoria,
      tipo_calidad: "estandar",
      cantidad_minima: Number(datos.cantidad),
      unidad_cantidad: datos.unidad,
      fotos_producto: datos.fotos,
      ciudad_entrega: datos.ciudad.trim(),
      lugar_recepcion: datos.lugar,
      proveedor_exterior: Boolean(datos.proveedor),
      cotizacion_proveedor_url: datos.proveedor ? datos.cotizacionProveedorUrl : undefined,
      link_referencia: texto(datos.link),
      medidas: texto(datos.medidas),
      color: texto(datos.color),
      fecha_requerida: datos.fecha || undefined,
      precio_objetivo_usd: datos.precio && precio >= 0 ? precio : undefined,
      moneda_precio_objetivo: datos.precio && precio >= 0 ? "COP" : undefined,
      notas_adicionales: texto(datos.notas),
      tendencia_item_id: prefill?.tendenciaItemId,
      catalogo_producto_id: prefill?.catalogoProductoId,
      origen: prefill?.origen ?? "directa",
    });
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5 pb-24 sm:pb-6">
      {/* Pasos */}
      <ol className="flex items-center gap-2 text-xs sm:text-sm">
        {PASOS.map((nombre, i) => (
          <li key={nombre} className="flex min-w-0 flex-1 items-center gap-2">
            <span
              className={clsx(
                "flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full border text-xs font-semibold",
                i < paso && "border-foreground bg-foreground text-background",
                i === paso && "border-foreground",
                i > paso && "border-border text-muted-foreground",
              )}
            >
              {i < paso ? <Check className="h-3.5 w-3.5" /> : i + 1}
            </span>
            <span className={clsx("truncate", i === paso ? "font-medium" : "text-muted-foreground", i !== paso && "hidden sm:inline")}>{nombre}</span>
            {i < PASOS.length - 1 && <span className="hidden h-px flex-1 bg-border sm:block" />}
          </li>
        ))}
      </ol>

      {prefill?.revisarRequisitos && paso < 2 && (
        <Aviso tono="atencion" icono={<Info className="h-4 w-4" />}>
          Este producto puede necesitar registros o permisos para entrar a Colombia. La importadora te dirá cuáles en su propuesta.
        </Aviso>
      )}

      {/* Paso 1 · Modalidad */}
      {paso === 0 && (
        <Caja className="space-y-4">
          <div>
            <h2 className="text-base font-semibold">¿Cómo quieres recibir propuestas?</h2>
            <p className="text-sm text-muted-foreground">Puedes recibir varias para comparar o pedírsela a una sola importadora.</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <OpcionModalidad
              activa={!dirigida}
              onClick={() => setModalidad("abierta")}
              icono={<Users className="h-5 w-5" />}
              titulo="Abierta"
              texto={`Hasta ${propuestasAbierta} importadoras verificadas te envían propuesta. Comparas y eliges.`}
            />
            <OpcionModalidad
              activa={dirigida}
              deshabilitada={!destinoId}
              onClick={() => destinoId && setModalidad("dirigida")}
              icono={<Building2 className="h-5 w-5" />}
              titulo="Dirigida"
              texto={
                destinoId
                  ? `Solo ${nombreImportadora} te envía propuesta.`
                  : "Solo la importadora que elijas te envía propuesta. Para pedírsela, abre su perfil en el directorio y toca «Pedirle una propuesta»."
              }
            />
          </div>
          {dirigida && importadora && (
            <div className="flex items-center gap-3 rounded-lg border border-border px-3 py-2.5 text-sm">
              <Building2 className="h-4 w-4 text-muted-foreground" />
              <span>Va dirigida a <strong>{importadora.nombre_empresa}</strong></span>
            </div>
          )}
          <Aviso icono={<ShieldCheck className="h-4 w-4" />}>
            {conRevision
              ? `Antes de publicarla, el equipo de Zarpi revisa tu solicitud (${diasRevision} ${diasRevision === 1 ? "día hábil" : "días hábiles"}). `
              : ""}
            Tus datos de contacto no se comparten con nadie: las importadoras te escriben solo por Zarpi hasta que se abra la Conexión.
          </Aviso>
        </Caja>
      )}

      {/* Paso 2 · Producto */}
      {paso === 1 && (
        <Caja className="space-y-4">
          <div>
            <h2 className="text-base font-semibold">Cuéntanos del producto</h2>
            <p className="text-sm text-muted-foreground">Entre más completa, más precisas las propuestas y sin que tengan que escribirte. Lo marcado con <span className="text-destructive">*</span> es obligatorio.</p>
          </div>
          <CamposProducto
            datos={datos}
            cambiar={cambiar}
            lugares={parametros.lugares_recepcion}
            conClasificacion
            categorias={especialidades.length ? especialidades : undefined}
            mostrarErrores={mostrarErrores}
          />
          {mostrarErrores && (falta.length > 0 || categoriaFuera) && (
            <Aviso tono="atencion">
              {falta.length > 0 && <p>Para continuar falta: {falta.join(", ")}.</p>}
              {categoriaFuera && <p>{nombreImportadora} no trabaja la categoría «{datos.categoria}». Elige una de sus categorías o cambia a solicitud abierta.</p>}
            </Aviso>
          )}
        </Caja>
      )}

      {/* Paso 3 · Confirmar */}
      {paso === 2 && (
        <div className="grid gap-4 md:grid-cols-[1fr_280px]">
          <Caja>
            <h2 className="mb-2 text-base font-semibold">Revisa tu solicitud</h2>
            {datos.fotos.length > 0 && (
              <div className="mb-3 flex gap-2 overflow-x-auto">
                {datos.fotos.map((url) => (
                  <Foto key={url} src={url} alt={datos.nombre} className="h-16 w-16 flex-shrink-0 rounded-lg border border-border" />
                ))}
              </div>
            )}
            <dl className="divide-y divide-border">
              <Dato etiqueta="Modalidad">{dirigida ? `Dirigida a ${nombreImportadora}` : `Abierta · hasta ${propuestasAbierta} propuestas`}</Dato>
              <Dato etiqueta="Producto">{datos.nombre}</Dato>
              <Dato etiqueta={datos.unidad === "m3" ? "Metros cúbicos" : "Unidades"}>{numero(Number(datos.cantidad))}</Dato>
              <Dato etiqueta="Para qué sirve y cómo es"><span className="whitespace-pre-line">{datos.descripcion}</span></Dato>
              <Dato etiqueta="Categoría">{datos.categoria}</Dato>
              <Dato etiqueta="Proveedor en el exterior">{datos.proveedor ? `Sí · ${datos.cotizacionProveedorNombre || "cotización adjunta"}` : "No, necesito que me lo consigan"}</Dato>
              <Dato etiqueta="Dónde lo recibes">{`${datos.ciudad} · ${datos.lugar}`}</Dato>
              {datos.link && <Dato etiqueta="Enlace de referencia"><span className="break-all">{datos.link}</span></Dato>}
              {datos.medidas && <Dato etiqueta="Medidas">{datos.medidas}</Dato>}
              {datos.color && <Dato etiqueta="Color">{datos.color}</Dato>}
              {datos.fecha && <Dato etiqueta="Lo necesitas para">{fecha(datos.fecha)}</Dato>}
              {datos.precio && <Dato etiqueta="Precio objetivo por unidad">{pesos(Number(datos.precio))}</Dato>}
              <Dato etiqueta="País de origen">{datos.pais}</Dato>
              {datos.notas && <Dato etiqueta="Algo más">{datos.notas}</Dato>}
            </dl>
            <button type="button" onClick={() => setPaso(1)} className="mt-3 text-sm font-medium underline underline-offset-4">
              Cambiar algo
            </button>
          </Caja>

          <aside className="space-y-3">
            <Caja className="space-y-3">
              <div>
                <p className="text-xs text-muted-foreground">Costo</p>
                {parametros.cobro_activo ? (
                  <p className="text-sm font-semibold">Se usa una solicitud de tu saldo</p>
                ) : (
                  <p className="text-lg font-semibold">Gratis</p>
                )}
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Propuestas</p>
                <p className="text-sm">
                  En {parametros.dias_propuestas} {parametros.dias_propuestas === 1 ? "día hábil" : "días hábiles"} desde que se publica
                </p>
              </div>
              <ol className="space-y-2 border-t border-border pt-3 text-sm">
                {[
                  ...(conRevision ? [`Zarpi la revisa (${diasRevision} ${diasRevision === 1 ? "día hábil" : "días hábiles"})`] : []),
                  "Se publica",
                  "Llegan las propuestas (te avisamos por correo)",
                ].map((t, i) => (
                  <li key={t} className="flex gap-2">
                    <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full border border-border text-[11px]">{i + 1}</span>
                    <span>{t}</span>
                  </li>
                ))}
              </ol>
            </Caja>
            {crear.error && <Aviso tono="atencion">{mensajeError(crear.error)}</Aviso>}
          </aside>
        </div>
      )}

      {/* Navegación: fija abajo en celular */}
      <div className="fixed inset-x-0 bottom-0 z-20 flex gap-2 border-t border-border bg-background p-3 sm:static sm:justify-end sm:border-0 sm:bg-transparent sm:p-0">
        <Button
          variant="secondary"
          className="flex-1 sm:flex-none"
          icon={paso > 0 ? <ChevronLeft className="h-4 w-4" /> : undefined}
          onClick={() => (paso === 0 ? onCancelar() : setPaso(paso - 1))}
          disabled={crear.isPending}
        >
          {paso === 0 ? "Cancelar" : "Atrás"}
        </Button>
        {paso < 2 ? (
          <Button variant="acento" className="flex-1 sm:flex-none" onClick={continuar}>
            Continuar
          </Button>
        ) : (
          <Button variant="acento" className="flex-1 sm:flex-none" loading={crear.isPending} onClick={enviar}>
            {conRevision ? "Enviar a revisión" : "Publicar solicitud"}
          </Button>
        )}
      </div>
    </div>
  );
}

function OpcionModalidad({
  activa, deshabilitada, onClick, icono, titulo, texto,
}: {
  activa: boolean;
  deshabilitada?: boolean;
  onClick: () => void;
  icono: React.ReactNode;
  titulo: string;
  texto: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={deshabilitada}
      aria-pressed={activa}
      className={clsx(
        "flex gap-3 rounded-lg border p-4 text-left transition-colors",
        activa ? "border-foreground bg-muted" : "border-border hover:bg-muted/60",
        deshabilitada && "cursor-not-allowed opacity-70 hover:bg-transparent",
      )}
    >
      <span className="mt-0.5 text-muted-foreground">{icono}</span>
      <span>
        <span className="flex items-center gap-2 text-sm font-semibold">
          {titulo}
          {activa && <Check className="h-4 w-4" />}
        </span>
        <span className="mt-1 block text-xs text-muted-foreground">{texto}</span>
      </span>
    </button>
  );
}
