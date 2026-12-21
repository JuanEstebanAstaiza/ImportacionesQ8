import { useEffect, useState, type FocusEvent } from "react";
import { AlertTriangle, Package } from "lucide-react";

import {
  calcularEmpaque, enteroDeCampo, leerNumero, numeroCorto, textoCaja, textoEmpaque,
  type CamposEmpaque, type FormularioPropuestaLeido,
} from "./calculo";
import { Aviso, CLASE_INPUT, Etiqueta, Opcion, Seccion } from "./campos";

/**
 * «Empaque y volumen» de la propuesta: si el proveedor pide cantidad mínima y
 * cómo viene empacado el producto. Con eso Zarpi calcula cuántas cajas son y
 * cuánto ocupan. Es obligatorio para enviar; un borrador se guarda sin ello.
 */

const LADO_MAXIMO_CM = 300;
const PESO_MAXIMO_KG = 10_000;

/** Lo que se escribe, como texto («60,5»). */
export interface EmpaqueEscrito {
  pideMinimo: "si" | "no" | null;
  minima: string;
  unidades: string;
  largo: string;
  ancho: string;
  alto: string;
  peso: string;
}

export function empaqueInicial(f?: FormularioPropuestaLeido | null): EmpaqueEscrito {
  const campo = (n: number | null | undefined) => (n ? numeroCorto(n, 1) : "");
  return {
    pideMinimo: f?.pide_minimo == null ? null : f.pide_minimo ? "si" : "no",
    minima: campo(f?.cantidad_minima),
    unidades: campo(f?.unidades_por_caja),
    largo: campo(f?.caja_largo_cm),
    ancho: campo(f?.caja_ancho_cm),
    alto: campo(f?.caja_alto_cm),
    peso: campo(f?.caja_peso_kg),
  };
}

function unDecimal(texto: string, maximo: number): number | null {
  const n = leerNumero(texto);
  if (!(n > 0 && n <= maximo)) return null;
  return Math.round(n * 10) / 10 || null;
}

/** Los datos listos para enviar y lo que falta, con nombre. */
export function leerEmpaque(e: EmpaqueEscrito): { campos: CamposEmpaque; falta: string[] } {
  const campos: CamposEmpaque = {
    pide_minimo: e.pideMinimo === null ? null : e.pideMinimo === "si",
    cantidad_minima: e.pideMinimo === "si" ? enteroDeCampo(e.minima) : null,
    unidades_por_caja: enteroDeCampo(e.unidades),
    caja_largo_cm: unDecimal(e.largo, LADO_MAXIMO_CM),
    caja_ancho_cm: unDecimal(e.ancho, LADO_MAXIMO_CM),
    caja_alto_cm: unDecimal(e.alto, LADO_MAXIMO_CM),
    caja_peso_kg: unDecimal(e.peso, PESO_MAXIMO_KG),
  };
  const falta: string[] = [];
  if (campos.pide_minimo === null) falta.push("si el proveedor pide cantidad mínima");
  if (campos.pide_minimo && !campos.cantidad_minima) falta.push("cantidad mínima del proveedor");
  if (!campos.unidades_por_caja) falta.push("unidades por caja");
  if (!campos.caja_largo_cm || !campos.caja_ancho_cm || !campos.caja_alto_cm) falta.push("medidas de la caja");
  if (e.peso.trim() && !campos.caja_peso_kg) falta.push("peso de la caja");
  return { campos, falta };
}

type Props = {
  valor: EmpaqueEscrito;
  onCambio: (valor: EmpaqueEscrito) => void;
  /** La cantidad que se está cotizando, de la sección Precio. */
  cantidad: number;
  onCotizarMinimo: (minimo: number) => void;
  onExplicar: () => void;
  /** Ya intentó enviar: se señala todo lo que falta. */
  revisar?: boolean;
};

