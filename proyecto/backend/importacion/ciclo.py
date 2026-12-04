"""Ciclo de vida de una Solicitud: publicación, plazos y vencimientos.

    en_revision ⇄ devuelta → (publicada) → con_propuestas → elegida_por_confirmar → conectada
                                 ↓               ↓
                     vencida_sin_propuestas  cerrada_sin_eleccion

«Publicada» son los estados internos `dirigida`/`abierta` de siempre y «Con
propuestas» es `propuestas_recibidas`; ver `Cotizacion.estado_publico`.

Los plazos se cuentan en días hábiles de Colombia (`utils/dias_habiles.py`) y se
aplican **al leer** (como Liquidaciones): cada lectura de una solicitud, y cada
listado, vence primero lo que ya pasó su fecha. El bucle de `main.py` hace lo
mismo cada hora para que los avisos salgan aunque nadie entre.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from importacion import parametros
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import EstadoPropuesta, Propuesta
from utils.dias_habiles import dias_habiles_entre, extender_limite, limite_habil

logger = logging.getLogger("importacionesq8")

E = EstadoCotizacion
PUBLICADAS = (E.creada.value, E.dirigida.value, E.abierta.value)
RECIBE_PROPUESTAS = PUBLICADAS + (E.propuestas_recibidas.value,)
ESTADOS_PROPUESTA_VIVA = (EstadoPropuesta.pendiente.value, EstadoPropuesta.aceptada.value)


def _estado(valor) -> str:
    return getattr(valor, "value", valor)


# ---------- Publicación ----------

def marcar_publicada(db: Session, cotizacion: Cotizacion, ahora: Optional[datetime] = None) -> None:
    """Fija estado, cupo y plazo de una solicitud que se publica. No reparte ni
    avisa: eso lo hace `publicar` (o `crear_cotizacion` cuando no hay revisión)."""
    ahora = ahora or datetime.utcnow()
    cotizacion.estado = cotizacion.modalidad if cotizacion.modalidad in ("dirigida", "abierta") else "abierta"
    cotizacion.publicada_en = ahora
    cotizacion.propuestas_max = 1 if cotizacion.modalidad == "dirigida" else parametros.numero(db, "propuestas_abierta")
    cotizacion.limite_propuestas_en = limite_habil(ahora, parametros.numero(db, "dias_propuestas"))
    cotizacion.plazo_pausado_desde = None


def publicar(db: Session, cotizacion: Cotizacion, *, usuario: Optional[dict] = None) -> None:
    """Publica una solicitud revisada: la entrega a su importadora (dirigida) o
    la reparte (abierta), y avisa a las empresas y al comprador. Hace commit."""
    from routers.cotizaciones import _notificar_cotizacion_en_pool
    from services.eventos import TiposEvento, evento_solicitud
    from services.notificacion_service import notificar

    estado_anterior = _estado(cotizacion.estado)
    marcar_publicada(db, cotizacion)
    if cotizacion.modalidad == "dirigida" and cotizacion.importador_id:
        from services.cupo_cotizaciones import registrar_recepcion

        registrar_recepcion(db, importador_id=str(cotizacion.importador_id),
                            cotizacion_id=cotizacion.id, modalidad="dirigida")
    evento_solicitud(db, TiposEvento.SOLICITUD_PUBLICADA, cotizacion, usuario=usuario,
                     estado_anterior=estado_anterior, estado_nuevo=_estado(cotizacion.estado))
    db.commit()

    notificables = []
    if cotizacion.modalidad == "abierta":
        from services.matching_service import matching_cotizacion_abierta

        notificables = matching_cotizacion_abierta(
            str(cotizacion.id), cotizacion.pais_importacion, cotizacion.linea_producto, db) or []
    try:
        _notificar_cotizacion_en_pool(db, cotizacion=cotizacion, importadores=notificables)
        notificar(
            db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
            titulo="Tu solicitud está publicada",
            mensaje=(f"«{cotizacion.nombre_producto}» ya está publicada. Las propuestas llegan hasta el "
                     f"{fecha_corta(cotizacion.limite_propuestas_en)}; te avisaremos por correo con cada una."),
            data={"cotizacion_id": str(cotizacion.id), "evento": "solicitud_publicada"},
            enlace_relativo="/cotizaciones", whatsapp=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.warning("No se pudieron enviar los avisos de publicación de %s", cotizacion.id)


def fecha_corta(momento: Optional[datetime]) -> str:
    if momento is None:
        return "—"
    from utils.dias_habiles import a_hora_colombia

    local = a_hora_colombia(momento)
    meses = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
    return f"{local.day} {meses[local.month - 1]}"


# ---------- Cupos ----------

def propuestas_vivas(db: Session, cotizacion_id: str) -> List[Propuesta]:
    return (
        db.query(Propuesta)
        .filter(Propuesta.cotizacion_id == cotizacion_id, Propuesta.estado.in_(ESTADOS_PROPUESTA_VIVA))
        .order_by(Propuesta.fecha_envio.asc())
        .all()
    )


def cupo_maximo(db: Session, cotizacion: Cotizacion) -> int:
    if cotizacion.propuestas_max:
        return int(cotizacion.propuestas_max)
    # Solicitudes publicadas antes del flujo nuevo: sin tope propio.
    return 1 if cotizacion.modalidad == "dirigida" else 1000


def puede_recibir_propuesta(db: Session, cotizacion: Cotizacion, importador_id: str,
                            ahora: Optional[datetime] = None) -> Tuple[bool, Optional[str]]:
    """Si una importadora puede enviar (o reenviar) una propuesta ahora. El cupo
    se ocupa al enviar, no al abrir el formulario."""
    ahora = ahora or datetime.utcnow()
    if _estado(cotizacion.estado) not in RECIBE_PROPUESTAS:
        return False, "Esta solicitud ya no recibe propuestas"
    if cotizacion.limite_propuestas_en and ahora > cotizacion.limite_propuestas_en and not cotizacion.plazo_pausado_desde:
        return False, "El plazo para enviar propuestas a esta solicitud ya venció"
    vivas = propuestas_vivas(db, cotizacion.id)
    if any(str(p.importador_id) == str(importador_id) for p in vivas):
        return True, None  # editar la propia no ocupa otro cupo
    if len(vivas) >= cupo_maximo(db, cotizacion):
        return False, "Los cupos de propuestas de esta solicitud ya se llenaron"
    return True, None


def resumen_cupos(db: Session, cotizacion: Cotizacion) -> dict:
    vivas = propuestas_vivas(db, cotizacion.id)
    maximo = cupo_maximo(db, cotizacion)
    return {
        "pedidas": maximo if maximo < 1000 else None,
        "recibidas": len(vivas),
        "llegadas": [p.fecha_envio for p in vivas],
        "limite": cotizacion.limite_propuestas_en,
        "libres": max(0, maximo - len(vivas)) if maximo < 1000 else None,
    }


# ---------- Pausa del plazo (aclaraciones en dirigidas) ----------

def pausar_plazo(cotizacion: Cotizacion, ahora: Optional[datetime] = None) -> None:
    if cotizacion.modalidad == "dirigida" and cotizacion.plazo_pausado_desde is None:
        cotizacion.plazo_pausado_desde = ahora or datetime.utcnow()


def reanudar_plazo(cotizacion: Cotizacion, ahora: Optional[datetime] = None) -> None:
    if cotizacion.plazo_pausado_desde is None:
        return
    ahora = ahora or datetime.utcnow()
    pausa = dias_habiles_entre(cotizacion.plazo_pausado_desde, ahora)
    cotizacion.limite_propuestas_en = extender_limite(cotizacion.limite_propuestas_en, max(pausa, 0))
    cotizacion.plazo_pausado_desde = None


# ---------- Vencimientos al leer ----------

def vencer(db: Session, cotizacion: Cotizacion, ahora: Optional[datetime] = None) -> bool:
    """Aplica a una solicitud los vencimientos que ya pasaron. No hace commit.
    Devuelve si cambió algo."""
    from importacion import eleccion
    from services.eventos import TiposEvento, evento_solicitud
    from services.notificacion_service import notificar

    ahora = ahora or datetime.utcnow()
    estado = _estado(cotizacion.estado)

    if estado == E.elegida_por_confirmar.value:
        if cotizacion.limite_confirmacion_en and ahora > cotizacion.limite_confirmacion_en:
            eleccion.vencer_eleccion(db, cotizacion, ahora)
            return True
        return False

    limite = cotizacion.limite_propuestas_en
    if limite is None or ahora <= limite or cotizacion.plazo_pausado_desde is not None:
        return False

    if estado in PUBLICADAS:
        cotizacion.estado = E.vencida_sin_propuestas.value
        cotizacion.cerrada_en = ahora
        evento_solicitud(db, TiposEvento.SOLICITUD_VENCIDA, cotizacion,
                         estado_anterior=estado, estado_nuevo=cotizacion.estado)
        notificar(
            db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
            titulo="Tu solicitud venció sin propuestas",
            mensaje=(f"«{cotizacion.nombre_producto}» no recibió propuestas en el plazo. Puedes ajustarla "
                     "y crear una nueva."),
            data={"cotizacion_id": str(cotizacion.id), "evento": "solicitud_vencida"},
            enlace_relativo="/cotizaciones", whatsapp=False,
        )
        return True

    if estado == E.propuestas_recibidas.value:
        vivas = [p for p in propuestas_vivas(db, cotizacion.id) if _estado(p.estado) == EstadoPropuesta.pendiente.value]
        if vivas and all(p.vigencia_hasta and p.vigencia_hasta < ahora for p in vivas):
            cotizacion.estado = E.cerrada_sin_eleccion.value
            cotizacion.cerrada_en = ahora
            cotizacion.motivo_cierre = "Las propuestas vencieron sin una elección"
            evento_solicitud(db, TiposEvento.SOLICITUD_CERRADA, cotizacion,
                             estado_anterior=estado, estado_nuevo=cotizacion.estado)
            return True
    return False


def vencer_pendientes(db: Session, *, solicitante_id: Optional[str] = None,
                      ids: Optional[List[str]] = None, ahora: Optional[datetime] = None) -> int:
    """Vence en lote lo que ya pasó su fecha (para listados y el bucle horario).
    Hace commit si cambió algo."""
    ahora = ahora or datetime.utcnow()
    consulta = db.query(Cotizacion).filter(or_(
        (Cotizacion.estado.in_(RECIBE_PROPUESTAS)) & (Cotizacion.limite_propuestas_en < ahora)
        & Cotizacion.plazo_pausado_desde.is_(None),
        (Cotizacion.estado == E.elegida_por_confirmar.value) & (Cotizacion.limite_confirmacion_en < ahora),
    ))
    if solicitante_id:
        consulta = consulta.filter(Cotizacion.solicitante_id == solicitante_id)
    if ids is not None:
        if not ids:
            return 0
        consulta = consulta.filter(Cotizacion.id.in_(ids))
    cambios = 0
    for cotizacion in consulta.limit(500).all():
        try:
            if vencer(db, cotizacion, ahora):
                cambios += 1
        except Exception:
            db.rollback()
            logger.exception("No se pudo vencer la solicitud %s", cotizacion.id)
    if cambios:
        db.commit()
    return cambios

