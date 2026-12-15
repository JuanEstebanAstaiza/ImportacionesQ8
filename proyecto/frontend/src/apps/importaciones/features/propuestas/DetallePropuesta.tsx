import type { ReactNode } from "react";
import { Check, ClipboardCheck, CreditCard, MapPin, Minus, Package } from "lucide-react";

import type { BackendPropuesta } from "@/services/business.service";
import { Card } from "@shared/ui/design-system";
import {
  estaVencida, etapasDePago, fechaCorta, formaPago, incluyeYNo, leerPropuesta, lineasCondiciones, pagosDe, pesos,
  resumenEmpaque, resumenEntrega, textoRegistros, textoTiempo,
} from "./calculo";
import { entregaDePropuesta, leerCondicionesPropuesta } from "./presentacion";

/**
 * Lo que el comprador lee de una propuesta, en orden: resumen, entrega y plazo,
 * pagos, empaque y qué incluye. Los totales y los botones los pone la pantalla.
 * Las propuestas del formato anterior muestran solo lo que traen.
 */

function Bloque({ titulo, icono, children }: { titulo: string; icono: ReactNode; children: ReactNode }) {
  return (
    <Card padding="md">
      <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold">
        <span className="text-primary dark:text-accent [&>svg]:h-4 [&>svg]:w-4">{icono}</span>{titulo}
      </h2>
      <div className="space-y-2 text-sm leading-relaxed">{children}</div>
    </Card>
  );
}

function Dato({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{titulo}</dt>
      <dd className="mt-0.5 text-sm font-semibold">{children}</dd>
    </div>
  );
}

export function TotalesPropuesta({ propuesta }: { propuesta: BackendPropuesta }) {
  const d = leerPropuesta(propuesta.condiciones_adicionales);
  if (!d) {
    return (
      <>
        <p className="text-2xl font-bold tracking-tight">USD {propuesta.precio_ofrecido_usd.toLocaleString("es-CO")}</p>
        <p className="text-xs text-muted-foreground">Precio en su moneda original, sin conversión a pesos.</p>
      </>
    );
  }
  const t = d.totales;
  const fila = (nombre: string, valor: string) => (
    <div className="flex justify-between gap-3"><dt className="text-muted-foreground">{nombre}</dt><dd className="font-medium">{valor}</dd></div>
  );
  return (
    <>
      <p className="text-3xl font-bold tracking-tight">{pesos(t.total_cop)}</p>
      <p className="text-xs text-muted-foreground">Total en pesos, IVA incluido</p>
      <p className="mt-1 text-sm"><strong>{pesos(t.unitario_cop)}</strong> <span className="text-muted-foreground">por unidad, con IVA</span></p>
      <dl className="mt-3 space-y-1.5 border-t border-border pt-3 text-sm">
        {fila("Subtotal", pesos(t.subtotal_cop))}
        {/* Las propuestas anteriores al desglose no registran el IVA: no se pinta «$0». */}
        {t.unitario_sin_iva_cop != null && fila(`IVA ${d.formulario.iva_pct} %`, pesos(t.iva_cop))}
        {t.unitario_sin_iva_cop != null && fila("Por unidad sin IVA", pesos(t.unitario_sin_iva_cop))}
        {fila(estaVencida(d) ? "Venció el" : "Válida hasta", fechaCorta(d.vigencia_hasta))}
      </dl>
    </>
  );
}

