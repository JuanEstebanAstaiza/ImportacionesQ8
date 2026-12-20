import textwrap
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion
from models.documental import OrdenDocumento
from models.orden import DocumentoOrden, Orden, TipoDocumentoOrden
from models.propuesta import Propuesta
from services.documental_service import create_document_file, ensure_folder_path, ensure_generated_docs_dir


def _escape_pdf_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_simple_pdf(lines: Iterable[str], win_ansi: bool = False) -> bytes:
    """PDF de una página con texto plano. `win_ansi`: tildes y eñes bien
    escritas (fuente con WinAnsiEncoding y texto en cp1252)."""
    content_lines = ["BT", "/F1 11 Tf", "40 790 Td", "14 TL"]
    first = True
    for line in lines:
        safe = _escape_pdf_text(str(line))
        if first:
            content_lines.append(f"({safe}) Tj")
            first = False
        else:
            content_lines.append("T*")
            content_lines.append(f"({safe}) Tj")
    content_lines.append("ET")
    content = "\n".join(content_lines).encode("cp1252" if win_ansi else "latin-1", errors="replace")

    objects = []
    objects.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objects.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n")
    objects.append(
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
    )
    codificacion = b" /Encoding /WinAnsiEncoding" if win_ansi else b""
    objects.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica" + codificacion + b" >> endobj\n")
    objects.append(
        f"5 0 obj << /Length {len(content)} >> stream\n".encode("ascii")
        + content
        + b"\nendstream endobj\n"
    )

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)

    xref_pos = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode("ascii")
    )
    return bytes(output)


def _write_pdf_file(base_name: str, lines: Iterable[str]) -> Path:
    folder = ensure_generated_docs_dir()
    filename = f"{base_name}_{uuid4().hex[:8]}.pdf"
    target = folder / filename
    target.write_bytes(_build_simple_pdf(lines))
    return target


def _persist_pdf_as_file(
    db: Session,
    *,
    owner_user_id: str,
    carpeta_id: Optional[str],
    nombre: str,
    origen: str,
    path: Path,
) -> str:
    archivo = create_document_file(
        db,
        owner_user_id=owner_user_id,
        nombre=nombre,
        carpeta_id=carpeta_id,
        extension="pdf",
        mime_type="application/pdf",
        size_bytes=path.stat().st_size,
        storage_url=None,
        storage_path=str(path),
        origen=origen,
    )
    return archivo.id


def generate_course_certificate(
    db: Session,
    *,
    curso,
    usuario,
    empresa_nombre: Optional[str] = None,
) -> str:
    """Genera el certificado de finalización y lo deja en gestión documental.

    Devuelve el `Archivo.id`. El PDF queda en la carpeta `Certificados` del
    alumno, así que se descarga por el mismo endpoint que cualquier otro archivo
    suyo y aparece en su explorador.
    """
    ahora = datetime.utcnow()
    nombre_alumno = (getattr(usuario, "nombre", None) or usuario.email or "Alumno").strip()

    lineas = [
        "CERTIFICADO DE FINALIZACION",
        "",
        "Zarpi certifica que",
        "",
        nombre_alumno,
        "",
        f"completo el 100% del curso: {curso.titulo}",
        f"Nivel: {curso.nivel}",
        f"Categoria: {curso.categoria}",
        f"Impartido por: {empresa_nombre or 'Empresa importadora'}",
        "",
        f"Fecha de emision: {ahora.strftime('%Y-%m-%d')}",
        f"Codigo de verificacion: {curso.id[:8]}-{str(usuario.id)[:8]}",
    ]

    path = _write_pdf_file(f"certificado_{curso.slug[:40]}", lineas)

    carpeta_id = ensure_folder_path(
        db,
        owner_user_id=str(usuario.id),
        segments=["Certificados"],
    )

    return _persist_pdf_as_file(
        db,
        owner_user_id=str(usuario.id),
        carpeta_id=carpeta_id,
        nombre=f"Certificado - {curso.titulo}.pdf"[:255],
        origen="curso",
        path=path,
    )


