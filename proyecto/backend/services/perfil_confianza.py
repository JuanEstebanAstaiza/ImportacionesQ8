"""Lo que el comprador ve de una importadora para confiar antes de elegir.

Punto 10 de «Zarpi: lo que sigue»: la tarjeta del directorio, el perfil y la
cabecera de cada propuesta muestran lo mismo:

- **Qué verificó Zarpi**: los documentos del expediente que el admin aprobó al
  verificar la empresa, con la fecha. Sin sello vigente no se muestra nada.
- **Métricas reales**: tasa de respuesta (90 días), operaciones entregadas y
  la calificación, que se muestra desde 3 reseñas (antes, «Sin valoraciones aún»).
- **Video** de presentación aprobado por Zarpi (máximo 90 s), fotos de bodega y
  la tarifa de referencia por m³, ambas opcionales.

Todo se calcula por lotes: el directorio entero son unas pocas consultas.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

# Desde cuántas reseñas se muestra el promedio, y desde cuántas solicitudes
# recibidas la tasa de respuesta: con menos, un solo caso decide el número.
MINIMO_CALIFICACIONES = 3
MINIMO_SOLICITUDES = 3
DIAS_TASA_RESPUESTA = 90

# Lo que se le muestra al comprador de cada documento aprobado del expediente.
# Los demás documentos (clientes propios, contactos, autorizaciones) son
# internos y no salen. La lista final la revisa José.
VERIFICACIONES_PUBLICAS: Dict[str, str] = {
    "camara_comercio": "Existe legalmente (Cámara de comercio vigente)",
    "rut": "RUT a nombre de la empresa",
    "cedula_representante": "Identidad del representante legal",
    "certificacion_bancaria": "Cuenta bancaria a nombre de la empresa",
    "declaraciones_importacion": "Ya ha importado (declaraciones de importación)",
    "constancia_dian": "Inscrita ante la DIAN",
    "referencias_comerciales": "Referencias comerciales",
    "seguro_transporte": "Seguro de transporte",
}
ORDEN_VERIFICACIONES = list(VERIFICACIONES_PUBLICAS)


def _verificaciones(db: Session, importadores: List) -> Dict[str, List[dict]]:
    from models.registro import DocumentoExpedienteImportador

    verificadas = {str(imp.id): imp for imp in importadores if imp.verificado}
    if not verificadas:
        return {}
    filas = (
        db.query(DocumentoExpedienteImportador.importador_id, DocumentoExpedienteImportador.tipo,
                 DocumentoExpedienteImportador.fecha_actualizacion)
        .filter(
            DocumentoExpedienteImportador.importador_id.in_(list(verificadas)),
            DocumentoExpedienteImportador.estado == "aprobado",
            DocumentoExpedienteImportador.tipo.in_(ORDEN_VERIFICACIONES),
        )
        .all()
    )
    por_empresa: Dict[str, List[dict]] = {}
    for importador_id, tipo, fecha_doc in filas:
        empresa = verificadas[str(importador_id)]
        fecha = empresa.fecha_verificacion or fecha_doc
        por_empresa.setdefault(str(importador_id), []).append({
            "tipo": tipo,
            "nombre": VERIFICACIONES_PUBLICAS[tipo],
            "fecha": fecha,
        })
    for lista in por_empresa.values():
        lista.sort(key=lambda v: ORDEN_VERIFICACIONES.index(v["tipo"]))
    return por_empresa


def _tasas_respuesta(db: Session, ids: List[str], ahora: datetime) -> Dict[str, dict]:
    """Solicitudes que le llegaron en 90 días y cuántas respondió con una propuesta.

    Misma regla que el panel de la empresa (`panel_empresa`): una solicitud que
    el admin le quitó no cuenta como recibida.
    """
    from models.evento import Evento
    from services.eventos import TiposEvento

    desde = ahora - timedelta(days=DIAS_TASA_RESPUESTA)
    asignadas = (
        db.query(Evento.importador_id, Evento.cotizacion_id, func.min(Evento.fecha))
        .filter(
            Evento.importador_id.in_(ids),
            Evento.tipo == TiposEvento.SOLICITUD_ASIGNADA,
            Evento.fecha >= desde,
            Evento.cotizacion_id.isnot(None),
        )
        .group_by(Evento.importador_id, Evento.cotizacion_id)
        .all()
    )
    if not asignadas:
        return {}
    desasignadas: Dict[tuple, datetime] = {}
    enviadas = set()
    for importador_id, cotizacion_id, tipo, fecha in (
        db.query(Evento.importador_id, Evento.cotizacion_id, Evento.tipo, Evento.fecha)
        .filter(
            Evento.importador_id.in_(ids),
            Evento.tipo.in_([TiposEvento.SOLICITUD_DESASIGNADA, TiposEvento.PROPUESTA_ENVIADA]),
            Evento.cotizacion_id.isnot(None),
        )
        .all()
    ):
        clave = (str(importador_id), str(cotizacion_id))
        if tipo == TiposEvento.PROPUESTA_ENVIADA:
            enviadas.add(clave)
        else:
            desasignadas[clave] = max(fecha, desasignadas.get(clave, fecha))

    resultado: Dict[str, dict] = {}
    for importador_id, cotizacion_id, fecha in asignadas:
        clave = (str(importador_id), str(cotizacion_id))
        quitada = desasignadas.get(clave)
        if quitada is not None and quitada >= fecha and clave not in enviadas:
            continue
        cuenta = resultado.setdefault(str(importador_id), {"recibidas": 0, "respondidas": 0})
        cuenta["recibidas"] += 1
        if clave in enviadas:
            cuenta["respondidas"] += 1
    return resultado


def _evidencias(db: Session, ids: List[str]) -> Dict[str, dict]:
    from models.evidencia import EstadoEvidenciaImportador, EvidenciaImportador

    filas = (
        db.query(EvidenciaImportador)
        .filter(
            EvidenciaImportador.importador_id.in_(ids),
            EvidenciaImportador.estado == EstadoEvidenciaImportador.aprobada.value,
            EvidenciaImportador.tipo.in_(["video_presentacion", "foto_bodega"]),
        )
        .order_by(EvidenciaImportador.fecha_creacion.desc())
        .all()
    )
    por_empresa: Dict[str, dict] = {}
    for ev in filas:
        datos = por_empresa.setdefault(str(ev.importador_id), {"video": None, "fotos_bodega": []})
        if ev.tipo == "video_presentacion":
            # El más reciente aprobado es el que se muestra.
            if datos["video"] is None:
                datos["video"] = {"url": ev.url, "titulo": ev.titulo, "duracion_segundos": ev.duracion_segundos}
        else:
            datos["fotos_bodega"].append({"url": ev.url, "titulo": ev.titulo})
    return por_empresa


def _tarifa_m3(importador) -> Optional[float]:
    perfil = importador.perfil_publico if isinstance(importador.perfil_publico, dict) else {}
    valor = perfil.get("tarifa_m3_ref")
    try:
        valor = float(valor)
    except (TypeError, ValueError):
        return None
    return valor if valor > 0 else None


def confianza_por_importador(db: Session, importadores: Iterable, ahora: Optional[datetime] = None) -> Dict[str, dict]:
    """`{importador_id: confianza}` para las empresas dadas (filas `Importador`)."""
    from services.proyectos_empresa import proyectos_completados_por_importador
    from services.resena_service import promedios_por_importador

    importadores = list(importadores)
    ids = [str(imp.id) for imp in importadores]
    if not ids:
        return {}
    ahora = ahora or datetime.utcnow()

    verificaciones = _verificaciones(db, importadores)
    tasas = _tasas_respuesta(db, ids, ahora)
    entregadas = proyectos_completados_por_importador(db, ids)
    resenas = promedios_por_importador(db, ids)
    evidencias = _evidencias(db, ids)

    resultado: Dict[str, dict] = {}
    for imp in importadores:
        iid = str(imp.id)
        tasa = tasas.get(iid, {"recibidas": 0, "respondidas": 0})
        resena = resenas.get(iid) or {"promedio": 0.0, "total": 0}
        material = evidencias.get(iid, {"video": None, "fotos_bodega": []})
        resultado[iid] = {
            "verificada": bool(imp.verificado),
            "verificada_en": imp.fecha_verificacion if imp.verificado else None,
            "verificaciones": verificaciones.get(iid, []),
            "solicitudes_recibidas": tasa["recibidas"],
            "tasa_respuesta_pct": (
                round(100 * tasa["respondidas"] / tasa["recibidas"])
                if tasa["recibidas"] >= MINIMO_SOLICITUDES else None
            ),
            "operaciones_entregadas": int(entregadas.get(iid, 0)),
            "n_calificaciones": int(resena["total"]),
            "calificacion_promedio": (
                round(float(resena["promedio"]), 1) if resena["total"] >= MINIMO_CALIFICACIONES else None
            ),
            "video": material["video"],
            "fotos_bodega": material["fotos_bodega"],
            "tarifa_m3_ref": _tarifa_m3(imp),
            "miembro_desde": imp.fecha_registro,
        }
    return resultado
