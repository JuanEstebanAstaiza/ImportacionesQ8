"""Reglas de negocio de Zarpi Liquidaciones.

Ciclo de un lote:
    en_revision → publicado → reservado → vendido
         ↓            ↓           ↓
     rechazado   cerrado_sin_venta  (cancelada o vencida la reserva: vuelve a publicado)

- El vendedor publica; el equipo de Zarpi revisa y aprueba o rechaza con motivos.
- Precio fijo: el primero en dar clic en «Comprar lote» lo reserva.
- El vendedor tiene `horas_para_confirmar` (48 h) para marcarlo vendido; si no,
  la reserva vence y el lote vuelve a estar disponible.
- Zarpi no recibe el dinero ni mueve la mercancía: pago y entrega son entre las
  partes, que se coordinan por el chat de la operación.

Los vencimientos se aplican de forma perezosa (`vencer_pendientes`) al leer, en
vez de con una tarea programada: así el estado siempre es correcto cuando
alguien lo mira, sin depender de que un proceso aparte esté vivo.
"""
from __future__ import annotations

import re
import hashlib
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError
from sqlalchemy.orm import Session

from liquidaciones import archivos, avisos, parametros
from liquidaciones import chat as chat_reserva
from liquidaciones.db import BUCKET_DOCUMENTOS, BUCKET_MEDIOS
from liquidaciones.identidad import ROLES_CLIENTE, cuenta_de, es_empresa, es_equipo
from services import cuentas_prueba

ESTADOS_LOTE = ("en_revision", "publicado", "rechazado", "reservado", "vendido", "cerrado_sin_venta")
ESTADOS_EN_CATALOGO = ("publicado", "reservado")
MAX_MENSAJES = 500
ESTADOS_ENTREGA = {
    "pendiente",
    "listo_para_recoger",
    "recogido",
    "despachado",
    "recibido",
}


def _ahora() -> datetime:
    return datetime.utcnow()


def _iso(fecha: Optional[datetime]) -> Optional[str]:
    # Las fechas se guardan en UTC sin zona; la «Z» evita que el navegador las
    # lea como hora local y descuadre las cuentas regresivas.
    return f"{fecha.isoformat(timespec='seconds')}Z" if fecha else None


def _error(codigo: int, detalle: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalle)


# LQ1: la venta se cierra cuando el lote llegó (recogido o recibido) y el vendedor
# adjuntó la factura. «Vendida» sin factura con la entrega hecha es «por facturar».
ENTREGAS_FINALES = ("recogido", "recibido")
ESTADOS_VENTA = ("vendida", "cerrada")


def _por_facturar(op: Dict) -> bool:
    return op.get("estado") == "vendida" and op.get("estado_entrega") in ENTREGAS_FINALES and not op.get("facturas")


def _cerrar_si_completa(db: Database, sql: Optional[Session], operacion_id: str) -> bool:
    op = db.operaciones.find_one({"_id": operacion_id})
    if not op or op.get("estado") != "vendida" or op.get("estado_entrega") not in ENTREGAS_FINALES or not op.get("facturas"):
        return False
    cambio = db.operaciones.update_one({"_id": operacion_id, "estado": "vendida"},
                                       {"$set": {"estado": "cerrada", "finalizada_en": _ahora()}})
    if not cambio.modified_count:
        return False
    texto = "Entrega confirmada y factura adjunta: la operación quedó cerrada."
    chat_reserva.avisar_en_chat(db, sql, op, texto)
    for lado, cuenta in (("vendedor", op["cuenta_vendedor"]), ("comprador", op["cuenta_comprador"])):
        avisos.avisar(sql, cuenta=cuenta, tipo="liquidacion_cerrada", titulo="Operación cerrada",
                      mensaje=f"«{op['lote']['nombre']}»: {texto}", data={"operacion_id": operacion_id, "lado": lado},
                      enlace=f"/liquidaciones/operaciones/{operacion_id}")
    return True


def pagos_obligatorios(sql: Optional[Session]) -> bool:
    """Módulo «Pagos en Liquidaciones»: encendido, el vendedor confirma el comprobante
    y no entrega (listo para recoger o despachado) sin un pago confirmado."""
    if sql is None:
        return True
    from services import modulos

    return modulos.activo(sql, "pagos_liquidaciones")


def _estado_comprobante(referencia: Dict) -> str:
    # Los comprobantes anteriores a la revisión no tienen estado: quedan por revisar.
    return referencia.get("estado") or "enviado"


def _pago_confirmado(op: Dict) -> bool:
    return any(_estado_comprobante(r) == "confirmado" for r in op.get("comprobantes_pago", []) if isinstance(r, dict))


def transicion_entrega_valida(entrega: str, actual: str, siguiente: str, lado: str) -> bool:
    transiciones = {
        ("comprador_recoge", "pendiente", "listo_para_recoger", "vendedor"),
        ("comprador_recoge", "listo_para_recoger", "recogido", "comprador"),
        ("vendedor_despacha", "pendiente", "despachado", "vendedor"),
        ("vendedor_despacha", "despachado", "recibido", "comprador"),
    }
    return (entrega, actual, siguiente, lado) in transiciones


def _clave_lectura(cuenta: str) -> str:
    return hashlib.sha256(cuenta.encode("utf-8")).hexdigest()


def _notificar_disponibilidad(db: Database, sql: Optional[Session], lote: Dict) -> None:
    if lote.get("estado") != "publicado":
        return
    ahora = _ahora()
    suscripciones = db.avisos_disponibilidad.find({"lote_id": lote["_id"], "estado": "pendiente"})
    for suscripcion in suscripciones:
        reclamada = db.avisos_disponibilidad.update_one(
            {"_id": suscripcion["_id"], "estado": "pendiente"},
            {"$set": {"estado": "avisado", "avisado_en": ahora}},
        )
        if not reclamada.modified_count:
            continue
        avisos.avisar(
            sql,
            cuenta=suscripcion["cuenta"],
            tipo="liquidacion_disponible",
            titulo="El lote volvió a estar disponible",
            mensaje=f"«{lote['nombre']}» está disponible para reservar. No se reservó automáticamente.",
            data={"lote_id": lote["_id"]},
            enlace=f"/liquidaciones/lotes/{lote['_id']}",
        )


# ==================== Activación ====================

def obtener_activacion(db: Database, cuenta: str) -> Optional[Dict]:
    return db.activaciones.find_one({"_id": cuenta})


def prellenado(sql: Session, usuario: dict) -> Dict[str, Any]:
    """Datos que la plataforma ya conoce, para no volver a pedirlos."""
    from models.importador import Importador
    from models.usuario import Usuario

    fila = sql.query(Usuario).filter(Usuario.id == usuario["user_id"]).first()
    datos: Dict[str, Any] = {
        "razon_social": "", "nit": "", "tipo_persona": "juridica", "contacto": "",
        "ciudad": "", "direccion": "", "telefono": "", "email": "",
    }
    if fila:
        datos.update({
            "razon_social": fila.razon_social or "",
            "nit": fila.nit or "",
            "tipo_persona": fila.tipo_persona or "juridica",
            "contacto": fila.nombre or "",
            "telefono": f"{fila.indicativo_pais_telefono or ''} {fila.telefono or ''}".strip(),
            "email": fila.email,
        })
    if es_empresa(usuario):
        empresa = sql.query(Importador).filter(Importador.id == usuario["importador_id"]).first()
        if empresa:
            datos["razon_social"] = empresa.nombre_empresa
            datos["tipo_persona"] = "juridica"
    return datos


def a_activacion(doc: Dict, *, privado: bool = True) -> Dict:
    salida = {
        "cuenta": doc["_id"],
        "razon_social": doc.get("razon_social"),
        "nit": doc.get("nit"),
        "tipo_persona": doc.get("tipo_persona"),
        "contacto": doc.get("contacto"),
        "ciudad": doc.get("ciudad"),
        "direccion": doc.get("direccion"),
        "telefono": doc.get("telefono"),
        "email": doc.get("email"),
        "es_empresa": doc["_id"].startswith("empresa:"),
        "suspendida": bool(doc.get("suspendida")),
        "activada_en": _iso(doc.get("declaracion_aceptada_en")),
    }
    if privado:
        salida["rut"] = archivos.ref_documento(doc.get("rut"))
        salida["motivo_suspension"] = doc.get("motivo_suspension")
    return salida


def activar(db: Database, sql: Session, usuario: dict, datos) -> Dict:
    if usuario["rol"] not in ROLES_CLIENTE:
        raise _error(status.HTTP_403_FORBIDDEN, "El equipo de Zarpi no opera en Liquidaciones")
    cuenta = cuenta_de(usuario)
    try:
        rut = archivos.reclamar(db, ids=[datos.rut_archivo_id], tipo="rut", cuenta=cuenta)[0]
    except archivos.ArchivoInvalido as exc:
        raise _error(status.HTTP_400_BAD_REQUEST, str(exc))

    email = prellenado(sql, usuario).get("email")
    ahora = _ahora()
    db.activaciones.update_one(
        {"_id": cuenta},
        {
            "$set": {
                "razon_social": datos.razon_social.strip(),
                "nit": datos.nit.strip(),
                "tipo_persona": datos.tipo_persona,
                "contacto": datos.contacto.strip(),
                "ciudad": datos.ciudad.strip(),
                "direccion": datos.direccion.strip(),
                "telefono": datos.telefono.strip(),
                "email": email,
                "rut": rut,
                "declaracion_aceptada_en": ahora,
                "activada_por": usuario["user_id"],
                "actualizado_en": ahora,
            },
            "$setOnInsert": {"suspendida": False, "creada_en": ahora},
        },
        upsert=True,
    )
    return a_activacion(obtener_activacion(db, cuenta))


