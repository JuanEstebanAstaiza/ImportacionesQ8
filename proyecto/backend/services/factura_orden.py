"""La factura electrónica y el cierre de la operación.

Con el recibido confirmado (`recepcion_operacion`), un administrador de la
importadora:

1. adjunta el archivo (`adjuntar`): solo se guarda, el comprador no lo ve;
2. escribe número, valor y fecha, y confirma (`cerrar`): se valida contra el total
   de la operación, se cierra una sola vez y el comprador recibe la factura.

Las facturas subidas antes del 15 dic 2026 conservan su archivo; si la operación
no se cerró, el administrador completa los datos.
"""
from datetime import date, datetime, timedelta
from typing import Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.documental import Archivo
from models.orden import EstadoOrden, FacturaOrden, Orden, SoporteEtapaOrden
from services import operacion_estado, pagos_orden, permisos_empresa
from services.documental_service import (
    EXTENSIONES_FACTURA, MAX_FACTURA_BYTES, MENSAJE_ARCHIVO_FACTURA, ORIGEN_FACTURA, soft_delete_file,
)
from utils.dias_habiles import ahora_colombia

# El IVA redondeado por unidad puede descuadrar el total en un peso.
TOLERANCIA_COP = 1


def _error(codigo: int, mensaje: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=mensaje)


def _estado(orden: Orden) -> str:
    return orden.estado.value if isinstance(orden.estado, EstadoOrden) else str(orden.estado)


def pesos(valor: int) -> str:
    return "$" + f"{int(valor):,}".replace(",", ".")


def de(db: Session, orden: Orden) -> Optional[FacturaOrden]:
    return db.query(FacturaOrden).filter(FacturaOrden.orden_id == str(orden.id)).first()


def total_operacion(orden: Orden) -> Optional[int]:
    """El total en pesos con IVA, o None en las operaciones anteriores en USD."""
    from services.formulario_propuesta import leer

    propuesta = leer(orden.condiciones_adicionales)
    total = ((propuesta or {}).get("totales") or {}).get("total_cop")
    return int(total) if isinstance(total, (int, float)) else None


def _fecha_minima(orden: Orden) -> date:
    """Día (en Colombia) en que se creó la operación."""
    return (orden.fecha_creacion - timedelta(hours=5)).date()


def a_dict(db: Session, orden: Orden, current_user: dict) -> Optional[Dict]:
    """La tarjeta «Factura de la operación» para quien mira, o None si no le toca.

    El comprador solo la ve con la operación cerrada.
    """
    estado = _estado(orden)
    if estado not in (EstadoOrden.entregado.value, EstadoOrden.cerrada.value):
        return None
    cerrada = estado == EstadoOrden.cerrada.value
    rol = current_user.get("rol")
    de_la_empresa = rol in permisos_empresa.ROLES_USUARIO_EMPRESA
    if rol == "solicitante" and not cerrada:
        return None
    if de_la_empresa and not permisos_empresa.puede(current_user, "ver_pagos"):
        return None
    factura = de(db, orden)
    archivo = db.query(Archivo).filter(Archivo.id == factura.archivo_id).first() if factura else None
    quien = None
    if factura and rol != "solicitante":
        quien = permisos_empresa.nombres_de(db, orden.importador_id, [factura.subida_por]).get(str(factura.subida_por))
    return {
        "archivo": {
            "id": archivo.id, "nombre": archivo.nombre, "extension": archivo.extension,
            "url": f"/documentos/archivos/{archivo.id}/descargar",
        } if archivo else None,
        "numero": factura.numero if factura else None,
        "valor_cop": factura.valor_cop if factura else None,
        "fecha_emision": factura.fecha_emision if factura else None,
        "subida_en": factura.fecha_creacion if factura else None,
        "subida_por": quien,
        "total_operacion_cop": total_operacion(orden),
        # Se avisa antes de cerrar; no lo impide (el saldo se puede pagar por fuera de Zarpi).
        "saldo_pendiente_cop": None if rol == "solicitante" else pagos_orden.saldo_pendiente(db, orden),
        "fecha_minima": _fecha_minima(orden),
        "puede_cerrar": (
            not cerrada and de_la_empresa and orden.recibido_confirmado_en is not None
            and permisos_empresa.puede(current_user, "cerrar")
        ),
    }


def _bloqueada(db: Session, orden_id: str, usuario: dict) -> Orden:
    """La operación de la empresa con su fila bloqueada: dos peticiones a la vez no cierran dos veces."""
    permisos_empresa.exigir(usuario, "cerrar")
    orden = db.query(Orden).filter(
        Orden.id == orden_id, Orden.importador_id == usuario.get("importador_id"),
    ).with_for_update().populate_existing().first()
    if orden is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Operación no encontrada")
    return orden


def _exigir_por_facturar(orden: Orden) -> None:
    if _estado(orden) == EstadoOrden.cerrada.value:
        raise _error(status.HTTP_409_CONFLICT, "La operación ya está cerrada; su factura no se puede cambiar.")
    if _estado(orden) != EstadoOrden.entregado.value or orden.recibido_confirmado_en is None:
        raise _error(status.HTTP_409_CONFLICT, operacion_estado.MENSAJE_FALTA_RECIBIDO)


