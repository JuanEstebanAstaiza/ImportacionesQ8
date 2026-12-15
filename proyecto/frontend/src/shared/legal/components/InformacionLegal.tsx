import { AVISOS_MODULO, type ModuloLegal } from "@shared/legal/avisos";
import { EMPRESA } from "@shared/legal/empresa";
import type { LegalPage } from "@shared/legal/types";

// Los botones traen su propio tamaño de letra: aquí siguen el del párrafo.
const enlace = "[font-size:inherit] font-medium text-primary underline-offset-2 hover:underline dark:text-accent";

/** «Lo que debes saber»: el resumen de los Términos que aplica a un producto de la suite. */
export function LoQueDebesSaber({ modulo, onPolicy, className = "" }: {
  modulo: ModuloLegal;
  onPolicy: (page: LegalPage) => void;
  className?: string;
}) {
  return (
    <section aria-labelledby="lo-que-debes-saber" className={className}>
      <h2 id="lo-que-debes-saber" className="text-2xl font-bold tracking-tight">Lo que debes saber</h2>
      <dl className="mt-6 grid gap-x-10 sm:grid-cols-2">
        {AVISOS_MODULO[modulo].map((punto) => (
          <div key={punto.titulo} className="border-t border-border py-5">
            <dt className="text-sm font-semibold">{punto.titulo}</dt>
            <dd className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{punto.texto}</dd>
          </div>
        ))}
      </dl>
      <p className="border-t border-border pt-5 text-sm text-muted-foreground">
        Es un resumen. El texto completo está en los{" "}
        <button type="button" onClick={() => onPolicy("terms")} className={enlace}>Términos y Condiciones</button>.
      </p>
    </section>
  );
}

/** Identificación del prestador, obligatoria en el sitio (Ley 1480 de 2011, art. 50). */
export function DatosEmpresa({ className = "" }: { className?: string }) {
  return (
    <p className={`text-xs leading-relaxed ${className}`}>
      <span className="font-semibold">{EMPRESA.razonSocial}</span> · NIT {EMPRESA.nit} · {EMPRESA.domicilio}
      <br />
      <a href={`tel:${EMPRESA.telefono.replace(/\s/g, "")}`} className="hover:underline">{EMPRESA.telefono}</a> (también WhatsApp) ·{" "}
      <a href={`mailto:${EMPRESA.correo}`} className="hover:underline">{EMPRESA.correo}</a>
    </p>
  );
}

/** Enlaces a los documentos legales para los pies de página, en el mismo orden en todo el sitio. */
export const ENLACES_LEGALES: { page: LegalPage; label: string }[] = [
  { page: "terms", label: "Términos y condiciones" },
  { page: "data", label: "Política de tratamiento de datos" },
  { page: "cookies", label: "Política de cookies" },
  { page: "payments", label: "Pagos y reembolsos" },
];

/**
 * Aviso de privacidad junto a un formulario: quién recibe los datos, para qué y
 * cómo ejercer los derechos (Política de datos, numerales 15 y 16).
 */
export function AvisoPrivacidad({ finalidad, onPolicy, className = "" }: {
  /** Completa «usa estos datos para…». */
  finalidad: string;
  onPolicy: () => void;
  className?: string;
}) {
  return (
    <p className={`text-xs leading-relaxed text-muted-foreground ${className}`}>
      {EMPRESA.razonSocial} usa estos datos para {finalidad}. Puedes consultarlos, corregirlos o pedir que se borren en{" "}
      <a href={`mailto:${EMPRESA.correo}`} className={enlace}>{EMPRESA.correo}</a>. Más en la{" "}
      <button type="button" onClick={onPolicy} className={enlace}>Política de tratamiento de datos</button>.
    </p>
  );
}