def requerir_activa(db: Database, usuario: dict) -> Dict:
    activacion = obtener_activacion(db, cuenta_de(usuario))
    if not activacion:
        raise _error(status.HTTP_403_FORBIDDEN, "Activa tu cuenta de Liquidaciones para continuar")
    if activacion.get("suspendida"):
        raise _error(status.HTTP_403_FORBIDDEN,
                     "Tu cuenta de Liquidaciones está suspendida. Escríbenos desde Soporte técnico.")
    return activacion


def estado_aviso_disponibilidad(db: Database, usuario: dict, lote_id: str) -> Dict:
    lote = db.lotes.find_one({"_id": lote_id}, {"estado": 1, "cuenta_vendedor": 1})
    if not lote:
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    cuenta = cuenta_de(usuario)
    if lote.get("cuenta_vendedor") == cuenta:
        return {"suscrito": False}
    fila = db.avisos_disponibilidad.find_one(
        {"lote_id": lote_id, "cuenta": cuenta, "estado": "pendiente"},
        {"_id": 1},
    )
    return {"suscrito": bool(fila)}


def suscribir_disponibilidad(db: Database, usuario: dict, lote_id: str) -> Dict:
    if usuario["rol"] not in ROLES_CLIENTE:
        raise _error(status.HTTP_403_FORBIDDEN, "Solo una cuenta cliente puede recibir este aviso")
    lote = db.lotes.find_one({"_id": lote_id}, {"estado": 1, "cuenta_vendedor": 1, "nombre": 1})
    if not lote:
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    cuenta = cuenta_de(usuario)
    if lote.get("cuenta_vendedor") == cuenta:
        raise _error(status.HTTP_400_BAD_REQUEST, "No puedes suscribirte a tu propio lote")
    if lote.get("estado") != "reservado":
        raise _error(status.HTTP_409_CONFLICT, "El lote no está reservado por otro comprador")
    if db.operaciones.find_one({"lote_id": lote_id, "cuenta_comprador": cuenta,
                                "estado": {"$in": ["activa", *ESTADOS_VENTA]}}, {"_id": 1}):
        raise _error(status.HTTP_409_CONFLICT, "Ya tienes una operación con este lote")
    db.avisos_disponibilidad.update_one(
        {"lote_id": lote_id, "cuenta": cuenta},
        {"$set": {"estado": "pendiente", "suscrito_en": _ahora()},
         "$setOnInsert": {"_id": str(uuid4())}},
        upsert=True,
    )
    return {"suscrito": True, "mensaje": "Te avisaremos si el lote vuelve a estar disponible."}


def cancelar_suscripcion_disponibilidad(db: Database, usuario: dict, lote_id: str) -> Dict:
    db.avisos_disponibilidad.update_one(
        {"lote_id": lote_id, "cuenta": cuenta_de(usuario), "estado": "pendiente"},
        {"$set": {"estado": "cancelado", "cancelado_en": _ahora()}},
    )
    return {"suscrito": False}


def _contacto_publico(activacion: Optional[Dict]) -> Optional[Dict]:
    if not activacion:
        return None
    return {
        "razon_social": activacion.get("razon_social"),
        "nit": activacion.get("nit"),
        "contacto": activacion.get("contacto"),
        "telefono": activacion.get("telefono"),
        "email": activacion.get("email"),
        "direccion": activacion.get("direccion"),
        "ciudad": activacion.get("ciudad"),
    }


# ==================== Vencimientos ====================

def vencer_pendientes(db: Database, sql: Optional[Session] = None) -> None:
    ahora = _ahora()
    for op in db.operaciones.find({"estado": "activa", "vence_en": {"$lte": ahora}}):
        cambio = db.operaciones.update_one(
            {"_id": op["_id"], "estado": "activa"},
            {"$set": {"estado": "vencida", "cerrada_en": ahora}},
        )
        if not cambio.modified_count:
            continue
        lote = db.lotes.find_one({"_id": op["lote_id"]}) or {}
        nuevo = "cerrado_sin_venta" if lote.get("cierra_en") and lote["cierra_en"] <= ahora else "publicado"
        liberado = db.lotes.update_one({"_id": op["lote_id"], "estado": "reservado"},
                                       {"$set": {"estado": nuevo, "actualizado_en": ahora}})
        if liberado.modified_count and nuevo == "publicado":
            lote_liberado = db.lotes.find_one({"_id": op["lote_id"]})
            if lote_liberado:
                _notificar_disponibilidad(db, sql, lote_liberado)
        chat_reserva.avisar_en_chat(db, sql, op, "La reserva venció sin marcarse como vendida. "
                                    "El lote volvió a estar disponible.")
        avisos.avisar(sql, cuenta=op["cuenta_comprador"], tipo="liquidacion_reserva_vencida",
                      titulo="Tu reserva venció", mensaje=f"La reserva de «{op['lote']['nombre']}» venció.",
                      data={"operacion_id": op["_id"], "lado": "comprador"})
        avisos.avisar(sql, cuenta=op["cuenta_vendedor"], tipo="liquidacion_reserva_vencida",
                      titulo="Una reserva venció", data={"lote_id": op["lote_id"]},
                      mensaje=f"«{op['lote']['nombre']}» volvió a estar disponible.")

    db.lotes.update_many(
        {"estado": "publicado", "cierra_en": {"$lte": ahora}},
        {"$set": {"estado": "cerrado_sin_venta", "actualizado_en": ahora}},
    )


# ==================== Lotes ====================

def _medios(ids: List[str]) -> List[Dict]:
    return [{"id": i, "url": archivos.url_de(BUCKET_MEDIOS, i)} for i in ids or []]


def a_lote(lote: Dict, usuario: Optional[dict] = None) -> Dict:
    propio = bool(usuario and lote.get("cuenta_vendedor") == cuenta_de(usuario))
    privado = propio or bool(usuario and es_equipo(usuario))
    unidades = max(int(lote.get("unidades") or 1), 1)
    salida = {
        "id": lote["_id"],
        "nombre": lote["nombre"],
        "descripcion": lote.get("descripcion") or "",
        "categoria": lote.get("categoria"),
        "unidades": lote.get("unidades"),
        "unidad_venta": lote.get("unidad_venta") or "unidades",
        "condicion": lote.get("condicion"),
        "detalle_condicion": lote.get("detalle_condicion"),
        "fotos": _medios(lote.get("fotos")),
        "videos": _medios(lote.get("videos")),
        "ficha_tecnica": archivos.ref_documento(lote.get("ficha_tecnica")),
        "precio_cop": lote.get("precio_cop"),
        "precio_unidad_cop": int(lote.get("precio_cop") or 0) // unidades,
        "ciudad": lote.get("ciudad"),
        "entrega": lote.get("entrega"),
        "requiere_registro_sanitario": bool(lote.get("requiere_registro_sanitario")),
        "registro_sanitario": lote.get("registro_sanitario"),
        "dias_cierre": lote.get("dias_cierre"),
        "cierra_en": _iso(lote.get("cierra_en")),
        "destacado": bool(lote.get("destacado")),
        "estado": lote.get("estado"),
        "vendedor": {
            "razon_social": (lote.get("vendedor") or {}).get("razon_social"),
            "nit": (lote.get("vendedor") or {}).get("nit"),
            "ciudad": (lote.get("vendedor") or {}).get("ciudad"),
        },
        "es_mio": propio,
        "publicado_en": _iso(lote.get("publicado_en")),
        "enviado_en": _iso(lote.get("enviado_en")),
        "creado_en": _iso(lote.get("creado_en")),
    }
    if privado:
        rechazo = lote.get("rechazo")
        salida["rechazo"] = {
            "motivos": rechazo.get("motivos", []),
            "nota": rechazo.get("nota"),
            "fecha": _iso(rechazo.get("fecha")),
        } if rechazo else None
        salida["cuenta_vendedor"] = lote.get("cuenta_vendedor")
    return salida


def _validar_lote(db: Database, datos, cuenta: str, lote_id: str) -> Optional[Dict]:
    """Valida contra los parámetros del módulo y liga los archivos al lote.
    Devuelve la referencia de la ficha técnica, si la hay."""
    p = parametros.leer(db)
    if not p["fotos_min"] <= len(datos.fotos) <= p["fotos_max"]:
        raise _error(status.HTTP_400_BAD_REQUEST,
                     f"Sube entre {p['fotos_min']} y {p['fotos_max']} fotos reales del lote")
    if len(datos.videos) > p["videos_max"]:
        raise _error(status.HTTP_400_BAD_REQUEST, f"Puedes adjuntar hasta {p['videos_max']} videos")
    if datos.categoria not in p["categorias"]:
        raise _error(status.HTTP_400_BAD_REQUEST, "Elige una categoría de la lista")
    if datos.dias_cierre > p["dias_max_cierre"]:
        raise _error(status.HTTP_400_BAD_REQUEST,
                     f"La fecha de cierre puede ser de hasta {p['dias_max_cierre']} días")
    grupos = [("foto", datos.fotos), ("video", datos.videos)]
    if datos.ficha_tecnica_id:
        grupos.append(("ficha_tecnica", [datos.ficha_tecnica_id]))
    try:
        # Primero se revisan todos: si uno falla, ninguno queda ligado al lote.
        for tipo, ids in grupos:
            archivos.verificar(db, ids=ids, tipo=tipo, cuenta=cuenta, lote_id=lote_id)
        ligados = {tipo: archivos.reclamar(db, ids=ids, tipo=tipo, cuenta=cuenta, lote_id=lote_id)
                   for tipo, ids in grupos}
    except archivos.ArchivoInvalido as exc:
        raise _error(status.HTTP_400_BAD_REQUEST, str(exc))
    return ligados["ficha_tecnica"][0] if datos.ficha_tecnica_id else None


