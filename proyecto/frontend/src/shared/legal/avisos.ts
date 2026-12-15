/**
 * Lo que hay que saber antes de usar cada producto de Zarpi, en corto.
 *
 * Son resúmenes de los Términos y Condiciones (el numeral está al lado de cada
 * grupo). Si cambian los Términos, hay que revisar estas frases.
 */
export type ModuloLegal = "importaciones" | "liquidaciones" | "marketplace" | "maquilas";

export type PuntoLegal = { titulo: string; texto: string };

const VERIFICADA = (aQuien: string, palabra = "verificada"): PuntoLegal => ({
  titulo: `Qué significa «${palabra}»`,
  // Numeral 10.
  texto: `Zarpi revisó los documentos que le pidió ${aQuien}, en una fecha determinada. No certifica su solvencia ni garantiza el resultado del negocio.`,
});

const RECLAMOS = (quien: string): PuntoLegal => ({
  titulo: "Si algo sale mal",
  // Numerales 28 y 44.
  texto: `Responde ${quien}. Zarpi recibe tu reclamo, le da un número de radicado, lo traslada y le hace seguimiento. También puedes acudir a la Superintendencia de Industria y Comercio.`,
});

export const AVISOS_MODULO: Record<ModuloLegal, PuntoLegal[]> = {
  // Numerales 2.2.a, 11, 20, 21, 25 y 26.
  importaciones: [
    {
      titulo: "Quién te vende",
      texto: "La empresa importadora que eliges. Compra en el exterior, importa y nacionaliza a su nombre, y te vende en Colombia con factura electrónica. Tú no figuras como importador.",
    },
    {
      titulo: "Qué hace Zarpi",
      texto: "Conecta, ordena la información y guarda la evidencia de cada etapa. No compra, no importa, no transporta ni vende la mercancía.",
    },
    {
      titulo: "A quién le pagas",
      texto: "A la importadora, en pesos colombianos y solo a la cuenta registrada que ves en la plataforma. Zarpi no recibe ese dinero. Si te piden pagar a otra cuenta, no pagues y avísanos.",
    },
    {
      titulo: "El precio acordado",
      texto: "Es cerrado para lo que describe la propuesta. Solo cambia por un supuesto que ya estaba escrito, con soportes, y si tú lo aceptas.",
    },
    VERIFICADA("a la empresa"),
    {
      titulo: "Si llega incompleto o dañado",
      texto: "Tienes mínimo tres días hábiles para reportar lo que se ve a simple vista. Responde la importadora; Zarpi recibe el reclamo, se lo traslada y le hace seguimiento. También puedes acudir a la Superintendencia de Industria y Comercio.",
    },
  ],
  // Numerales 2.2.b, 8.4, 8.7 y 36.2.
  liquidaciones: [
    {
      titulo: "Quién te vende",
      texto: "El vendedor que publica el lote. Responde por su origen, estado, cantidad, disponibilidad y precio, te factura y te lo entrega.",
    },
    {
      titulo: "Qué hace Zarpi",
      texto: "Publica el lote, guarda el registro y conecta a las partes. No es dueño de la mercancía, no la almacena ni la despacha.",
    },
    {
      titulo: "A quién le pagas",
      texto: "Directamente al vendedor. Zarpi no recibe, guarda ni transfiere ese dinero.",
    },
    {
      titulo: "Qué es una liquidación",
      texto: "Mercancía que ya está en Colombia y se vende con un precio especial. No quiere decir que esté usada o defectuosa: revisa el estado que declara el vendedor.",
    },
    VERIFICADA("al vendedor", "verificado"),
    RECLAMOS("el vendedor del lote"),
  ],
  // Numerales 2.2.c, 8.4, 8.7 y 36.2 («Zarpi Mayorista»).
  marketplace: [
    {
      titulo: "Quién te vende",
      texto: "El importador, distribuidor o mayorista que publica el producto. Responde por el inventario, la calidad, la factura, la entrega y las garantías.",
    },
    {
      titulo: "Qué hace Zarpi",
      texto: "Publica las ofertas y conecta a las partes. No es dueño de la mercancía, no la almacena ni la despacha.",
    },
    {
      titulo: "A quién le pagas",
      texto: "Directamente al vendedor. Zarpi no recibe, guarda ni transfiere ese dinero.",
    },
    {
      titulo: "Para quién es",
      texto: "Para tiendas, comerciantes y revendedores que compran por volumen. No es venta por unidad ni despacho al consumidor final.",
    },
    VERIFICADA("al vendedor", "verificado"),
    RECLAMOS("el vendedor"),
  ],
  // Numerales 2.2.d, 8.4, 8.7, 36.2 y 40.4.
  maquilas: [
    {
      titulo: "Quién fabrica",
      texto: "La maquila que eliges. Responde por la fabricación, la calidad, los permisos, la factura y la entrega, según la ficha técnica y la muestra aprobada.",
    },
    {
      titulo: "Qué hace Zarpi",
      texto: "Conecta marcas con maquilas y guarda el registro del pedido. No diseña, no fabrica, no certifica ni entrega productos.",
    },
    {
      titulo: "A quién le pagas",
      texto: "Directamente a la maquila. Zarpi no recibe, guarda ni transfiere ese dinero.",
    },
    {
      titulo: "Tu marca y tus fichas",
      texto: "Siguen siendo tuyas. La maquila solo puede usarlas para cotizar y fabricar tu pedido. Si la información es confidencial, pueden firmar un acuerdo antes de compartirla completa.",
    },
    VERIFICADA("a la maquila"),
    RECLAMOS("la maquila"),
  ],
};
