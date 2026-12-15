export type LegalPage = "data" | "terms" | "payments" | "cookies" | "planes";

/**
 * Un bloque es un párrafo (texto), una lista de viñetas (arreglo de textos), un
 * subtítulo o una tabla (la primera fila es el encabezado). Basta para los
 * documentos legales y evita guardar HTML en el contenido.
 */
export type LegalBlock = string | string[] | { subtitulo: string } | { tabla: string[][] };

export interface LegalSection {
  /** Título de la parte del documento que empieza en esta sección. */
  parte?: string;
  titulo: string;
  bloques: LegalBlock[];
}

export interface LegalDocument {
  titulo: string;
  /** Una frase que resume el documento, bajo el título (los Términos no la llevan). */
  resumen?: string;
  version: string;
  vigenteDesde: string;
  /** Encabezado del cuadro final con los datos de la empresa. */
  tituloDatos: string;
  /** Los Términos incluyen la matrícula mercantil en ese cuadro. */
  mostrarMatricula?: boolean;
  /** Borrador que todavía no aprobó el abogado: se muestra con un aviso. */
  provisional?: boolean;
  secciones: LegalSection[];
}
