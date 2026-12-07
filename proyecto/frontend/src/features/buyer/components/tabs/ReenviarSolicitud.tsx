import { useState } from "react";
import type { Quote } from "@/types/quote";
import { businessService } from "@/services/business.service";
import { toApiPath } from "@/services/api-client";
import { Button, Card, Input, Textarea } from "@shared/ui/design-system";
import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";

export function ReenviarSolicitud({ quote, onRefresh }: { quote: Quote; onRefresh?: () => Promise<void> }) {
  const [nombre, setNombre] = useState(quote.product);
  const [descripcion, setDescripcion] = useState(quote.description || "");
  const [cantidad, setCantidad] = useState(quote.minQuantity);
  const [ciudad, setCiudad] = useState(quote.deliveryCity || "");
  const [fotos, setFotos] = useState(quote.productPhotoUrls || []);
  const [proveedor, setProveedor] = useState<"" | "si" | "no">(quote.tieneProveedor == null ? "" : quote.tieneProveedor ? "si" : "no");
  const [archivoProveedor, setArchivoProveedor] = useState(quote.cotizacionProveedorArchivoId || "");
  const [error, setError] = useState("");
  const [guardando, setGuardando] = useState(false);

  async function reenviar() {
    const numero = Number(cantidad.replace(",", "."));
    if (!nombre.trim()) { setError("Escribe el nombre del producto."); return; }
    if (descripcion.trim().length < 10) { setError("Describe el producto con al menos 10 caracteres."); return; }
    if (!Number.isFinite(numero) || numero <= 0 || (quote.unit !== "m3" && !Number.isInteger(numero))) {
      setError("Indica una cantidad mayor a cero; las unidades deben ser enteras.");
      return;
    }
    if (ciudad.trim().length < 2) { setError("Escribe la ciudad de entrega."); return; }
    if (!fotos.length) { setError("Adjunta al menos una foto del producto."); return; }
    if (!proveedor) { setError("Indica si tienes proveedor en el exterior."); return; }
    if (proveedor === "si" && !archivoProveedor) { setError("Adjunta la cotización de tu proveedor."); return; }
    setError("");
    setGuardando(true);
    try {
      await businessService.resubmitQuote(quote.id, {
        nombre_producto: nombre.trim(), descripcion_cliente: descripcion.trim(),
        cantidad_minima: numero, ciudad_entrega: ciudad.trim(), fotos_producto: fotos,
        tiene_proveedor: proveedor === "si", cotizacion_proveedor_archivo_id: proveedor === "si" ? archivoProveedor : undefined,
      });
      await onRefresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo reenviar la solicitud.");
    } finally {
      setGuardando(false);
    }
  }

  return <Card padding="md" className="mb-5 space-y-3">
    <h2 className="font-semibold">Completa y reenvía tu solicitud</h2>
    <p className="text-sm whitespace-pre-wrap">{quote.motivoRechazo}</p>
    <Input label="Producto" value={nombre} onChange={(e) => setNombre(e.target.value)} />
    <Textarea label="Descripción" value={descripcion} onChange={(e) => setDescripcion(e.target.value)} rows={3} />
    <Input label={`Cantidad (${quote.unit || "unidades"})`} value={cantidad} onChange={(e) => setCantidad(e.target.value)} />
    <Input label="Ciudad de entrega" value={ciudad} onChange={(e) => setCiudad(e.target.value)} />
    <label htmlFor="reenviar-proveedor" className="block text-sm font-medium">¿Ya tienes proveedor en el exterior?</label>
    <select id="reenviar-proveedor" className="w-full rounded-lg border border-border bg-background p-2 text-sm" value={proveedor}
      onChange={(e) => { setProveedor(e.target.value as "" | "si" | "no"); setArchivoProveedor(""); }}>
      <option value="">Selecciona una opción</option><option value="si">Sí</option><option value="no">No</option>
    </select>
    {proveedor === "si" && <div className="flex items-center gap-2">
      <DocumentUploadButton label={archivoProveedor ? "Cambiar cotización del proveedor" : "Adjuntar cotización del proveedor"} origen="cotizacion"
        onError={setError} onUploaded={(archivo) => setArchivoProveedor(archivo.id)} />
      {archivoProveedor && <span className="text-xs">Archivo adjunto</span>}
    </div>}
    <div className="flex gap-2 flex-wrap">{fotos.map((foto) => <div key={foto}>
      <ImagenArchivo src={foto} alt="Foto del producto" className="w-20 h-20 rounded" />
      <button type="button" className="text-xs underline" onClick={() => setFotos((actuales) => actuales.filter((f) => f !== foto))}>Quitar</button>
    </div>)}</div>
    <DocumentUploadButton label="Agregar foto" accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp" origen="cotizacion"
      disabled={fotos.length >= 10} onError={setError}
      onUploaded={(archivo) => setFotos((actuales) => [...actuales, toApiPath(archivo.storage_url || `/documentos/archivos/${archivo.id}/descargar`)])} />
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    <Button variant="primary" loading={guardando} onClick={() => { void reenviar(); }}>Reenviar para revisión</Button>
  </Card>;
}
