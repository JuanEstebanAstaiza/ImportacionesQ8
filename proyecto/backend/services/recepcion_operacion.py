"""Recepción de la operación: «¿lo recibiste bien?» (punto 51 de la revisión del 9 dic).

Cuando la importadora marca «Entregado», el comprador tiene
`importacion.dias_confirmar_recibido` días hábiles (5 por defecto) para:

- confirmar que lo recibió completo (`confirmar`), o
- reportar una novedad (`reportar_novedad`): abre una disputa que revisa el
  equipo de Zarpi y detiene el plazo mientras siga abierta. Cerrada la disputa,
  el plazo vuelve a contar desde el reporte, para que el comprador alcance a
  confirmar.

Sin respuesta dentro del plazo se confirma solo (`revisar_pendientes`, en la
pasada periódica de plazos). Con el recibido confirmado, un administrador de la
importadora sube la factura y cierra la operación (`services/factura_orden.py`).
La valoración de la importadora se pide desde el recibido, no antes.
"""
from datetime import datetime
from typing import Dict, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.orden import EstadoOrden, Orden
from services import operacion_estado


def _valor(estado) -> str:
    return estado.value if isinstance(estado, EstadoOrden) else str(estado)


def _base_plazo(orden: Orden) -> Optional[datetime]:
    fechas = [f for f in (orden.entregado_en, orden.novedad_reportada_en) if f]
    return max(fechas) if fechas else None


def pendiente(orden: Orden) -> bool:
    """Entregada y el comprador todavía no confirma."""
    return _valor(orden.estado) == EstadoOrden.entregado.value and orden.recibido_confirmado_en is None


def plazo_confirmacion(db: Session, orden: Orden) -> Optional[datetime]:
    """Hasta cuándo (UTC sin zona) puede responder el comprador, o None si no corre."""
    base = _base_plazo(orden)
    if not pendiente(orden) or base is None:
        return None
    from services import parametros_importacion as parametros
    from utils.dias_habiles import fin_dias_habiles

    return fin_dias_habiles(base, parametros.numero(db, "dias_confirmar_recibido"))


def a_dict(db: Session, orden: Orden, rol: Optional[str], user_id: Optional[str]) -> Dict:
    limite = plazo_confirmacion(db, orden)
    es_cliente = rol == "solicitante" and str(user_id) == str(orden.solicitante_id)
    return {
        "entregado_en": orden.entregado_en,
        "confirmar_hasta": limite,
        "recibido_confirmado_en": orden.recibido_confirmado_en,
        "recibido_automatico": bool(orden.recibido_automatico),
        "novedad": orden.novedad_recepcion,
        "novedad_reportada_en": orden.novedad_reportada_en,
        "novedad_abierta": bool(orden.en_disputa and orden.novedad_recepcion),
        "puede_confirmar": es_cliente and pendiente(orden),
        "puede_reportar": es_cliente and pendiente(orden) and not orden.en_disputa,
        "falta_para_cerrar": (
            operacion_estado.falta_para_cerrar(orden)
            if _valor(orden.estado) == EstadoOrden.entregado.value else None
        ),
    }


def _avisar_empresa(db: Session, orden: Orden, titulo: str, mensaje: str, evento: str) -> None:
    from services.notificacion_service import notificar
    from services.pagos_orden import _empresa, codigo

    for usuario_id in _empresa(db, orden):
        notificar(
            db, usuario_id=usuario_id, tipo="orden", titulo=f"{titulo} · {codigo(orden)}", mensaje=mensaje,
            data={"orden_id": str(orden.id), "evento": evento}, enlace_relativo="/ordenes",
        )


def _confirmar(db: Session, orden: Orden, *, automatico: bool, ahora: datetime) -> None:
    orden.recibido_confirmado_en = ahora
    orden.recibido_automatico = automatico
    orden.fecha_actualizacion = ahora
    producto = operacion_estado.de_producto(db, orden)
    texto = ("Pasó el plazo sin novedades: la operación se dio por recibida." if automatico
             else "El comprador confirmó que recibió el pedido completo.")
    operacion_estado.anotar_en_chat(
        db, orden=orden, remitente_id=orden.solicitante_id, contenido=texto,
        metadata={"tipo_evento": "recibido_confirmado", "orden_id": str(orden.id), "automatico": automatico},
    )
    _avisar_empresa(
        db, orden, "Pedido recibido",
        f"{texto} Ya se puede subir la factura electrónica y cerrar la operación: lo hace un administrador.",
        "recibido_confirmado",
    )
    if automatico:
        from services.notificacion_service import notificar

        notificar(
            db, usuario_id=orden.solicitante_id, tipo="orden", titulo="Dimos por recibida tu operación",
            mensaje=(f"Pasó el plazo para confirmar el recibido de tu operación{producto} sin novedades, "
                     "así que se dio por recibida. Cuéntanos cómo te fue calificando a la importadora."),
            data={"orden_id": str(orden.id), "evento": "recibido_automatico"}, enlace_relativo="/ordenes",
        )


