import type { ReactNode } from "react";
import { ArrowRight, BadgeCheck, Clock, FileSignature, Landmark, Lock, Mail, MessageCircle, Phone, ShieldAlert, UserRound } from "lucide-react";

import { Button } from "@shared/ui/design-system";
import { fechaHora, mensajeError } from "@apps/importaciones/flujo/formato";
import { useConexion } from "@apps/importaciones/flujo/useFlujo";
import type { Conexion } from "@apps/importaciones/flujo/tipos";
import { Aviso, Cargando, Dato, Tarjeta, enlaceWhatsapp, estadoHttp } from "@apps/importaciones/flujo/pantallas/comun/piezas";

/** C6 Conexión: contactos de las dos partes, Cuenta Registrada y acceso al chat. */
export interface ConexionPantallaProps {
  cotizacionId: string;
  esComprador: boolean;
  onOperacion: (ordenId: string) => void;
  /** Abre el chat de la Conexión en la bandeja de chats. */
  onChat: () => void;
}

const TIPO_CUENTA: Record<string, string> = { ahorros: "Ahorros", corriente: "Corriente" };

function Contacto({ icono, etiqueta, children }: { icono: ReactNode; etiqueta: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 items-start gap-3 rounded-lg border border-border px-3 py-2.5">
      <span className="mt-0.5 text-muted-foreground">{icono}</span>
      <div className="min-w-0">
        <p className="text-xs text-muted-foreground">{etiqueta}</p>
        <div className="break-words text-sm font-medium text-foreground">{children}</div>
      </div>
    </div>
  );
}

function Whatsapp({ numero }: { numero: string | null }) {
  const enlace = enlaceWhatsapp(numero);
  if (!numero) return <span className="text-muted-foreground">Sin número registrado</span>;
  return enlace ? (
    <a href={enlace} target="_blank" rel="noopener noreferrer" className="text-primary underline-offset-2 hover:underline dark:text-accent">
      {numero}
    </a>
  ) : (
    <span>{numero}</span>
  );
}

function Correo({ correo }: { correo: string | null }) {
  if (!correo) return <span className="text-muted-foreground">Sin correo registrado</span>;
  return (
    <a href={`mailto:${correo}`} className="text-primary underline-offset-2 hover:underline dark:text-accent">
      {correo}
    </a>
  );
}

function CuentaRegistrada({ cuenta }: { cuenta: Conexion["importadora"]["cuenta_registrada"] }) {
  return (
    <Tarjeta titulo={<span className="flex items-center gap-2"><Landmark className="h-4 w-4" /> Cuenta Registrada</span>}>
      <Aviso tono="alerta" className="mb-4">
        <strong className="font-semibold">Paga solo a la Cuenta Registrada. Un cambio de cuenta nunca se hace por chat.</strong>
      </Aviso>
      {cuenta ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <Dato etiqueta="Banco">{cuenta.banco || "—"}</Dato>
            <Dato etiqueta="Titular">{cuenta.titular || "—"}</Dato>
            <Dato etiqueta="Tipo de cuenta">{(cuenta.tipo_cuenta && TIPO_CUENTA[cuenta.tipo_cuenta]) || cuenta.tipo_cuenta || "—"}</Dato>
            <Dato etiqueta="Número">
              <span className="font-mono tracking-wide">
                {cuenta.numero || (cuenta.terminacion ? `•••• ${cuenta.terminacion}` : "—")}
              </span>
            </Dato>
          </div>
          <p className="mt-4 flex items-center gap-1.5 text-sm">
            {cuenta.verificada ? (
              <>
                <BadgeCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                <span className="font-medium text-emerald-700 dark:text-emerald-300">Certificación verificada</span>
              </>
            ) : (
              <>
                <Clock className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                <span className="font-medium text-amber-700 dark:text-amber-300">Pendiente de verificación</span>
              </>
            )}
          </p>
        </>
      ) : (
        <p className="text-sm text-muted-foreground">
          La importadora todavía no registra su cuenta. No hagas pagos hasta que aparezca aquí.
        </p>
      )}
    </Tarjeta>
  );
}

