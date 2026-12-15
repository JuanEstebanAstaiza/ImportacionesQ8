import { EMPRESA, VERSIONES } from "@shared/legal/empresa";
import cookies from "@shared/legal/textos/cookies.json";
import politicaDatos from "@shared/legal/textos/politica-datos.json";
import terminos from "@shared/legal/textos/terminos.json";
import type { LegalDocument, LegalPage, LegalSection } from "@shared/legal/types";

/*
 * Los Términos, la Política de datos y la de Cookies se generan desde los Word
 * aprobados de docs/ con scripts/textos_legales.py: no se editan a mano. Del
 * Manual de Tratamiento de Datos solo es pública su Política de Cookies.
 */

const fecha = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" });

const vigencia = (pagina: keyof typeof VERSIONES) => ({
  version: VERSIONES[pagina].version,
  vigenteDesde: fecha(VERSIONES[pagina].desde),
});

const SECCIONES_TERMINOS = terminos as LegalSection[];

const TERMINOS: LegalDocument = {
  titulo: "Términos y Condiciones de Uso de Zarpi",
  ...vigencia("terms"),
  tituloDatos: "Datos del prestador del servicio",
  mostrarMatricula: true,
  secciones: SECCIONES_TERMINOS,
};

const POLITICA_DATOS: LegalDocument = {
  titulo: "Política de Tratamiento de Datos Personales y Privacidad",
  resumen: "Qué datos recogemos, para qué los usamos, con quién los compartimos y cómo ejercer tus derechos.",
  ...vigencia("data"),
  tituloDatos: "Datos del responsable",
  secciones: politicaDatos as LegalSection[],
};

const POLITICA_COOKIES: LegalDocument = {
  titulo: "Política de Cookies, Almacenamiento Local y Tecnologías Similares",
  resumen: "Qué guarda Zarpi en tu navegador, para qué y cómo borrarlo.",
  ...vigencia("cookies"),
  tituloDatos: "Datos del responsable",
  secciones: cookies as LegalSection[],
};

// ─────────────────────────────────────────────────────────────────────────────
// POLÍTICA DE PAGOS, CANCELACIONES Y REEMBOLSOS
// ─────────────────────────────────────────────────────────────────────────────
// Lo que Zarpi cobra y cómo se devuelve es la Parte IV de los Términos (numerales
// 30 a 35): se muestra ese mismo texto para que los dos documentos no se
// contradigan. El alcance, los reembolsos y cómo pedirlos vienen del documento
// de pagos.
const PARTE_PAGOS = SECCIONES_TERMINOS.slice(29, 35).map(({ titulo, bloques }) => ({ titulo, bloques }));

const POLITICA_PAGOS: LegalDocument = {
  titulo: "Política de Pagos, Cancelaciones y Reembolsos",
  resumen: "Qué cobra Zarpi, cómo se paga con ePayco y cuándo procede el retracto, la reversión o el reembolso.",
  ...vigencia("payments"),
  tituloDatos: "Datos del prestador del servicio",
  secciones: [
    {
      titulo: "Alcance",
      bloques: [
        `Esta política aplica a los pagos que los usuarios hacen a ${EMPRESA.razonSocial} (NIT ${EMPRESA.nit}) por los servicios de la Plataforma Zarpi.`,
        "No aplica al pago de la mercancía ni de los demás conceptos de cada operación, que el solicitante acuerda y paga directamente a la empresa importadora. Zarpi no recibe esos dineros, así que las devoluciones, garantías y reclamos sobre ellos se dirigen a la empresa importadora, sin perjuicio del acompañamiento que Zarpi presta a través del reporte de problemas.",
      ],
    },
    ...PARTE_PAGOS,
    {
      titulo: "Cancelaciones y reembolsos",
      bloques: [
        [
          "Error atribuible a Zarpi: si un pago se cobró dos veces, por un valor distinto al informado o por un servicio que no se activó, Zarpi devolverá la diferencia o la totalidad del pago.",
          "Error de una empresa importadora: si una solicitud pagada debe cancelarse y volver a crearse por un error que Zarpi determine atribuible a la empresa, la nueva solicitud no tendrá costo para el solicitante.",
          "Solicitudes sin propuestas: una solicitud que no recibe propuestas no da lugar a reembolso automático, porque el servicio consiste en publicarla y distribuirla a las empresas. Zarpi puede, a su criterio, conceder una nueva solicitud sin costo.",
        ],
        "Los reembolsos se hacen por el mismo medio de pago cuando es posible, o por transferencia a una cuenta bancaria a nombre del titular del pago, y se tramitan dentro de los treinta (30) días calendario siguientes a su aprobación. El tiempo en que el dinero se ve reflejado depende de la entidad financiera.",
      ],
    },
    {
      titulo: "Cómo solicitarlo",
      bloques: [
        `Cualquier solicitud de retracto, reversión, cancelación o reembolso se presenta por la sección de Ayuda y Soporte de la Plataforma o al correo ${EMPRESA.correo}, con el nombre del titular, el correo de la cuenta, la referencia o fecha del pago y el motivo. Zarpi enviará una constancia de recibo y responderá dentro de los quince (15) días hábiles siguientes.`,
        "Si el usuario no queda satisfecho con la respuesta, puede acudir a la Superintendencia de Industria y Comercio (www.sic.gov.co).",
      ],
    },
  ],
};

