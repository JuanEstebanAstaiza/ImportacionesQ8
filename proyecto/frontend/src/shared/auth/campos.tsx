import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

import { AvisoPrivacidad } from "@shared/legal/components/InformacionLegal";
import { Input, Select } from "@shared/ui/design-system";
import { CLASE_ENLACE } from "./MarcoEntrada";

const INDICATIVOS = ["+57", "+1", "+52", "+34", "+44", "+49", "+55", "+54", "+56", "+51", "+593", "+507", "+58"];

export const claveValida = (clave: string) => clave.length >= 8 && /\p{L}/u.test(clave) && /\d/.test(clave);
export const MENSAJE_CLAVE = "La contraseña debe tener 8 caracteres o más, con una letra y un número.";

export function CampoContrasena({ label = "Contraseña", valor, onCambio, nueva = false, error }: {
  label?: string;
  valor: string;
  onCambio: (valor: string) => void;
  nueva?: boolean;
  error?: string;
}) {
  const [ver, setVer] = useState(false);
  return (
    <div className="relative">
      <Input label={label} type={ver ? "text" : "password"} value={valor} onChange={(e) => onCambio(e.target.value)} error={error}
        autoComplete={nueva ? "new-password" : "current-password"} autoFocus={!nueva} placeholder={nueva ? "8 caracteres o más" : ""} className="pr-10" required />
      <button type="button" onClick={() => setVer(!ver)} aria-label={ver ? "Ocultar contraseña" : "Mostrar contraseña"}
        className="absolute right-3 top-[38px] text-muted-foreground hover:text-foreground">
        {ver ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </button>
    </div>
  );
}

export function CampoCelular({ label = "Celular", indicativo, telefono, onIndicativo, onTelefono }: {
  label?: string;
  indicativo: string;
  telefono: string;
  onIndicativo: (valor: string) => void;
  onTelefono: (valor: string) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor="celular" className="text-sm font-medium">{label}</label>
      <div className="flex gap-2">
        <Select aria-label="Indicativo del país" value={indicativo} onChange={(e) => onIndicativo(e.target.value)} className="w-24 shrink-0">
          {INDICATIVOS.map((i) => <option key={i}>{i}</option>)}
        </Select>
        <div className="min-w-0 flex-1">
          <Input id="celular" type="tel" inputMode="tel" autoComplete="tel-national" placeholder="310 000 0000" value={telefono}
            onChange={(e) => onTelefono(e.target.value)} required />
        </div>
      </div>
    </div>
  );
}

export const telefonoValido = (telefono: string) => telefono.replace(/\D/g, "").length >= 7;

/** Las dos aceptaciones obligatorias del registro. Los documentos abren aparte para no perder lo escrito. */
export function Aceptaciones({ terminos, datos, onTerminos, onDatos }: {
  terminos: boolean;
  datos: boolean;
  onTerminos: (valor: boolean) => void;
  onDatos: (valor: boolean) => void;
}) {
  const casilla = "mt-0.5 h-4 w-4 shrink-0 accent-primary dark:accent-accent";
  return (
    <div className="space-y-2.5">
      <label className="flex items-start gap-2.5 text-sm">
        <input type="checkbox" checked={terminos} onChange={(e) => onTerminos(e.target.checked)} className={casilla} />
        <span>Acepto los <a href="/terminos" target="_blank" rel="noopener" className={CLASE_ENLACE}>Términos</a></span>
      </label>
      <label className="flex items-start gap-2.5 text-sm">
        <input type="checkbox" checked={datos} onChange={(e) => onDatos(e.target.checked)} className={casilla} />
        <span>Autorizo el <a href="/politica-de-datos" target="_blank" rel="noopener" className={CLASE_ENLACE}>tratamiento de datos</a></span>
      </label>
      <AvisoPrivacidad finalidad="crear tu cuenta, verificarla y prestarte el servicio" onPolicy={() => window.open("/politica-de-datos", "_blank", "noopener")} />
    </div>
  );
}