def _campos_lote(datos) -> Dict[str, Any]:
    return {
        "nombre": datos.nombre.strip(),
        "descripcion": datos.descripcion.strip(),
        "categoria": datos.categoria,
        "unidades": datos.unidades,
        "unidad_venta": datos.unidad_venta,
        "condicion": datos.condicion,
        "detalle_condicion": (datos.detalle_condicion or "").strip() or None if datos.condicion != "nuevo" else None,
        "fotos": datos.fotos,
        "videos": datos.videos,
        "ficha_tecnica_id": datos.ficha_tecnica_id,
        "precio_cop": datos.precio_cop,
        "ciudad": datos.ciudad.strip(),
        "entrega": datos.entrega,
        "requiere_registro_sanitario": datos.requiere_registro_sanitario,
        "registro_sanitario": (datos.registro_sanitario or "").strip() or None if datos.requiere_registro_sanitario else None,
        "dias_cierre": datos.dias_cierre,
        "destacado": datos.destacado,
    }


def _vendedor_de(activacion: Dict) -> Dict:
    return {"razon_social": activacion.get("razon_social"), "nit": activacion.get("nit"),
            "ciudad": activacion.get("ciudad")}


def _logo_empresa(sql: Optional[Session], cuenta: Optional[str]) -> Optional[str]:
    if not sql or not cuenta or not cuenta.startswith("empresa:"):
        return None
    from models.importador import Importador

    empresa_id = cuenta.split(":", 1)[1]
    empresa = sql.query(Importador).filter(Importador.id == empresa_id).first()
    return empresa.logo_url if empresa else None


def _requerir_empresa(usuario: dict) -> None:
    if not es_empresa(usuario):
        raise _error(status.HTTP_403_FORBIDDEN, "Solo las empresas registradas en Zarpi publican lotes")