export function SeccionEmpaque({ valor, onCambio, cantidad, onCotizarMinimo, onExplicar, revisar = false }: Props) {
  // Los errores salen al dejar el campo, no mientras se escribe.
  const [vistos, setVistos] = useState({ minima: false, unidades: false, medidas: false, peso: false });
  useEffect(() => {
    if (revisar) setVistos({ minima: true, unidades: true, medidas: true, peso: true });
  }, [revisar]);
  const { campos } = leerEmpaque(valor);
  const poner = (cambio: Partial<EmpaqueEscrito>) => onCambio({ ...valor, ...cambio });
  const visto = (campo: keyof typeof vistos) => setVistos((v) => ({ ...v, [campo]: true }));

  const empaque = calcularEmpaque({ ...campos, cantidad });
  const bajoElMinimo = campos.cantidad_minima && cantidad > 0 && cantidad < campos.cantidad_minima ? campos.cantidad_minima : null;
  const faltaResponder = campos.pide_minimo === null && (vistos.unidades || vistos.medidas);

  return (
    <Seccion numero={3} titulo="Empaque y volumen">
      <div>
        <p className="mb-2 text-sm">¿El proveedor pide cantidad mínima?</p>
        <div className="flex gap-2 sm:w-64" role="radiogroup" aria-label="El proveedor pide cantidad mínima">
          <Opcion activa={valor.pideMinimo === "si"} onClick={() => poner({ pideMinimo: "si" })} titulo="Sí" />
          <Opcion activa={valor.pideMinimo === "no"} onClick={() => poner({ pideMinimo: "no" })} titulo="No" />
        </div>
        {faltaResponder && <Aviso>Indica si el proveedor pide cantidad mínima.</Aviso>}
      </div>

      {valor.pideMinimo === "si" && (
        <div className="sm:w-64">
          <Etiqueta texto="Cantidad mínima (unidades)">
            <input className={CLASE_INPUT} inputMode="numeric" value={valor.minima} placeholder="300"
              onChange={(e) => poner({ minima: e.target.value })} onBlur={() => visto("minima")} />
          </Etiqueta>
          {vistos.minima && !campos.cantidad_minima && <Aviso>Escribe la cantidad mínima del proveedor.</Aviso>}
        </div>
      )}

      {bajoElMinimo && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          <span>
            Estás cotizando {numeroCorto(cantidad)} unidades y el proveedor vende desde {numeroCorto(bajoElMinimo)}. Puedes{" "}
            <button type="button" className="text-sm font-semibold underline" onClick={() => onCotizarMinimo(bajoElMinimo)}>cotizar {numeroCorto(bajoElMinimo)} unidades</button>
            {" "}o{" "}
            <button type="button" className="text-sm font-semibold underline" onClick={onExplicar}>explicárselo al cliente en una nota</button>.
          </span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <Etiqueta texto="Unidades por caja">
            <input className={CLASE_INPUT} inputMode="numeric" value={valor.unidades} placeholder="50"
              onChange={(e) => poner({ unidades: e.target.value })} onBlur={() => visto("unidades")} />
          </Etiqueta>
          {vistos.unidades && !campos.unidades_por_caja && <Aviso>Escribe cuántas unidades van en cada caja.</Aviso>}
        </div>
        <div>
          <Etiqueta texto="Peso por caja, en kg (opcional)">
            <input className={CLASE_INPUT} inputMode="decimal" value={valor.peso} placeholder="18"
              onChange={(e) => poner({ peso: e.target.value })} onBlur={() => visto("peso")} />
          </Etiqueta>
          {vistos.peso && valor.peso.trim() && !campos.caja_peso_kg && <Aviso>El peso debe ser mayor que cero.</Aviso>}
        </div>
      </div>

      <div onBlur={(e: FocusEvent<HTMLDivElement>) => { if (!e.currentTarget.contains(e.relatedTarget)) visto("medidas"); }}>
        <p className="mb-1.5 text-xs font-medium text-muted-foreground">Medidas de la caja, en centímetros</p>
        <div className="grid grid-cols-3 gap-2 sm:w-96">
          {([["largo", "Largo", "60"], ["ancho", "Ancho", "40"], ["alto", "Alto", "45"]] as const).map(([lado, nombre, ejemplo]) => (
            <Etiqueta key={lado} texto={nombre}>
              <input className={CLASE_INPUT} inputMode="decimal" value={valor[lado]} placeholder={ejemplo}
                onChange={(e) => poner({ [lado]: e.target.value })} />
            </Etiqueta>
          ))}
        </div>
        {vistos.medidas && !(campos.caja_largo_cm && campos.caja_ancho_cm && campos.caja_alto_cm) && (
          <Aviso>Escribe las tres medidas de la caja en centímetros.{[valor.largo, valor.ancho, valor.alto].some((m) => leerNumero(m) > LADO_MAXIMO_CM) && ` Cada lado puede medir hasta ${LADO_MAXIMO_CM}.`}</Aviso>
        )}
      </div>

      <div className="flex items-start gap-2 rounded-lg bg-muted/50 px-3 py-2.5 text-sm" aria-live="polite">
        <Package className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted-foreground" />
        {empaque ? (
          <span>
            <strong>{textoEmpaque(empaque)}</strong>
            <span className="block text-xs text-muted-foreground">{textoCaja(campos, empaque)}</span>
          </span>
        ) : (
          <span className="text-muted-foreground">Con las unidades y las medidas de la caja calculamos cuántas cajas son y cuánto ocupan.</span>
        )}
      </div>
    </Seccion>
  );
}