def adjuntar(db: Session, orden_id: str, usuario: dict, archivo_id: str) -> Orden:
    """Guarda (o reemplaza) el archivo de la factura. No cierra ni avisa. No hace commit."""
    orden = _bloqueada(db, orden_id, usuario)
    _exigir_por_facturar(orden)
    archivo = db.query(Archivo).filter(Archivo.id == archivo_id, Archivo.deleted_at.is_(None)).first()
    if archivo is None or archivo.owner_user_id != str(usuario["user_id"]):
        raise _error(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")
    if (archivo.extension or "").lower() not in EXTENSIONES_FACTURA or (archivo.size_bytes or 0) > MAX_FACTURA_BYTES:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, MENSAJE_ARCHIVO_FACTURA)
    factura = de(db, orden)
    if factura and factura.archivo_id == archivo.id:
        return orden
    en_uso = (
        db.query(FacturaOrden.id).filter(FacturaOrden.archivo_id == archivo.id).first()
        or db.query(SoporteEtapaOrden.id).filter(SoporteEtapaOrden.archivo_id == archivo.id).first()
    )
    if en_uso:
        raise _error(status.HTTP_409_CONFLICT, "Ese archivo ya está asociado a una operación.")
    _borrar(db, orden, factura)
    db.add(FacturaOrden(orden_id=str(orden.id), archivo_id=archivo.id, subida_por=str(usuario["user_id"])))
    db.flush()
    return orden


def quitar(db: Session, orden_id: str, usuario: dict) -> Orden:
    """Quita la factura antes de cerrar. No hace commit."""
    orden = _bloqueada(db, orden_id, usuario)
    _exigir_por_facturar(orden)
    _borrar(db, orden, de(db, orden))
    return orden


def _borrar(db: Session, orden: Orden, factura: Optional[FacturaOrden]) -> None:
    if factura is None:
        return
    # Las de antes del 15 dic 2026 también están como soporte de la etapa «cerrada».
    db.query(SoporteEtapaOrden).filter(
        SoporteEtapaOrden.orden_id == str(orden.id), SoporteEtapaOrden.archivo_id == factura.archivo_id,
    ).delete(synchronize_session=False)
    archivo = db.query(Archivo).filter(Archivo.id == factura.archivo_id).first()
    if archivo is not None and archivo.origen == ORIGEN_FACTURA:
        soft_delete_file(archivo)
    db.delete(factura)
    db.flush()


def cerrar(db: Session, orden_id: str, usuario: dict, *, numero: str, valor_cop: int, fecha_emision: date) -> Orden:
    """Valida la factura y cierra la operación. Si ya estaba cerrada no hace nada. No hace commit."""
    orden = _bloqueada(db, orden_id, usuario)
    if _estado(orden) == EstadoOrden.cerrada.value:
        return orden
    _exigir_por_facturar(orden)
    factura = de(db, orden)
    if factura is None:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_ARCHIVO_FACTURA)
    numero = " ".join(numero.split())
    if not 1 <= len(numero) <= 30:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escribe el número de la factura.")
    total = total_operacion(orden)
    if total is not None and abs(valor_cop - total) > TOLERANCIA_COP:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"La factura dice {pesos(valor_cop)} y la operación {pesos(total)}. "
            "Corrige el valor o sube la factura correcta.",
        )
    if not _fecha_minima(orden) <= fecha_emision <= ahora_colombia().date():
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Revisa la fecha de emisión.")
    ahora = datetime.utcnow()
    factura.numero, factura.valor_cop, factura.fecha_emision = numero, valor_cop, fecha_emision
    orden.cerrada_en = ahora
    orden.cerrada_por = str(usuario["user_id"])
    db.flush()
    operacion_estado.aplicar_cambio(db, orden, EstadoOrden.cerrada.value, usuario, ahora)
    return orden


def acceso_al_archivo(db: Session, archivo_id: str, current_user: dict) -> Optional[bool]:
    """Si el archivo es una factura, ¿la puede ver? None si no lo es."""
    orden = (
        db.query(Orden).join(FacturaOrden, FacturaOrden.orden_id == Orden.id)
        .filter(FacturaOrden.archivo_id == archivo_id).first()
    )
    if orden is None:
        return None
    rol = current_user.get("rol")
    if rol == "admin":
        return True
    if rol == "solicitante":
        return (orden.solicitante_id == str(current_user.get("user_id"))
                and _estado(orden) == EstadoOrden.cerrada.value)
    return (
        orden.importador_id == current_user.get("importador_id")
        and permisos_empresa.puede(current_user, "ver_pagos")
    )


def exigir_borrable(db: Session, *, archivo_id: Optional[str] = None, carpeta_id: Optional[str] = None) -> None:
    """La factura de una operación no se borra desde la gestión documental."""
    consulta = db.query(FacturaOrden.id).join(Archivo, Archivo.id == FacturaOrden.archivo_id)
    consulta = consulta.filter(Archivo.id == archivo_id) if archivo_id else consulta.filter(Archivo.carpeta_id == carpeta_id)
    if consulta.first():
        raise _error(
            status.HTTP_409_CONFLICT,
            "Aquí está la factura de una operación y no se puede borrar. Si la operación sigue abierta, "
            "quítala desde su tarjeta «Factura de la operación».",
        )
