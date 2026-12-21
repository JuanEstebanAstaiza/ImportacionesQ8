import { useCallback, useEffect, useState } from "react";
import { FileText } from "lucide-react";
import { toast } from "sonner";

import { businessService } from "@/services/business.service";
import { cuentasService, type CambioDeCuenta, type CuentaPorRevisar, type EstadoCuenta } from "@/services/cuentas.service";
import { formatFechaColombia } from "@/utils/format";
import { TIPOS_CUENTA } from "@apps/importaciones/features/importador/cuentas";
import { useConfirmacion } from "@shared/ui/ConfirmDialog";
import { HistorialCuentas } from "@shared/ui/HistorialCuentas";
import { Button, Card, Input, Select } from "@shared/ui/design-system";
import { EtiquetaPrueba } from "./CuentaPrueba";

const FILTROS: [EstadoCuenta, string][] = [
  ["por_verificar", "Por verificar"], ["verificada", "Verificadas"], ["rechazada", "No aprobadas"],
  ["detenida", "Detenidas"], ["reemplazada", "Reemplazadas"],
];
const mensajeDe = (e: unknown, si: string) => (e instanceof Error ? e.message : si);

/** Admin › Empresas › Cuentas por verificar: cada cuenta se compara con su certificación. */
export function CuentasPorVerificar() {
  const [estado, setEstado] = useState<EstadoCuenta>("por_verificar");
  const [cuentas, setCuentas] = useState<CuentaPorRevisar[] | null>(null);
  const [rechazando, setRechazando] = useState("");
  const [motivo, setMotivo] = useState("");
  const [ocupada, setOcupada] = useState("");
  const [historial, setHistorial] = useState<{ empresa: string; cambios: CambioDeCuenta[] } | null>(null);
  const [error, setError] = useState("");
  const [ventana, preguntar] = useConfirmacion();

  const cargar = useCallback(() => {
    setError("");
    return cuentasService.porRevisar(estado).then(setCuentas).catch((e) => setError(mensajeDe(e, "No se pudieron cargar las cuentas.")));
  }, [estado]);
  useEffect(() => { setCuentas(null); setRechazando(""); setHistorial(null); void cargar(); }, [cargar]);

  const hacer = async (id: string, accion: () => Promise<unknown>, listo: string) => {
    setOcupada(id);
    try {
      await accion();
      toast.success(listo);
      setRechazando("");
      setMotivo("");
      await cargar();
    } catch (e) {
      toast.error(mensajeDe(e, "No se pudo guardar."));
    } finally {
      setOcupada("");
    }
  };

  const aprobar = async (c: CuentaPorRevisar) => {
    if (await preguntar({
      titulo: `¿Apruebas la cuenta de ${c.empresa.nombre}?`,
      descripcion: `${c.banco} · ****${c.ultimos_digitos}. Los compradores la verán en las operaciones nuevas${c.reemplaza ? ` en vez de ${c.reemplaza}` : ""}.`,
      confirmar: "Sí, coincide", irreversible: false,
    })) await hacer(c.id, () => cuentasService.aprobar(c.id), "Cuenta verificada. Avisamos a la empresa.");
  };

  return (
    <div className="space-y-5">
      {ventana}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">Cuentas por verificar</h1>
          <p className="text-sm text-muted-foreground">Compara cada cuenta con su certificación antes de aprobarla. Si el titular no es la misma empresa, no se aprueba.</p>
        </div>
        <Select label="Estado" value={estado} onChange={(e) => setEstado(e.target.value as EstadoCuenta)}>
          {FILTROS.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
        </Select>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {!cuentas && !error && <p className="text-sm text-muted-foreground">Cargando…</p>}
      {cuentas?.length === 0 && <Card padding="md"><p className="text-sm text-muted-foreground">{estado === "por_verificar" ? "No hay cuentas por revisar." : "No hay cuentas en este estado."}</p></Card>}
      {cuentas?.map((c) => (
        <Card key={c.id} padding="md" className="space-y-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="flex items-center gap-2 font-semibold">{c.empresa.nombre}{c.empresa.es_prueba && <EtiquetaPrueba />}</p>
              <p className="text-xs text-muted-foreground">NIT {c.empresa.nit ?? "sin registrar"}</p>
            </div>
            <p className="text-xs text-muted-foreground">{[c.creada_por, c.creada_en && formatFechaColombia(c.creada_en)].filter(Boolean).join(" · ")}</p>
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div><dt className="text-xs text-muted-foreground">Cuenta</dt><dd className="font-medium">{c.banco} · {TIPOS_CUENTA[c.tipo_cuenta] ?? c.tipo_cuenta}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Número</dt><dd className="font-mono font-medium">{c.numero_cuenta}</dd></div>
            <div>
              <dt className="text-xs text-muted-foreground">Titular</dt>
              <dd className="font-medium">{c.titular}</dd>
              <dd className={c.nit_coincide ? "text-xs text-emerald-700 dark:text-emerald-400" : "text-xs font-medium text-destructive"}>
                NIT {c.nit_titular ?? "sin registrar"} · {c.nit_coincide ? "coincide" : "no coincide"}
              </dd>
            </div>
            <div><dt className="text-xs text-muted-foreground">Certificación</dt><dd className="font-medium">{c.certificacion_fecha ? formatFechaColombia(`${c.certificacion_fecha}T12:00:00Z`) : "Sin fecha"}</dd></div>
          </dl>
          {c.reemplaza && <p className="text-sm text-muted-foreground">Reemplaza a {c.reemplaza}.</p>}
          {c.motivo_rechazo && <p className="text-sm text-destructive">{c.motivo_rechazo}</p>}
          {rechazando === c.id && (
            <div className="space-y-2 border-t border-border pt-3">
              <Input label="Motivo que verá la empresa" value={motivo} maxLength={500} autoFocus placeholder="Ej.: la certificación no está a nombre de la empresa" onChange={(e) => setMotivo(e.target.value)} />
              <div className="flex justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setRechazando("")}>Volver</Button>
                <Button variant="primary" size="sm" loading={ocupada === c.id} disabled={motivo.trim().length < 5 || Boolean(ocupada)}
                  onClick={() => void hacer(c.id, () => cuentasService.rechazar(c.id, motivo.trim()), "Cuenta no aprobada. La empresa sigue con la anterior.")}>Rechazar cuenta</Button>
              </div>
            </div>
          )}
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => void cuentasService.historialDe(c.empresa.id).then((cambios) => setHistorial({ empresa: c.empresa.nombre, cambios })).catch((e) => toast.error(mensajeDe(e, "No se pudo cargar el historial.")))}>Historial</Button>
            {c.certificacion_archivo_id && <Button variant="secondary" size="sm" icon={<FileText className="h-3.5 w-3.5" />} onClick={() => void businessService.downloadPrivateDocument(c.certificacion_archivo_id!).catch((e) => toast.error(mensajeDe(e, "No se pudo descargar la certificación.")))}>Ver certificación</Button>}
            {estado === "por_verificar" && rechazando !== c.id && <>
              <Button variant="secondary" size="sm" disabled={Boolean(ocupada)} onClick={() => { setMotivo(""); setRechazando(c.id); }}>Rechazar</Button>
              <Button variant="primary" size="sm" loading={ocupada === c.id} disabled={Boolean(ocupada)} onClick={() => void aprobar(c)}>Aprobar</Button>
            </>}
          </div>
        </Card>
      ))}
      {historial && <HistorialCuentas cambios={historial.cambios} titulo={`Historial de ${historial.empresa}`} />}
    </div>
  );
}
