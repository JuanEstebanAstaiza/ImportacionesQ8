import { useState } from "react";
import type { Quote } from "@/types/quote";
import { businessService } from "@/services/business.service";
import { toApiPath } from "@/services/api-client";
import { Button, Card, Input, Select, Textarea } from "@shared/ui/design-system";
import { usePlatformConfig } from "@/hooks/usePlatformConfig";
import { DocumentUploadButton } from "@shared/ui/files/DocumentUploadButton";
import { errorReferencia } from "@apps/importaciones/features/quotes/referencia";
import { ImagenArchivo } from "@shared/ui/files/ImagenArchivo";
import { CampoCantidad, cantidadParaEnviar, errorCantidad, type ValoresCantidad } from "./CampoCantidad";

export function ReenviarSolicitud({ quote, onRefresh }: { quote: Quote; onRefresh?: () => Promise<void> }) {
  const [nombre, setNombre] = useState(quote.product);
  const [descripcion, setDescripcion] = useState(quote.description || "");
  const [cantidad, setCantidad] = useState<ValoresCantidad>({
    modoCantidad: quote.modoCantidad ?? "exacta", minQuantity: quote.minQuantity, unit: quote.unit === "m3" ? "m3" : "unidades",
    presupuestoDesde: quote.presupuestoMin ? String(quote.presupuestoMin) : "",
    presupuestoHasta: quote.presupuestoMax ? String(quote.presupuestoMax) : "",
  });
  const [ciudad, setCiudad] = useState(quote.deliveryCity || "");
  const { config } = usePlatformConfig();
  const opcionesLugar = config.parametros_importacion.lugares_recepcion;
  const [lugar, setLugar] = useState(quote.receivePlace || "");
  const [medidas, setMedidas] = useState(quote.dimensions || "");
  const [color, setColor] = useState(quote.color || "");
  const [fecha, setFecha] = useState(quote.neededBy || "");
  const [enlace, setEnlace] = useState(quote.referenceLink || "");
  const [noPuedeCambiar, setNoPuedeCambiar] = useState(quote.noPuedeCambiar || "");
  const [fotos, setFotos] = useState(quote.productPhotoUrls || []);
  const [proveedor, setProveedor] = useState<"" | "si" | "no">(quote.tieneProveedor == null ? "" : quote.tieneProveedor ? "si" : "no");
  const [archivoProveedor, setArchivoProveedor] = useState(quote.cotizacionProveedorArchivoId || "");
  const [error, setError] = useState("");
  const [guardando, setGuardando] = useState(false);

  async function reenviar() {
    if (!nombre.trim()) { setError("Escribe el nombre del producto."); return; }
    if (descripcion.trim().length < 10) { setError("Describe el producto con al menos 10 caracteres."); return; }
    const faltaCantidad = errorCantidad(cantidad);
    if (faltaCantidad) { setError(faltaCantidad); return; }
    if (ciudad.trim().length < 2) { setError("Escribe la ciudad de recepción."); return; }
    if (!lugar) { setError("Elige dónde lo recibes."); return; }
    const faltaReferencia = errorReferencia(fotos, enlace);
    if (faltaReferencia) { setError(faltaReferencia); return; }
    if (!proveedor) { setError("Indica si tienes proveedor en el exterior."); return; }
    if (proveedor === "si" && !archivoProveedor) { setError("Adjunta la cotización de tu proveedor."); return; }
    setError("");
    setGuardando(true);
    try {
      await businessService.resubmitQuote(quote.id, {
        nombre_producto: nombre.trim(), descripcion_cliente: descripcion.trim(),
        ...cantidadParaEnviar(cantidad), ciudad_entrega: ciudad.trim(), fotos_producto: fotos,
        link_referencia: enlace.trim(), no_puede_cambiar: noPuedeCambiar.trim(),
        tiene_proveedor: proveedor === "si", cotizacion_proveedor_archivo_id: proveedor === "si" ? archivoProveedor : undefined,
        lugar_recepcion: lugar, medidas: medidas.trim(), color: color.trim(), fecha_requerida: fecha || null,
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
    {/* La unidad no cambia al reenviar: es la de la solicitud. */}
    <CampoCantidad valores={cantidad} onCambio={(c) => setCantidad((v) => ({ ...v, ...c, unit: v.unit }))} />
    <Input label="Ciudad de recepción" value={ciudad} onChange={(e) => setCiudad(e.target.value)} />
    <Select label="¿Dónde lo recibes?" value={lugar} onChange={(e) => setLugar(e.target.value)}>
      <option value="">Seleccionar</option>
      {/* Si el admin quitó la opción que tenía, se muestra igual para que la cambie. */}
      {lugar && !opcionesLugar.includes(lugar) && <option value={lugar}>{lugar} (ya no disponible)</option>}
      {opcionesLugar.map((opcion) => <option key={opcion} value={opcion}>{opcion}</option>)}
    </Select>
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <Input label="Medidas (opcional)" maxLength={300} value={medidas} onChange={(e) => setMedidas(e.target.value)} />
      <Input label="Color (opcional)" maxLength={120} value={color} onChange={(e) => setColor(e.target.value)} />
      <Input label="Lo necesitas para (opcional)" type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} />
    </div>
    <Input label="Enlace de referencia (reel, TikTok, Alibaba, tienda)" type="url" value={enlace} onChange={(e) => setEnlace(e.target.value)} />
    <Input label="Lo que no puede cambiar (opcional)" maxLength={300} value={noPuedeCambiar} onChange={(e) => setNoPuedeCambiar(e.target.value)} />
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
