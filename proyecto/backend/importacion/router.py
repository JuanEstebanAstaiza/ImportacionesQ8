"""API del flujo de Importación de punta a punta (`/importacion`).

Complementa a `/cotizaciones`, `/propuestas` y `/ordenes`, que siguen sirviendo
lo de siempre (crear la solicitud, subir fotos, rechazar una solicitud). Aquí
está lo nuevo: revisión del equipo, estados únicos y cupos, preguntas sin chat,
propuesta en pesos con versiones, elegir y confirmar la Conexión, Operación por
etapas con hitos de pago, y comisión.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from importacion import ciclo, comision, eleccion, operacion, parametros, preguntas, revision
from importacion.propuesta import (
    INCLUYE_OPCIONES, MOMENTOS_PAGO, TOPE_CANCELACION, Desglose, FormularioPropuestaV3, HITOS_POR_DEFECTO,
    armar as armar_propuesta, datos_version, para_comprador,
)
from models.cotizacion import Cotizacion, EstadoCotizacion, ESTADOS_EN_CURSO
from models.importacion import (
    Comision, EstadoHito, FraccionComision, HitoPagoOperacion, PreguntaImportacion, VersionPropuesta,
)
from models.importador import Importador
from models.orden import DocumentoOrden, Orden
from models.propuesta import EstadoPropuesta, Propuesta
from models.usuario import Usuario
from utils.dependencies import get_current_user, get_db, require_rol, require_rol_in

router = APIRouter(prefix="/importacion", tags=["Importación"])
E = EstadoCotizacion
EQUIPO = ("admin", "soporte")


def _estado(valor) -> str:
    return getattr(valor, "value", valor)


def _http(exc: Exception):
    return HTTPException(status_code=getattr(exc, "codigo", 400), detail=getattr(exc, "mensaje", str(exc)))


def _cotizacion(db: Session, cotizacion_id: str) -> Cotizacion:
    cot = db.query(Cotizacion).filter(Cotizacion.id == str(cotizacion_id)).first()
    if cot is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    return cot


def _propuesta(db: Session, propuesta_id: str) -> Propuesta:
    prop = db.query(Propuesta).filter(Propuesta.id == str(propuesta_id)).first()
    if prop is None:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    return prop


def _es_comprador(cot: Cotizacion, usuario: dict) -> bool:
    return usuario["rol"] == "solicitante" and str(cot.solicitante_id) == str(usuario["user_id"])


def _empresa_recibio(db: Session, cot: Cotizacion, importador_id: Optional[str]) -> bool:
    """La importadora recibió la solicitud (dirigida a ella o asignada en una abierta)."""
    if not importador_id:
        return False
    if cot.modalidad == "dirigida":
        return str(cot.importador_id or "") == str(importador_id)
    from services.asignacion import esta_asignada

    if esta_asignada(db, str(importador_id), str(cot.id)):
        return True
    return db.query(Propuesta.id).filter(Propuesta.cotizacion_id == cot.id,
                                         Propuesta.importador_id == str(importador_id)).first() is not None


def _exigir_empresa(db: Session, cot: Cotizacion, usuario: dict) -> str:
    importador_id = usuario.get("importador_id")
    if usuario["rol"] not in ("importador", "asesor") or not _empresa_recibio(db, cot, importador_id):
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    return str(importador_id)


def _exigir_dueño(usuario: dict) -> str:
    if usuario["rol"] != "importador" or not usuario.get("importador_id"):
        raise HTTPException(status_code=403, detail="Lo hace la cuenta dueña de la importadora")
    return str(usuario["importador_id"])


# ======================= Vistas =======================

def _vista_solicitud(db: Session, cot: Cotizacion, *, comprador: bool, importador_id: Optional[str] = None) -> Dict:
    vista = {
        "id": cot.id,
        "codigo": "SOL-" + str(cot.id).replace("-", "")[:8].upper(),
        "estado": _estado(cot.estado),
        "estado_publico": cot.estado_publico,
        "modalidad": cot.modalidad,
        "nombre_producto": cot.nombre_producto,
        "descripcion": cot.descripcion_cliente,
        "categoria": cot.linea_producto,
        "cantidad": cot.cantidad_minima,
        "unidad": cot.unidad_cantidad,
        "fotos": cot.fotos_producto or ([cot.foto_producto] if cot.foto_producto else []),
        "link_referencia": cot.link_referencia,
        "medidas": cot.medidas,
        "color": cot.color,
        "fecha_requerida": cot.fecha_requerida,
        "precio_objetivo_cop": cot.precio_objetivo_usd if (cot.moneda_precio_objetivo or "").upper() == "COP" else None,
        "ciudad_entrega": cot.ciudad_entrega,
        "lugar_recepcion": cot.lugar_recepcion,
        "proveedor_exterior": cot.proveedor_exterior,
        "notas": cot.notas_adicionales,
        "fecha_creacion": cot.fecha_creacion,
        "publicada_en": cot.publicada_en,
        "limite_propuestas_en": cot.limite_propuestas_en,
        "plazo_pausado": cot.plazo_pausado_desde is not None,
        "cupos": ciclo.resumen_cupos(db, cot),
        "elegida": {
            "propuesta_id": cot.propuesta_elegida_id, "version": cot.elegida_version,
            "elegida_en": cot.elegida_en, "limite_confirmacion_en": cot.limite_confirmacion_en,
        } if cot.propuesta_elegida_id else None,
        "conexion_en": cot.conexion_en,
        "cerrada_en": cot.cerrada_en,
        "motivo_cierre": cot.motivo_cierre or cot.motivo_rechazo,
        "preguntas": preguntas.visibles(db, cot, comprador=comprador, importador_id=importador_id),
    }
    if cot.estado_publico == "conectada":
        orden = db.query(Orden.id).filter(Orden.cotizacion_id == cot.id).first()
        vista["operacion_id"] = orden[0] if orden else None
    if comprador:
        vista.update({
            "importador_id": cot.importador_id,
            "mensaje_revision": cot.mensaje_revision,
            "cotizacion_proveedor_url": cot.cotizacion_proveedor_url,
        })
        if cot.importador_id:
            vista["importadora"] = db.query(Importador.nombre_empresa).filter(
                Importador.id == cot.importador_id).scalar()
    else:
        # La importadora no sabe quién es el comprador antes de la Conexión.
        vista["comprador"] = _comprador_anonimo(db, cot)
        vista["cotizacion_proveedor_url"] = cot.cotizacion_proveedor_url
        vista["estado_para_mi"] = _estado_para_empresa(db, cot, importador_id)
    return vista


def _comprador_anonimo(db: Session, cot: Cotizacion) -> Dict:
    from models.categoria_cotizante import CategoriaCotizante

    usuario = db.query(Usuario).filter(Usuario.id == cot.solicitante_id).first()
    tipo = None
    if usuario is not None:
        if usuario.categoria_id:
            tipo = db.query(CategoriaCotizante.nombre).filter(CategoriaCotizante.id == usuario.categoria_id).scalar()
        tipo = tipo or ("Empresa" if usuario.tipo_persona == "juridica" else "Persona natural")
    previas = db.query(Orden.id).filter(Orden.solicitante_id == cot.solicitante_id).count()
    importo = previas > 0 or bool(usuario and (usuario.importaciones_fuera_plataforma or 0) > 0)
    return {"tipo_negocio": tipo, "ciudad": cot.ciudad_entrega, "ha_importado": importo}


def _estado_para_empresa(db: Session, cot: Cotizacion, importador_id: Optional[str]) -> str:
    from models.recepcion_cotizacion import RecepcionCotizacion

    propia = db.query(Propuesta).filter(Propuesta.cotizacion_id == cot.id,
                                        Propuesta.importador_id == str(importador_id)).first()
    if cot.estado_publico == "conectada":
        return "conectada" if str(cot.importador_id) == str(importador_id) else "no_elegida"
    if propia is not None:
        estado = _estado(propia.estado)
        if cot.estado_publico == "elegida_por_confirmar" and str(cot.propuesta_elegida_id) == str(propia.id):
            return "te_eligieron"
        if estado == EstadoPropuesta.pendiente.value:
            return "enviada"
        if estado == EstadoPropuesta.rechazada.value:
            return "no_elegida"
    rechazo = db.query(RecepcionCotizacion).filter(
        RecepcionCotizacion.cotizacion_id == cot.id, RecepcionCotizacion.importador_id == str(importador_id),
        RecepcionCotizacion.rechazada_en.isnot(None)).first()
    if rechazo is not None or (cot.modalidad == "dirigida" and _estado(cot.estado) == E.rechazada.value):
        return "declinada"
    puede, _ = ciclo.puede_recibir_propuesta(db, cot, str(importador_id))
    if propia is not None and _estado(propia.estado) == EstadoPropuesta.borrador.value and puede:
        return "borrador"
    return "por_cotizar" if puede else "vencida"


def _ficha_empresa(db: Session, importador_id: str) -> Dict:
    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    operaciones = db.query(Orden.id).filter(Orden.importador_id == importador_id,
                                            Orden.estado.in_(("entregado", "cerrada"))).count()
    ciudad = None
    if empresa and isinstance(empresa.perfil_publico, dict):
        ciudad = empresa.perfil_publico.get("ciudad") or empresa.perfil_publico.get("city")
    return {
        "id": importador_id,
        "nombre": empresa.nombre_empresa if empresa else "Importadora",
        "logo_url": empresa.logo_url if empresa else None,
        "ciudad": ciudad,
        "en_zarpi_desde": empresa.fecha_registro if empresa else None,
        "verificada": bool(empresa and empresa.verificado),
        "operaciones_entregadas": operaciones,
        "calificacion": (empresa.calificacion_promedio or None) if empresa and operaciones else None,
    }


def _vista_propuesta(db: Session, prop: Propuesta, *, para_empresa: bool = False) -> Dict:
    from importacion.propuesta import leer

    datos = leer(prop.condiciones_adicionales)
    vista = {
        "id": prop.id,
        "cotizacion_id": prop.cotizacion_id,
        "estado": _estado(prop.estado),
        "version": eleccion.version_actual(prop),
        "enviada_en": prop.fecha_envio,
        "modificada_en": prop.fecha_modificacion,
        "vigencia_hasta": prop.vigencia_hasta,
        "subtotal_cop": prop.subtotal_cop,
        "iva_cop": prop.iva_cop,
        "total_cop": prop.total_cop,
        "precio_unitario_cop": prop.precio_unitario_cop,
        "cantidad": prop.cantidad,
        "empresa": _ficha_empresa(db, prop.importador_id),
        "datos": datos if para_empresa else (
            None if datos is None else {k: v for k, v in datos.items() if k != "contacto_detectado"}),
        "condiciones_adicionales": prop.condiciones_adicionales if para_empresa else para_comprador(
            prop.condiciones_adicionales),
        "versiones": db.query(VersionPropuesta.id).filter(VersionPropuesta.propuesta_id == prop.id).count(),
    }
    if para_empresa:
        vista["desglose_privado"] = prop.desglose_privado
        vista["compartir_desglose_con_zarpi"] = bool(prop.compartir_desglose_con_zarpi)
    return vista


# ======================= Comprador =======================

@router.get("/parametros")
async def ver_parametros(db: Session = Depends(get_db), usuario: dict = Depends(get_current_user)):
    """Lo que necesitan los formularios: lugares de recepción, cupos, plazos."""
    from services import modulos

    return {
        "lugares_recepcion": parametros.lugares_recepcion(db),
        "propuestas_abierta": parametros.numero(db, "propuestas_abierta"),
        "max_solicitudes_en_curso": parametros.numero(db, "max_solicitudes_en_curso"),
        "dias_propuestas": parametros.numero(db, "dias_propuestas"),
        "dias_revision": parametros.numero(db, "dias_revision"),
        "dias_confirmar": parametros.numero(db, "dias_confirmar"),
        "revision_activa": modulos.activo(db, "revision_solicitudes"),
        "cobro_activo": modulos.activo(db, "cobro_cotizaciones"),
        "incluye_opciones": INCLUYE_OPCIONES,
        "momentos_pago": MOMENTOS_PAGO,
        "topes_cancelacion": TOPE_CANCELACION,
    }


@router.get("/mis-solicitudes")
async def mis_solicitudes(db: Session = Depends(get_db), usuario: dict = Depends(require_rol("solicitante"))):
    uid = str(usuario["user_id"])
    ciclo.vencer_pendientes(db, solicitante_id=uid)
    filas = (db.query(Cotizacion).filter(Cotizacion.solicitante_id == uid)
             .order_by(Cotizacion.fecha_creacion.desc()).all())
    en_curso = sum(1 for c in filas if _estado(c.estado) in ESTADOS_EN_CURSO)
    return {
        "en_curso": en_curso,
        "max_en_curso": parametros.numero(db, "max_solicitudes_en_curso"),
        "solicitudes": [{
            "id": c.id, "codigo": "SOL-" + str(c.id).replace("-", "")[:8].upper(),
            "nombre_producto": c.nombre_producto, "modalidad": c.modalidad, "estado": _estado(c.estado),
            "estado_publico": c.estado_publico, "foto": (c.fotos_producto or [c.foto_producto])[0] if (c.fotos_producto or c.foto_producto) else None,
            "fecha_creacion": c.fecha_creacion, "publicada_en": c.publicada_en,
            "limite_propuestas_en": c.limite_propuestas_en, "limite_confirmacion_en": c.limite_confirmacion_en,
            "cupos": ciclo.resumen_cupos(db, c),
        } for c in filas],
    }


@router.get("/solicitudes/{cotizacion_id}")
async def ver_solicitud(cotizacion_id: str, db: Session = Depends(get_db),
                        usuario: dict = Depends(get_current_user)):
    cot = _cotizacion(db, cotizacion_id)
    if ciclo.vencer(db, cot):
        db.commit()
    if _es_comprador(cot, usuario):
        return _vista_solicitud(db, cot, comprador=True)
    if usuario["rol"] in EQUIPO:
        vista = _vista_solicitud(db, cot, comprador=True)
        vista["contacto_detectado"] = cot.contacto_detectado or revision.detectar(cot)
        vista["limite_revision_en"] = revision.limite_revision(db, cot) if _estado(cot.estado) == E.en_revision.value else None
        return vista
    importador_id = _exigir_empresa(db, cot, usuario)
    if cot.estado_publico in ("en_revision", "devuelta", "rechazada"):
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    return _vista_solicitud(db, cot, comprador=False, importador_id=importador_id)


class EdicionSolicitud(BaseModel):
    nombre_producto: Optional[str] = Field(None, min_length=2, max_length=255)
    descripcion_cliente: Optional[str] = Field(None, min_length=10)
    cantidad_minima: Optional[float] = Field(None, gt=0)
    fotos_producto: Optional[List[str]] = None
    ciudad_entrega: Optional[str] = Field(None, min_length=2, max_length=100)
    lugar_recepcion: Optional[str] = Field(None, max_length=60)
    proveedor_exterior: Optional[bool] = None
    cotizacion_proveedor_url: Optional[str] = Field(None, max_length=500)
    link_referencia: Optional[str] = Field(None, max_length=500)
    medidas: Optional[str] = Field(None, max_length=255)
    color: Optional[str] = Field(None, max_length=120)
    fecha_requerida: Optional[date] = None
    precio_objetivo_cop: Optional[float] = Field(None, ge=0)
    notas_adicionales: Optional[str] = None


@router.put("/solicitudes/{cotizacion_id}")
async def completar_solicitud(cotizacion_id: str, datos: EdicionSolicitud, db: Session = Depends(get_db),
                              usuario: dict = Depends(require_rol("solicitante"))):
    """El comprador completa una solicitud devuelta y la reenvía a revisión."""
    cot = _cotizacion(db, cotizacion_id)
    if not _es_comprador(cot, usuario):
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    cambios = datos.model_dump(exclude_unset=True)
    if "fotos_producto" in cambios:
        fotos = [f for f in (cambios.pop("fotos_producto") or []) if f][:10]
        if not fotos:
            raise HTTPException(status_code=400, detail="Agrega al menos una foto del producto")
        cot.fotos_producto, cot.foto_producto = fotos, fotos[0]
    if "ciudad_entrega" in cambios:
        valores = dict(cot.campos_personalizados_valores or {})
        valores[Cotizacion.CLAVE_CIUDAD_ENTREGA] = cambios.pop("ciudad_entrega")
        cot.campos_personalizados_valores = valores
    if "precio_objetivo_cop" in cambios:
        cot.precio_objetivo_usd = cambios.pop("precio_objetivo_cop")
        cot.moneda_precio_objetivo = "COP"
    for campo, valor in cambios.items():
        setattr(cot, campo, valor)
    if cot.proveedor_exterior and not cot.cotizacion_proveedor_url:
        raise HTTPException(status_code=400, detail="Adjunta la cotización de tu proveedor")
    try:
        revision.reenviar(db, cot, usuario)
    except revision.ErrorRevision as exc:
        raise _http(exc)
    db.commit()
    return _vista_solicitud(db, cot, comprador=True)


@router.get("/solicitudes/{cotizacion_id}/propuestas")
async def propuestas_de_solicitud(cotizacion_id: str, db: Session = Depends(get_db),
                                  usuario: dict = Depends(get_current_user)):
    """Propuestas en orden de llegada (nunca ordenadas por precio). La
    importadora solo ve la suya."""
    cot = _cotizacion(db, cotizacion_id)
    if ciclo.vencer(db, cot):
        db.commit()
    consulta = db.query(Propuesta).filter(Propuesta.cotizacion_id == cot.id,
                                          Propuesta.estado != EstadoPropuesta.borrador.value)
    if _es_comprador(cot, usuario) or usuario["rol"] in EQUIPO:
        return [_vista_propuesta(db, p) for p in consulta.order_by(Propuesta.fecha_envio.asc()).all()]
    importador_id = _exigir_empresa(db, cot, usuario)
    propia = db.query(Propuesta).filter(Propuesta.cotizacion_id == cot.id,
                                        Propuesta.importador_id == importador_id).all()
    return [_vista_propuesta(db, p, para_empresa=True) for p in propia]


@router.get("/propuestas/{propuesta_id}")
async def ver_propuesta(propuesta_id: str, db: Session = Depends(get_db), usuario: dict = Depends(get_current_user)):
    """Propuesta completa (C4). El comprador la ve sin desglose; la importadora
    dueña la ve con su desglose privado."""
    prop = _propuesta(db, propuesta_id)
    cot = _cotizacion(db, prop.cotizacion_id)
    propia = str(usuario.get("importador_id") or "") == str(prop.importador_id) and usuario["rol"] in ("importador", "asesor")
    if propia:
        return _vista_propuesta(db, prop, para_empresa=True)
    if (_es_comprador(cot, usuario) or usuario["rol"] in EQUIPO) and _estado(prop.estado) != EstadoPropuesta.borrador.value:
        return _vista_propuesta(db, prop)
    raise HTTPException(status_code=404, detail="Propuesta no encontrada")


@router.get("/propuestas/{propuesta_id}/versiones")
async def versiones(propuesta_id: str, db: Session = Depends(get_db), usuario: dict = Depends(get_current_user)):
    prop = _propuesta(db, propuesta_id)
    cot = _cotizacion(db, prop.cotizacion_id)
    if not (_es_comprador(cot, usuario) or usuario["rol"] in EQUIPO
            or str(usuario.get("importador_id") or "") == str(prop.importador_id)):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    filas = (db.query(VersionPropuesta).filter(VersionPropuesta.propuesta_id == prop.id)
             .order_by(VersionPropuesta.version.desc()).all())
    return [{"version": v.version, "total_cop": v.total_cop, "datos": v.datos, "fecha": v.fecha_creacion}
            for v in filas]


class EleccionRequest(BaseModel):
    motivo: Optional[str] = Field(None, pattern="^(precio|tiempo|condiciones|otro)$")
    motivo_detalle: Optional[str] = Field(None, max_length=500)


@router.post("/propuestas/{propuesta_id}/elegir")
async def elegir(propuesta_id: str, datos: EleccionRequest, db: Session = Depends(get_db),
                 usuario: dict = Depends(require_rol("solicitante"))):
    prop = _propuesta(db, propuesta_id)
    cot = _cotizacion(db, prop.cotizacion_id)
    if not _es_comprador(cot, usuario):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    db.query(Cotizacion).filter(Cotizacion.id == cot.id).with_for_update().first()
    try:
        eleccion.elegir(db, cot, prop, usuario, motivo=datos.motivo, motivo_detalle=datos.motivo_detalle)
    except eleccion.ErrorEleccion as exc:
        db.commit()  # lo que haya vencido al revisar queda guardado
        raise _http(exc)
    db.commit()
    return _vista_solicitud(db, cot, comprador=True)


@router.post("/solicitudes/{cotizacion_id}/retirar-eleccion")
async def retirar_eleccion(cotizacion_id: str, db: Session = Depends(get_db),
                           usuario: dict = Depends(require_rol("solicitante"))):
    cot = _cotizacion(db, cotizacion_id)
    if not _es_comprador(cot, usuario):
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    try:
        eleccion.retirar(db, cot, usuario)
    except eleccion.ErrorEleccion as exc:
        raise _http(exc)
    db.commit()
    return _vista_solicitud(db, cot, comprador=True)


class TextoRequest(BaseModel):
    texto: str = Field(..., min_length=1, max_length=2000)


@router.post("/propuestas/{propuesta_id}/preguntas", status_code=201)
async def preguntar(propuesta_id: str, datos: TextoRequest, db: Session = Depends(get_db),
                    usuario: dict = Depends(require_rol("solicitante"))):
    prop = _propuesta(db, propuesta_id)
    cot = _cotizacion(db, prop.cotizacion_id)
    if not _es_comprador(cot, usuario):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    if cot.estado_publico not in ("con_propuestas", "publicada", "elegida_por_confirmar"):
        raise HTTPException(status_code=409, detail="Ya no se pueden hacer preguntas sobre esta propuesta")
    try:
        fila = preguntas.preguntar_propuesta(db, cot, prop, usuario, datos.texto)
    except preguntas.ErrorPregunta as exc:
        raise _http(exc)
    db.commit()
    return {"id": fila.id, "pregunta": fila.pregunta, "limite_respuesta_en": fila.limite_respuesta_en}


@router.post("/preguntas/{pregunta_id}/responder")
async def responder(pregunta_id: str, datos: TextoRequest, db: Session = Depends(get_db),
                    usuario: dict = Depends(get_current_user)):
    fila = db.query(PreguntaImportacion).filter(PreguntaImportacion.id == pregunta_id).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Pregunta no encontrada")
    cot = _cotizacion(db, fila.cotizacion_id)
    try:
        if fila.tipo == "aclaracion":
            if not _es_comprador(cot, usuario):
                raise HTTPException(status_code=404, detail="Pregunta no encontrada")
            preguntas.responder_aclaracion(db, fila, cot, usuario, datos.texto)
        else:
            if usuario["rol"] not in ("importador", "asesor") or str(usuario.get("importador_id")) != str(fila.importador_id):
                raise HTTPException(status_code=404, detail="Pregunta no encontrada")
            preguntas.responder_pregunta(db, fila, cot, usuario, datos.texto)
    except preguntas.ErrorPregunta as exc:
        raise _http(exc)
    db.commit()
    return {"id": fila.id, "respuesta": fila.respuesta, "respondida_en": fila.respondida_en}


# ======================= Importadora =======================

@router.get("/por-cotizar")
async def por_cotizar(db: Session = Depends(get_db), usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    """Solicitudes que la importadora puede cotizar o ya cotizó, por plazo más cercano."""
    from models.recepcion_cotizacion import RecepcionCotizacion

    importador_id = str(usuario.get("importador_id") or "")
    if not importador_id:
        raise HTTPException(status_code=403, detail="Tu cuenta no está ligada a una importadora")
    recibidas = {r[0] for r in db.query(RecepcionCotizacion.cotizacion_id).filter(
        RecepcionCotizacion.importador_id == importador_id, RecepcionCotizacion.entregada.is_(True)).all()}
    recibidas |= {r[0] for r in db.query(Cotizacion.id).filter(
        Cotizacion.modalidad == "dirigida", Cotizacion.importador_id == importador_id).all()}
    recibidas |= {r[0] for r in db.query(Propuesta.cotizacion_id).filter(Propuesta.importador_id == importador_id).all()}
    ciclo.vencer_pendientes(db, ids=list(recibidas))
    filas = db.query(Cotizacion).filter(Cotizacion.id.in_(list(recibidas) or [""])).all()
    items = []
    for c in filas:
        if c.estado_publico in ("en_revision", "devuelta", "rechazada"):
            continue
        estado = _estado_para_empresa(db, c, importador_id)
        cupos = ciclo.resumen_cupos(db, c)
        items.append({
            "id": c.id, "codigo": "SOL-" + str(c.id).replace("-", "")[:8].upper(),
            "nombre_producto": c.nombre_producto, "modalidad": c.modalidad, "categoria": c.linea_producto,
            "cantidad": c.cantidad_minima, "unidad": c.unidad_cantidad,
            "comprador": _comprador_anonimo(db, c), "estado_para_mi": estado,
            "estado_publico": c.estado_publico, "limite_propuestas_en": c.limite_propuestas_en,
            "plazo_pausado": c.plazo_pausado_desde is not None,
            "limite_confirmacion_en": c.limite_confirmacion_en if estado == "te_eligieron" else None,
            "cupos": {"recibidas": cupos["recibidas"], "pedidas": cupos["pedidas"], "libres": cupos["libres"]},
            "publicada_en": c.publicada_en,
        })
    lejano = datetime.max
    items.sort(key=lambda i: (i["estado_para_mi"] not in ("te_eligieron", "por_cotizar", "borrador"),
                              i["limite_confirmacion_en"] or i["limite_propuestas_en"] or lejano))
    return {
        "contadores": {
            "por_cotizar": sum(1 for i in items if i["estado_para_mi"] in ("por_cotizar", "borrador")),
            "enviadas": sum(1 for i in items if i["estado_para_mi"] == "enviada"),
            "vencidas": sum(1 for i in items if i["estado_para_mi"] == "vencida"),
            "te_eligieron": sum(1 for i in items if i["estado_para_mi"] == "te_eligieron"),
        },
        "solicitudes": items,
    }


@router.post("/solicitudes/{cotizacion_id}/aclaraciones", status_code=201)
async def pedir_aclaracion(cotizacion_id: str, datos: TextoRequest, db: Session = Depends(get_db),
                           usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    cot = _cotizacion(db, cotizacion_id)
    importador_id = _exigir_empresa(db, cot, usuario)
    try:
        fila = preguntas.pedir_aclaracion(db, cot, importador_id, usuario, datos.texto)
    except preguntas.ErrorPregunta as exc:
        raise _http(exc)
    db.commit()
    return {"id": fila.id, "pregunta": fila.pregunta, "plazo_pausado": cot.plazo_pausado_desde is not None}


@router.get("/solicitudes/{cotizacion_id}/formulario-propuesta")
async def formulario_propuesta(cotizacion_id: str, db: Session = Depends(get_db),
                               usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    """Valores iniciales del formulario: la propuesta ya guardada, o las
    condiciones habituales de «Mi empresa»."""
    from importacion.propuesta import leer
    from services.formulario_propuesta import condiciones_de

    cot = _cotizacion(db, cotizacion_id)
    importador_id = _exigir_empresa(db, cot, usuario)
    propia = db.query(Propuesta).filter(Propuesta.cotizacion_id == cot.id,
                                        Propuesta.importador_id == importador_id).first()
    guardada = leer(propia.condiciones_adicionales) if propia else None
    cond = condiciones_de(db, importador_id)
    iniciales = guardada["formulario"] if guardada else {
        "cantidad": cot.cantidad_minima, "cantidad_minima": cot.cantidad_minima, "iva_pct": cond.iva_pct,
        "lugar_entrega": cot.ciudad_entrega or "", "dias_entrega": cond.tiempo_maritimo.maximo,
        "hitos_pago": [h.model_dump() for h in HITOS_POR_DEFECTO],
        "incluye": list(INCLUYE_OPCIONES)[:5],
        "permisos": "", "supuestos": cond.supuestos or "", "tolerancia_pct": cond.tolerancia_pct,
        "seguro_transporte": "Incluido" if cond.seguro_incluido else "No incluido",
        "dias_reporte_faltantes": max(cond.dias_reclamo, parametros.numero(db, "dias_reporte_faltantes_min")),
        "cancelacion": {"antes_compra": 0, "en_produccion": 30, "embarcado": 70},
        "documentos": "Factura electrónica y declaración de importación al entregar.",
        "descargue": "", "vigencia_dias": cond.vigencia_dias,
    }
    puede, motivo = ciclo.puede_recibir_propuesta(db, cot, importador_id)
    return {
        "iniciales": iniciales,
        "desglose": propia.desglose_privado if propia else None,
        "compartir_desglose_con_zarpi": bool(propia and propia.compartir_desglose_con_zarpi),
        "propuesta": _vista_propuesta(db, propia, para_empresa=True) if propia else None,
        "puede_enviar": puede, "motivo": motivo,
        "cupos": ciclo.resumen_cupos(db, cot), "limite_propuestas_en": cot.limite_propuestas_en,
        "incluye_opciones": INCLUYE_OPCIONES, "momentos_pago": MOMENTOS_PAGO,
        "topes_cancelacion": TOPE_CANCELACION,
    }


class PropuestaRequest(BaseModel):
    formulario: FormularioPropuestaV3
    enviar: bool = True
    desglose: Optional[Desglose] = None
    compartir_desglose_con_zarpi: bool = False


@router.post("/solicitudes/{cotizacion_id}/propuesta")
async def guardar_propuesta(cotizacion_id: str, datos: PropuestaRequest, db: Session = Depends(get_db),
                            usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    """Guarda (borrador) o envía la propuesta. El cupo se ocupa al enviar; si se
    llenó mientras se escribía, se avisa con 409 y no se envía."""
    from routers.cotizaciones import _validar_congruencia_categoria, _notificar_propuesta_enviada
    from services.eventos import TiposEvento, evento_propuesta
    from services.trm import obtener_trm

    cot = _cotizacion(db, cotizacion_id)
    importador_id = _exigir_empresa(db, cot, usuario)
    if datos.enviar and usuario["rol"] != "importador":
        raise HTTPException(status_code=403, detail="La propuesta la envía la cuenta dueña de la importadora; "
                                                    "guárdala como borrador para que la revise")
    if datos.formulario.dias_reporte_faltantes < parametros.numero(db, "dias_reporte_faltantes_min"):
        raise HTTPException(status_code=400, detail="Los días para reportar faltantes no pueden ser menos de "
                                                    f"{parametros.numero(db, 'dias_reporte_faltantes_min')}")
    _validar_congruencia_categoria(cot, importador_id, db)
    db.query(Cotizacion).filter(Cotizacion.id == cot.id).with_for_update().first()
    if ciclo.vencer(db, cot):
        db.commit()
    puede, motivo = ciclo.puede_recibir_propuesta(db, cot, importador_id)
    if not puede:
        raise HTTPException(status_code=409, detail=motivo)
    try:
        trm = float(obtener_trm(db).get("valor") or 4000)
    except Exception:
        trm = 4000.0
    campos = armar_propuesta(datos.formulario, trm=trm)
    propia = db.query(Propuesta).filter(Propuesta.cotizacion_id == cot.id,
                                        Propuesta.importador_id == importador_id).first()
    ahora = datetime.utcnow()
    nueva = propia is None
    ya_enviada = propia is not None and _estado(propia.estado) == EstadoPropuesta.pendiente.value
    if nueva:
        propia = Propuesta(cotizacion_id=cot.id, importador_id=importador_id,
                           creado_por_usuario_id=str(usuario["user_id"]), estado=EstadoPropuesta.borrador.value)
        db.add(propia)
    elif _estado(propia.estado) not in (EstadoPropuesta.borrador.value, EstadoPropuesta.pendiente.value):
        raise HTTPException(status_code=409, detail="Esta propuesta ya no se puede editar")
    if ya_enviada and not datos.enviar:
        # El comprador ya la ve: un cambio es una versión nueva, no un borrador.
        raise HTTPException(status_code=409, detail="Ya enviaste esta propuesta: para cambiarla envía una versión nueva "
                                                    "(la anterior queda guardada)")
    for campo, valor in campos.items():
        setattr(propia, campo, valor)
    propia.desglose_privado = datos.desglose.model_dump() if datos.desglose else None
    propia.compartir_desglose_con_zarpi = bool(datos.compartir_desglose_con_zarpi and datos.desglose)
    propia.preaceptada_por_solicitante = False
    propia.preaceptada_por_empresa = False
    if ya_enviada:
        propia.revisiones = int(propia.revisiones or 0) + 1
        propia.fecha_modificacion = ahora
    if datos.enviar:
        if not ya_enviada:
            propia.estado = EstadoPropuesta.pendiente.value
            propia.fecha_envio = ahora
        db.flush()
        db.add(VersionPropuesta(propuesta_id=propia.id, version=eleccion.version_actual(propia),
                                total_cop=propia.total_cop, datos=datos_version(propia),
                                creada_por=str(usuario["user_id"])))
        if _estado(cot.estado) in ciclo.PUBLICADAS:
            cot.estado = E.propuestas_recibidas.value
        evento_propuesta(db, TiposEvento.PROPUESTA_EDITADA if ya_enviada else TiposEvento.PROPUESTA_ENVIADA,
                         propia, cot, usuario=usuario, datos={"version": eleccion.version_actual(propia)})
        _notificar_propuesta_enviada(db, cotizacion=cot, importador_id=importador_id)
    db.commit()
    return _vista_propuesta(db, propia, para_empresa=True)


@router.get("/te-eligieron")
async def te_eligieron(db: Session = Depends(get_db), usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    importador_id = str(usuario.get("importador_id") or "")
    ids = [r[0] for r in db.query(Cotizacion.id).join(Propuesta, Propuesta.id == Cotizacion.propuesta_elegida_id)
           .filter(Propuesta.importador_id == importador_id).all()]
    ciclo.vencer_pendientes(db, ids=ids)
    filas = db.query(Cotizacion).join(Propuesta, Propuesta.id == Cotizacion.propuesta_elegida_id).filter(
        Propuesta.importador_id == importador_id, Cotizacion.estado == E.elegida_por_confirmar.value).all()
    return [{
        "cotizacion_id": c.id, "propuesta_id": c.propuesta_elegida_id, "nombre_producto": c.nombre_producto,
        "version": c.elegida_version, "elegida_en": c.elegida_en, "limite_confirmacion_en": c.limite_confirmacion_en,
        "total_cop": db.query(Propuesta.total_cop).filter(Propuesta.id == c.propuesta_elegida_id).scalar(),
        "comision_bloquea": comision.bloquea_conexiones(db, importador_id),
    } for c in filas]


@router.post("/propuestas/{propuesta_id}/confirmar")
async def confirmar(propuesta_id: str, db: Session = Depends(get_db),
                    usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    prop = _propuesta(db, propuesta_id)
    if str(usuario.get("importador_id") or "") != str(prop.importador_id):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    _exigir_dueño(usuario)
    cot = _cotizacion(db, prop.cotizacion_id)
    db.query(Cotizacion).filter(Cotizacion.id == cot.id).with_for_update().first()
    try:
        orden = eleccion.confirmar(db, cot, prop, usuario)
    except eleccion.ErrorEleccion as exc:
        db.commit()
        raise _http(exc)
    db.commit()
    return {"operacion_id": orden.id, "cotizacion_id": cot.id, "conexion_en": cot.conexion_en}


class MotivoRequest(BaseModel):
    motivo: str = Field(..., min_length=3, max_length=500)


@router.post("/propuestas/{propuesta_id}/declinar")
async def declinar(propuesta_id: str, datos: MotivoRequest, db: Session = Depends(get_db),
                   usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    prop = _propuesta(db, propuesta_id)
    if str(usuario.get("importador_id") or "") != str(prop.importador_id):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    _exigir_dueño(usuario)
    cot = _cotizacion(db, prop.cotizacion_id)
    try:
        eleccion.declinar(db, cot, prop, usuario, datos.motivo)
    except eleccion.ErrorEleccion as exc:
        db.commit()
        raise _http(exc)
    db.commit()
    return {"ok": True, "estado_solicitud": cot.estado_publico}


# ======================= Conexión =======================

@router.get("/conexion/{cotizacion_id}")
async def conexion(cotizacion_id: str, db: Session = Depends(get_db), usuario: dict = Depends(get_current_user)):
    """Datos de contacto de las dos partes: solo desde la Conexión."""
    from utils.cifrado import descifrar

    cot = _cotizacion(db, cotizacion_id)
    es_comprador = _es_comprador(cot, usuario)
    es_empresa = str(usuario.get("importador_id") or "") == str(cot.importador_id or "") and usuario["rol"] in ("importador", "asesor")
    if not (es_comprador or es_empresa or usuario["rol"] in EQUIPO):
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    if cot.estado_publico != "conectada" or not cot.conexion_en:
        raise HTTPException(status_code=403, detail="Los datos de contacto se ven desde la Conexión")
    orden = db.query(Orden).filter(Orden.cotizacion_id == cot.id).first()
    empresa = db.query(Importador).filter(Importador.id == cot.importador_id).first()
    atiende_id = (orden.asesor_asignado_id if orden else None) or cot.asesor_asignado_id
    atiende = db.query(Usuario).filter(Usuario.id == atiende_id).first() if atiende_id else None
    if atiende is None:
        atiende = db.query(Usuario).filter(Usuario.importador_id == cot.importador_id, Usuario.rol == "importador").first()
    comprador = db.query(Usuario).filter(Usuario.id == cot.solicitante_id).first()
    cuenta = dict((empresa.cuenta_registrada or {}) if empresa else {})
    if cuenta.get("numero_cifrado"):
        try:
            cuenta["numero"] = descifrar(cuenta.pop("numero_cifrado"))
        except ValueError:
            cuenta.pop("numero_cifrado", None)
    return {
        "conexion_en": cot.conexion_en,
        "producto": cot.nombre_producto,
        "operacion_id": orden.id if orden else None,
        "importadora": {
            "nombre": empresa.nombre_empresa if empresa else None,
            "te_atiende": " ".join(x for x in ((atiende.nombre if atiende else None),
                                                (atiende.apellido if atiende else None)) if x) or None,
            "whatsapp": (atiende.whatsapp or atiende.telefono) if atiende else None,
            "correo": atiende.email if atiende else None,
            "cuenta_registrada": {k: cuenta.get(k) for k in ("banco", "titular", "tipo_cuenta", "numero",
                                                             "verificada", "verificada_en")} if cuenta else None,
        },
        "comprador": {
            "nombre": " ".join(x for x in ((comprador.nombre if comprador else None),
                                            (comprador.apellido if comprador else None)) if x)
            or (comprador.razon_social if comprador else None),
            "whatsapp": (comprador.whatsapp or comprador.telefono) if comprador else None,
            "correo": comprador.email if comprador else None,
        },
    }


class CuentaRequest(BaseModel):
    banco: str = Field(..., min_length=2, max_length=80)
    titular: str = Field(..., min_length=2, max_length=120)
    tipo_cuenta: str = Field(..., pattern="^(ahorros|corriente)$")
    numero: str = Field(..., min_length=6, max_length=30)
    certificacion_url: str = Field(..., min_length=5, max_length=500)


@router.get("/mi-empresa/cuenta-registrada")
async def ver_cuenta(db: Session = Depends(get_db), usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    empresa = db.query(Importador).filter(Importador.id == usuario.get("importador_id")).first()
    cuenta = dict((empresa.cuenta_registrada or {}) if empresa else {})
    cuenta.pop("numero_cifrado", None)
    return cuenta or None


@router.put("/mi-empresa/cuenta-registrada")
async def guardar_cuenta(datos: CuentaRequest, db: Session = Depends(get_db),
                         usuario: dict = Depends(require_rol("importador"))):
    """La cuenta a la que el comprador paga. Cambiarla la deja sin verificar
    hasta que el equipo revise la certificación bancaria."""
    from utils.cifrado import cifrar

    empresa = db.query(Importador).filter(Importador.id == usuario.get("importador_id")).first()
    if empresa is None:
        raise HTTPException(status_code=404, detail="Importadora no encontrada")
    numero = "".join(ch for ch in datos.numero if ch.isdigit())
    if len(numero) < 6:
        raise HTTPException(status_code=400, detail="El número de cuenta no es válido")
    empresa.cuenta_registrada = {
        "banco": datos.banco.strip(), "titular": datos.titular.strip(), "tipo_cuenta": datos.tipo_cuenta,
        "numero_cifrado": cifrar(numero), "terminacion": numero[-4:], "certificacion_url": datos.certificacion_url,
        "verificada": False, "actualizada_en": datetime.utcnow().isoformat(timespec="seconds"),
    }
    db.commit()
    return {k: v for k, v in empresa.cuenta_registrada.items() if k != "numero_cifrado"}


# ======================= Operación =======================

def _orden(db: Session, orden_id: str, usuario: dict) -> tuple:
    orden = db.query(Orden).filter(Orden.id == str(orden_id)).first()
    if orden is None:
        raise HTTPException(status_code=404, detail="Operación no encontrada")
    es_comprador = usuario["rol"] == "solicitante" and str(orden.solicitante_id) == str(usuario["user_id"])
    es_empresa = usuario["rol"] in ("importador", "asesor") and str(usuario.get("importador_id") or "") == str(orden.importador_id)
    if not (es_comprador or es_empresa or usuario["rol"] in EQUIPO):
        raise HTTPException(status_code=404, detail="Operación no encontrada")
    return orden, es_comprador, es_empresa


@router.get("/operaciones/{orden_id}")
async def ver_operacion(orden_id: str, db: Session = Depends(get_db), usuario: dict = Depends(get_current_user)):
    orden, es_comprador, _ = _orden(db, orden_id, usuario)
    return operacion.vista(db, orden, es_comprador=es_comprador)


class SoporteRequest(BaseModel):
    tipo: str
    nombre: str = Field(..., min_length=1, max_length=255)
    url: str = Field(..., min_length=5, max_length=500)
    etapa: Optional[str] = None


@router.post("/operaciones/{orden_id}/soportes", status_code=201)
async def subir_soporte(orden_id: str, datos: SoporteRequest, db: Session = Depends(get_db),
                        usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    orden, _, es_empresa = _orden(db, orden_id, usuario)
    if not es_empresa:
        raise HTTPException(status_code=403, detail="Los soportes los sube la importadora")
    if datos.tipo not in operacion.TIPOS_SOPORTE:
        raise HTTPException(status_code=400, detail="Tipo de soporte desconocido")
    db.add(DocumentoOrden(orden_id=orden.id, nombre=datos.nombre.strip(), url=datos.url, tipo=datos.tipo,
                          etapa=datos.etapa, subido_por=str(usuario["user_id"]), fecha_subida=datetime.utcnow()))
    db.commit()
    return operacion.vista(db, orden, es_comprador=False)


class RegistroPagoRequest(BaseModel):
    comprobante_url: str = Field(..., min_length=5, max_length=500)
    nota: Optional[str] = Field(None, max_length=500)


@router.post("/operaciones/{orden_id}/hitos/{hito_id}/registrar")
async def registrar_pago(orden_id: str, hito_id: str, datos: RegistroPagoRequest, db: Session = Depends(get_db),
                         usuario: dict = Depends(require_rol_in("importador", "asesor"))):
    from services.notificacion_service import notificar

    orden, _, es_empresa = _orden(db, orden_id, usuario)
    hito = db.query(HitoPagoOperacion).filter(HitoPagoOperacion.id == hito_id,
                                              HitoPagoOperacion.orden_id == orden.id).first()
    if not es_empresa or hito is None:
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    try:
        operacion.registrar_pago(db, hito, usuario_id=str(usuario["user_id"]),
                                 comprobante_url=datos.comprobante_url, nota=datos.nota)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    notificar(db, usuario_id=orden.solicitante_id, tipo="orden", titulo="Confirma un pago de tu Operación",
              mensaje=(f"La importadora registró el pago «{hito.nombre}» por ${hito.monto_cop:,.0f}. "
                       "Confírmalo u obsérvalo.").replace(",", "."),
              data={"orden_id": orden.id, "hito_id": hito.id}, enlace_relativo="/ordenes", whatsapp=False)
    db.commit()
    return operacion.vista(db, orden, es_comprador=False)


class ConfirmacionPagoRequest(BaseModel):
    confirmar: bool
    observacion: Optional[str] = Field(None, max_length=500)


@router.post("/operaciones/{orden_id}/hitos/{hito_id}/confirmar")
async def confirmar_pago(orden_id: str, hito_id: str, datos: ConfirmacionPagoRequest, db: Session = Depends(get_db),
                         usuario: dict = Depends(require_rol("solicitante"))):
    from routers.cotizaciones import _notificar_empresa

    orden, es_comprador, _ = _orden(db, orden_id, usuario)
    hito = db.query(HitoPagoOperacion).filter(HitoPagoOperacion.id == hito_id,
                                              HitoPagoOperacion.orden_id == orden.id).first()
    if not es_comprador or hito is None:
        raise HTTPException(status_code=404, detail="Pago no encontrado")
    try:
        operacion.confirmar_pago(db, hito, usuario_id=str(usuario["user_id"]), confirmar=datos.confirmar,
                                 observacion=datos.observacion)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    _notificar_empresa(db, importador_id=orden.importador_id, tipo="orden",
                       titulo=f"El comprador {'confirmó' if datos.confirmar else 'observó'} el pago «{hito.nombre}»",
                       mensaje=hito.observacion or "Ya puedes continuar con la Operación.",
                       data={"orden_id": orden.id, "hito_id": hito.id}, enlace_relativo="/ordenes")
    db.commit()
    return operacion.vista(db, orden, es_comprador=True)


# ======================= Mi cuenta con Zarpi (comisión) =======================

@router.get("/mi-cuenta")
async def mi_cuenta(db: Session = Depends(get_db), usuario: dict = Depends(require_rol("importador"))):
    importador_id = str(usuario.get("importador_id") or "")
    filas = (db.query(Comision).filter(Comision.importador_id == importador_id)
             .order_by(Comision.fecha_creacion.desc()).all())
    vistas = [comision.vista(db, c) for c in filas]
    db.commit()
    por_pagar = [f for v in vistas for f in v["fracciones"] if f["estado"] == "por_pagar"]
    return {
        "activa": comision.activa(db),
        "configuracion": comision.configuracion_actual(db),
        "bloquea_conexiones": comision.bloquea_conexiones(db, importador_id),
        "total_por_pagar_cop": sum(f["monto_cop"] for f in por_pagar),
        "comisiones": vistas,
    }


class ObjecionRequest(BaseModel):
    motivo: str = Field(..., min_length=10, max_length=2000)
    soporte_url: Optional[str] = Field(None, max_length=500)


@router.post("/comisiones/{comision_id}/objetar")
async def objetar(comision_id: str, datos: ObjecionRequest, db: Session = Depends(get_db),
                  usuario: dict = Depends(require_rol("importador"))):
    fila = db.query(Comision).filter(Comision.id == comision_id,
                                     Comision.importador_id == str(usuario.get("importador_id") or "")).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Comisión no encontrada")
    try:
        comision.objetar(db, fila, datos.motivo, datos.soporte_url)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    db.commit()
    return comision.vista(db, fila)


# ======================= Equipo de Zarpi =======================

def _equipo(usuario: dict = Depends(get_current_user)) -> dict:
    if usuario["rol"] not in EQUIPO:
        raise HTTPException(status_code=403, detail="Solo el equipo de Zarpi")
    return usuario


@router.get("/admin/revision")
async def cola_revision(db: Session = Depends(get_db), usuario: dict = Depends(_equipo)):
    from routers.cotizaciones import _nombre_empresa

    ciclo.vencer_pendientes(db)
    pendientes = revision.por_vencer(db)
    filas = revision.cola(db)
    return {
        "contadores": {"por_revisar": len(filas), "por_vencer": sum(len(v) for v in pendientes.values())},
        "solicitudes": [{
            "id": c.id, "codigo": "SOL-" + str(c.id).replace("-", "")[:8].upper(),
            "nombre_producto": c.nombre_producto, "modalidad": c.modalidad, "categoria": c.linea_producto,
            "comprador": (db.query(Usuario.nombre).filter(Usuario.id == c.solicitante_id).scalar() or "Comprador"),
            "importadora": _nombre_empresa(db, c.importador_id) if c.importador_id else None,
            "llego_en": c.fecha_creacion, "reenviada": bool(c.mensaje_revision),
            "limite_revision_en": revision.limite_revision(db, c),
            "contacto_detectado": len(revision.detectar(c)),
        } for c in filas],
        "por_vencer": {
            "revisiones": [{"id": c.id, "nombre_producto": c.nombre_producto,
                            "limite": revision.limite_revision(db, c)} for c in pendientes["revisiones"]],
            "cupos": [{"id": c.id, "nombre_producto": c.nombre_producto, "limite": c.limite_propuestas_en,
                       "libres": ciclo.resumen_cupos(db, c)["libres"]} for c in pendientes["cupos"]],
            "elecciones": [{"id": c.id, "nombre_producto": c.nombre_producto,
                            "limite": c.limite_confirmacion_en} for c in pendientes["elecciones"]],
            "preguntas": [{"id": p.id, "cotizacion_id": p.cotizacion_id, "tipo": p.tipo,
                           "limite": p.limite_respuesta_en} for p in pendientes["preguntas"]],
        },
    }


class PublicarRequest(BaseModel):
    categoria: Optional[str] = Field(None, max_length=100)


@router.post("/admin/solicitudes/{cotizacion_id}/publicar")
async def publicar(cotizacion_id: str, datos: PublicarRequest, db: Session = Depends(get_db),
                   usuario: dict = Depends(_equipo)):
    cot = _cotizacion(db, cotizacion_id)
    try:
        revision.publicar(db, cot, usuario, datos.categoria)
    except revision.ErrorRevision as exc:
        raise _http(exc)
    return {"estado_publico": cot.estado_publico, "limite_propuestas_en": cot.limite_propuestas_en}


class MensajeRequest(BaseModel):
    mensaje: str = Field(..., min_length=5, max_length=2000)


@router.post("/admin/solicitudes/{cotizacion_id}/devolver")
async def devolver(cotizacion_id: str, datos: MensajeRequest, db: Session = Depends(get_db),
                   usuario: dict = Depends(_equipo)):
    cot = _cotizacion(db, cotizacion_id)
    try:
        revision.devolver(db, cot, usuario, datos.mensaje)
    except revision.ErrorRevision as exc:
        raise _http(exc)
    return {"estado_publico": cot.estado_publico}


@router.post("/admin/solicitudes/{cotizacion_id}/rechazar")
async def rechazar(cotizacion_id: str, datos: MensajeRequest, db: Session = Depends(get_db),
                   usuario: dict = Depends(_equipo)):
    cot = _cotizacion(db, cotizacion_id)
    try:
        revision.rechazar(db, cot, usuario, datos.mensaje)
    except revision.ErrorRevision as exc:
        raise _http(exc)
    return {"estado_publico": cot.estado_publico}


@router.get("/admin/solicitudes/{cotizacion_id}/historial")
async def historial(cotizacion_id: str, db: Session = Depends(get_db), usuario: dict = Depends(_equipo)):
    from models.evento import Evento

    filas = (db.query(Evento).filter(Evento.cotizacion_id == str(cotizacion_id))
             .order_by(Evento.fecha.asc()).all())
    nombres = {u.id: u.nombre or u.email for u in db.query(Usuario).filter(
        Usuario.id.in_([f.usuario_id for f in filas if f.usuario_id] or [""])).all()}
    return [{"tipo": f.tipo, "fecha": f.fecha, "usuario": nombres.get(f.usuario_id), "rol": f.rol_usuario,
             "estado_anterior": f.estado_anterior, "estado_nuevo": f.estado_nuevo,
             "detalle": f.motivo_detalle, "datos": f.datos} for f in filas]


@router.get("/admin/parametros")
async def ver_parametros_admin(db: Session = Depends(get_db), usuario: dict = Depends(require_rol("admin"))):
    return parametros.todos(db)


@router.put("/admin/parametros")
async def guardar_parametros(cambios: Dict[str, Any], db: Session = Depends(get_db),
                             usuario: dict = Depends(require_rol("admin"))):
    try:
        parametros.guardar(db, cambios, str(usuario["user_id"]))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.commit()
    return parametros.todos(db)


@router.get("/admin/comision/configuracion")
async def ver_config_comision(db: Session = Depends(get_db), usuario: dict = Depends(require_rol("admin"))):
    from models.importacion import CambioConfigComision

    historial_cambios = (db.query(CambioConfigComision).order_by(CambioConfigComision.fecha.desc()).limit(20).all())
    nombres = {u.id: u.nombre or u.email for u in db.query(Usuario).filter(
        Usuario.id.in_([h.usuario_id for h in historial_cambios if h.usuario_id] or [""])).all()}
    return {
        "activa": comision.activa(db),
        **comision.configuracion_actual(db),
        "accesos_rapidos": comision.ACCESOS_RAPIDOS,
        "historial": [{"tramos": h.tramos, "iva_pct": h.iva_pct, "usuario": nombres.get(h.usuario_id),
                       "nota": h.nota, "fecha": h.fecha} for h in historial_cambios],
    }


class ConfigComisionRequest(BaseModel):
    tramos: List[Dict[str, Any]]
    iva_pct: float = 19
    nota: Optional[str] = Field(None, max_length=255)


@router.put("/admin/comision/configuracion")
async def guardar_config_comision(datos: ConfigComisionRequest, db: Session = Depends(get_db),
                                  usuario: dict = Depends(require_rol("admin"))):
    try:
        comision.guardar_configuracion(db, datos.tramos, datos.iva_pct, str(usuario["user_id"]), datos.nota)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.commit()
    return await ver_config_comision(db=db, usuario=usuario)


class SimulacionRequest(BaseModel):
    valor_base_cop: float = Field(..., gt=0)
    tramos: Optional[List[Dict[str, Any]]] = None


@router.post("/admin/comision/simular")
async def simular_comision(datos: SimulacionRequest, db: Session = Depends(get_db),
                           usuario: dict = Depends(require_rol("admin"))):
    try:
        tramos = comision.validar_tramos(datos.tramos) if datos.tramos else comision.configuracion_actual(db)["tramos"]
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return comision.calcular(datos.valor_base_cop, tramos)


@router.get("/admin/comisiones")
async def comisiones_admin(db: Session = Depends(get_db), usuario: dict = Depends(_equipo)):
    from routers.cotizaciones import _nombre_empresa

    filas = db.query(Comision).order_by(Comision.fecha_creacion.desc()).limit(500).all()
    salida = []
    for fila in filas:
        vista = comision.vista(db, fila)
        vista["importadora"] = _nombre_empresa(db, fila.importador_id)
        salida.append(vista)
    db.commit()
    return salida


@router.post("/admin/comisiones/fracciones/{fraccion_id}/pagada")
async def fraccion_pagada(fraccion_id: str, db: Session = Depends(get_db), usuario: dict = Depends(require_rol("admin"))):
    fraccion = db.query(FraccionComision).filter(FraccionComision.id == fraccion_id).first()
    if fraccion is None:
        raise HTTPException(status_code=404, detail="Fracción no encontrada")
    if fraccion.estado != "por_pagar":
        # Solo se paga lo causado: la fracción nace cuando el comprador confirma su pago.
        detalle = "Esta fracción ya está pagada" if fraccion.estado == "pagada" else             "Esta fracción aún no está por pagar: se causa cuando el comprador confirma su pago"
        raise HTTPException(status_code=409, detail=detalle)
    comision.marcar_fraccion_pagada(db, fraccion, str(usuario["user_id"]))
    fila = db.query(Comision).filter(Comision.id == fraccion.comision_id).first()
    comision.actualizar_estado(db, fila)
    db.commit()
    return comision.vista(db, fila)


class ResolucionRequest(BaseModel):
    nuevo_valor_cop: Optional[float] = Field(None, ge=0)


@router.post("/admin/comisiones/{comision_id}/resolver")
async def resolver(comision_id: str, datos: ResolucionRequest, db: Session = Depends(get_db),
                   usuario: dict = Depends(require_rol("admin"))):
    fila = db.query(Comision).filter(Comision.id == comision_id).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Comisión no encontrada")
    comision.resolver_objecion(db, fila, nuevo_valor=datos.nuevo_valor_cop)
    db.commit()
    return comision.vista(db, fila)


@router.post("/admin/empresas/{importador_id}/cuenta-registrada/verificar")
async def verificar_cuenta(importador_id: str, db: Session = Depends(get_db), usuario: dict = Depends(_equipo)):
    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    if empresa is None or not empresa.cuenta_registrada:
        raise HTTPException(status_code=404, detail="La importadora no tiene Cuenta Registrada")
    cuenta = dict(empresa.cuenta_registrada)
    cuenta.update({"verificada": True, "verificada_por": str(usuario["user_id"]),
                   "verificada_en": datetime.utcnow().isoformat(timespec="seconds")})
    empresa.cuenta_registrada = cuenta
    db.commit()
    return {k: v for k, v in cuenta.items() if k != "numero_cifrado"}


# ======================= Archivos =======================

def puede_ver_archivo(db: Session, archivo_id: str, usuario: dict) -> bool:
    """Comprobantes, soportes y cotizaciones de proveedor del flujo: los ven las
    partes de la Operación (o de la solicitud) y el equipo."""
    patron = f"%{archivo_id}%"
    rol = usuario.get("rol", "")
    uid = str(usuario.get("user_id"))
    imp = str(usuario.get("importador_id") or "")
    if rol in EQUIPO:
        return True

    def parte(orden_id: str) -> bool:
        orden = db.query(Orden).filter(Orden.id == orden_id).first()
        return bool(orden and (str(orden.solicitante_id) == uid or (imp and str(orden.importador_id) == imp)))

    for (orden_id,) in db.query(HitoPagoOperacion.orden_id).filter(HitoPagoOperacion.comprobante_url.like(patron)).all():
        if parte(orden_id):
            return True
    for (orden_id,) in db.query(DocumentoOrden.orden_id).filter(DocumentoOrden.url.like(patron)).all():
        if parte(orden_id):
            return True
    for cot in db.query(Cotizacion).filter(Cotizacion.cotizacion_proveedor_url.like(patron)).all():
        if str(cot.solicitante_id) == uid or (imp and _empresa_recibio(db, cot, imp)):
            return True
    return False
