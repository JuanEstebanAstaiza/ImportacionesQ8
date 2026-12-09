"""Decisión E: una solicitud con propuestas que el comprador no elige se cierra.

Dos caminos llegan a «Cerrada sin elección»:

- El comprador la cierra con «Cerrar sin elegir» y dice por qué (`MOTIVOS_CIERRE`).
- Se cierra sola `dias_cierre_sin_eleccion` días hábiles (parámetro, 5 por
  defecto) después del plazo de propuestas. Un día hábil antes se le avisa al
  comprador con la fecha exacta.

El plazo de cierre no corre mientras hay una elección esperando la confirmación
de la importadora; si esa elección vence, cuenta desde su fecha límite, para que
el comprador alcance a elegir otra.

Al cerrarse, las propuestas pendientes quedan descartadas (`sin_eleccion`) y las
importadoras que las enviaron reciben el aviso. El motivo del comprador lo ve
Zarpi, no las importadoras. La solicitud deja de contar para el límite de
abiertas en curso.
"""
from datetime import datetime
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import EstadoPropuesta
from services.eventos import TiposEvento, registrar_evento

MOTIVOS_CIERRE = {
    "precio": "Los precios no me sirven",
    "tiempo": "Los tiempos de entrega no me sirven",
    "condiciones": "Las condiciones no me convencen",
    "ya_no_lo_necesito": "Ya no lo necesito",
    "otro": "Otro motivo",
}
MOTIVO_AUTOMATICO = "sin_respuesta"
ETIQUETAS_MOTIVO_CIERRE = {**MOTIVOS_CIERRE, MOTIVO_AUTOMATICO: "No eligió dentro del plazo"}
MOTIVO_DESCARTE = "sin_eleccion"


def _valor(estado) -> Optional[str]:
    return getattr(estado, "value", estado)


def eleccion_en_curso(cotizacion: Cotizacion) -> bool:
    """El comprador eligió y la importadora todavía no confirma."""
    return any(
        _valor(p.estado) == EstadoPropuesta.pendiente.value
        and p.preaceptada_por_solicitante and not p.preaceptada_por_empresa
        for p in cotizacion.propuestas
    )


def fechas_cierre(db: Session, cotizacion: Cotizacion) -> Optional[Tuple[datetime, datetime]]:
    """(aviso, cierre) en UTC sin zona, o None si el plazo de cierre no corre."""
    if (
        _valor(cotizacion.estado) != EstadoCotizacion.propuestas_recibidas.value
        or cotizacion.fecha_limite_propuestas is None
        or cotizacion.plazo_suspendido_en is not None
        or eleccion_en_curso(cotizacion)
    ):
        return None
    from services import parametros_importacion as parametros
    from utils.dias_habiles import fin_dias_habiles

    base = max([cotizacion.fecha_limite_propuestas]
               + [p.confirmar_hasta for p in cotizacion.propuestas if p.confirmar_hasta])
    dias = parametros.numero(db, "dias_cierre_sin_eleccion")
    cierre = fin_dias_habiles(base, dias)
    # El aviso llega al empezar el día hábil anterior al del cierre.
    aviso = fin_dias_habiles(base, dias - 2) if dias > 2 else base
    return aviso, cierre


def _cuentas_de_empresa(db: Session, importador_id: Optional[str]):
    from models.usuario import Usuario

    if not importador_id:
        return []
    return db.query(Usuario).filter(
        Usuario.importador_id == str(importador_id),
        Usuario.rol.in_(("importador", "asesor")),
        Usuario.activo.is_(True),
    ).all()


