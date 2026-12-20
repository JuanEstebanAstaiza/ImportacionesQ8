import { BadgeCheck, Clock, XCircle } from "lucide-react";

import type { EstadoCuenta } from "@/services/cuentas.service";

export const RUTA_CUENTAS = "/empresa/expediente/cuentas";
export const TIPOS_CUENTA: Record<string, string> = { ahorros: "Ahorros", corriente: "Corriente" };

/** «Bancolombia · Ahorros · ****1234» */
export function cuentaCorta(cuenta: { banco: string; tipo_cuenta: string; ultimos_digitos: string }): string {
  return `${cuenta.banco} · ${TIPOS_CUENTA[cuenta.tipo_cuenta] ?? cuenta.tipo_cuenta} · ****${cuenta.ultimos_digitos}`;
}

const ESTADOS: Record<EstadoCuenta, { texto: string; clase: string; Icono: typeof Clock }> = {
  verificada: { texto: "Verificada", clase: "text-emerald-700 dark:text-emerald-400", Icono: BadgeCheck },
  por_verificar: { texto: "Por verificar", clase: "text-amber-700 dark:text-amber-400", Icono: Clock },
  rechazada: { texto: "No aprobada", clase: "text-destructive", Icono: XCircle },
  reemplazada: { texto: "Reemplazada", clase: "text-muted-foreground", Icono: Clock },
  detenida: { texto: "Detenida", clase: "text-destructive", Icono: XCircle },
};

export function ChipEstadoCuenta({ estado }: { estado: EstadoCuenta }) {
  const { texto, clase, Icono } = ESTADOS[estado];
  return <span className={`inline-flex items-center gap-1 text-xs font-medium ${clase}`}><Icono className="h-3.5 w-3.5" />{texto}</span>;
}