def crear_lote(db: Database, sql: Session, usuario: dict, datos) -> Dict:
    _requerir_empresa(usuario)
    activacion = requerir_activa(db, usuario)
    cuenta = cuenta_de(usuario)
    lote_id = str(uuid4())
    ficha = _validar_lote(db, datos, cuenta, lote_id)
    ahora = _ahora()
    lote = {
        "_id": lote_id,
        "cuenta_vendedor": cuenta,
        "vendedor": _vendedor_de(activacion),
        "creado_por": usuario["user_id"],
        **_campos_lote(datos),
        "ficha_tecnica": ficha,
        "estado": "en_revision",
        "rechazo": None,
        "cierra_en": None,
        "publicado_en": None,
        "enviado_en": ahora,
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    db.lotes.insert_one(lote)
    avisos.avisar(sql, usuarios=avisos.usuarios_del_equipo(sql, ("admin", "soporte")),
                  tipo="liquidacion_por_revisar", titulo="Nueva liquidación por revisar",
                  mensaje=f"{activacion.get('razon_social')} envió «{lote['nombre']}».", data={"lote_id": lote_id})
    return a_lote(lote, usuario)


def _lote_propio(db: Database, usuario: dict, lote_id: str) -> Dict:
    lote = db.lotes.find_one({"_id": lote_id})
    if not lote or lote.get("cuenta_vendedor") != cuenta_de(usuario):
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    return lote


def editar_lote(db: Database, sql: Session, usuario: dict, lote_id: str, datos) -> Dict:
    _requerir_empresa(usuario)
    activacion = requerir_activa(db, usuario)
    lote = _lote_propio(db, usuario, lote_id)
    if lote["estado"] not in ("en_revision", "rechazado"):
        raise _error(status.HTTP_409_CONFLICT,
                     "Solo se edita una liquidación pendiente de revisión o rechazada")
    cuenta = cuenta_de(usuario)
    ficha = _validar_lote(db, datos, cuenta, lote_id)

    # Los archivos que se quitaron del lote ya no los ve nadie: se borran.
    anteriores = {
        BUCKET_MEDIOS: set(lote.get("fotos") or []) | set(lote.get("videos") or []),
        BUCKET_DOCUMENTOS: {lote["ficha_tecnica_id"]} if lote.get("ficha_tecnica_id") else set(),
    }
    nuevos = {
        BUCKET_MEDIOS: set(datos.fotos) | set(datos.videos),
        BUCKET_DOCUMENTOS: {datos.ficha_tecnica_id} if datos.ficha_tecnica_id else set(),
    }
    for nombre_bucket, ids in anteriores.items():
        archivos.borrar(db, nombre_bucket, ids - nuevos[nombre_bucket])

    ahora = _ahora()
    cambios = {**_campos_lote(datos), "ficha_tecnica": ficha, "vendedor": _vendedor_de(activacion), "estado": "en_revision",
               "rechazo": None, "enviado_en": ahora, "actualizado_en": ahora}
    db.lotes.update_one({"_id": lote_id}, {"$set": cambios})
    if lote["estado"] == "rechazado":
        avisos.avisar(sql, usuarios=avisos.usuarios_del_equipo(sql, ("admin", "soporte")),
                      tipo="liquidacion_por_revisar", titulo="Liquidación corregida por revisar",
                      mensaje=f"{activacion.get('razon_social')} reenvió «{datos.nombre}».", data={"lote_id": lote_id})
    return a_lote(db.lotes.find_one({"_id": lote_id}), usuario)


def mis_lotes(db: Database, sql: Session, usuario: dict) -> Dict:
    _requerir_empresa(usuario)
    vencer_pendientes(db, sql)
    cuenta = cuenta_de(usuario)
    lotes = list(db.lotes.find({"cuenta_vendedor": cuenta}).sort("actualizado_en", -1).limit(500))
    activas = {
        op["lote_id"]: op
        for op in db.operaciones.find({"cuenta_vendedor": cuenta, "estado": "activa"})
    }
    filas = []
    for lote in lotes:
        fila = a_lote(lote, usuario)
        op = activas.get(lote["_id"])
        fila["operacion"] = {"id": op["_id"], "vence_en": _iso(op["vence_en"])} if op else None
        filas.append(fila)
    contar = lambda estado: sum(1 for l in lotes if l["estado"] == estado)  # noqa: E731
    return {
        "contadores": {
            "disponibles": contar("publicado"),
            "pendientes": contar("en_revision"),
            "reservadas": contar("reservado"),
            "vendidas": contar("vendido"),
            "necesitan_cambios": contar("rechazado"),
        },
        "lotes": filas,
    }


def _filtro_texto(q: Optional[str]) -> Optional[Dict]:
    q = (q or "").strip()[:80]
    if not q:
        return None
    patron = {"$regex": re.escape(q), "$options": "i"}
    return {"$or": [{"nombre": patron}, {"descripcion": patron}, {"categoria": patron},
                    {"vendedor.razon_social": patron}]}


def catalogo(
    db: Database,
    sql: Optional[Session],
    usuario: Optional[dict],
    *,
    q: Optional[str] = None,
    categoria: Optional[str] = None,
    ciudad: Optional[str] = None,
    condicion: Optional[str] = None,
    entrega: Optional[str] = None,
) -> Dict:
    vencer_pendientes(db, sql)
    visible = cuentas_prueba.filtro_cuentas(sql, usuario, "cuenta_vendedor")
    filtro: Dict[str, Any] = {"estado": {"$in": list(ESTADOS_EN_CATALOGO)}, **visible}
    if categoria:
        filtro["categoria"] = categoria
    if ciudad:
        filtro["ciudad"] = ciudad
    if condicion:
        filtro["condicion"] = condicion
    if entrega:
        filtro["entrega"] = {"$in": [entrega, "ambas"]} if entrega != "ambas" else "ambas"
    texto = _filtro_texto(q)
    if texto:
        filtro.update(texto)

    lotes = list(db.lotes.find(filtro).sort([("cierra_en", 1)]).limit(300))
    destacados = [a_lote(l, usuario) for l in lotes if l.get("destacado") and l["estado"] == "publicado"]
    ids_destacados = {d["id"] for d in destacados}
    resto = [a_lote(l, usuario) for l in lotes if l["_id"] not in ids_destacados]
    # Los reservados al final: se ven, pero ya no se pueden comprar.
    resto.sort(key=lambda l: l["estado"] == "reservado")
    return {
        "destacados": destacados,
        "lotes": resto,
        "disponibles": db.lotes.count_documents({"estado": "publicado", **visible}),
        "publicados": db.lotes.count_documents({"estado": {"$in": list(ESTADOS_EN_CATALOGO)}, **visible}),
        "ciudades": sorted(c for c in db.lotes.distinct(
            "ciudad", {"estado": {"$in": list(ESTADOS_EN_CATALOGO)}, **visible}) if c),
        "categorias": parametros.leer(db)["categorias"],
    }


def vista_publica(db: Database, sql: Optional[Session], limite: int) -> List[Dict]:
    vencer_pendientes(db, sql)
    visible = cuentas_prueba.filtro_cuentas(sql, None, "cuenta_vendedor")
    lotes = db.lotes.find({"estado": "publicado", **visible}).sort([("destacado", -1), ("cierra_en", 1)]).limit(limite)
    return [a_lote(l) for l in lotes]


def detalle_lote(db: Database, sql: Optional[Session], usuario: Optional[dict], lote_id: str) -> Dict:
    vencer_pendientes(db, sql)
    lote = db.lotes.find_one({"_id": lote_id})
    if not lote:
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    propio = bool(usuario and lote.get("cuenta_vendedor") == cuenta_de(usuario))
    if lote["estado"] not in archivos.ESTADOS_LOTE_PUBLICOS and not propio and not (usuario and es_equipo(usuario)):
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    if not propio and not cuentas_prueba.cuenta_visible(sql, usuario, lote.get("cuenta_vendedor")) and not (
        usuario and db.operaciones.find_one({"lote_id": lote_id, "cuenta_comprador": cuenta_de(usuario)}, {"_id": 1})
    ):
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    salida = a_lote(lote, usuario)
    salida["vendedor"]["logo_url"] = _logo_empresa(sql, lote.get("cuenta_vendedor"))
    salida["mi_operacion_id"] = None
    if usuario:
        op = db.operaciones.find_one({"lote_id": lote_id, "cuenta_comprador": cuenta_de(usuario),
                                      "estado": {"$in": ["activa", *ESTADOS_VENTA]}})
        salida["mi_operacion_id"] = op["_id"] if op else None
        if lote.get("estado") == "reservado" and not propio and not salida["mi_operacion_id"]:
            salida["aviso_disponibilidad_suscrito"] = bool(db.avisos_disponibilidad.find_one(
                {"lote_id": lote_id, "cuenta": cuenta_de(usuario), "estado": "pendiente"}, {"_id": 1}
            ))
    return salida


# ==================== Revisión (equipo) ====================

def cola_revision(db: Database, usuario: dict) -> List[Dict]:
    lotes = db.lotes.find({"estado": "en_revision"}).sort("enviado_en", 1).limit(200)
    return [a_lote(l, usuario) for l in lotes]


def aprobar(db: Database, sql: Session, usuario: dict, lote_id: str) -> Dict:
    ahora = _ahora()
    lote = db.lotes.find_one({"_id": lote_id, "estado": "en_revision"})
    if not lote:
        raise _error(status.HTTP_409_CONFLICT, "Esta liquidación ya no está pendiente de revisión")
    cierra_en = ahora + timedelta(days=int(lote.get("dias_cierre") or 1))
    db.lotes.update_one(
        {"_id": lote_id, "estado": "en_revision"},
        {"$set": {"estado": "publicado", "publicado_en": ahora, "cierra_en": cierra_en,
                  "revisado_por": usuario["user_id"], "revisado_en": ahora, "actualizado_en": ahora}},
    )
    avisos.avisar(sql, cuenta=lote["cuenta_vendedor"], tipo="liquidacion_aprobada",
                  titulo="Tu liquidación está publicada",
                  mensaje=f"«{lote['nombre']}» pasó la revisión y ya aparece en el catálogo.",
                  data={"lote_id": lote_id}, enlace="/liquidaciones/mis-lotes", externo=True)
    return a_lote(db.lotes.find_one({"_id": lote_id}), usuario)


def rechazar(db: Database, sql: Session, usuario: dict, lote_id: str, motivos: List[str], nota: Optional[str]) -> Dict:
    ahora = _ahora()
    rechazo = {"motivos": motivos, "nota": (nota or "").strip() or None, "fecha": ahora, "por": usuario["user_id"]}
    lote = db.lotes.find_one_and_update(
        {"_id": lote_id, "estado": "en_revision"},
        {"$set": {"estado": "rechazado", "rechazo": rechazo, "revisado_por": usuario["user_id"],
                  "revisado_en": ahora, "actualizado_en": ahora}},
        return_document=ReturnDocument.AFTER,
    )
    if not lote:
        raise _error(status.HTTP_409_CONFLICT, "Esta liquidación ya no está pendiente de revisión")
    avisos.avisar(sql, cuenta=lote["cuenta_vendedor"], tipo="liquidacion_rechazada",
                  titulo="Tu liquidación necesita cambios",
                  mensaje=f"«{lote['nombre']}»: {'; '.join(motivos)}."
                          + (f" Nota de Zarpi: «{rechazo['nota']}»." if rechazo["nota"] else "")
                          + " Corrígela y vuelve a enviarla.",
                  data={"lote_id": lote_id}, enlace="/liquidaciones/mis-lotes", externo=True)
    return a_lote(lote, usuario)


def despublicar(db: Database, sql: Session, usuario: dict, lote_id: str, motivo: str) -> Dict:
    ahora = _ahora()
    rechazo = {"motivos": ["Despublicado por el equipo de Zarpi"], "nota": motivo.strip(), "fecha": ahora,
               "por": usuario["user_id"]}
    lote = db.lotes.find_one_and_update(
        {"_id": lote_id, "estado": "publicado"},
        {"$set": {"estado": "rechazado", "rechazo": rechazo, "destacado": False, "actualizado_en": ahora}},
        return_document=ReturnDocument.AFTER,
    )
    if not lote:
        raise _error(status.HTTP_409_CONFLICT,
                     "Solo se despublica un lote disponible; si está reservado, cancela primero la operación")
    avisos.avisar(sql, cuenta=lote["cuenta_vendedor"], tipo="liquidacion_despublicada",
                  titulo="Despublicamos una de tus liquidaciones", mensaje=f"«{lote['nombre']}»: {motivo}",
                  data={"lote_id": lote_id}, enlace="/liquidaciones/mis-lotes", externo=True)
    return a_lote(lote, usuario)


def destacar(db: Database, usuario: dict, lote_id: str, destacado: bool) -> Dict:
    lote = db.lotes.find_one_and_update(
        {"_id": lote_id},
        {"$set": {"destacado": destacado, "actualizado_en": _ahora()}},
        return_document=ReturnDocument.AFTER,
    )
    if not lote:
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    return a_lote(lote, usuario)


def lotes_admin(db: Database, sql: Session, usuario: dict, *, estado: Optional[str], q: Optional[str],
                limite: int, desde: int) -> Dict:
    vencer_pendientes(db, sql)
    filtro: Dict[str, Any] = {}
    if estado in ESTADOS_LOTE:
        filtro["estado"] = estado
    texto = _filtro_texto(q)
    if texto:
        filtro.update(texto)
    total = db.lotes.count_documents(filtro)
    lotes = db.lotes.find(filtro).sort("actualizado_en", -1).skip(desde).limit(limite)
    prueba = set(cuentas_prueba.cuentas_modulo(sql))
    return {"total": total, "lotes": [{**a_lote(l, usuario), "es_prueba": l.get("cuenta_vendedor") in prueba}
                                      for l in lotes]}


# ==================== Operaciones ====================

def reservar(db: Database, sql: Session, usuario: dict, lote_id: str,
             metodo_entrega: Optional[str] = None) -> Dict:
    if usuario["rol"] not in ROLES_CLIENTE:
        raise _error(status.HTTP_403_FORBIDDEN, "El equipo de Zarpi no compra lotes")
    activacion = requerir_activa(db, usuario)
    vencer_pendientes(db, sql)
    cuenta = cuenta_de(usuario)
    ahora = _ahora()
    actual = db.lotes.find_one({"_id": lote_id}, {"entrega": 1, "estado": 1, "cuenta_vendedor": 1})
    if actual and actual.get("cuenta_vendedor") != cuenta and not cuentas_prueba.cuenta_visible(
            sql, usuario, actual.get("cuenta_vendedor")):
        raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
    if actual and actual.get("estado") == "publicado":
        entrega_publicada = actual.get("entrega")
        if entrega_publicada == "ambas" and metodo_entrega is None:
            raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Elige la forma de entrega antes de confirmar la reserva")
        if entrega_publicada != "ambas" and metodo_entrega not in (None, entrega_publicada):
            raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "La forma de entrega elegida no está disponible")
        if metodo_entrega not in (None, "vendedor_despacha", "comprador_recoge"):
            raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "La forma de entrega elegida no está disponible")
        entrega_elegida = metodo_entrega or entrega_publicada
    else:
        entrega_elegida = None

    # El primero en dar clic se lo lleva: la actualización es condicional y
    # atómica, así que de dos clics simultáneos solo uno encuentra el lote publicado.
    lote = db.lotes.find_one_and_update(
        {"_id": lote_id, "estado": "publicado", "entrega": actual.get("entrega") if actual else None,
         "cierra_en": {"$gt": ahora}, "cuenta_vendedor": {"$ne": cuenta}},
        {"$set": {"estado": "reservado", "actualizado_en": ahora}},
        return_document=ReturnDocument.AFTER,
    )
    if not lote:
        existente = db.lotes.find_one({"_id": lote_id}, {"cuenta_vendedor": 1, "estado": 1})
        if not existente:
            raise _error(status.HTTP_404_NOT_FOUND, "Liquidación no encontrada")
        if existente.get("cuenta_vendedor") == cuenta:
            raise _error(status.HTTP_400_BAD_REQUEST, "No puedes comprar tu propio lote")
        raise _error(status.HTTP_409_CONFLICT, "Otro comprador reservó este lote primero")

    vendedor = obtener_activacion(db, lote["cuenta_vendedor"]) or {}
    horas = int(parametros.leer(db)["horas_para_confirmar"])
    operacion = {
        "_id": str(uuid4()),
        "lote_id": lote_id,
        "lote": {
            "nombre": lote["nombre"], "unidades": lote["unidades"], "unidad_venta": lote.get("unidad_venta"),
            "precio_cop": lote["precio_cop"], "entrega": entrega_elegida,
            "entrega_publicada": lote["entrega"], "ciudad": lote.get("ciudad"),
            "foto": (lote.get("fotos") or [None])[0],
        },
        "cuenta_vendedor": lote["cuenta_vendedor"],
        "cuenta_comprador": cuenta,
        "comprador_usuario_id": usuario["user_id"],
        "vendedor": {"razon_social": vendedor.get("razon_social"), "nit": vendedor.get("nit")},
        "comprador": {"razon_social": activacion.get("razon_social"), "nit": activacion.get("nit")},
        "estado": "activa",
        "estado_entrega": "pendiente",
        "historial_entrega": [],
        "novedades": [],
        "soportes_entrega": [],
        "lecturas_por_cuenta": {},
        "reservada_en": ahora,
        "vence_en": ahora + timedelta(hours=horas),
        "comprobantes_pago": [],
        "facturas": [],
        "total_mensajes": 0,
        "ultimo_mensaje_en": ahora,
        "cerrada_en": None,
        chat_reserva.CAMPO_EN_SUITE: False,
    }
    try:
        db.operaciones.insert_one(operacion)
    except DuplicateKeyError:
        # Compensación: Mongo sin réplica no tiene transacciones entre documentos.
        db.lotes.update_one({"_id": lote_id, "estado": "reservado"}, {"$set": {"estado": "publicado"}})
        raise _error(status.HTTP_409_CONFLICT, "Otro comprador reservó este lote primero")
    except Exception:
        db.lotes.update_one({"_id": lote_id, "estado": "reservado"}, {"$set": {"estado": "publicado"}})
        raise

    chat_reserva.avisar_en_chat(db, sql, operacion,
                                f"{activacion.get('razon_social')} reservó el lote. Los datos de contacto ya "
                                "están visibles para las dos partes.")
    avisos.avisar(sql, cuenta=lote["cuenta_vendedor"], tipo="liquidacion_reservada",
                  titulo="Reservaron tu lote",
                  mensaje=f"{activacion.get('razon_social')} reservó «{lote['nombre']}». Tienes {horas} h para "
                          "marcarlo como vendido.",
                  data={"operacion_id": operacion["_id"], "lado": "vendedor"},
                  enlace=f"/liquidaciones/operaciones/{operacion['_id']}", externo=True)
    return detalle_operacion(db, sql, usuario, operacion["_id"], vencer=False)