export function ConexionPantalla({ cotizacionId, esComprador, onOperacion, onChat }: ConexionPantallaProps) {
  const { data: conexion, isLoading, error } = useConexion(cotizacionId);

  if (isLoading) return <Cargando texto="Cargando la Conexión…" />;

  if (error || !conexion) {
    const estado = estadoHttp(error);
    return (
      <div className="mx-auto flex max-w-md flex-col items-center gap-2 rounded-lg border border-border bg-white p-8 text-center shadow-sm">
        <Lock className="h-7 w-7 text-muted-foreground" />
        <p className="font-medium">
          {estado === 403 || estado === 404 || !error ? "Los datos de contacto se ven desde la Conexión" : "No pudimos cargar la Conexión"}
        </p>
        {error && estado !== 403 && estado !== 404 && <p className="text-sm text-muted-foreground">{mensajeError(error)}</p>}
      </div>
    );
  }

  const { importadora, comprador } = conexion;

  return (
    <div className="mx-auto w-full max-w-3xl space-y-4">
      <Tarjeta>
        <p className="text-xs text-muted-foreground">Conexión abierta el {fechaHora(conexion.conexion_en)}</p>
        <h1 className="mt-1 break-words text-lg font-semibold text-foreground">{conexion.producto}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {esComprador
            ? `Desde ahora hablas directo con ${importadora.nombre || "la importadora"}.`
            : "Desde ahora hablas directo con el comprador."}
        </p>
        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <Button
            variant="acento"
            icon={<ArrowRight className="h-4 w-4" />}
            disabled={!conexion.operacion_id}
            onClick={() => conexion.operacion_id && onOperacion(conexion.operacion_id)}
            className="w-full sm:w-auto"
          >
            Ir a la Operación
          </Button>
          <Button variant="secondary" icon={<MessageCircle className="h-4 w-4" />} onClick={onChat} className="w-full sm:w-auto">
            Abrir el chat
          </Button>
        </div>
      </Tarjeta>

      {esComprador ? (
        <>
          <Tarjeta titulo={importadora.nombre || "Importadora"}>
            <div className="grid gap-2 sm:grid-cols-3">
              <Contacto icono={<UserRound className="h-4 w-4" />} etiqueta="Te atiende">
                {importadora.te_atiende || importadora.nombre || "—"}
              </Contacto>
              <Contacto icono={<Phone className="h-4 w-4" />} etiqueta="WhatsApp">
                <Whatsapp numero={importadora.whatsapp} />
              </Contacto>
              <Contacto icono={<Mail className="h-4 w-4" />} etiqueta="Correo">
                <Correo correo={importadora.correo} />
              </Contacto>
            </div>
          </Tarjeta>
          <CuentaRegistrada cuenta={importadora.cuenta_registrada} />
        </>
      ) : (
        <Tarjeta titulo="Comprador">
          <div className="grid gap-2 sm:grid-cols-3">
            <Contacto icono={<UserRound className="h-4 w-4" />} etiqueta="Nombre">
              {comprador.nombre || "—"}
            </Contacto>
            <Contacto icono={<Phone className="h-4 w-4" />} etiqueta="WhatsApp">
              <Whatsapp numero={comprador.whatsapp} />
            </Contacto>
            <Contacto icono={<Mail className="h-4 w-4" />} etiqueta="Correo">
              <Correo correo={comprador.correo} />
            </Contacto>
          </div>
          <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
            El comprador te paga solo a tu Cuenta Registrada. Un cambio de cuenta nunca se hace por chat.
          </p>
        </Tarjeta>
      )}

      <Tarjeta titulo="Acuerdo de Operación">
        <Button variant="secondary" icon={<FileSignature className="h-4 w-4" />} disabled className="w-full sm:w-auto">
          Acuerdo de Operación
        </Button>
        <p className="mt-2 text-sm text-muted-foreground">
          Próximamente. Mientras tanto, firmen el acuerdo en PDF y súbanlo al chat.
        </p>
      </Tarjeta>
    </div>
  );
}