export function DetallePropuesta({ propuesta, empresa }: { propuesta: BackendPropuesta; empresa: string }) {
  const d = leerPropuesta(propuesta.condiciones_adicionales);
  const entrega = entregaDePropuesta(propuesta);

  if (!d) {
    const libre = leerCondicionesPropuesta(propuesta.condiciones_adicionales);
    return (
      <Bloque titulo="Entrega y plazo" icono={<MapPin />}>
        <p>{entrega.larga}</p>
        <p>{propuesta.tiempo_estimado_entrega}</p>
        {[libre.descripcion, libre.ventajas, libre.detalles.join(" · ")].filter(Boolean).map((linea) => (
          <p key={linea} className="whitespace-pre-line text-muted-foreground">{linea}</p>
        ))}
      </Bloque>
    );
  }

  const f = d.formulario;
  const empaque = resumenEmpaque(d);
  const pagos = pagosDe(d);
  const { incluye, noIncluye } = incluyeYNo(d);

  return (
    <div className="space-y-4">
      <Card padding="md">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
          <Dato titulo="Entrega">{entrega.corta}</Dato>
          <Dato titulo="Plazo">{f.dias_min} a {f.dias_max} días</Dato>
          <Dato titulo={estaVencida(d) ? "Venció el" : "Válida hasta"}>{fechaCorta(d.vigencia_hasta)}</Dato>
          <Dato titulo="Pagos">{etapasDePago(d)}</Dato>
        </dl>
      </Card>

      <Bloque titulo="Entrega y plazo" icono={<MapPin />}>
        <p>{resumenEntrega(f)}</p>
        <p>{textoTiempo(f)}.</p>
        {f.entrega_modo === "cliente" && f.bodega_direccion && <p className="text-muted-foreground">Bodega: {f.bodega_direccion}, {f.bodega_ciudad}.</p>}
        {f.descargue && <p className="text-muted-foreground">Descargue: {f.descargue}</p>}
        {(f.responsable_operativo || f.agencia) && (
          <p className="text-muted-foreground">
            {[f.responsable_operativo && `Responsable operativo: ${f.responsable_operativo}`, f.agencia && `Agencia: ${f.agencia}`].filter(Boolean).join(" · ")}
          </p>
        )}
      </Bloque>

      <Bloque titulo={pagos.length > 0 ? "Pagos por etapas" : "Pagos"} icono={<CreditCard />}>
        {pagos.length > 0 ? (
          <ol className="divide-y divide-border/60">
            {pagos.map((pago, i) => (
              <li key={i} className="flex items-start justify-between gap-4 py-2 first:pt-0 last:pb-0">
                <span className="min-w-0">
                  <span className="block font-medium">{i + 1}. {pago.nombre} · {pago.porcentaje}</span>
                  <span className="block text-xs text-muted-foreground">{pago.cuando}. {pago.condicion}</span>
                </span>
                <span className="flex-shrink-0 font-semibold">{pesos(pago.monto)}</span>
              </li>
            ))}
          </ol>
        ) : <p>{formaPago(d.condiciones.forma_pago)}.</p>}
        <p className="text-xs text-muted-foreground">
          Le pagas directo a la cuenta registrada de la importadora, que ves en la operación. Zarpi no recibe el dinero de la mercancía.
        </p>
      </Bloque>

      {empaque && (
        <Bloque titulo="Empaque y volumen" icono={<Package />}>
          <p className="font-semibold">{empaque.total}</p>
          <p className="text-muted-foreground">{empaque.caja}.</p>
          {empaque.minimo && <p>El proveedor vende desde {empaque.minimo}.</p>}
        </Bloque>
      )}

      <Bloque titulo="Qué incluye" icono={<ClipboardCheck />}>
        <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          <div>
            <p className="mb-1 text-xs text-muted-foreground">Incluye</p>
            <ul className="space-y-1">
              {incluye.map((x) => <li key={x} className="flex items-start gap-2"><Check className="mt-1 h-3.5 w-3.5 flex-shrink-0 text-emerald-600 dark:text-emerald-400" />{mayuscula(x)}</li>)}
            </ul>
          </div>
          {noIncluye.length > 0 && (
            <div>
              <p className="mb-1 text-xs text-muted-foreground">No incluye</p>
              <ul className="space-y-1">
                {noIncluye.map((x) => <li key={x} className="flex items-start gap-2"><Minus className="mt-1 h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" />{mayuscula(x)}</li>)}
              </ul>
            </div>
          )}
        </div>
        <p><span className="text-xs text-muted-foreground">Registros y permisos</span><br />{textoRegistros(f)}</p>
        {f.nota && <p className="rounded-lg bg-muted/50 px-3 py-2"><span className="block text-xs text-muted-foreground">Nota de la importadora</span>{f.nota}</p>}
        <details className="text-sm">
          <summary className="cursor-pointer text-xs font-semibold text-primary dark:text-accent">Condiciones: cancelación, faltantes, tolerancia y documentos</summary>
          <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
            {/* La primera línea es la forma de pago, que ya está en su bloque. */}
            {lineasCondiciones(d.condiciones, empresa).slice(1).map((linea) => <li key={linea}>{linea}</li>)}
            <li>Precio cerrado: solo puede cambiar hasta un {d.variacion_maxima_pct} % por los supuestos de esta propuesta y con tu aprobación.</li>
          </ul>
        </details>
      </Bloque>
    </div>
  );
}

function mayuscula(texto: string): string {
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}