def _otro_lado(lado: Optional[str]) -> str:
    return "vendedor" if lado == "comprador" else "comprador"


def _lado(operacion: Dict, usuario: dict) -> Optional[str]:
    cuenta = cuenta_de(usuario)
    if cuenta == operacion["cuenta_comprador"]:
        return "comprador"
    if cuenta == operacion["cuenta_vendedor"]:
        return "vendedor"
    if es_equipo(usuario):
        return "equipo"
    return None


def _operacion_visible(db: Database, usuario: dict, operacion_id: str) -> Dict:
    operacion = db.operaciones.find_one({"_id": operacion_id})
    if not operacion or not _lado(operacion, usuario):
        raise _error(status.HTTP_404_NOT_FOUND, "Operación no encontrada")
    return operacion


def a_operacion_resumen(op: Dict, usuario: Optional[dict] = None) -> Dict:
    lado = _lado(op, usuario) if usuario else "equipo"
    contraparte = op.get("vendedor") if lado == "comprador" else op.get("comprador")
    lote = op.get("lote") or {}
    return {
        "id": op["_id"],
        "lote_id": op["lote_id"],
        "lote": {**{k: v for k, v in lote.items() if k != "foto"},
                 "foto": {"id": lote["foto"], "url": archivos.url_de(BUCKET_MEDIOS, lote["foto"])} if lote.get("foto") else None},
        "estado": op["estado"],
        "lado": lado,
        "vendedor": op.get("vendedor"),
        "comprador": op.get("comprador"),
        "contraparte": contraparte,
        "reservada_en": _iso(op.get("reservada_en")),
        "vence_en": _iso(op.get("vence_en")),
        "cerrada_en": _iso(op.get("cerrada_en")),
        "total_mensajes": op.get("total_mensajes", 0),
        "ultimo_mensaje_en": _iso(op.get("ultimo_mensaje_en")),
        "estado_entrega": op.get("estado_entrega", "pendiente"),
        "por_facturar": _por_facturar(op),
        "finalizada_en": _iso(op.get("finalizada_en")),
        "historial_entrega": [
            {**evento, "fecha": _iso(evento.get("fecha"))}
            for evento in op.get("historial_entrega", [])
        ],
        "novedades": [
            {**novedad, "fecha": _iso(novedad.get("fecha"))}
            for novedad in op.get("novedades", [])
        ],
    }


def detalle_operacion(db: Database, sql: Optional[Session], usuario: dict, operacion_id: str, *,
                      vencer: bool = True) -> Dict:
    if vencer:
        vencer_pendientes(db, sql)
    op = _operacion_visible(db, usuario, operacion_id)
    salida = a_operacion_resumen(op, usuario)
    salida["contactos"] = {
        "vendedor": _contacto_publico(obtener_activacion(db, op["cuenta_vendedor"])),
        "comprador": _contacto_publico(obtener_activacion(db, op["cuenta_comprador"])),
    }
    salida["comprobantes_pago"] = [
        {**archivos.ref_documento(r), "estado": _estado_comprobante(r if isinstance(r, dict) else {})}
        for r in op.get("comprobantes_pago", [])
    ]
    salida["pagos_obligatorios"] = pagos_obligatorios(sql)
    salida["pago_confirmado"] = _pago_confirmado(op)
    salida["facturas"] = [archivos.ref_documento(r) for r in op.get("facturas", [])]
    salida["soportes_entrega"] = [archivos.ref_documento(r) for r in op.get("soportes_entrega", [])]
    salida["mensajes"] = _mensajes_de(db, sql, op, usuario)
    return salida


def _mensajes_de(db: Database, sql: Optional[Session], op: Dict, usuario: dict) -> List[Dict]:
    """Combina el historial embebido con los mensajes históricos de la suite."""
    from models.chat import ConversacionChat, MensajeChat, TipoConversacion
    from models.usuario import Usuario
    from models.documental import Archivo, MensajeAdjunto

    mensajes = []
    if op.get(chat_reserva.CAMPO_EN_SUITE) is not False:
        if sql is None:
            raise RuntimeError("Se necesita SQL para consultar el historial anterior de la reserva")
        mensajes = (sql.query(MensajeChat)
                    .join(ConversacionChat, ConversacionChat.id == MensajeChat.conversacion_id)
                    .filter(MensajeChat.conversacion_id == op["_id"],
                            ConversacionChat.tipo == TipoConversacion.reserva.value)
                    .order_by(MensajeChat.fecha_envio.desc(), MensajeChat.id.desc()).limit(MAX_MENSAJES).all())
    propios = list(db.mensajes.find({"operacion_id": op["_id"]})
                   .sort([("fecha", -1), ("_id", -1)]).limit(MAX_MENSAJES))
    remitentes = {str(m.remitente_id) for m in mensajes}
    remitentes.update(str(m["remitente_id"]) for m in propios
                      if m["tipo"] != "sistema" and not m.get("remitente_cuenta") and m.get("remitente_id"))
    if remitentes and sql is None:
        raise RuntimeError("Se necesita SQL para identificar a los autores del historial")
    nombres = {str(u.id): u.nombre for u in sql.query(Usuario.id, Usuario.nombre)
               .filter(Usuario.id.in_(remitentes)).all()} if remitentes else {}
    lados = chat_reserva.lados_de_usuarios(sql, op, remitentes) if remitentes else {}
    mi_lado = _lado(op, usuario)
    historicos = {}
    if mensajes:
        filas = (sql.query(MensajeAdjunto, Archivo)
                 .join(Archivo, Archivo.id == MensajeAdjunto.archivo_id)
                 .filter(MensajeAdjunto.mensaje_id.in_([m.id for m in mensajes]),
                         MensajeAdjunto.deleted_at.is_(None), Archivo.deleted_at.is_(None)).all())
        for enlace, archivo in filas:
            adjuntos = historicos.setdefault(str(enlace.mensaje_id), {})
            clave = (archivo.nombre, archivo.size_bytes)
            if clave not in adjuntos or archivo.owner_user_id == usuario["user_id"]:
                adjuntos[clave] = {"id": archivo.id, "nombre": archivo.nombre,
                                   "url": f"/documentos/archivos/{archivo.id}/descargar"}
    salida = {}
    fechas = {}
    for m in mensajes:
        meta = (m.metadata_json or {}).get(chat_reserva.CLAVE_METADATA) or {}
        if m.tipo == "sistema":
            autor = "equipo" if meta.get("autor") == chat_reserva.AUTOR_EQUIPO else "sistema"
        else:
            autor = "yo" if lados.get(str(m.remitente_id)) == mi_lado else "contraparte"
        salida[str(m.id)] = {
            "id": str(m.id), "tipo": str(m.tipo), "autor": autor,
            "remitente_nombre": meta.get("autor") or nombres.get(str(m.remitente_id)),
            "contenido": m.contenido, "archivo": meta.get("archivo"), "fecha": _iso(m.fecha_envio),
            "adjuntos": list(historicos.get(str(m.id), {}).values()),
        }
        fechas[str(m.id)] = m.fecha_envio
    for m in propios:
        if m["_id"] in salida:
            continue
        es_mio = (m.get("remitente_cuenta") == cuenta_de(usuario) if m.get("remitente_cuenta")
                  else mi_lado in ("comprador", "vendedor") and lados.get(str(m.get("remitente_id"))) == mi_lado)
        autor = ("equipo" if m.get("remitente_id") else "sistema") if m["tipo"] == "sistema" else (
            "yo" if es_mio else "contraparte")
        salida[m["_id"]] = {
            "id": m["_id"], "tipo": m["tipo"], "autor": autor,
            "remitente_nombre": m.get("remitente_nombre"), "contenido": m["contenido"],
            "archivo": m.get("archivo"), "fecha": _iso(m["fecha"]), "adjuntos": [],
        }
        fechas[m["_id"]] = m["fecha"]
    ids = sorted(salida, key=lambda ident: (fechas[ident], ident))[-MAX_MENSAJES:]
    return [salida[ident] for ident in ids]


