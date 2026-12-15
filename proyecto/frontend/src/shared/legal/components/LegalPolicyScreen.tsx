import { Fragment, useEffect, type ReactNode } from "react";
import { Moon, Sun, ChevronLeft } from "lucide-react";

import { DOCUMENTOS_LEGALES } from "@shared/legal/documentos";
import { EMPRESA } from "@shared/legal/empresa";
import type { LegalBlock, LegalPage } from "@shared/legal/types";
import { useBrandTheme } from "@/hooks/useBrandTheme";
import { PublicSicLogo } from "@/components/navigation/PublicSicLogo";

type LegalPolicyScreenProps = {
  page: LegalPage;
  onBack: () => void;
  onOpen: (page: LegalPage) => void;
};

/** Nombre corto de cada documento para las pestañas. */
const ETIQUETA: Record<LegalPage, string> = {
  terms: "Términos y Condiciones",
  data: "Tratamiento de Datos",
  cookies: "Cookies",
  payments: "Pagos y Reembolsos",
  planes: "Condiciones de los planes",
};

/** Orden de las pestañas. Las condiciones de los planes solo aparecen al venir de los planes. */
const PESTANAS: LegalPage[] = ["terms", "data", "cookies", "payments"];

/** Los correos y las direcciones web del texto quedan como enlaces. */
function conEnlaces(texto: string): ReactNode[] {
  return texto.split(/(https?:\/\/[^\s)]*[^\s).,;]|[\w.-]+@[\w-]+(?:\.[\w-]+)+)/g).map((parte, i) =>
    i % 2 === 0 ? parte : (
      <a key={i} href={parte.includes("@") ? `mailto:${parte}` : parte} className="text-primary hover:underline dark:text-accent">{parte}</a>
    ),
  );
}

