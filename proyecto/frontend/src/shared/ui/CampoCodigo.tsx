import { useEffect, useState, type ReactNode } from "react";

import { Button } from "@shared/ui/design-system";
import { InputOTP, InputOTPGroup, InputOTPSlot } from "@shared/ui/kit/input-otp";

const reloj = (segundos: number) => `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, "0")}`;

/** Código de 6 dígitos: cuánto le queda, reenviar al minuto y el error con los intentos que quedan. */
export function CampoCodigo({ venceEn, esperaReenvio, error, ocupado, bloqueado = false, textoBoton, onConfirmar, onReenviar, onVolver, children }: {
  venceEn: string;
  esperaReenvio: number;
  error?: string;
  ocupado: boolean;
  /** Falta algo más del formulario (p. ej. la nota): no deja confirmar. */
  bloqueado?: boolean;
  textoBoton: string;
  onConfirmar: (codigo: string) => void;
  onReenviar: () => void;
  onVolver?: () => void;
  children?: ReactNode;
}) {
  const [codigo, setCodigo] = useState("");
  const [enviadoEn, setEnviadoEn] = useState(() => Date.now());
  const [ahora, setAhora] = useState(() => Date.now());

  // Un código nuevo trae otro vencimiento: se empieza de cero.
  useEffect(() => { setCodigo(""); setEnviadoEn(Date.now()); setAhora(Date.now()); }, [venceEn]);
  useEffect(() => { if (error) setCodigo(""); }, [error]);
  useEffect(() => {
    const id = window.setInterval(() => setAhora(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const vence = Math.max(0, Math.round((new Date(venceEn).getTime() - ahora) / 1000));
  const reenviar = Math.max(0, Math.ceil(esperaReenvio - (ahora - enviadoEn) / 1000));

  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (codigo.length === 6 && !bloqueado) onConfirmar(codigo); }}>
      <div className="flex flex-col items-center gap-2">
        <InputOTP maxLength={6} value={codigo} autoFocus inputMode="numeric" autoComplete="one-time-code" aria-label="Código de 6 dígitos"
          onChange={(valor) => setCodigo(valor.replace(/\D/g, "").slice(0, 6))}>
          <InputOTPGroup>{[0, 1, 2, 3, 4, 5].map((i) => <InputOTPSlot key={i} index={i} />)}</InputOTPGroup>
        </InputOTP>
        {error && <p role="alert" className="text-center text-sm font-medium text-destructive">{error}</p>}
        <p className="text-xs text-muted-foreground">
          {vence > 0 ? `Vence en ${reloj(vence)}` : "El código venció"}{" · "}
          {reenviar > 0
            ? `Reenviar en ${reloj(reenviar)}`
            : <button type="button" className="font-medium text-primary underline underline-offset-2 dark:text-accent" disabled={ocupado} onClick={onReenviar}>Reenviar código</button>}
        </p>
      </div>
      {children}
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        {onVolver && <Button type="button" variant="secondary" onClick={onVolver} disabled={ocupado}>Volver</Button>}
        <Button type="submit" variant="primary" loading={ocupado} disabled={ocupado || bloqueado || codigo.length !== 6 || vence === 0}>{textoBoton}</Button>
      </div>
    </form>
  );
}