def operaciones(db: Database, sql: Session, usuario: dict, lado: str) -> List[Dict]:
    vencer_pendientes(db, sql)
    campo = "cuenta_vendedor" if lado == "vendedor" else "cuenta_comprador"
    filas = db.operaciones.find({campo: cuenta_de(usuario)}).sort("reservada_en", -1).limit(300)
    return [a_operacion_resumen(op, usuario) for op in filas]


def bandeja_conversaciones(db: Database, sql: Session, usuario: dict) -> List[Dict]:
    vencer_pendientes(db, sql)
    cuenta = cuenta_de(usuario)
    filas = db.operaciones.find({"$or": [{"cuenta_comprador": cuenta}, {"cuenta_vendedor": cuenta}]}).sort(
        "ultimo_mensaje_en", -1
    ).limit(300)
    salida = []
    for op in filas:
        lado = _lado(op, usuario)
        clave_lectura = _clave_lectura(cuenta)
        ultimo = db.mensajes.find_one({"operacion_id": op["_id"]}, sort=[("fecha", -1), ("_id", -1)])
        if ultimo:
            ultimo_texto = ultimo.get("contenido") or "Documento adjunto"
            ultima_fecha = ultimo.get("fecha")
        else:
            ultimo_texto = ""
            ultima_fecha = None

        no_leidos = 0
        if op.get(chat_reserva.CAMPO_EN_SUITE) is False:
            lectura = op.get("lecturas_por_cuenta", {}).get(clave_lectura)
            filtro: Dict[str, Any] = {"operacion_id": op["_id"], "remitente_cuenta": {"$ne": cuenta}}
            if lectura:
                filtro["fecha"] = {"$gt": lectura}
            no_leidos = db.mensajes.count_documents(filtro)
        else:
            from models.chat import LecturaConversacion, MensajeChat

            lectura = sql.query(LecturaConversacion).filter(
                LecturaConversacion.conversacion_id == op["_id"],
                LecturaConversacion.usuario_id == str(usuario["user_id"]),
            ).first()
            consulta = sql.query(MensajeChat).filter(
                MensajeChat.conversacion_id == op["_id"],
                MensajeChat.remitente_id != str(usuario["user_id"]),
            )
            if lectura:
                consulta = consulta.filter(MensajeChat.fecha_envio > lectura.fecha_ultima_lectura)
            no_leidos = int(consulta.count())
            ultimo_sql = sql.query(MensajeChat).filter(
                MensajeChat.conversacion_id == op["_id"],
            ).order_by(MensajeChat.fecha_envio.desc()).first()
            if ultimo_sql and (ultima_fecha is None or ultimo_sql.fecha_envio > ultima_fecha):
                ultimo_texto = ultimo_sql.contenido
                ultima_fecha = ultimo_sql.fecha_envio

        resumen = a_operacion_resumen(op, usuario)
        salida.append({
            "id": resumen["id"],
            "modulo": "liquidaciones",
            "lado": lado,
            "operacion": resumen["id"][:8].upper(),
            "lote_nombre": (op.get("lote") or {}).get("nombre", "Lote"),
            "contraparte": ((op.get("vendedor") if lado == "comprador" else op.get("comprador")) or {}).get("razon_social"),
            "estado": op.get("estado"),
            "no_leidos": no_leidos,
            "ultimo_mensaje": ultimo_texto,
            "ultima_fecha": _iso(ultima_fecha),
        })
    return salida


def marcar_conversacion_leida(db: Database, sql: Session, usuario: dict, operacion_id: str) -> None:
    op = _operacion_visible(db, usuario, operacion_id)
    ahora = _ahora()
    if op.get(chat_reserva.CAMPO_EN_SUITE) is False:
        db.operaciones.update_one(
            {"_id": operacion_id},
            {"$set": {f"lecturas_por_cuenta.{_clave_lectura(cuenta_de(usuario))}": ahora}},
        )
        return

    from models.chat import LecturaConversacion

    lectura = sql.query(LecturaConversacion).filter(
        LecturaConversacion.conversacion_id == operacion_id,
        LecturaConversacion.usuario_id == str(usuario["user_id"]),
    ).first()
    if lectura:
        lectura.fecha_ultima_lectura = ahora
    else:
        sql.add(LecturaConversacion(
            conversacion_id=operacion_id, usuario_id=str(usuario["user_id"]), fecha_ultima_lectura=ahora,
        ))
    sql.commit()


def enviar_mensaje(db: Database, sql: Session, usuario: dict, operacion_id: str, contenido: str) -> Dict:
    op = _operacion_visible(db, usuario, operacion_id)
    lado = _lado(op, usuario)
    if lado == "equipo":
        raise _error(status.HTTP_403_FORBIDDEN, "El equipo interviene desde el panel de monitoreo")
    if op["estado"] in ("cancelada", "vencida"):
        raise _error(status.HTTP_409_CONFLICT, "Esta operación está cerrada")
    activacion = obtener_activacion(db, cuenta_de(usuario)) or {}
    mensaje = chat_reserva.registrar_mensaje(
        db, sql, op, contenido=contenido, remitente_id=usuario["user_id"],
        remitente_cuenta=cuenta_de(usuario), autor=activacion.get("contacto") or activacion.get("razon_social"))
    otra = op["cuenta_vendedor"] if lado == "comprador" else op["cuenta_comprador"]
    avisos.avisar(sql, cuenta=otra, tipo="liquidacion_mensaje", titulo="Nuevo mensaje en una operación",
                  mensaje=f"«{op['lote']['nombre']}»: {contenido[:120]}",
                  data={"operacion_id": operacion_id, "lado": _otro_lado(lado)})
    return {"id": str(mensaje["_id"]), "tipo": "texto", "autor": "yo",
            "remitente_nombre": activacion.get("contacto") or activacion.get("razon_social"),
            "contenido": contenido, "archivo": None, "fecha": _iso(mensaje["fecha"])}


def _cerrar_operacion(db: Database, op: Dict, nuevo_estado: str, extra: Dict) -> str:
    ahora = _ahora()
    cambio = db.operaciones.update_one(
        {"_id": op["_id"], "estado": "activa"},
        {"$set": {"estado": nuevo_estado, "cerrada_en": ahora, **extra}},
    )
    if not cambio.modified_count:
        raise _error(status.HTTP_409_CONFLICT, "Esta operación ya no está activa")
    if nuevo_estado == "vendida":
        estado_lote = "vendido"
    else:
        lote = db.lotes.find_one({"_id": op["lote_id"]}, {"cierra_en": 1}) or {}
        estado_lote = "cerrado_sin_venta" if lote.get("cierra_en") and lote["cierra_en"] <= ahora else "publicado"
    db.lotes.update_one({"_id": op["lote_id"], "estado": "reservado"},
                        {"$set": {"estado": estado_lote, "actualizado_en": ahora}})
    return estado_lote


def marcar_vendido(db: Database, sql: Session, usuario: dict, operacion_id: str) -> Dict:
    vencer_pendientes(db, sql)
    op = _operacion_visible(db, usuario, operacion_id)
    if _lado(op, usuario) != "vendedor":
        raise _error(status.HTTP_403_FORBIDDEN, "Solo el vendedor marca el lote como vendido")
    _cerrar_operacion(db, op, "vendida", {})
    chat_reserva.avisar_en_chat(db, sql, op, "El vendedor marcó el lote como vendido. Operación cerrada.")
    avisos.avisar(sql, cuenta=op["cuenta_comprador"], tipo="liquidacion_vendida",
                  titulo="Operación cerrada", mensaje=f"El vendedor marcó «{op['lote']['nombre']}» como vendido.",
                  data={"operacion_id": operacion_id, "lado": "comprador"})
    return detalle_operacion(db, sql, usuario, operacion_id, vencer=False)


def cancelar(db: Database, sql: Session, usuario: dict, operacion_id: str, motivo: Optional[str]) -> Dict:
    vencer_pendientes(db, sql)
    op = _operacion_visible(db, usuario, operacion_id)
    lado = _lado(op, usuario)
    motivo = (motivo or "").strip() or None
    estado_lote = _cerrar_operacion(
        db, op, "cancelada",
        {"cancelada_por": usuario["user_id"], "cancelada_por_lado": lado, "motivo_cancelacion": motivo},
    )
    if estado_lote == "publicado":
        lote_liberado = db.lotes.find_one({"_id": op["lote_id"]})
        if lote_liberado:
            _notificar_disponibilidad(db, sql, lote_liberado)
    quien = {"comprador": "El comprador", "vendedor": "El vendedor", "equipo": "El equipo de Zarpi"}[lado]
    texto = f"{quien} canceló la reserva." + (f" Motivo: {motivo}" if motivo else "") + \
        " El lote volvió a estar disponible."
    chat_reserva.avisar_en_chat(db, sql, op, texto)
    for lado_destino, cuenta in (("vendedor", op["cuenta_vendedor"]), ("comprador", op["cuenta_comprador"])):
        if lado_destino == lado:
            continue
        avisos.avisar(sql, cuenta=cuenta, tipo="liquidacion_cancelada", titulo="Reserva cancelada",
                      mensaje=f"«{op['lote']['nombre']}»: {texto}",
                      data={"operacion_id": operacion_id, "lado": lado_destino}, externo=True)
    return detalle_operacion(db, sql, usuario, operacion_id, vencer=False)