function Bloque({ bloque }: { bloque: LegalBlock }) {
  if (typeof bloque === "string") return <p>{conEnlaces(bloque)}</p>;
  if (Array.isArray(bloque)) {
    return (
      <ul className="list-disc space-y-2 pl-5 marker:text-primary dark:marker:text-accent">
        {bloque.map((item, i) => <li key={i}>{conEnlaces(item)}</li>)}
      </ul>
    );
  }
  if ("subtitulo" in bloque) return <h3 className="pt-3 text-sm font-semibold text-foreground">{bloque.subtitulo}</h3>;
  const [encabezado, ...filas] = bloque.tabla;
  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full text-left">
        <thead className="bg-muted text-foreground">
          <tr>{encabezado.map((celda) => <th key={celda} scope="col" className="px-4 py-2 font-semibold">{celda}</th>)}</tr>
        </thead>
        <tbody>
          {filas.map((fila, i) => (
            <tr key={i} className="border-t border-border align-top">
              {fila.map((celda, j) => <td key={j} className="break-words px-4 py-2">{conEnlaces(celda)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function idSeccion(indice: number) {
  return `seccion-${indice + 1}`;
}

export function LegalPolicyScreen({ page, onBack, onOpen }: LegalPolicyScreenProps) {
  const { dark, toggleTheme } = useBrandTheme();
  const documento = DOCUMENTOS_LEGALES[page];

  // Al cambiar de documento desde las pestañas, empezar a leerlo desde arriba.
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [page]);

  function irASeccion(indice: number) {
    document.getElementById(idSeccion(indice))?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 flex items-center justify-between bg-white px-4 py-3.5 border-b border-border z-10 sm:px-6">
        <img src={dark ? "/brand/zarpi-wordmark-acid.svg" : "/brand/zarpi-wordmark.svg"} alt="Zarpi" className="h-8 w-28 object-contain object-left" />
        <div className="flex flex-shrink-0 items-center gap-2">
            <button
              onClick={toggleTheme}
              title={dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}
              aria-label={dark ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}
              className="w-8 h-8 flex items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-primary hover:text-primary-foreground dark:hover:bg-accent dark:hover:text-accent-foreground active:bg-primary/90 dark:active:bg-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40"
            >
              {dark ? <Sun className="w-4 h-4"/> : <Moon className="w-4 h-4"/>}
            </button>
          <button
            onClick={onBack}
            className="inline-flex items-center justify-center gap-1.5 font-medium rounded-lg transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed select-none text-muted-foreground hover:text-foreground hover:bg-muted h-8 px-3 text-xs"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Volver
          </button>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-4 sm:px-6 py-10 sm:py-14">
        <nav aria-label="Documentos legales" className="flex flex-wrap gap-2 mb-10">
          {(page === "planes" ? [...PESTANAS, page] : PESTANAS).map(otro => (
            <button
              key={otro}
              onClick={() => onOpen(otro)}
              aria-current={otro === page ? "page" : undefined}
              className={
                otro === page
                  ? "min-h-8 max-w-full rounded-full bg-primary px-3 py-1 text-left text-xs font-semibold text-primary-foreground dark:bg-accent dark:text-accent-foreground"
                  : "min-h-8 max-w-full rounded-full border border-border px-3 py-1 text-left text-xs font-medium text-muted-foreground transition-colors hover:text-foreground hover:bg-muted"
              }
            >
              {ETIQUETA[otro]}
            </button>
          ))}
        </nav>

        {documento.provisional ? (
          <p role="note" className="mb-6 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
            Texto provisional, pendiente de revisión legal. Puede cambiar antes de su versión definitiva.
          </p>
        ) : null}
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">{documento.titulo}</h1>
        {documento.resumen && <p className="text-muted-foreground mt-3">{documento.resumen}</p>}
        <p className="text-xs text-muted-foreground mt-3">
          Versión {documento.version} · {documento.provisional ? "Pendiente de aprobación legal" : `Vigente desde el ${documento.vigenteDesde}`}
        </p>

        <div className="mt-8 p-5 bg-muted rounded-xl border border-border">
          <p className="text-xs font-semibold uppercase tracking-wide text-foreground mb-3">Contenido</p>
          <ol className="grid sm:grid-cols-2 gap-x-6 gap-y-1.5 text-sm">
            {documento.secciones.map((seccion, i) => (
              <Fragment key={i}>
              {seccion.parte && (
                <li className={`font-medium text-foreground sm:col-span-2 ${i ? "pt-3" : ""}`}>{seccion.parte}</li>
              )}
              <li>
                <button
                  onClick={() => irASeccion(i)}
                  className="text-left text-sm text-muted-foreground transition-colors hover:text-primary dark:hover:text-accent"
                >
                  {i + 1}. {seccion.titulo}
                </button>
              </li>
              </Fragment>
            ))}
          </ol>
        </div>

        <div className="mt-10 space-y-10 text-sm leading-relaxed text-muted-foreground">
          {documento.secciones.map((seccion, i) => (
            <section key={i} id={idSeccion(i)} className="scroll-mt-20">
              {seccion.parte && (
                <p className="mb-6 border-b border-border pb-2 text-xl font-bold tracking-tight text-foreground">{seccion.parte}</p>
              )}
              <h2 className="text-lg font-semibold text-foreground mb-3">
                {i + 1}. {seccion.titulo}
              </h2>
              <div className="space-y-3">
                {seccion.bloques.map((bloque, j) => <Bloque key={j} bloque={bloque} />)}
              </div>
            </section>
          ))}
        </div>

        <div className="mt-14 p-6 rounded-xl border border-border text-sm">
          <p className="font-semibold text-foreground mb-3">{documento.tituloDatos}</p>
          <dl className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-muted-foreground">
            <dt>Razón social</dt><dd className="text-foreground">{EMPRESA.razonSocial}</dd>
            <dt>NIT</dt><dd className="text-foreground">{EMPRESA.nit}</dd>
            {documento.mostrarMatricula && (
              <><dt>Matrícula mercantil</dt><dd className="text-foreground">{EMPRESA.matricula}, {EMPRESA.camaraComercio}</dd></>
            )}
            <dt>Domicilio</dt><dd className="text-foreground">{EMPRESA.domicilio}</dd>
            <dt>Teléfono</dt><dd className="text-foreground">{EMPRESA.telefono}</dd>
            <dt>Correo</dt>
            <dd className="min-w-0 break-all">
              <a href={`mailto:${EMPRESA.correo}`} className="text-primary dark:text-accent font-medium hover:underline">{EMPRESA.correo}</a>
            </dd>
          </dl>
        </div>
      </main>

      <footer className="flex flex-col items-center gap-3 border-t border-border py-6 text-center text-xs text-muted-foreground">
        <span>© 2026 Zarpi. Todos los derechos reservados.</span>
        <PublicSicLogo />
      </footer>
    </div>
  );
}
