import { useState, type ReactNode } from "react";
import { ChevronDown, FileText, X } from "lucide-react";
import { clsx } from "clsx";

import { Input, Select, Textarea } from "@shared/ui/design-system";
import { CATEGORIAS_PRODUCTO } from "@/utils/categorias";
import { COUNTRIES } from "@/config/business";
import { SubirArchivo } from "@apps/importaciones/flujo/componentes/SubirArchivo";
import { Foto } from "./comun";

/** Lo que el comprador escribe del producto (C1 paso 2 y «Devuelta para completar»). */
export interface DatosProducto {
  nombre: string;
  cantidad: string;
  unidad: "unidades" | "m3";
  descripcion: string;
  fotos: string[];
  proveedor: boolean | null;
  cotizacionProveedorUrl: string;
  cotizacionProveedorNombre: string;
  ciudad: string;
  lugar: string;
  categoria: string;
  pais: string;
  link: string;
  medidas: string;
  color: string;
  fecha: string;
  precio: string;
  notas: string;
}

export const MAX_FOTOS = 10;

/** Países de origen: nunca Colombia (se importa hacia Colombia). */
export const PAISES_ORIGEN = COUNTRIES.filter((p) => p !== "Colombia");

export function productoVacio(): DatosProducto {
  return {
    nombre: "", cantidad: "", unidad: "unidades", descripcion: "", fotos: [], proveedor: null,
    cotizacionProveedorUrl: "", cotizacionProveedorNombre: "", ciudad: "", lugar: "", categoria: "",
    pais: "China", link: "", medidas: "", color: "", fecha: "", precio: "", notas: "",
  };
}

/** Qué falta para continuar, en el orden del formulario. Vacío = completo. */
export function faltantes(d: DatosProducto, conClasificacion: boolean): string[] {
  const faltan: string[] = [];
  const cantidad = Number(d.cantidad);
  if (d.nombre.trim().length < 2) faltan.push("qué producto es");
  if (!d.cantidad || !(cantidad > 0)) faltan.push("cuántas unidades");
  else if (d.unidad === "unidades" && !Number.isInteger(cantidad)) faltan.push("una cantidad en unidades enteras");
  if (d.descripcion.trim().length < 10) faltan.push("para qué sirve y cómo es (mínimo 10 caracteres)");
  if (!d.fotos.length) faltan.push("al menos una foto");
  if (conClasificacion && !d.categoria) faltan.push("la categoría");
  if (d.proveedor === null) faltan.push("si ya tienes proveedor en el exterior");
  else if (d.proveedor && !d.cotizacionProveedorUrl) faltan.push("la cotización de tu proveedor");
  if (d.ciudad.trim().length < 2) faltan.push("la ciudad donde lo recibes");
  if (!d.lugar) faltan.push("dónde lo recibes");
  return faltan;
}

function Obligatorio() {
  return <span className="text-destructive"> *</span>;
}

function Etiqueta({ children, obligatorio, opcional }: { children: ReactNode; obligatorio?: boolean; opcional?: boolean }) {
  return (
    <p className="mb-1.5 text-sm font-medium">
      {children}
      {obligatorio && <Obligatorio />}
      {opcional && <span className="font-normal text-muted-foreground"> (opcional)</span>}
    </p>
  );
}

