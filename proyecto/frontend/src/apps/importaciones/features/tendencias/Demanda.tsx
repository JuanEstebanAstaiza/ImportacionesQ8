/**
 * «Demanda» (revisión 9 dic, 52): lo que los comerciantes pidieron este mes,
 * por producto de Tendencias y por línea. Solo conteos: nunca nombres ni
 * datos del comprador. La cuenta dueña puede sumar una línea a las suyas.
 */
import { useEffect, useState, type ReactNode } from "react";
import { Loader2, MapPin, Plus } from "lucide-react";
import { toast } from "sonner";
import { tendenciasService, type DemandaTendencias, type GrupoDemanda } from "@/services/tendencias.service";
import { usePuede } from "@shared/permisos/permisos";
import { ImagenPublica, type RolTendencias } from "./piezas";

const MES = new Intl.DateTimeFormat("es-CO", { month: "long", timeZone: "America/Bogota" });

function Cifras({ grupo }: { grupo: GrupoDemanda }) {
  return (
    <div className="space-y-1 text-sm">
      <p>
        <strong>{grupo.solicitudes}</strong> {grupo.solicitudes === 1 ? "solicitud" : "solicitudes"}
        {grupo.unidades > 0 && <> · <strong>{grupo.unidades.toLocaleString("es-CO")}</strong> unidades</>}
      </p>
      {grupo.ciudades.length > 0 && (
        <p className="flex items-start gap-1 text-xs text-muted-foreground">
          <MapPin className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
          {grupo.ciudades.map((c) => `${c.ciudad} (${c.solicitudes})`).join(" · ")}
        </p>
      )}
    </div>
  );
}

export function DemandaTendencias({ puedeAgregarLineas }: { puedeAgregarLineas: boolean }) {
  const [datos, setDatos] = useState<DemandaTendencias | null>(null);
  const [error, setError] = useState("");
  const [agregando, setAgregando] = useState<string | null>(null);

  const cargar = () => tendenciasService.demanda().then(setDatos).catch((e: unknown) => setError(e instanceof Error ? e.message : "No se pudo cargar la demanda."));
  useEffect(() => { void cargar(); }, []);

  async function agregar(linea: string) {
    setAgregando(linea);
    try {
      await tendenciasService.agregarLinea(linea);
      toast.success(`${linea} quedó en tus líneas: te llegarán sus solicitudes abiertas.`);
      await cargar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo agregar la línea.");
    } finally {
      setAgregando(null);
    }
  }

  if (error) return <p role="alert" className="text-sm text-destructive">{error}</p>;
  if (!datos) return <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Cargando la demanda…</p>;

  const mes = MES.format(new Date(datos.desde));
  const botonLinea = (linea: string, enMisLineas: boolean | null) => puedeAgregarLineas && enMisLineas === false ? (
    <button type="button" disabled={agregando === linea} onClick={() => { void agregar(linea); }}
      className="inline-flex items-center gap-1 rounded-lg border border-border px-2.5 py-1 text-xs font-medium hover:bg-muted disabled:opacity-50">
      {agregando === linea ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />} Agregar a mis líneas
    </button>
  ) : enMisLineas ? <span className="text-xs font-medium text-emerald-700 dark:text-accent">En tus líneas</span> : null;

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted-foreground">
        Lo que pidieron los comerciantes en {mes}: {datos.total_solicitudes} {datos.total_solicitudes === 1 ? "solicitud" : "solicitudes"}.
        Solo se muestran conteos; los datos de quien pide no salen aquí.
      </p>

      <section className="space-y-3">
        <h2 className="text-base font-semibold">Productos de Tendencias más pedidos</h2>
        {datos.productos.length === 0
          ? <p className="text-sm text-muted-foreground">Este mes nadie ha pedido todavía un producto desde Tendencias.</p>
          : <ul className="grid gap-3 sm:grid-cols-2">
              {datos.productos.map((p) => (
                <li key={p.item_id} className="flex gap-3 rounded-xl border border-border bg-card p-3">
                  <ImagenPublica src={p.portada_url} alt={p.nombre} className="h-16 w-16 flex-shrink-0 rounded-lg object-cover" />
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="truncate font-medium">{p.nombre}</p>
                    <p className="text-xs text-muted-foreground">{p.categoria}{!p.publicado && " · ya no está en el catálogo"}</p>
                    <Cifras grupo={p} />
                    {botonLinea(p.categoria, p.en_mis_lineas)}
                  </div>
                </li>
              ))}
            </ul>}
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-semibold">Demanda por línea</h2>
        {datos.categorias.length === 0
          ? <p className="text-sm text-muted-foreground">Sin solicitudes este mes.</p>
          : <ul className="divide-y divide-border rounded-xl border border-border bg-card">
              {datos.categorias.map((c) => (
                <li key={c.categoria} className="flex flex-wrap items-start justify-between gap-2 p-3">
                  <div className="space-y-1">
                    <p className="font-medium">{c.categoria}</p>
                    <Cifras grupo={c} />
                  </div>
                  {botonLinea(c.categoria, c.en_mis_lineas)}
                </li>
              ))}
            </ul>}
      </section>
    </div>
  );
}

/** Pestañas «Productos | Demanda» para importadoras; los demás ven solo el feed. */
export function TendenciasConDemanda({ rol, children }: { rol: RolTendencias; children: ReactNode }) {
  const puede = usePuede();
  const [vista, setVista] = useState<"productos" | "demanda">("productos");
  if (rol !== "importadora" && rol !== "admin") return <>{children}</>;
  const pestaña = (clave: typeof vista, texto: string) => (
    <button type="button" role="tab" aria-selected={vista === clave} onClick={() => setVista(clave)}
      className={`rounded-lg px-3 py-1.5 text-sm font-medium ${vista === clave ? "bg-primary text-white dark:bg-accent dark:text-accent-foreground" : "hover:bg-muted"}`}>
      {texto}
    </button>
  );
  return (
    <div className="space-y-4">
      <div role="tablist" className="inline-flex gap-1 rounded-xl border border-border bg-card p-1">
        {pestaña("productos", "Productos")}
        {pestaña("demanda", "Demanda")}
      </div>
      {vista === "productos" ? children : <DemandaTendencias puedeAgregarLineas={puede("empresa")} />}
    </div>
  );
}