def adjuntar(db: Database, sql: Session, usuario: dict, operacion_id: str, archivo_id: str, tipo: str) -> Dict:
    op = _operacion_visible(db, usuario, operacion_id)
    lado = _lado(op, usuario)
    esperado = {"comprobante_pago": "comprador", "factura": "vendedor"}[tipo]
    if lado != esperado:
        quien = "El comprador sube el comprobante de pago" if tipo == "comprobante_pago" else "El vendedor sube la factura"
        raise _error(status.HTTP_403_FORBIDDEN, quien)
    if op["estado"] not in ("activa", "vendida"):
        raise _error(status.HTTP_409_CONFLICT, "Esta operación está cerrada")
    try:
        referencia = archivos.reclamar(db, ids=[archivo_id], tipo=tipo, cuenta=cuenta_de(usuario),
                                       operacion_id=operacion_id)[0]
    except archivos.ArchivoInvalido as exc:
        raise _error(status.HTTP_400_BAD_REQUEST, str(exc))
    referencia["subido_en"] = _iso(_ahora())
    if tipo == "comprobante_pago":
        referencia["estado"] = "enviado"
    campo = "comprobantes_pago" if tipo == "comprobante_pago" else "facturas"
    agregado = db.operaciones.update_one({"_id": operacion_id, f"{campo}.id": {"$ne": archivo_id}},
                                         {"$push": {campo: referencia}})
    if not agregado.modified_count:
        raise _error(status.HTTP_409_CONFLICT, "Ese documento ya está adjunto")

    info = archivos.ref_documento(referencia)
    nombre = "el comprobante de pago" if tipo == "comprobante_pago" else "la factura"
    activacion = obtener_activacion(db, cuenta_de(usuario)) or {}
    chat_reserva.avisar_en_chat(db, sql, op, f"Adjuntó {nombre}.", tipo="archivo",
                               remitente_id=usuario["user_id"], remitente_cuenta=cuenta_de(usuario),
                               autor=activacion.get("contacto") or activacion.get("razon_social"), archivo=info)
    otra = op["cuenta_vendedor"] if lado == "comprador" else op["cuenta_comprador"]
    avisos.avisar(sql, cuenta=otra, tipo=f"liquidacion_{tipo}",
                  titulo="Nuevo documento en una operación",
                  mensaje=f"«{op['lote']['nombre']}»: la otra parte adjuntó {nombre}.",
                  data={"operacion_id": operacion_id, "lado": _otro_lado(lado)})
    if tipo == "factura":
        _cerrar_si_completa(db, sql, operacion_id)
    return detalle_operacion(db, sql, usuario, operacion_id)


def revisar_comprobante(db: Database, sql: Session, usuario: dict, operacion_id: str, archivo_id: str,
                        confirmado: bool, motivo: Optional[str]) -> Dict:
    """El vendedor confirma que el dinero llegó, o rechaza el comprobante con un motivo."""
    op = _operacion_visible(db, usuario, operacion_id)
    if _lado(op, usuario) != "vendedor":
        raise _error(status.HTTP_403_FORBIDDEN, "Solo el vendedor revisa el comprobante de pago")
    if op["estado"] not in ("activa", "vendida"):
        raise _error(status.HTTP_409_CONFLICT, "Esta operación está cerrada")
    referencia = next((r for r in op.get("comprobantes_pago", []) if isinstance(r, dict) and r.get("id") == archivo_id), None)
    if referencia is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Comprobante no encontrado")
    if _estado_comprobante(referencia) != "enviado":
        raise _error(status.HTTP_409_CONFLICT, "Ese comprobante ya fue revisado")
    motivo = (motivo or "").strip()
    if not confirmado and len(motivo) < 3:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Cuéntale al comprador por qué no puedes confirmar el pago")
    cambios = {
        "comprobantes_pago.$.estado": "confirmado" if confirmado else "rechazado",
        "comprobantes_pago.$.revisado_en": _iso(_ahora()),
        "comprobantes_pago.$.motivo_rechazo": None if confirmado else motivo[:300],
    }
    cambio = db.operaciones.update_one(
        {"_id": operacion_id, "comprobantes_pago": {"$elemMatch": {"id": archivo_id, "estado": {"$in": [None, "enviado"]}}}},
        {"$set": cambios},
    )
    if not cambio.modified_count:
        raise _error(status.HTTP_409_CONFLICT, "Ese comprobante ya fue revisado")
    texto = ("El vendedor confirmó el pago." if confirmado
             else f"El vendedor no pudo confirmar el comprobante de pago: {motivo[:300]}")
    chat_reserva.avisar_en_chat(db, sql, op, texto)
    avisos.avisar(
        sql, cuenta=op["cuenta_comprador"], tipo="liquidacion_pago_revisado",
        titulo="Pago confirmado" if confirmado else "Revisa tu comprobante de pago",
        mensaje=f"«{op['lote']['nombre']}»: {texto}",
        data={"operacion_id": operacion_id, "lado": "comprador"},
        enlace=f"/liquidaciones/operaciones/{operacion_id}",
    )
    return detalle_operacion(db, sql, usuario, operacion_id)


def actualizar_estado_entrega(db: Database, sql: Session, usuario: dict, operacion_id: str,
                              siguiente: str) -> Dict:
    op = _operacion_visible(db, usuario, operacion_id)
    lado = _lado(op, usuario)
    if lado not in ("comprador", "vendedor"):
        raise _error(status.HTTP_403_FORBIDDEN, "Solo las partes de la operación actualizan la entrega")
    if op.get("estado") != "vendida":
        raise _error(status.HTTP_409_CONFLICT, "La entrega se registra después de confirmar la venta")
    if siguiente not in ESTADOS_ENTREGA:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Estado de entrega no reconocido")
    actual = op.get("estado_entrega", "pendiente")
    metodo = (op.get("lote") or {}).get("entrega")
    if not transicion_entrega_valida(metodo, actual, siguiente, lado):
        raise _error(status.HTTP_409_CONFLICT, "Ese cambio de estado no corresponde a esta entrega")
    if siguiente in ("listo_para_recoger", "despachado") and pagos_obligatorios(sql) and not _pago_confirmado(op):
        raise _error(status.HTTP_409_CONFLICT,
                     "Antes de entregar el lote, confirma el comprobante de pago del comprador en la operación.")
    ahora = _ahora()
    selector: Dict[str, Any] = {"_id": operacion_id, "estado": "vendida"}
    selector["estado_entrega"] = actual if "estado_entrega" in op else {"$in": [None, "pendiente"]}
    cambio = db.operaciones.update_one(
        selector,
        {"$set": {"estado_entrega": siguiente},
         "$push": {"historial_entrega": {"estado": siguiente, "lado": lado, "fecha": ahora}}},
    )
    if not cambio.modified_count:
        raise _error(status.HTTP_409_CONFLICT, "El estado de entrega cambió; actualiza la operación")
    texto = {
        "listo_para_recoger": "El vendedor informó que el lote está listo para recoger.",
        "recogido": "El comprador confirmó que recogió el lote.",
        "despachado": "El vendedor informó que despachó el lote.",
        "recibido": "El comprador confirmó que recibió el lote.",
    }[siguiente]
    chat_reserva.avisar_en_chat(db, sql, op, texto)
    otra = op["cuenta_vendedor"] if lado == "comprador" else op["cuenta_comprador"]
    avisos.avisar(
        sql, cuenta=otra, tipo="liquidacion_estado_entrega", titulo="Actualización de entrega",
        mensaje=f"«{op['lote']['nombre']}»: {texto}",
        data={"operacion_id": operacion_id, "lado": _otro_lado(lado)},
        enlace=f"/liquidaciones/operaciones/{operacion_id}",
    )
    if siguiente in ENTREGAS_FINALES:
        _cerrar_si_completa(db, sql, operacion_id)
    return detalle_operacion(db, sql, usuario, operacion_id)


def adjuntar_soporte_entrega(db: Database, sql: Session, usuario: dict, operacion_id: str,
                             archivo_id: str) -> Dict:
    op = _operacion_visible(db, usuario, operacion_id)
    lado = _lado(op, usuario)
    if lado not in ("comprador", "vendedor"):
        raise _error(status.HTTP_403_FORBIDDEN, "Solo las partes pueden adjuntar soportes")
    if op.get("estado") not in ("activa", "vendida"):
        raise _error(status.HTTP_409_CONFLICT, "Esta operación está cerrada")
    try:
        referencia = archivos.reclamar(
            db, ids=[archivo_id], tipo="soporte_entrega", cuenta=cuenta_de(usuario),
            operacion_id=operacion_id,
        )[0]
    except archivos.ArchivoInvalido as exc:
        raise _error(status.HTTP_400_BAD_REQUEST, str(exc))
    referencia["subido_en"] = _iso(_ahora())
    agregado = db.operaciones.update_one(
        {"_id": operacion_id, "soportes_entrega.id": {"$ne": archivo_id}},
        {"$push": {"soportes_entrega": referencia}},
    )
    if not agregado.modified_count:
        raise _error(status.HTTP_409_CONFLICT, "Ese soporte ya está adjunto")
    info = archivos.ref_documento(referencia)
    activacion = obtener_activacion(db, cuenta_de(usuario)) or {}
    chat_reserva.avisar_en_chat(
        db, sql, op, f"Adjuntó el soporte de entrega «{info.get('nombre') or 'Documento'}».",
        tipo="archivo", remitente_id=usuario["user_id"], remitente_cuenta=cuenta_de(usuario),
        autor=activacion.get("contacto") or activacion.get("razon_social"), archivo=info,
    )
    otra = op["cuenta_vendedor"] if lado == "comprador" else op["cuenta_comprador"]
    avisos.avisar(
        sql, cuenta=otra, tipo="liquidacion_soporte_entrega", titulo="Nuevo soporte de entrega",
        mensaje=f"«{op['lote']['nombre']}»: la otra parte adjuntó un documento.",
        data={"operacion_id": operacion_id, "lado": _otro_lado(lado)},
        enlace=f"/liquidaciones/operaciones/{operacion_id}",
    )
    return detalle_operacion(db, sql, usuario, operacion_id)