// ─────────────────────────────────────────────────────────────────────────────
// CONDICIONES DE LOS PLANES (PROVISIONAL)
// ─────────────────────────────────────────────────────────────────────────────
// Borrador armado con lo que dice el copy v1 (zarpi-home-copy-v1.md) mientras
// llega el documento «Textos legales y de pantalla del módulo de Planes». Los
// valores, lo que incluye cada plan y los cupos NO van aquí: salen de
// Admin › Planes y se ven en la sección Planes del inicio.
const CONDICIONES_PLANES: LegalDocument = {
  titulo: "Condiciones de los planes",
  resumen: "Qué incluye un plan de acceso, cómo se paga, cuándo se activa y cuánto dura.",
  version: "Borrador",
  vigenteDesde: "pendiente de aprobación",
  tituloDatos: "Datos del prestador del servicio",
  provisional: true,
  secciones: [
    {
      titulo: "Qué es un plan de acceso",
      bloques: [
        "Zarpi funciona con planes de acceso para quienes importan. Cada plan indica su precio (más IVA), cuántas solicitudes de cotización incluye, su vigencia y lo que trae además. Los planes vigentes, su precio y los cupos disponibles se publican en la sección Planes del sitio, y el precio se conoce antes de pagar.",
        "El precio de lanzamiento se mantiene mientras haya cupos. Cuando un plan no tiene cupos, se puede dejar los datos en la lista de espera.",
      ],
    },
    {
      titulo: "Qué es una solicitud",
      bloques: [
        "Una solicitud es una publicación con producto y cantidad que llega a las empresas importadoras. Cada solicitud publicada descuenta una unidad del saldo.",
        "Si una solicitud no recibe propuestas en 72 horas, la unidad vuelve al saldo.",
        "Las solicitudes del plan se pueden usar mientras el plan esté vigente; la vigencia se cuenta desde la activación. Las que no se usen dentro de la vigencia vencen con el plan.",
      ],
    },
    {
      titulo: "Pago y activación",
      bloques: [
        "El pago se hace por transferencia a la cuenta que Zarpi indica en el formulario de inscripción, y el comprobante se carga en ese mismo formulario.",
        "Zarpi verifica el pago y activa el plan en máximo 2 horas en horario hábil. Al activarlo, envía al correo inscrito el acceso a la cuenta. Si el pago no se puede confirmar, Zarpi lo informa al mismo correo con el motivo.",
      ],
    },
    {
      titulo: "Lo que el plan no incluye",
      bloques: [
        "Zarpi es una plataforma de intermediación tecnológica. No importa, no transporta, no nacionaliza ni recibe el dinero de las operaciones. Cada operación se celebra directamente entre quien importa y la empresa importadora que elige, y se paga directamente a esa empresa.",
      ],
    },
    {
      titulo: "Retracto, cancelaciones y reembolsos",
      bloques: [
        "Pendiente de redacción. Mientras tanto aplica la Política de Pagos, Cancelaciones y Reembolsos.",
      ],
    },
  ],
};

export const DOCUMENTOS_LEGALES: Record<LegalPage, LegalDocument> = {
  terms: TERMINOS,
  data: POLITICA_DATOS,
  cookies: POLITICA_COOKIES,
  payments: POLITICA_PAGOS,
  planes: CONDICIONES_PLANES,
};