export function CamposProducto({
  datos,
  cambiar,
  lugares,
  conClasificacion,
  categorias,
  mostrarErrores,
}: {
  datos: DatosProducto;
  cambiar: (cambios: Partial<DatosProducto>) => void;
  lugares: string[];
  /** Categoría y país: solo al crear (no se editan al completar una devuelta). */
  conClasificacion: boolean;
  /** Categorías permitidas (en una dirigida, las especialidades de la importadora). */
  categorias?: string[];
  mostrarErrores?: boolean;
}) {
  const [masDetalles, setMasDetalles] = useState(Boolean(datos.link || datos.medidas || datos.color || datos.fecha || datos.precio || datos.notas));
  const listaCategorias = (() => {
    const base: string[] = categorias?.length ? [...categorias] : [...CATEGORIAS_PRODUCTO];
    if (datos.categoria && !base.includes(datos.categoria)) base.unshift(datos.categoria);
    return base;
  })();
  const listaPaises = datos.pais && !PAISES_ORIGEN.includes(datos.pais) && datos.pais !== "Colombia" ? [datos.pais, ...PAISES_ORIGEN] : PAISES_ORIGEN;
  const error = (falta: boolean) => (mostrarErrores && falta ? "border-destructive" : undefined);

  return (
    <div className="space-y-5">
      <Input
        label="¿Qué producto es? *"
        value={datos.nombre}
        onChange={(e) => cambiar({ nombre: e.target.value })}
        maxLength={255}
        placeholder="Ej.: termos de acero inoxidable de 500 ml"
        className={error(datos.nombre.trim().length < 2)}
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label={datos.unidad === "m3" ? "¿Cuántos metros cúbicos? *" : "¿Cuántas unidades? *"}
          type="number"
          inputMode={datos.unidad === "m3" ? "decimal" : "numeric"}
          min={datos.unidad === "m3" ? 0.1 : 1}
          step={datos.unidad === "m3" ? 0.1 : 1}
          value={datos.cantidad}
          onChange={(e) => cambiar({ cantidad: e.target.value })}
          placeholder={datos.unidad === "m3" ? "Ej.: 2,5" : "Ej.: 500"}
          className={error(!(Number(datos.cantidad) > 0))}
        />
        {conClasificacion && (
          <Select
            label="¿En qué categoría está? *"
            value={datos.categoria}
            onChange={(e) => cambiar({ categoria: e.target.value })}
            className={error(!datos.categoria)}
          >
            <option value="">Elige una categoría</option>
            {listaCategorias.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
        )}
      </div>

      <Textarea
        label="¿Para qué sirve y cómo es? *"
        value={datos.descripcion}
        onChange={(e) => cambiar({ descripcion: e.target.value })}
        rows={4}
        placeholder="Cuéntale a la importadora para qué lo usas, el material, el tamaño, si lleva tu marca…"
        hint={`${datos.descripcion.trim().length} caracteres (mínimo 10). No escribas teléfonos, correos ni enlaces: Zarpi los oculta.`}
        className={error(datos.descripcion.trim().length < 10)}
      />

      <div>
        <Etiqueta obligatorio>Fotos del producto</Etiqueta>
        <p className="mb-2 text-xs text-muted-foreground">Al menos una. Sirven fotos tuyas, de internet o de una muestra. Máximo {MAX_FOTOS}.</p>
        <div className="flex flex-wrap gap-2">
          {datos.fotos.map((url) => (
            <div key={url} className="relative h-20 w-20 overflow-hidden rounded-lg border border-border">
              <Foto src={url} alt="Foto del producto" className="h-full w-full" />
              <button
                type="button"
                aria-label="Quitar foto"
                onClick={() => cambiar({ fotos: datos.fotos.filter((f) => f !== url) })}
                className="absolute right-1 top-1 rounded-full bg-black/70 p-0.5 text-white"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
        <div className={clsx("mt-2", mostrarErrores && !datos.fotos.length && "rounded-lg ring-1 ring-destructive")}>
          <SubirArchivo
            etiqueta={datos.fotos.length ? "Agregar más fotos" : "Subir fotos"}
            acepta="image/jpeg,image/png,image/webp"
            multiple
            disabled={datos.fotos.length >= MAX_FOTOS}
            onSubido={(archivos) => cambiar({ fotos: [...datos.fotos, ...archivos.map((a) => a.url)].filter((v, i, t) => t.indexOf(v) === i).slice(0, MAX_FOTOS) })}
          />
        </div>
      </div>

      <div>
        <Etiqueta obligatorio>¿Ya tienes proveedor en el exterior?</Etiqueta>
        <div className="grid gap-2 sm:grid-cols-2">
          {[
            { valor: true, titulo: "Sí, ya tengo uno", ayuda: "Adjunta la cotización que te dio" },
            { valor: false, titulo: "No", ayuda: "Necesito que me lo consigan" },
          ].map((o) => (
            <button
              key={String(o.valor)}
              type="button"
              onClick={() => cambiar({ proveedor: o.valor })}
              className={clsx(
                "rounded-lg border px-3 py-2.5 text-left text-sm transition-colors",
                datos.proveedor === o.valor ? "border-foreground bg-muted" : "border-border hover:bg-muted/60",
                mostrarErrores && datos.proveedor === null && "border-destructive",
              )}
            >
              <span className="font-medium">{o.titulo}</span>
              <span className="block text-xs text-muted-foreground">{o.ayuda}</span>
            </button>
          ))}
        </div>
        {datos.proveedor && (
          <div className="mt-3 rounded-lg border border-border p-3">
            <Etiqueta obligatorio>Cotización de tu proveedor</Etiqueta>
            <p className="mb-2 text-xs text-muted-foreground">Solo la ven las importadoras que reciben tu solicitud.</p>
            {datos.cotizacionProveedorUrl ? (
              <div className="flex items-center gap-2 text-sm">
                <FileText className="h-4 w-4 text-muted-foreground" />
                <span className="min-w-0 flex-1 truncate">{datos.cotizacionProveedorNombre || "Archivo adjunto"}</span>
                <button
                  type="button"
                  className="text-xs font-medium text-muted-foreground hover:text-foreground"
                  onClick={() => cambiar({ cotizacionProveedorUrl: "", cotizacionProveedorNombre: "" })}
                >
                  Quitar
                </button>
              </div>
            ) : (
              <SubirArchivo
                etiqueta="Adjuntar cotización"
                onSubido={([a]) => a && cambiar({ cotizacionProveedorUrl: a.url, cotizacionProveedorNombre: a.nombre })}
              />
            )}
          </div>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label="Ciudad donde lo recibes *"
          value={datos.ciudad}
          onChange={(e) => cambiar({ ciudad: e.target.value })}
          maxLength={100}
          placeholder="Ej.: Medellín"
          className={error(datos.ciudad.trim().length < 2)}
        />
        <Select
          label="¿Dónde lo recibes? *"
          value={datos.lugar}
          onChange={(e) => cambiar({ lugar: e.target.value })}
          className={error(!datos.lugar)}
        >
          <option value="">Elige una opción</option>
          {(datos.lugar && !lugares.includes(datos.lugar) ? [datos.lugar, ...lugares] : lugares).map((l) => (
            <option key={l} value={l}>{l}</option>
          ))}
        </Select>
      </div>

      <div className="rounded-lg border border-border">
        <button
          type="button"
          onClick={() => setMasDetalles(!masDetalles)}
          className="flex w-full items-center justify-between px-3 py-2.5 text-left text-sm font-medium"
          aria-expanded={masDetalles}
        >
          <span>Más detalles <span className="font-normal text-muted-foreground">(opcional)</span></span>
          <ChevronDown className={clsx("h-4 w-4 transition-transform", masDetalles && "rotate-180")} />
        </button>
        {masDetalles && (
          <div className="grid gap-4 border-t border-border p-3 sm:grid-cols-2">
            <Input label="Enlace de referencia (opcional)" value={datos.link} onChange={(e) => cambiar({ link: e.target.value })} maxLength={500} placeholder="Un producto parecido en una tienda" />
            <Input label="Medidas (opcional)" value={datos.medidas} onChange={(e) => cambiar({ medidas: e.target.value })} maxLength={255} placeholder="Ej.: 20 × 8 cm" />
            <Input label="Color (opcional)" value={datos.color} onChange={(e) => cambiar({ color: e.target.value })} maxLength={120} placeholder="Ej.: negro mate" />
            <Input label="Fecha en que lo necesitas (opcional)" type="date" value={datos.fecha} onChange={(e) => cambiar({ fecha: e.target.value })} />
            <Input
              label="Precio objetivo por unidad, en pesos (opcional)"
              type="number"
              inputMode="numeric"
              min={0}
              value={datos.precio}
              onChange={(e) => cambiar({ precio: e.target.value })}
              placeholder="Ej.: 25000"
              hint="Lo que esperas pagar por unidad, con todo incluido."
            />
            {conClasificacion && (
              <Select label="País de origen (opcional)" value={datos.pais} onChange={(e) => cambiar({ pais: e.target.value })}>
                {listaPaises.map((p) => <option key={p} value={p}>{p}</option>)}
              </Select>
            )}
            <div className="sm:col-span-2">
              <Textarea label="Algo más que deba saber la importadora (opcional)" rows={2} value={datos.notas} onChange={(e) => cambiar({ notas: e.target.value })} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
