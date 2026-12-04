import { useState } from "react";
import { clsx } from "clsx";
import { FileText, Landmark, Pencil, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { abrirArchivoEnPestana } from "@/utils/abrir-archivo";
import { flujoService } from "@apps/importaciones/flujo/servicio";
import { useAccion, useCuentaRegistrada, useMiCuenta } from "@apps/importaciones/flujo/useFlujo";
import { SubirArchivo, type ArchivoFlujo } from "@apps/importaciones/flujo/componentes/SubirArchivo";
import { fecha, fechaHora, fechaLimite, mensajeError, numero, pesos } from "@apps/importaciones/flujo/formato";
import type { Comision, CuentaRegistrada, EstadoComision, FraccionComision, Tramo } from "@apps/importaciones/flujo/tipos";
import {
  Aviso, Bloque, Boton, CLASE_AREA, CLASE_CAMPO, Campo, Cargando, Dialogo, Encabezado, ErrorCarga,
} from "@apps/importaciones/flujo/pantallas/importadora/comunes";

/** I5 Mi cuenta con Zarpi: comisión por Operación y Cuenta Registrada. */
export interface MiCuentaZarpiProps {
  onOperacion: (ordenId: string) => void;
}

const ESTADO_COMISION: Record<EstadoComision, { texto: string; clase: string }> = {
  pendiente: { texto: "Pendiente", clase: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" },
  vencida: { texto: "Vencida", clase: "bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300" },
  en_revision: { texto: "En revisión", clase: "bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300" },
  pagada: { texto: "Pagada", clase: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300" },
};

function Etiqueta({ texto, clase }: { texto: string; clase: string }) {
  return <span className={clsx("inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium", clase)}>{texto}</span>;
}

const pct = (v: number) => `${numero(v)} %`;

/** «5 % de los primeros $20.000.000 · 3 % de $20.000.000 a $100.000.000 · 2 % sobre $100.000.000». */
function textoTramos(tramos: Tramo[]): string {
  let desde = 0;
  return tramos
    .map((t, i) => {
      const parte =
        t.hasta === null
          ? tramos.length === 1
            ? `${pct(t.porcentaje)} sobre todo el valor`
            : `${pct(t.porcentaje)} sobre ${pesos(desde)}`
          : i === 0
            ? `${pct(t.porcentaje)} de los primeros ${pesos(t.hasta)}`
            : `${pct(t.porcentaje)} de ${pesos(desde)} a ${pesos(t.hasta)}`;
      if (t.hasta !== null) desde = t.hasta;
      return parte;
    })
    .join(" · ");
}

function EstadoFraccion({ f }: { f: FraccionComision }) {
  if (f.estado === "pagada") return <span className="text-emerald-700 dark:text-emerald-300">Pagada el {fecha(f.pagada_en)}</span>;
  if (f.estado === "por_causar") return <span className="text-muted-foreground">Por causar: cuando el comprador confirme este pago</span>;
  if (f.vencida) return <span className="font-medium text-red-700 dark:text-red-300">Vencida desde el {fechaLimite(f.vence_en).replace(", fin del día", "")}</span>;
  return <span className="text-foreground">Por pagar · vence el {fechaLimite(f.vence_en)}</span>;
}

function TarjetaComision({ c, onOperacion, onObjetar }: { c: Comision; onOperacion: (id: string) => void; onObjetar: () => void }) {
  const estado = ESTADO_COMISION[c.estado] ?? { texto: c.estado, clase: "bg-muted text-muted-foreground" };
  return (
    <Bloque className={clsx(c.estado === "vencida" && "border-red-300 dark:border-red-500/50")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <button type="button" onClick={() => onOperacion(c.orden_id)} className="text-sm font-semibold text-foreground underline-offset-2 hover:underline">
            Operación {c.codigo_operacion}
          </button>
          <p className="text-sm text-muted-foreground">{c.producto || "Producto"}</p>
        </div>
        <Etiqueta {...estado} />
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <p className="text-xs text-muted-foreground">Valor Base (subtotal sin IVA de la propuesta aceptada)</p>
          <p className="text-sm font-medium text-foreground">{pesos(c.valor_base_cop)}</p>
          <ul className="mt-2 space-y-0.5 text-sm text-muted-foreground">
            {c.detalle.map((d, i) => (
              <li key={i} className="tabular-nums">
                {pct(d.porcentaje)} de {pesos(d.base)} = <span className="text-foreground">{pesos(d.valor)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="sm:text-right">
          <p className="text-xs text-muted-foreground">Comisión</p>
          <p className="text-lg font-semibold text-foreground tabular-nums">{pesos(c.comision_cop)} + IVA</p>
          <p className="text-xs text-muted-foreground tabular-nums">
            IVA {pct(c.iva_pct)}: {pesos(c.iva_cop)} · con IVA {pesos(c.comision_cop + c.iva_cop)}
          </p>
        </div>
      </div>

      {c.fracciones.length > 0 && (
        <div className="mt-4 border-t border-border pt-3">
          <p className="text-xs font-medium text-muted-foreground">Fracciones (en la misma proporción en que te paga el comprador)</p>
          <ul className="mt-2 divide-y divide-border">
            {c.fracciones.map((f) => (
              <li
                key={f.id}
                className={clsx(
                  "flex flex-col gap-0.5 py-2 text-sm sm:flex-row sm:items-center sm:justify-between sm:gap-3",
                  f.vencida && "-mx-2 rounded-lg bg-red-50 px-2 dark:bg-red-500/10",
                )}
              >
                <span className="min-w-0 text-foreground">
                  {f.nombre} · {pct(f.porcentaje)} · <span className="tabular-nums">{pesos(f.monto_cop)} + IVA</span>
                </span>
                <span className="text-xs sm:text-right">
                  <EstadoFraccion f={f} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {c.estado === "en_revision" ? (
        <div className="mt-3 rounded-lg bg-muted/60 p-3 text-sm">
          <p className="font-medium text-foreground">La estamos revisando</p>
          {c.objecion && <p className="mt-0.5 text-muted-foreground">Tu objeción: «{c.objecion}»</p>}
          <p className="mt-0.5 text-xs text-muted-foreground">
            Te respondemos a más tardar el {fechaLimite(c.limite_revision_en)}. Mientras tanto, no bloquea tus Conexiones.
          </p>
        </div>
      ) : (
        c.estado !== "pagada" && (
          <div className="mt-3 flex justify-end">
            <Boton tamaño="sm" variante="suave" onClick={onObjetar}>Objetar</Boton>
          </div>
        )
      )}
    </Bloque>
  );
}

// ---------- Cuenta Registrada ----------

function CuentaRegistradaSeccion() {
  const { data: cuenta, isLoading, error, refetch } = useCuentaRegistrada();
  const [editando, setEditando] = useState(false);
  const [banco, setBanco] = useState("");
  const [titular, setTitular] = useState("");
  const [tipo, setTipo] = useState<"ahorros" | "corriente">("ahorros");
  const [numeroCuenta, setNumeroCuenta] = useState("");
  const [certificacion, setCertificacion] = useState<ArchivoFlujo | null>(null);

  const guardar = useAccion(flujoService.guardarCuentaRegistrada, () => {
    toast.success("Cuenta guardada. Queda pendiente de verificación.");
    setEditando(false);
  });

  function empezar(c: CuentaRegistrada | null | undefined) {
    setBanco(c?.banco ?? "");
    setTitular(c?.titular ?? "");
    setTipo(c?.tipo_cuenta ?? "ahorros");
    setNumeroCuenta("");
    setCertificacion(null);
    setEditando(true);
  }

  const digitos = numeroCuenta.replace(/\D/g, "");
  const falta: string[] = [];
  if (banco.trim().length < 2) falta.push("banco");
  if (titular.trim().length < 2) falta.push("titular");
  if (digitos.length < 6) falta.push("número de cuenta");
  if (!certificacion) falta.push("certificación bancaria");

  return (
    <Bloque
      titulo={
        <span className="flex items-center gap-2">
          <Landmark className="h-4 w-4" /> Cuenta Registrada
        </span>
      }
      descripcion="La cuenta a la que te pagan los compradores. Se muestra en cada Conexión."
      accion={
        !editando &&
        !isLoading &&
        !error && (
          <Boton tamaño="sm" icono={cuenta ? <Pencil className="h-3.5 w-3.5" /> : undefined} onClick={() => empezar(cuenta)}>
            {cuenta ? "Cambiar cuenta" : "Registrar cuenta"}
          </Boton>
        )
      }
    >
      {isLoading ? (
        <Cargando />
      ) : error ? (
        <ErrorCarga error={error} onReintentar={() => void refetch()} />
      ) : editando ? (
        <form
          className="space-y-4"
          onSubmit={(ev) => {
            ev.preventDefault();
            if (falta.length || !certificacion) return;
            guardar.mutate(
              { banco: banco.trim(), titular: titular.trim(), tipo_cuenta: tipo, numero: digitos, certificacion_url: certificacion.url },
              { onError: (err) => toast.error(mensajeError(err)) },
            );
          }}
        >
          <Aviso tono="atencion">
            {cuenta
              ? "Al cambiarla, queda pendiente de verificación hasta que el equipo de Zarpi revise la certificación bancaria."
              : "Queda pendiente de verificación hasta que el equipo de Zarpi revise la certificación bancaria."}{" "}
            Un cambio de cuenta nunca se hace por chat.
          </Aviso>
          <div className="grid gap-4 sm:grid-cols-2">
            <Campo etiqueta="Banco">
              <input type="text" maxLength={80} className={CLASE_CAMPO} value={banco} onChange={(e) => setBanco(e.target.value)} />
            </Campo>
            <Campo etiqueta="Titular" ayuda="Igual que en la certificación bancaria.">
              <input type="text" maxLength={120} className={CLASE_CAMPO} value={titular} onChange={(e) => setTitular(e.target.value)} />
            </Campo>
            <Campo etiqueta="Tipo de cuenta">
              <select className={CLASE_CAMPO} value={tipo} onChange={(e) => setTipo(e.target.value as "ahorros" | "corriente")}>
                <option value="ahorros">Ahorros</option>
                <option value="corriente">Corriente</option>
              </select>
            </Campo>
            <Campo etiqueta="Número de cuenta">
              <input type="text" inputMode="numeric" autoComplete="off" maxLength={30} className={CLASE_CAMPO} value={numeroCuenta} onChange={(e) => setNumeroCuenta(e.target.value)} />
            </Campo>
          </div>
          <div className="space-y-1.5">
            <p className="text-sm font-medium text-foreground">Certificación bancaria</p>
            <div className="flex flex-wrap items-center gap-2">
              <SubirArchivo
                etiqueta={certificacion ? "Cambiar archivo" : "Adjuntar certificación"}
                acepta="application/pdf,image/jpeg,image/png,image/webp"
                onSubido={(archivos) => setCertificacion(archivos[0] ?? null)}
              />
              {certificacion && (
                <span className="flex min-w-0 items-center gap-1.5 text-sm text-foreground">
                  <FileText className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                  <span className="truncate">{certificacion.nombre}</span>
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground">PDF o imagen.</p>
          </div>
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:items-center sm:justify-end">
            {falta.length > 0 && <p className="text-xs text-muted-foreground sm:mr-auto">Falta: {falta.join(", ")}.</p>}
            <Boton variante="suave" onClick={() => setEditando(false)} disabled={guardar.isPending}>Cancelar</Boton>
            <Boton type="submit" variante="principal" disabled={falta.length > 0} cargando={guardar.isPending}>Guardar cuenta</Boton>
          </div>
        </form>
      ) : !cuenta ? (
        <p className="text-sm text-muted-foreground">
          Aún no registras la cuenta a la que te pagan los compradores. Regístrala antes de tu primera Conexión.
        </p>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            {cuenta.verificada ? (
              <Etiqueta texto="Verificada" clase="bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300" />
            ) : (
              <Etiqueta texto="Pendiente de verificación" clase="bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" />
            )}
            {cuenta.verificada && cuenta.verificada_en && <span className="text-xs text-muted-foreground">desde el {fecha(cuenta.verificada_en)}</span>}
          </div>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <dt className="text-xs text-muted-foreground">Banco</dt>
              <dd className="text-sm text-foreground">{cuenta.banco}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Titular</dt>
              <dd className="text-sm text-foreground">{cuenta.titular}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Tipo</dt>
              <dd className="text-sm text-foreground">{cuenta.tipo_cuenta === "corriente" ? "Corriente" : "Ahorros"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Número</dt>
              <dd className="text-sm tabular-nums text-foreground">{cuenta.terminacion ? `•••• ${cuenta.terminacion}` : "—"}</dd>
            </div>
          </dl>
          <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
            {cuenta.certificacion_url && (
              <button
                type="button"
                className="inline-flex items-center gap-1 text-foreground underline underline-offset-2"
                onClick={async () => {
                  const r = await abrirArchivoEnPestana(cuenta.certificacion_url, "Certificación bancaria");
                  if (!r.ok) toast.error(r.motivo ?? "No se pudo abrir el archivo");
                }}
              >
                <FileText className="h-3.5 w-3.5" /> Ver certificación bancaria
              </button>
            )}
            {cuenta.actualizada_en && <span>Actualizada el {fechaHora(cuenta.actualizada_en)}</span>}
          </div>
          {!cuenta.verificada && (
            <p className="text-xs text-muted-foreground">El equipo de Zarpi está revisando la certificación. Te avisamos cuando quede verificada.</p>
          )}
        </div>
      )}
    </Bloque>
  );
}

// ---------- Pantalla ----------

const MIN_OBJECION = 10;

export function MiCuentaZarpi({ onOperacion }: MiCuentaZarpiProps) {
  const { data, isLoading, error, refetch } = useMiCuenta();
  const [objetando, setObjetando] = useState<Comision | null>(null);
  const [motivo, setMotivo] = useState("");
  const [soporte, setSoporte] = useState<ArchivoFlujo | null>(null);

  const objetar = useAccion(
    ({ id, texto, url }: { id: string; texto: string; url?: string }) => flujoService.objetarComision(id, texto, url),
    () => {
      toast.success("Recibimos tu objeción. La revisamos en máximo 5 días hábiles.");
      cerrar();
    },
  );

  function cerrar() {
    setObjetando(null);
    setMotivo("");
    setSoporte(null);
  }

  const corto = motivo.trim().length < MIN_OBJECION;

  return (
    <div className="space-y-4">
      <Encabezado titulo="Mi cuenta con Zarpi" descripcion="Cotizar no cuesta; Zarpi cobra una comisión solo cuando cierras una venta." />

      {isLoading ? (
        <Cargando />
      ) : error || !data ? (
        <ErrorCarga error={error} onReintentar={() => void refetch()} />
      ) : !data.activa ? (
        <Aviso tono="info" titulo="La comisión está en pausa">
          Por ahora Zarpi no te cobra comisión por tus ventas.
        </Aviso>
      ) : (
        <>
          {data.bloquea_conexiones && (
            <Aviso tono="peligro" titulo="Tienes una fracción vencida: no puedes confirmar nuevas Conexiones hasta pagarla" />
          )}

          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
            <Bloque>
              <p className="text-xs text-muted-foreground">Total por pagar</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums text-foreground">{pesos(data.total_por_pagar_cop)} + IVA</p>
              <p className="mt-1 text-xs text-muted-foreground">Cada fracción se paga dentro de los 2 días hábiles siguientes a que el comprador confirme su pago.</p>
            </Bloque>
            <Bloque>
              <p className="text-xs text-muted-foreground">Cómo se calcula</p>
              <p className="mt-1 text-sm text-foreground">
                Comisión por tramos sobre el Valor Base (subtotal sin IVA de la propuesta aceptada): cada tramo cobra su porcentaje solo sobre la parte del valor que cae en él.
              </p>
              <p className="mt-1 text-sm text-muted-foreground">{textoTramos(data.configuracion.tramos)} · más IVA del {pct(data.configuracion.iva_pct)}.</p>
            </Bloque>
          </div>

          {data.comisiones.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border px-4 py-10 text-center">
              <p className="text-sm font-medium text-foreground">Sin comisiones todavía</p>
              <p className="mt-1 text-sm text-muted-foreground">Aparecen aquí cuando confirmas una Conexión y arranca la Operación.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {data.comisiones.map((c) => (
                <TarjetaComision key={c.id} c={c} onOperacion={onOperacion} onObjetar={() => setObjetando(c)} />
              ))}
            </div>
          )}
        </>
      )}

      <CuentaRegistradaSeccion />

      <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
        <ShieldCheck className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
        El comprador no ve la comisión de Zarpi en ninguna pantalla.
      </p>

      <Dialogo
        abierto={objetando !== null}
        titulo={objetando ? `Objetar la comisión de ${objetando.codigo_operacion}` : "Objetar la comisión"}
        onCerrar={() => !objetar.isPending && cerrar()}
        pie={
          <>
            <Boton variante="suave" onClick={cerrar} disabled={objetar.isPending}>Cancelar</Boton>
            <Boton
              variante="principal"
              disabled={corto}
              cargando={objetar.isPending}
              onClick={() =>
                objetando &&
                objetar.mutate({ id: objetando.id, texto: motivo.trim(), url: soporte?.url }, { onError: (err) => toast.error(mensajeError(err)) })
              }
            >
              Enviar objeción
            </Boton>
          </>
        }
      >
        <p className="text-sm text-muted-foreground">
          Si crees que el valor no es correcto, explícanos por qué. La comisión queda en revisión máximo 5 días hábiles y, mientras tanto, no bloquea tus Conexiones.
        </p>
        <label className="flex flex-col gap-1.5">
          <span className="text-sm font-medium text-foreground">Motivo</span>
          <textarea className={CLASE_AREA} maxLength={2000} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          <span className="text-xs text-muted-foreground">
            {corto ? `Escribe al menos ${MIN_OBJECION} caracteres (llevas ${motivo.trim().length}).` : "Listo para enviar."}
          </span>
        </label>
        <div className="space-y-1.5">
          <p className="text-sm font-medium text-foreground">
            Soporte <span className="font-normal text-muted-foreground">(opcional)</span>
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <SubirArchivo etiqueta={soporte ? "Cambiar archivo" : "Adjuntar soporte"} onSubido={(a) => setSoporte(a[0] ?? null)} />
            {soporte && <span className="truncate text-sm text-foreground">{soporte.nombre}</span>}
          </div>
        </div>
      </Dialogo>
    </div>
  );
}
