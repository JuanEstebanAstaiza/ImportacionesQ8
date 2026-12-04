import { useRef, useState } from "react";
import { Loader2, Paperclip } from "lucide-react";
import { toast } from "sonner";

import { flujoService } from "@apps/importaciones/flujo/servicio";
import { mensajeError } from "@apps/importaciones/flujo/formato";

export interface ArchivoFlujo {
  id: string;
  url: string;
  nombre: string;
}

/**
 * Botón para subir un archivo a Documentos (comprobantes, soportes, fotos,
 * cotización del proveedor). Devuelve la URL de descarga para guardarla; el
 * backend solo deja descargarla a las partes de la solicitud u Operación.
 */
export function SubirArchivo({
  etiqueta,
  acepta = "application/pdf,image/jpeg,image/png,image/webp",
  maxMb = 15,
  multiple = false,
  disabled,
  onSubido,
}: {
  etiqueta: string;
  acepta?: string;
  maxMb?: number;
  multiple?: boolean;
  disabled?: boolean;
  onSubido: (archivos: ArchivoFlujo[]) => void;
}) {
  const entrada = useRef<HTMLInputElement>(null);
  const [subiendo, setSubiendo] = useState(false);

  async function elegir(lista: FileList | null) {
    if (!lista?.length) return;
    const archivos = Array.from(lista);
    const grande = archivos.find((a) => a.size > maxMb * 1024 * 1024);
    if (grande) {
      toast.error(`«${grande.name}» pesa más de ${maxMb} MB`);
      return;
    }
    setSubiendo(true);
    try {
      const subidos = await Promise.all(archivos.map((a) => flujoService.subirArchivo(a)));
      onSubido(subidos);
    } catch (error) {
      toast.error(mensajeError(error, "No se pudo subir el archivo"));
    } finally {
      setSubiendo(false);
      if (entrada.current) entrada.current.value = "";
    }
  }

  return (
    <>
      <input ref={entrada} type="file" accept={acepta} multiple={multiple} className="hidden" onChange={(e) => void elegir(e.target.files)} />
      <button
        type="button"
        disabled={disabled || subiendo}
        onClick={() => entrada.current?.click()}
        className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:bg-muted disabled:opacity-50"
      >
        {subiendo ? <Loader2 className="h-4 w-4 animate-spin" /> : <Paperclip className="h-4 w-4" />}
        {subiendo ? "Subiendo…" : etiqueta}
      </button>
    </>
  );
}
