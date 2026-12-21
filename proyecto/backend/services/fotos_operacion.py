"""Las fotos de la operación: el lote antes del despacho y lo que llegó.

Antes de marcar «En tránsito» la importadora sube fotos del lote real. El comprador
tiene `importacion.dias_objetar_fotos` días calendario (2 por defecto) para decir que
algo no se ve como la propuesta; no tiene que aprobarlas: si el plazo pasa sin dudas,
el despacho se puede marcar. Una duda frena el despacho hasta que la importadora la
responda o suba fotos nuevas, y entonces el plazo vuelve a empezar.

Solo aplica a operaciones nacidas del formato único de propuesta: las anteriores no
tienen fotos con qué comparar.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.documental import Archivo
from models.orden import EstadoOrden, FotoOrden, Orden
from models.usuario import Usuario
from services import operacion_estado, permisos_empresa

PREDESPACHO, RECIBIDO = "predespacho", "recibido"
MAXIMAS = 10

MENSAJE_FALTAN = "Sube las fotos del lote antes de marcar el despacho."
MENSAJE_DUDA = "El comprador tiene una duda sobre las fotos. Respóndela o sube fotos nuevas para poder despachar."


def _valor(estado) -> str:
    return estado.value if isinstance(estado, EstadoOrden) else str(estado)


def _formulario(orden: Orden) -> dict:
    from services.formulario_propuesta import leer

    return (leer(orden.condiciones_adicionales) or {}).get("formulario") or {}


def aplica(orden: Orden) -> bool:
    return bool(orden.flujo_operativo_v2 and _formulario(orden).get("lineas"))


def _duda_abierta(orden: Orden) -> bool:
    return orden.objecion_en is not None and orden.objecion_respondida_en is None


def bloqueo(orden: Orden, ahora: Optional[datetime] = None) -> Optional[str]:
    """Por qué todavía no se puede marcar el despacho, o None."""
    from utils.dias_habiles import fecha_colombia_texto

    if not aplica(orden) or _valor(orden.estado) != EstadoOrden.en_produccion.value:
        return None
    if orden.fotos_enviadas_en is None:
        return MENSAJE_FALTAN
    if orden.fotos_aceptadas_en is not None:
        return None
    if _duda_abierta(orden):
        return MENSAJE_DUDA
    if orden.objetar_hasta and (ahora or datetime.utcnow()) <= orden.objetar_hasta:
        return (f"El comprador puede revisar las fotos hasta el final del {fecha_colombia_texto(orden.objetar_hasta)}. "
                "Si no tiene dudas, después puedes marcar el despacho.")
    return None


def _a_json(foto: FotoOrden) -> dict:
    return {
        "id": foto.id, "url": f"/documentos/archivos/{foto.archivo_id}/descargar",
        "tomada_el": foto.tomada_el, "fecha": foto.fecha_creacion,
    }


def a_dict(db: Session, orden: Orden, current_user: dict) -> Optional[Dict]:
    """Las fotos tal como las ve quien mira, o None en las operaciones anteriores."""
    if not aplica(orden):
        return None
    ahora = datetime.utcnow()
    fotos = db.query(FotoOrden).filter(FotoOrden.orden_id == str(orden.id)).order_by(
        FotoOrden.fecha_creacion, FotoOrden.id).all()
    del_lote = [f for f in fotos if f.momento == PREDESPACHO]
    ultima = max((f.ronda for f in del_lote), default=0)
    en_produccion = _valor(orden.estado) == EstadoOrden.en_produccion.value
    es_cliente = current_user.get("rol") == "solicitante" and str(current_user.get("user_id")) == str(orden.solicitante_id)
    de_la_empresa = (current_user.get("importador_id") == orden.importador_id
                     and permisos_empresa.puede(current_user, "operar"))
    enviadas = orden.fotos_enviadas_en is not None
    en_plazo = bool(orden.objetar_hasta and ahora <= orden.objetar_hasta)
    return {
        "de_la_propuesta": _formulario(orden).get("fotos") or [],
        "del_lote": [_a_json(f) for f in del_lote if f.ronda == ultima],
        "recibidas": [_a_json(f) for f in fotos if f.momento == RECIBIDO],
        "enviadas_en": orden.fotos_enviadas_en,
        "objetar_hasta": orden.objetar_hasta,
        "aceptadas_en": orden.fotos_aceptadas_en,
        "duda": orden.objecion_texto,
        "duda_en": orden.objecion_en,
        "respuesta": orden.objecion_respuesta,
        "respondida_en": orden.objecion_respondida_en,
        "puede_subir": de_la_empresa and en_produccion and orden.fotos_aceptadas_en is None,
        "puede_responder": de_la_empresa and en_produccion and _duda_abierta(orden),
        "puede_objetar": es_cliente and en_produccion and enviadas and en_plazo
            and orden.fotos_aceptadas_en is None and not _duda_abierta(orden),
        "puede_aceptar": es_cliente and en_produccion and enviadas and orden.fotos_aceptadas_en is None
            and (en_plazo or _duda_abierta(orden)),
        "bloqueo": bloqueo(orden, ahora),
    }


def guardar(db: Session, orden: Orden, usuario_id: str, archivo_ids: List[str], momento: str, *,
            ronda: int = 1, tomada_el=None) -> List[FotoOrden]:
    """Fotos ya subidas por esa persona a sus documentos. No hace commit."""
    ids = list(dict.fromkeys(archivo_ids))
    propias = db.query(Archivo.id).filter(
        Archivo.id.in_(ids), Archivo.owner_user_id == str(usuario_id), Archivo.tipo_recurso == "imagen",
        Archivo.deleted_at.is_(None),
    ).count()
    if propias != len(ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Sube las fotos como imágenes desde esta pantalla.")
    filas = [FotoOrden(orden_id=str(orden.id), momento=momento, ronda=ronda, archivo_id=i, tomada_el=tomada_el,
                       subida_por=str(usuario_id)) for i in ids]
    db.add_all(filas)
    db.flush()
    return filas


def _plazo(db: Session, ahora: datetime) -> datetime:
    """Final del día en Colombia, tantos días calendario después."""
    from services import parametros_importacion as parametros

    local = ahora - timedelta(hours=5) + timedelta(days=parametros.numero(db, "dias_objetar_fotos"))
    fin = local.replace(hour=23, minute=59, second=59, microsecond=0, tzinfo=None)
    return fin + timedelta(hours=5)


def _exigir_en_produccion(orden: Orden) -> None:
    if not aplica(orden) or _valor(orden.estado) != EstadoOrden.en_produccion.value:
        raise HTTPException(status.HTTP_409_CONFLICT, "Las fotos del lote se revisan mientras la operación está en producción.")


def _avisar_comprador(db: Session, orden: Orden, titulo: str, mensaje: str, evento: str) -> None:
    from services.notificacion_service import notificar
    from services.pagos_orden import codigo

    notificar(
        db, usuario_id=orden.solicitante_id, tipo="orden", titulo=f"{titulo} · {codigo(orden)}", mensaje=mensaje,
        data={"orden_id": str(orden.id), "evento": evento}, enlace_relativo="/ordenes",
    )


def _avisar_empresa(db: Session, orden: Orden, titulo: str, mensaje: str, evento: str) -> None:
    from services.recepcion_operacion import _avisar_empresa as avisar

    avisar(db, orden, titulo, mensaje, evento)


def subir(db: Session, orden: Orden, usuario: Usuario, archivo_ids: List[str], tomada_el=None) -> None:
    """La importadora sube las fotos del lote (o las reemplaza) y empieza el plazo del comprador."""
    from utils.dias_habiles import ahora_colombia, fecha_colombia_texto

    _exigir_en_produccion(orden)
    if orden.fotos_aceptadas_en is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "El comprador ya dio el visto bueno a las fotos del lote.")
    if tomada_el and tomada_el > ahora_colombia().date():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "La fecha de las fotos no puede ser futura.")
    ahora = datetime.utcnow()
    anterior = db.query(FotoOrden.ronda).filter(
        FotoOrden.orden_id == str(orden.id), FotoOrden.momento == PREDESPACHO,
    ).order_by(FotoOrden.ronda.desc()).first()
    guardar(db, orden, usuario.id, archivo_ids, PREDESPACHO, ronda=(anterior.ronda + 1) if anterior else 1,
            tomada_el=tomada_el)
    if _duda_abierta(orden):
        orden.objecion_respuesta = "La importadora subió fotos nuevas del lote."
        orden.objecion_respondida_en = ahora
    orden.fotos_enviadas_en = ahora
    orden.objetar_hasta = _plazo(db, ahora)
    orden.fecha_actualizacion = ahora
    hasta = fecha_colombia_texto(orden.objetar_hasta)
    _avisar_comprador(
        db, orden, "Fotos de tu pedido antes del despacho",
        f"La importadora subió fotos del lote{operacion_estado.de_producto(db, orden)}. Compáralas con la propuesta: si algo "
        f"no se ve igual, dilo antes del final del {hasta}. No tienes que aprobarlas.", "fotos_predespacho",
    )
    operacion_estado.anotar_en_chat(
        db, orden=orden, remitente_id=usuario.id,
        contenido=f"La importadora subió las fotos del lote antes del despacho. El comprador las puede revisar hasta el {hasta}.",
        metadata={"tipo_evento": "fotos_predespacho", "orden_id": str(orden.id)},
    )


def objetar(db: Session, orden: Orden, texto: str) -> None:
    _exigir_en_produccion(orden)
    ahora = datetime.utcnow()
    if orden.fotos_enviadas_en is None or orden.fotos_aceptadas_en is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No hay fotos del lote por revisar.")
    if _duda_abierta(orden):
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya enviaste una duda. La importadora te responde aquí mismo.")
    if orden.objetar_hasta and ahora > orden.objetar_hasta:
        raise HTTPException(status.HTTP_409_CONFLICT, "El plazo para revisar las fotos del lote terminó.")
    orden.objecion_texto, orden.objecion_en = texto, ahora
    orden.objecion_respuesta = orden.objecion_respondida_en = None
    orden.fecha_actualizacion = ahora
    _avisar_empresa(
        db, orden, "Duda sobre las fotos del lote",
        f"El comprador tiene una duda sobre las fotos: «{texto}». Respóndela o sube fotos nuevas; mientras tanto no se puede "
        "marcar el despacho.", "duda_fotos",
    )
    operacion_estado.anotar_en_chat(
        db, orden=orden, remitente_id=orden.solicitante_id,
        contenido=f"El comprador tiene una duda sobre las fotos del lote: {texto}",
        metadata={"tipo_evento": "duda_fotos", "orden_id": str(orden.id)},
    )


def responder(db: Session, orden: Orden, usuario_id: str, texto: str) -> None:
    from utils.dias_habiles import fecha_colombia_texto

    _exigir_en_produccion(orden)
    if not _duda_abierta(orden):
        raise HTTPException(status.HTTP_409_CONFLICT, "No hay una duda por responder.")
    ahora = datetime.utcnow()
    orden.objecion_respuesta, orden.objecion_respondida_en = texto, ahora
    orden.objetar_hasta = _plazo(db, ahora)
    orden.fecha_actualizacion = ahora
    _avisar_comprador(
        db, orden, "Respondieron tu duda sobre las fotos",
        f"La importadora respondió: «{texto}». Si todavía no te convence, dilo antes del final del "
        f"{fecha_colombia_texto(orden.objetar_hasta)}.", "respuesta_fotos",
    )
    operacion_estado.anotar_en_chat(
        db, orden=orden, remitente_id=usuario_id, contenido=f"Respuesta sobre las fotos del lote: {texto}",
        metadata={"tipo_evento": "respuesta_fotos", "orden_id": str(orden.id)},
    )


def aceptar(db: Session, orden: Orden) -> None:
    _exigir_en_produccion(orden)
    if orden.fotos_enviadas_en is None or orden.fotos_aceptadas_en is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No hay fotos del lote por revisar.")
    ahora = datetime.utcnow()
    orden.fotos_aceptadas_en = orden.fecha_actualizacion = ahora
    if _duda_abierta(orden):
        orden.objecion_respondida_en = ahora
    _avisar_empresa(
        db, orden, "Las fotos del lote se ven bien",
        "El comprador revisó las fotos y se ven como la propuesta. Ya puedes marcar el despacho.", "fotos_aceptadas",
    )
    operacion_estado.anotar_en_chat(
        db, orden=orden, remitente_id=orden.solicitante_id,
        contenido="El comprador revisó las fotos del lote: se ven como la propuesta.",
        metadata={"tipo_evento": "fotos_aceptadas", "orden_id": str(orden.id)},
    )


def acceso_al_archivo(db: Session, archivo_id: str, current_user: dict) -> bool:
    """Las ven el comprador, la empresa de la operación y el equipo de Zarpi."""
    fila = db.query(Orden.solicitante_id, Orden.importador_id).join(
        FotoOrden, FotoOrden.orden_id == Orden.id).filter(FotoOrden.archivo_id == archivo_id).first()
    if fila is None:
        return False
    if current_user.get("rol") in ("admin", "soporte"):
        return True
    if current_user.get("rol") == "solicitante":
        return fila.solicitante_id == str(current_user.get("user_id"))
    return bool(current_user.get("importador_id")) and fila.importador_id == current_user.get("importador_id")


def exigir_borrable(db: Session, archivo_id: str) -> None:
    """Las fotos de una operación o de una propuesta enviada son lo que se compara: no se borran."""
    from models.propuesta import EstadoPropuesta, Propuesta

    en_uso = db.query(FotoOrden.id).filter(FotoOrden.archivo_id == archivo_id).first() or db.query(Propuesta.id).filter(
        Propuesta.estado != EstadoPropuesta.borrador.value,
        Propuesta.condiciones_adicionales.like(f"%/documentos/archivos/{archivo_id}/%"),
    ).first()
    if en_uso:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Esta foto es parte de una propuesta o de una operación y no se puede borrar.")