def cerrar(
    db: Session,
    cotizacion: Cotizacion,
    *,
    motivo: str,
    detalle: Optional[str],
    ahora: datetime,
    usuario: Optional[dict] = None,
) -> None:
    """Requiere la fila de la cotización bloqueada."""
    from services.notificacion_service import notificar

    automatico = motivo == MOTIVO_AUTOMATICO
    anterior = _valor(cotizacion.estado)
    cotizacion.estado = EstadoCotizacion.cerrada_sin_eleccion.value
    cotizacion.motivo_cierre = motivo
    cotizacion.motivo_cierre_detalle = detalle
    cotizacion.cerrada_en = ahora
    registrar_evento(
        db, "solicitud_cerrada_sin_eleccion", cotizacion_id=cotizacion.id, usuario=usuario,
        estado_anterior=anterior, estado_nuevo=EstadoCotizacion.cerrada_sin_eleccion.value,
        motivo=motivo, motivo_detalle=detalle, datos={"automatico": automatico}, fecha=ahora,
    )
    producto = cotizacion.nombre_producto or "tu producto"
    avisadas = set()
    for propuesta in cotizacion.propuestas:
        estado = _valor(propuesta.estado)
        if estado not in (EstadoPropuesta.pendiente.value, EstadoPropuesta.borrador.value):
            continue
        propuesta.estado = EstadoPropuesta.rechazada.value
        # Un borrador nunca llegó al comprador: solo se cierra.
        if estado == EstadoPropuesta.borrador.value:
            continue
        propuesta.motivo_descarte = MOTIVO_DESCARTE
        propuesta.fecha_descarte = ahora
        registrar_evento(
            db, TiposEvento.PROPUESTA_DESCARTADA, cotizacion_id=cotizacion.id, propuesta_id=propuesta.id,
            importador_id=propuesta.importador_id, usuario=usuario,
            estado_anterior=estado, estado_nuevo=EstadoPropuesta.rechazada.value,
            motivo=MOTIVO_DESCARTE, fecha=ahora,
        )
        if propuesta.importador_id in avisadas:
            continue
        avisadas.add(propuesta.importador_id)
        for cuenta in _cuentas_de_empresa(db, propuesta.importador_id):
            notificar(
                db, usuario_id=str(cuenta.id), tipo="propuesta",
                titulo="La solicitud se cerró sin elección",
                mensaje=f"La solicitud de {producto} terminó sin que el comprador eligiera una propuesta.",
                data={"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)},
                enlace_relativo="/importador/cotizaciones",
            )
    if automatico:
        notificar(
            db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
            titulo="Tu solicitud se cerró sin elección",
            mensaje=(f"Pasó el plazo para elegir una propuesta para {producto}. "
                     "Si todavía lo necesitas, puedes crear una solicitud nueva."),
            data={"cotizacion_id": str(cotizacion.id)},
            enlace_relativo=f"/cotizaciones/{cotizacion.id}",
        )


def revisar(db: Session, cotizacion: Cotizacion, ahora: datetime) -> Optional[str]:
    """Avisa o cierra si ya toca. Requiere la fila bloqueada. Devuelve "aviso", "cierre" o None."""
    fechas = fechas_cierre(db, cotizacion)
    if fechas is None:
        return None
    aviso, cierre = fechas
    if ahora > cierre:
        cerrar(db, cotizacion, motivo=MOTIVO_AUTOMATICO, detalle=None, ahora=ahora)
        return "cierre"
    if ahora > aviso and cotizacion.aviso_cierre_en is None:
        from services.notificacion_service import notificar
        from utils.dias_habiles import fecha_colombia_texto

        cotizacion.aviso_cierre_en = ahora
        notificar(
            db, usuario_id=cotizacion.solicitante_id, tipo="cotizacion",
            titulo="Elige una propuesta o tu solicitud se cerrará",
            mensaje=(f"Si no eliges una propuesta para {cotizacion.nombre_producto or 'tu producto'} "
                     f"antes del final del {fecha_colombia_texto(cierre)}, la solicitud se cerrará sin elección."),
            data={"cotizacion_id": str(cotizacion.id), "cierre_en": cierre.isoformat()},
            enlace_relativo=f"/cotizaciones/{cotizacion.id}",
        )
        return "aviso"
    return None


def revisar_pendientes(db: Session, ahora: datetime) -> Tuple[int, int]:
    """Pasada periódica: (avisos enviados, solicitudes cerradas)."""
    ids = db.query(Cotizacion.id).filter(
        Cotizacion.estado == EstadoCotizacion.propuestas_recibidas.value,
        Cotizacion.fecha_limite_propuestas < ahora,
        Cotizacion.plazo_suspendido_en.is_(None),
    ).order_by(Cotizacion.id).all()
    avisos = cierres = 0
    for (cotizacion_id,) in ids:
        cotizacion = db.query(Cotizacion).filter(
            Cotizacion.id == cotizacion_id,
        ).with_for_update().populate_existing().first()
        resultado = revisar(db, cotizacion, ahora) if cotizacion else None
        avisos += resultado == "aviso"
        cierres += resultado == "cierre"
        db.commit()
    return avisos, cierres