def confirmar(db: Session, orden: Orden, usuario: dict, ahora: Optional[datetime] = None,
              fotos: Optional[list] = None) -> None:
    """El comprador confirma que lo recibió completo."""
    if str(usuario.get("user_id")) != str(orden.solicitante_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo el comprador de la operación confirma el recibido")
    if not pendiente(orden):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "La operación no está esperando tu confirmación de recibido" if orden.recibido_confirmado_en is None
            else "Ya confirmaste el recibido de esta operación",
        )
    if fotos:
        from services import fotos_operacion

        fotos_operacion.guardar(db, orden, usuario["user_id"], fotos, fotos_operacion.RECIBIDO)
    _confirmar(db, orden, automatico=False, ahora=ahora or datetime.utcnow())


def reportar_novedad(db: Session, orden: Orden, usuario: dict, motivo: str,
                     ahora: Optional[datetime] = None, *, fotos: Optional[list] = None,
                     no_coincide: bool = False, video: Optional[str] = None) -> str:
    """Abre una disputa con lo que pasó; el plazo para confirmar se detiene. Devuelve el id.

    `no_coincide`: lo que llegó no es lo de la foto de la propuesta. Pide la foto del
    comprador como prueba y cuenta en la valoración de la importadora (resena_service).
    """
    from models.disputa import (
        Disputa, EstadoDisputa, EvidenciaDisputa, MensajeDisputa, TipoEvidenciaDisputa, TipoMensajeDisputa,
    )
    from services import fotos_operacion

    ahora = ahora or datetime.utcnow()
    user_id = str(usuario.get("user_id"))
    if user_id != str(orden.solicitante_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo el comprador de la operación reporta novedades")
    if not pendiente(orden):
        raise HTTPException(status.HTTP_409_CONFLICT, "Las novedades se reportan antes de confirmar el recibido")
    abierta = db.query(Disputa).filter(
        Disputa.orden_id == str(orden.id),
        Disputa.estado.notin_((EstadoDisputa.resuelta.value, EstadoDisputa.cerrada.value)),
    ).first()
    if abierta or orden.en_disputa:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya hay una novedad abierta para esta operación")

    if no_coincide and not fotos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Sube una foto de lo que llegó.")
    if video:
        from models.documental import Archivo

        propio = db.query(Archivo).filter(
            Archivo.id == str(video), Archivo.owner_user_id == user_id,
            Archivo.tipo_recurso == "video", Archivo.deleted_at.is_(None),
        ).first()
        if propio is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Sube el video desde esta pantalla.")

    orden.en_disputa = True
    orden.producto_no_coincide = bool(no_coincide)
    orden.motivo_disputa = motivo
    orden.novedad_recepcion = motivo
    orden.novedad_reportada_en = ahora
    orden.fecha_actualizacion = ahora
    disputa = Disputa(
        id=str(uuid4()), orden_id=str(orden.id), abierta_por_usuario_id=user_id,
        estado=EstadoDisputa.abierta.value, motivo=motivo,
    )
    db.add(disputa)
    db.flush()
    db.add(MensajeDisputa(
        id=str(uuid4()), disputa_id=disputa.id, autor_id=user_id,
        contenido=f"Novedad en la entrega: {motivo}", tipo=TipoMensajeDisputa.sistema.value,
    ))
    if fotos:
        for foto in fotos_operacion.guardar(db, orden, user_id, fotos, fotos_operacion.RECIBIDO):
            db.add(EvidenciaDisputa(
                id=str(uuid4()), disputa_id=disputa.id, subido_por_usuario_id=user_id,
                url=f"/documentos/archivos/{foto.archivo_id}/descargar", tipo=TipoEvidenciaDisputa.imagen.value,
                descripcion="Foto de lo que recibió el comprador",
            ))
    if video:
        db.add(EvidenciaDisputa(
            id=str(uuid4()), disputa_id=disputa.id, subido_por_usuario_id=user_id,
            url=f"/documentos/archivos/{video}/descargar", tipo=TipoEvidenciaDisputa.otro.value,
            descripcion="Video de lo que recibió el comprador",
        ))
    operacion_estado.anotar_en_chat(
        db, orden=orden, remitente_id=user_id,
        contenido=f"El comprador reportó una novedad en la entrega: {motivo}",
        metadata={"tipo_evento": "novedad_recepcion", "orden_id": str(orden.id)},
    )
    _avisar_empresa(
        db, orden, "Novedad en la entrega",
        f"El comprador reportó una novedad en la entrega: «{motivo}». El equipo de Zarpi la revisa con ustedes.",
        "novedad_recepcion",
    )
    return disputa.id


def revisar_pendientes(db: Session, ahora: datetime) -> int:
    """Pasada periódica: confirma solas las entregas cuyo plazo venció. Devuelve cuántas."""
    ids = db.query(Orden.id).filter(
        Orden.estado == EstadoOrden.entregado.value,
        Orden.recibido_confirmado_en.is_(None),
        Orden.en_disputa.is_(False),
        Orden.entregado_en.isnot(None),
    ).order_by(Orden.id).all()
    confirmadas = 0
    for (orden_id,) in ids:
        orden = db.query(Orden).filter(Orden.id == orden_id).with_for_update().populate_existing().first()
        if orden is None or orden.en_disputa:
            continue
        limite = plazo_confirmacion(db, orden)
        if limite is None or ahora <= limite:
            continue
        _confirmar(db, orden, automatico=True, ahora=ahora)
        confirmadas += 1
        db.commit()
    return confirmadas
