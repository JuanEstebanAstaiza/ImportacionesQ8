import { useState } from "react";
import { Camera, Lightbulb, Package, Ruler, Search, type LucideIcon } from "lucide-react";

import { Modal } from "@shared/ui/kit/Modal";
import { CONDICIONES_POR_DEFECTO, vistaPrevia, type FormularioPropuesta } from "./calculo";
import { DesglosePrecio, PrecioEnBodega, QueIncluye } from "./PrecioBodega";

/** «Cómo hacer una propuesta que gana»: la guía corta dentro del formulario, con un ejemplo. */

const CONSEJOS = [
  "Fotos reales, buena luz, fondo limpio.",
  "Una foto que muestre el tamaño.",
  "Si no es idéntico, dilo.",
  "Antes del despacho, fotos del lote.",
];

const FOTOS_EJEMPLO: Array<[LucideIcon, string, string]> = [
  [Camera, "El producto completo", "De frente, con luz de día y sin objetos alrededor."],
  [Ruler, "El tamaño", "En la mano o al lado de una regla."],
  [Search, "El detalle que pidieron", "La tapa de bambú y el grosor del vidrio, de cerca."],
  [Package, "Cómo viene empacado", "La caja individual y la caja de embarque."],
];

const EJEMPLO: FormularioPropuesta = {
  cantidad: 650, iva_pct: 19,
  lineas: { producto: 7200, flete_internacional: 1900, aranceles: 1650, transporte_bodega: 700, servicio: 1070 },
  incluye: ["producto", "flete", "nacionalizacion", "iva", "entrega"],
  anticipo_pct: 50, fotos: [], video: null, es_alternativa: false, que_cambia: null,
  especificaciones: [
    { nombre: "Material", valor: "Vidrio borosilicato 4 mm" }, { nombre: "Tapa", valor: "Bambú con silicona" },
    { nombre: "Medidas", valor: "8 × 26 cm · 420 g" }, { nombre: "Empaque", valor: "Caja individual" },
  ],
  bodega_ciudad: "Medellín", bodega_direccion: null, ciudad_destino: "Medellín", descargue: "", responsable_operativo: null,
  agencia: null, entrega_modo: "incluida", entrega_valor_cop: null, flete_aprox_cop: null, via: "maritimo",
  dias_min: 45, dias_max: 45, requiere_permisos: false, permiso_cual: null, permiso_gestiona: "importadora", nota: null,
  compartir_desglose_zarpi: false,
};

export function GuiaPropuesta() {
  const [abierta, setAbierta] = useState(false);
  const ejemplo = vistaPrevia(EJEMPLO, CONDICIONES_POR_DEFECTO);
  return (
    <div className="rounded-xl border border-primary/25 bg-primary/5 p-4 dark:border-accent/30 dark:bg-accent/10">
      <p className="flex items-center gap-2 text-sm font-semibold"><Lightbulb className="h-4 w-4 text-primary dark:text-accent" />Cómo hacer una propuesta que gana</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{CONSEJOS.map((c) => <li key={c}>{c}</li>)}</ul>
      <button type="button" onClick={() => setAbierta(true)} className="mt-2 text-sm font-semibold text-primary hover:underline dark:text-accent">
        Ver un ejemplo de propuesta bien hecha ›
      </button>
      <Modal open={abierta} onClose={() => setAbierta(false)} title="Ejemplo: botella de vidrio de 1 L" width="max-w-2xl">
        <div className="space-y-5">
          <p className="text-sm text-muted-foreground">
            El comprador mandó un reel y pidió que la tapa fuera de bambú y el vidrio grueso. Los valores son solo para mostrar cómo se ve.
          </p>
          <div>
            <p className="mb-2 text-sm font-semibold">1. Cuatro fotos que responden sus dudas</p>
            <ul className="grid gap-2 sm:grid-cols-2">
              {FOTOS_EJEMPLO.map(([Icono, titulo, texto]) => (
                <li key={titulo} className="flex gap-3 rounded-lg border border-border p-3">
                  <Icono className="mt-0.5 h-5 w-5 flex-shrink-0 text-primary dark:text-accent" />
                  <span className="text-sm"><strong className="block">{titulo}</strong><span className="text-muted-foreground">{texto}</span></span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold">2. Dice si es el mismo y lo describe con datos</p>
            <p className="text-sm">Es el mismo de la referencia. Si cambiara la tapa, lo explicaría: «La tapa es de plástico imitación bambú. Por eso cuesta $1.200 menos por unidad».</p>
            <dl className="mt-2 divide-y divide-border/60 text-sm">
              {EJEMPLO.especificaciones.map((e) => (
                <div key={e.nombre} className="flex justify-between gap-4 py-1.5"><dt className="text-muted-foreground">{e.nombre}</dt><dd className="text-right font-medium">{e.valor}</dd></div>
              ))}
            </dl>
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold">3. El precio llega hasta la bodega del comprador</p>
            <div className="space-y-3 rounded-lg border border-border p-4">
              <PrecioEnBodega datos={ejemplo} />
              <QueIncluye datos={ejemplo} deQuien="su" />
              <DesglosePrecio datos={ejemplo} abierto />
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
}