def generate_order_documents(
    db: Session,
    *,
    orden: Orden,
    cotizacion: Cotizacion,
    propuesta: Optional[Propuesta],
) -> None:
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")

    cot_lines = [
        "Resumen de Cotizacion",
        f"Fecha: {now}",
        f"Cotizacion ID: {cotizacion.id}",
        f"Producto: {cotizacion.nombre_producto}",
        f"Pais importacion: {cotizacion.pais_importacion}",
        (f"Cantidad: {cotizacion.cantidad_minima:g} {getattr(cotizacion, 'unidad_cantidad', None) or 'unidades'}"
         if cotizacion.cantidad_minima is not None else "Cantidad: por definir (cotiza por presupuesto)"),
        f"Precio objetivo USD: {cotizacion.precio_objetivo_usd}",
    ]
    prop_lines = [
        "Resumen de Propuesta",
        f"Fecha: {now}",
        f"Propuesta ID: {propuesta.id if propuesta else 'N/A'}",
        f"Importador ID: {propuesta.importador_id if propuesta else orden.importador_id}",
        f"Precio ofrecido USD: {propuesta.precio_ofrecido_usd if propuesta else orden.precio_acordado_usd}",
        f"Tiempo estimado entrega: {propuesta.tiempo_estimado_entrega if propuesta else orden.tiempo_estimado_entrega}",
    ]
    # Propuesta rápida: el precio cerrado es en pesos (formulario_propuesta.py).
    # El comprador lee dónde recibe, no el incoterm.
    from services.formulario_propuesta import leer, monto_a_pagar, texto_entrega

    condiciones = propuesta.condiciones_adicionales if propuesta else orden.condiciones_adicionales
    monto_cop = monto_a_pagar(condiciones)
    if monto_cop:
        prop_lines.append(f"Precio cerrado: {monto_cop}")
        prop_lines.append("Entrega:")
        prop_lines += textwrap.wrap(texto_entrega(leer(condiciones).get("formulario") or {}), 85)
    ord_lines = [
        "Operacion de compra",
        f"Fecha: {now}",
        f"Operacion ID: {orden.id}",
        f"Cotizacion ID: {orden.cotizacion_id}",
        f"Comprador ID: {orden.solicitante_id}",
        f"Importador ID: {orden.importador_id}",
        f"Precio acordado USD: {orden.precio_acordado_usd}",
        f"Estado: {orden.estado.value if hasattr(orden.estado, 'value') else orden.estado}",
    ]

    generated = [
        ("cotizacion", _write_pdf_file(f"cotizacion_{cotizacion.id[:8]}", cot_lines), TipoDocumentoOrden.factura_proforma.value),
        ("propuesta", _write_pdf_file(f"propuesta_{orden.id[:8]}", prop_lines), TipoDocumentoOrden.packing_list.value),
        ("orden", _write_pdf_file(f"orden_{orden.id[:8]}", ord_lines), TipoDocumentoOrden.factura_comercial.value),
    ]

    pdf_folder_id = ensure_folder_path(
        db,
        owner_user_id=orden.solicitante_id,
        segments=["Empresas", f"Importador-{orden.importador_id[:8]}", f"Orden-{orden.id[:8]}"],
    )

    for doc_kind, path, legacy_type in generated:
        archivo_id = _persist_pdf_as_file(
            db,
            owner_user_id=orden.solicitante_id,
            carpeta_id=pdf_folder_id,
            nombre=path.name,
            origen="orden",
            path=path,
        )

        db.add(
            OrdenDocumento(
                id=str(uuid4()),
                orden_id=orden.id,
                archivo_id=archivo_id,
                tipo=doc_kind,
            )
        )
        db.add(
            DocumentoOrden(
                id=str(uuid4()),
                orden_id=orden.id,
                nombre=path.name,
                url=f"/documentos/archivos/{archivo_id}/descargar",
                tipo=legacy_type,
            )
        )