def reportar_novedad(db: Database, sql: Session, usuario: dict, operacion_id: str,
                     contenido: str) -> Dict:
    op = _operacion_visible(db, usuario, operacion_id)
    lado = _lado(op, usuario)
    if lado not in ("comprador", "vendedor"):
        raise _error(status.HTTP_403_FORBIDDEN, "Solo las partes pueden reportar novedades")
    if op.get("estado") not in ("activa", "vendida"):
        raise _error(status.HTTP_409_CONFLICT, "Esta operación está cerrada")
    texto = contenido.strip()
    if not texto:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Describe la novedad")
    ahora = _ahora()
    novedad = {"id": str(uuid4()), "contenido": texto, "lado": lado, "fecha": ahora}
    db.operaciones.update_one({"_id": operacion_id}, {"$push": {"novedades": novedad}})
    activacion = obtener_activacion(db, cuenta_de(usuario)) or {}
    chat_reserva.registrar_mensaje(
        db, sql, op, contenido=f"Novedad reportada: {texto}", remitente_id=usuario["user_id"],
        remitente_cuenta=cuenta_de(usuario), autor=activacion.get("contacto") or activacion.get("razon_social"),
    )
    otra = op["cuenta_vendedor"] if lado == "comprador" else op["cuenta_comprador"]
    avisos.avisar(
        sql, cuenta=otra, tipo="liquidacion_novedad", titulo="Novedad en una operación",
        mensaje=f"«{op['lote']['nombre']}»: {texto[:120]}",
        data={"operacion_id": operacion_id, "lado": _otro_lado(lado)},
        enlace=f"/liquidaciones/operaciones/{operacion_id}",
    )
    return detalle_operacion(db, sql, usuario, operacion_id)


# ==================== Monitoreo y cuentas (equipo) ====================

def operaciones_admin(db: Database, sql: Session, *, q: Optional[str], estado: Optional[str],
                      limite: int, desde: int) -> Dict:
    vencer_pendientes(db, sql)
    filtro: Dict[str, Any] = {}
    if estado in ("activa", "vendida", "cerrada", "cancelada", "vencida"):
        filtro["estado"] = estado
    q = (q or "").strip()[:80]
    if q:
        patron = {"$regex": re.escape(q), "$options": "i"}
        filtro["$or"] = [{"lote.nombre": patron}, {"vendedor.razon_social": patron},
                         {"comprador.razon_social": patron}, {"vendedor.nit": patron}, {"comprador.nit": patron}]
    total = db.operaciones.count_documents(filtro)
    filas = db.operaciones.find(filtro).sort("ultimo_mensaje_en", -1).skip(desde).limit(limite)
    prueba = set(cuentas_prueba.cuentas_modulo(sql))
    return {"total": total, "operaciones": [
        {**a_operacion_resumen(op), "es_prueba": bool({op.get("cuenta_vendedor"), op.get("cuenta_comprador")} & prueba)}
        for op in filas]}


def intervenir(db: Database, sql: Session, usuario: dict, operacion_id: str, contenido: str) -> Dict:
    op = db.operaciones.find_one({"_id": operacion_id})
    if not op:
        raise _error(status.HTTP_404_NOT_FOUND, "Operación no encontrada")
    chat_reserva.registrar_mensaje(db, sql, op, contenido=f"[{chat_reserva.AUTOR_EQUIPO}] {contenido}",
                                   tipo="sistema", remitente_id=usuario["user_id"],
                                   autor=chat_reserva.AUTOR_EQUIPO)
    for lado_destino, cuenta in (("vendedor", op["cuenta_vendedor"]), ("comprador", op["cuenta_comprador"])):
        avisos.avisar(sql, cuenta=cuenta, tipo="liquidacion_soporte", titulo="Soporte Zarpi escribió en tu operación",
                      mensaje=f"«{op['lote']['nombre']}»: {contenido[:120]}",
                      data={"operacion_id": operacion_id, "lado": lado_destino})
    return detalle_operacion(db, sql, usuario, operacion_id, vencer=False)


def cuentas_admin(db: Database, *, q: Optional[str], limite: int, desde: int) -> Dict:
    filtro: Dict[str, Any] = {}
    q = (q or "").strip()[:80]
    if q:
        patron = {"$regex": re.escape(q), "$options": "i"}
        filtro["$or"] = [{"razon_social": patron}, {"nit": patron}, {"email": patron}, {"contacto": patron}]
    total = db.activaciones.count_documents(filtro)
    filas = list(db.activaciones.find(filtro).sort("declaracion_aceptada_en", -1).skip(desde).limit(limite))
    cuentas = [f["_id"] for f in filas]
    publicados = {r["_id"]: r["n"] for r in db.lotes.aggregate([
        {"$match": {"cuenta_vendedor": {"$in": cuentas}}}, {"$group": {"_id": "$cuenta_vendedor", "n": {"$sum": 1}}}])}
    compras = {r["_id"]: r["n"] for r in db.operaciones.aggregate([
        {"$match": {"cuenta_comprador": {"$in": cuentas}, "estado": {"$in": list(ESTADOS_VENTA)}}},
        {"$group": {"_id": "$cuenta_comprador", "n": {"$sum": 1}}}])}
    salida = []
    for fila in filas:
        item = a_activacion(fila)
        item["lotes"] = publicados.get(fila["_id"], 0)
        item["compras"] = compras.get(fila["_id"], 0)
        salida.append(item)
    return {"total": total, "cuentas": salida}


def suspender(db: Database, sql: Session, usuario: dict, cuenta: str, suspendida: bool, motivo: Optional[str]) -> Dict:
    doc = db.activaciones.find_one_and_update(
        {"_id": cuenta},
        {"$set": {"suspendida": suspendida, "motivo_suspension": (motivo or "").strip() or None if suspendida else None,
                  "suspendida_por": usuario["user_id"] if suspendida else None, "actualizado_en": _ahora()}},
        return_document=ReturnDocument.AFTER,
    )
    if not doc:
        raise _error(status.HTTP_404_NOT_FOUND, "Cuenta no encontrada")
    avisos.avisar(sql, cuenta=cuenta, tipo="liquidacion_cuenta",
                  titulo="Tu cuenta de Liquidaciones fue suspendida" if suspendida else "Tu cuenta de Liquidaciones está activa de nuevo",
                  mensaje=(motivo or "") if suspendida else "Ya puedes volver a comprar y publicar lotes.",
                  externo=True)
    return a_activacion(doc)


def metricas(db: Database, sql: Optional[Session]) -> Dict:
    vencer_pendientes(db, sql)
    ahora = _ahora()
    desde = ahora - timedelta(days=30)
    # Lo de las cuentas de prueba no suma en ninguna cifra.
    fuera = {"$nin": cuentas_prueba.cuentas_modulo(sql)}
    de_lotes = {"cuenta_vendedor": fuera}
    de_ops = {"cuenta_vendedor": fuera, "cuenta_comprador": fuera}
    vendidas = list(db.operaciones.find({"estado": {"$in": list(ESTADOS_VENTA)}, "cerrada_en": {"$gte": desde}, **de_ops},
                                        {"lote.precio_cop": 1}))
    vencidas = db.operaciones.count_documents({"estado": "vencida", "cerrada_en": {"$gte": desde}, **de_ops})
    canceladas = db.operaciones.count_documents({"estado": "cancelada", "cerrada_en": {"$gte": desde}, **de_ops})
    cerradas = len(vendidas) + vencidas + canceladas

    revisados = db.lotes.find({"revisado_en": {"$gte": desde}, "enviado_en": {"$ne": None}, **de_lotes},
                              {"revisado_en": 1, "enviado_en": 1}).limit(2000)
    horas = [(l["revisado_en"] - l["enviado_en"]).total_seconds() / 3600 for l in revisados
             if l.get("revisado_en") and l.get("enviado_en") and l["revisado_en"] >= l["enviado_en"]]
    return {
        "publicados": db.lotes.count_documents({"estado": "publicado", **de_lotes}),
        "en_revision": db.lotes.count_documents({"estado": "en_revision", **de_lotes}),
        "reservas_activas": db.operaciones.count_documents({"estado": "activa", **de_ops}),
        "vendidos_30d": len(vendidas),
        "valor_vendido_30d_cop": sum(int((v.get("lote") or {}).get("precio_cop") or 0) for v in vendidas),
        "vencidas_30d": vencidas,
        "canceladas_30d": canceladas,
        "cerrados_sin_venta_30d": db.lotes.count_documents({"estado": "cerrado_sin_venta",
                                                             "actualizado_en": {"$gte": desde}, **de_lotes}),
        "tasa_venta_30d": round(len(vendidas) / cerradas, 3) if cerradas else None,
        "horas_promedio_revision": round(sum(horas) / len(horas), 3) if horas else None,
        "cuentas_activadas": db.activaciones.count_documents({"_id": fuera}),
        "cuentas_suspendidas": db.activaciones.count_documents({"suspendida": True, "_id": fuera}),
    }
