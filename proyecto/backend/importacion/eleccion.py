"""Elegir una propuesta y confirmar la Conexión (pasos 7, 8 y 9).

1. El comprador **elige** una propuesta: la solicitud queda «Elegida, por
   confirmar» con la versión exacta, la fecha y una fecha límite de 2 días
   hábiles. Elegir no es pagar y no cuesta nada.
2. La importadora **confirma** («Confirmar y abrir la Conexión») o **declina**
   con motivo («No puedo cumplirla»). Si no responde a tiempo, la elección se
   cancela sola y el comprador puede elegir otra propuesta vigente.
3. Confirmar abre la **Conexión**: crea la Operación con sus hitos de pago,
   revela los contactos, abre el chat y causa la comisión.

Tres elecciones sin confirmar (vencidas o declinadas) en 12 meses sacan a la
importadora de la rotación de solicitudes abiertas por 30 días; a la penúltima
se le avisa.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from importacion import ciclo, parametros
from importacion.propuesta import leer as leer_v3
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.evento import Evento
from models.importador import Importador
from models.propuesta import EstadoPropuesta, Propuesta
from services.eventos import TiposEvento, evento_propuesta, evento_solicitud
from utils.dias_habiles import limite_habil

logger = logging.getLogger("importacionesq8")
E = EstadoCotizacion


class ErrorEleccion(Exception):
    def __init__(self, mensaje: str, codigo: int = 400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


def _estado(valor) -> str:
    return getattr(valor, "value", valor)


def version_actual(propuesta: Propuesta) -> int:
    return int(propuesta.revisiones or 0) + 1


def _avisar_empresa(db: Session, importador_id: str, titulo: str, mensaje: str, data: dict) -> None:
    from routers.cotizaciones import _notificar_empresa

    _notificar_empresa(db, importador_id=importador_id, tipo="propuesta", titulo=titulo, mensaje=mensaje,
                       data=data, enlace_relativo="/cotizaciones")


def _avisar_comprador(db: Session, cotizacion: Cotizacion, titulo: str, mensaje: str, data: dict) -> None:
    from services.notificacion_service import notificar

    notificar(db, usuario_id=cotizacion.solicitante_id, tipo="propuesta", titulo=titulo, mensaje=mensaje,
              data={"cotizacion_id": str(cotizacion.id), **data}, enlace_relativo="/cotizaciones", whatsapp=False)


# ---------- Elegir ----------

def elegir(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, usuario: dict, *,
           motivo: Optional[str] = None, motivo_detalle: Optional[str] = None,
           ahora: Optional[datetime] = None) -> None:
    ahora = ahora or datetime.utcnow()
    ciclo.vencer(db, cotizacion, ahora)
    estado = _estado(cotizacion.estado)
    if estado == E.elegida_por_confirmar.value:
        raise ErrorEleccion("Ya elegiste una propuesta; espera la confirmación o retira tu elección", 409)
    if estado not in (E.propuestas_recibidas.value,) + ciclo.PUBLICADAS:
        raise ErrorEleccion("Esta solicitud ya no admite elegir una propuesta", 409)
    if str(propuesta.cotizacion_id) != str(cotizacion.id) or _estado(propuesta.estado) != EstadoPropuesta.pendiente.value:
        raise ErrorEleccion("Solo puedes elegir una propuesta enviada y vigente")
    if propuesta.vigencia_hasta and propuesta.vigencia_hasta < ahora:
        raise ErrorEleccion("Esta propuesta ya no está vigente")

    cotizacion.estado = E.elegida_por_confirmar.value
    cotizacion.propuesta_elegida_id = propuesta.id
    cotizacion.elegida_version = version_actual(propuesta)
    cotizacion.elegida_en = ahora
    cotizacion.limite_confirmacion_en = limite_habil(ahora, parametros.numero(db, "dias_confirmar"))
    if motivo:
        cotizacion.motivo_eleccion = motivo
        cotizacion.motivo_eleccion_detalle = (motivo_detalle or "").strip() or None
    propuesta.preaceptada_por_solicitante = True
    evento_propuesta(db, TiposEvento.PROPUESTA_ELEGIDA, propuesta, cotizacion, usuario=usuario,
                     motivo=motivo, motivo_detalle=motivo_detalle,
                     datos={"version": cotizacion.elegida_version,
                            "limite": cotizacion.limite_confirmacion_en.isoformat()})
    _avisar_empresa(
        db, propuesta.importador_id, "Te eligieron: confirma la Conexión",
        (f"El comprador eligió tu propuesta para {cotizacion.nombre_producto}. Confírmala antes del "
         f"{ciclo.fecha_corta(cotizacion.limite_confirmacion_en)} (fin del día). Confirmar no tiene costo."),
        {"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id), "evento": "te_eligieron"},
    )


def retirar(db: Session, cotizacion: Cotizacion, usuario: dict) -> None:
    if _estado(cotizacion.estado) != E.elegida_por_confirmar.value:
        raise ErrorEleccion("No hay una elección por confirmar", 409)
    propuesta = db.query(Propuesta).filter(Propuesta.id == cotizacion.propuesta_elegida_id).first()
    _deshacer_eleccion(cotizacion, propuesta)
    if propuesta:
        evento_propuesta(db, TiposEvento.ELECCION_RETIRADA, propuesta, cotizacion, usuario=usuario)
        _avisar_empresa(db, propuesta.importador_id, "El comprador retiró su elección",
                        f"Solicitud de {cotizacion.nombre_producto}. Tu propuesta sigue vigente.",
                        {"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)})


def _deshacer_eleccion(cotizacion: Cotizacion, propuesta: Optional[Propuesta]) -> None:
    cotizacion.estado = E.propuestas_recibidas.value
    cotizacion.propuesta_elegida_id = None
    cotizacion.elegida_version = None
    cotizacion.elegida_en = None
    cotizacion.limite_confirmacion_en = None
    # El motivo era de esa elección: si vuelve a elegir sin motivo, queda «sin_motivo».
    cotizacion.motivo_eleccion = None
    cotizacion.motivo_eleccion_detalle = None
    if propuesta is not None:
        propuesta.preaceptada_por_solicitante = False


def _sin_confirmar(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, *, tipo: str,
                   usuario: Optional[dict], motivo: Optional[str], ahora: datetime) -> None:
    """La importadora no confirmó (venció o declinó): su propuesta sale y la
    solicitud vuelve a «Con propuestas» si queda alguna vigente."""
    propuesta.estado = EstadoPropuesta.rechazada.value
    propuesta.motivo_descarte = "otro"
    propuesta.motivo_descarte_detalle = motivo or "La importadora no confirmó a tiempo"
    propuesta.fecha_descarte = ahora
    _deshacer_eleccion(cotizacion, propuesta)
    quedan = [p for p in ciclo.propuestas_vivas(db, cotizacion.id)
              if p.id != propuesta.id and _estado(p.estado) == EstadoPropuesta.pendiente.value
              and not (p.vigencia_hasta and p.vigencia_hasta < ahora)]
    if not quedan:
        if cotizacion.limite_propuestas_en and ahora <= cotizacion.limite_propuestas_en and cotizacion.modalidad == "abierta":
            cotizacion.estado = cotizacion.modalidad  # el cupo vuelve a quedar libre
        else:
            cotizacion.estado = E.cerrada_sin_eleccion.value
            cotizacion.cerrada_en = ahora
            cotizacion.motivo_cierre = "La importadora elegida no confirmó y no quedan propuestas vigentes"
    evento_propuesta(db, tipo, propuesta, cotizacion, usuario=usuario, motivo="otro", motivo_detalle=motivo)
    _revisar_rotacion(db, propuesta.importador_id, ahora)


def vencer_eleccion(db: Session, cotizacion: Cotizacion, ahora: Optional[datetime] = None) -> None:
    ahora = ahora or datetime.utcnow()
    propuesta = db.query(Propuesta).filter(Propuesta.id == cotizacion.propuesta_elegida_id).first()
    if propuesta is None:
        _deshacer_eleccion(cotizacion, None)
        return
    _sin_confirmar(db, cotizacion, propuesta, tipo=TiposEvento.ELECCION_VENCIDA, usuario=None,
                   motivo="No confirmó dentro del plazo", ahora=ahora)
    _avisar_comprador(
        db, cotizacion, "La importadora no confirmó a tiempo",
        (f"Tu elección para {cotizacion.nombre_producto} se canceló sola. "
         + ("Puedes elegir otra propuesta vigente." if _estado(cotizacion.estado) == E.propuestas_recibidas.value
            else "Tu solicitud no se pierde.")),
        {"evento": "eleccion_vencida"},
    )
    _avisar_empresa(db, propuesta.importador_id, "Tu elección venció sin confirmar",
                    f"No confirmaste a tiempo la solicitud de {cotizacion.nombre_producto}.",
                    {"cotizacion_id": str(cotizacion.id), "propuesta_id": str(propuesta.id)})


def declinar(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, usuario: dict, motivo: str,
             ahora: Optional[datetime] = None) -> None:
    ahora = ahora or datetime.utcnow()
    _validar_turno_empresa(db, cotizacion, propuesta, ahora)
    texto = (motivo or "").strip()
    if len(texto) < 3:
        raise ErrorEleccion("Indica el motivo por el que no puedes cumplirla")
    _sin_confirmar(db, cotizacion, propuesta, tipo=TiposEvento.ELECCION_DECLINADA, usuario=usuario,
                   motivo=texto[:500], ahora=ahora)
    _avisar_comprador(
        db, cotizacion, "La importadora no puede cumplir la propuesta",
        (f"Motivo: {texto[:200]}. "
         + ("Puedes elegir otra propuesta vigente." if _estado(cotizacion.estado) == E.propuestas_recibidas.value
            else "Tu solicitud no se pierde.")),
        {"evento": "eleccion_declinada"},
    )


def _revisar_rotacion(db: Session, importador_id: str, ahora: datetime) -> None:
    desde = ahora - timedelta(days=365)
    db.flush()  # el evento de esta falla ya está en la sesión
    fallas = db.query(Evento).filter(
        Evento.importador_id == importador_id,
        Evento.tipo.in_((TiposEvento.ELECCION_VENCIDA, TiposEvento.ELECCION_DECLINADA)),
        Evento.fecha >= desde,
    ).count()
    maximo = parametros.numero(db, "sin_confirmar_max")
    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    if empresa is None:
        return
    if fallas >= maximo:
        dias = parametros.numero(db, "dias_fuera_rotacion")
        empresa.fuera_rotacion_hasta = ahora + timedelta(days=dias)
        _avisar_empresa(db, importador_id, "Quedaste fuera de la rotación",
                        (f"Llevas {fallas} elecciones sin confirmar en 12 meses: durante {dias} días no recibirás "
                         "solicitudes abiertas. Las dirigidas siguen llegando."), {"evento": "fuera_rotacion"})
    elif fallas == maximo - 1:
        _avisar_empresa(db, importador_id, "Cuida tus confirmaciones",
                        (f"Llevas {fallas} elecciones sin confirmar en 12 meses. Con {maximo} sales de la rotación "
                         f"de solicitudes abiertas por {parametros.numero(db, 'dias_fuera_rotacion')} días."),
                        {"evento": "aviso_rotacion"})


def en_rotacion(empresa: Importador, ahora: Optional[datetime] = None) -> bool:
    return not (empresa.fuera_rotacion_hasta and empresa.fuera_rotacion_hasta > (ahora or datetime.utcnow()))


# ---------- Confirmar: la Conexión ----------

def _validar_turno_empresa(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, ahora: datetime) -> None:
    ciclo.vencer(db, cotizacion, ahora)
    if _estado(cotizacion.estado) != E.elegida_por_confirmar.value or str(cotizacion.propuesta_elegida_id) != str(propuesta.id):
        raise ErrorEleccion("El comprador no ha elegido esta propuesta, o la elección ya venció", 409)


def confirmar(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, usuario: dict,
              ahora: Optional[datetime] = None):
    """Abre la Conexión. Devuelve la Operación creada. No hace commit."""
    from importacion import comision

    ahora = ahora or datetime.utcnow()
    _validar_turno_empresa(db, cotizacion, propuesta, ahora)
    if comision.bloquea_conexiones(db, propuesta.importador_id, ahora):
        raise ErrorEleccion(
            "Tienes una fracción de comisión vencida. Págala en «Mi cuenta con Zarpi» para abrir nuevas Conexiones.",
            409)
    propuesta.preaceptada_por_empresa = True
    return abrir_conexion(db, cotizacion, propuesta, usuario, ahora)


def abrir_conexion(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, usuario: dict,
                   ahora: Optional[datetime] = None):
    from importacion import comision, operacion
    from models.orden import EstadoOrden, HistorialEstadosOrden, Orden
    from services.eventos import evento_pedido
    from utils.shipping_mark import componer_shipping_mark

    ahora = ahora or datetime.utcnow()
    propuesta.estado = EstadoPropuesta.aceptada.value
    propuesta.preaceptada_por_solicitante = True
    propuesta.preaceptada_por_empresa = True

    for otra in db.query(Propuesta).filter(
        Propuesta.cotizacion_id == cotizacion.id, Propuesta.id != propuesta.id,
        Propuesta.estado.in_([EstadoPropuesta.pendiente.value, EstadoPropuesta.borrador.value]),
    ).all():
        previo = _estado(otra.estado)
        otra.estado = EstadoPropuesta.rechazada.value
        if previo != EstadoPropuesta.pendiente.value:
            continue
        otra.motivo_descarte = cotizacion.motivo_eleccion
        otra.motivo_descarte_detalle = cotizacion.motivo_eleccion_detalle
        otra.fecha_descarte = ahora
        evento_propuesta(db, TiposEvento.PROPUESTA_DESCARTADA, otra, cotizacion, usuario=usuario,
                         estado_anterior=previo, estado_nuevo=EstadoPropuesta.rechazada.value,
                         motivo=cotizacion.motivo_eleccion or "sin_motivo",
                         motivo_detalle=cotizacion.motivo_eleccion_detalle,
                         datos={"propuesta_ganadora_id": str(propuesta.id)})

    cotizacion.estado = E.orden_activa.value
    cotizacion.importador_id = propuesta.importador_id
    cotizacion.conexion_en = ahora
    if cotizacion.elegida_version is None:
        cotizacion.elegida_version = version_actual(propuesta)

    orden = db.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
    datos_v3 = leer_v3(propuesta.condiciones_adicionales)
    if orden is None:
        empresa = db.query(Importador).filter(Importador.id == propuesta.importador_id).first()
        orden = Orden(
            id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=propuesta.importador_id,
            solicitante_id=cotizacion.solicitante_id, asesor_asignado_id=cotizacion.asesor_asignado_id,
            estado=EstadoOrden.cotizacion_aceptada.value, precio_acordado_usd=propuesta.precio_ofrecido_usd,
            tiempo_estimado_entrega=propuesta.tiempo_estimado_entrega,
            condiciones_adicionales=propuesta.condiciones_adicionales,
            shipping_mark=componer_shipping_mark(empresa.shipping_mark_prefijo if empresa else None,
                                                 cotizacion.shipping_mark_sufijo),
            propuesta_id=propuesta.id, propuesta_version=cotizacion.elegida_version,
            subtotal_cop=propuesta.subtotal_cop, iva_cop=propuesta.iva_cop, total_cop=propuesta.total_cop,
            cantidad=propuesta.cantidad,
        )
        db.add(orden)
        db.flush()
        db.add(HistorialEstadosOrden(orden_id=orden.id, estado_anterior=None,
                                     estado_nuevo=EstadoOrden.cotizacion_aceptada.value, fecha_cambio=ahora))
        evento_pedido(db, orden, estado_anterior=None, estado_nuevo=EstadoOrden.cotizacion_aceptada.value,
                      usuario=usuario, cotizacion=cotizacion)
        if datos_v3 and propuesta.total_cop:
            hitos = operacion.crear_hitos(db, orden, datos_v3["totales"]["hitos"], float(propuesta.total_cop))
            comision.causar(db, orden, hitos)
        else:
            try:
                from services.pagos_orden import carpeta_de_pagos

                with db.begin_nested():
                    carpeta_de_pagos(db, orden)
            except Exception:
                logger.warning("No se pudo crear la carpeta de pagos de la operación %s", orden.id)

    evento_propuesta(db, TiposEvento.PROPUESTA_ACEPTADA, propuesta, cotizacion, usuario=usuario,
                     estado_anterior=EstadoPropuesta.pendiente.value, estado_nuevo=EstadoPropuesta.aceptada.value,
                     orden_id=orden.id, motivo=cotizacion.motivo_eleccion,
                     motivo_detalle=cotizacion.motivo_eleccion_detalle)
    evento_solicitud(db, TiposEvento.CONEXION_CONFIRMADA, cotizacion, usuario=usuario,
                     importador_id=propuesta.importador_id, estado_nuevo=cotizacion.estado)

    try:
        from services.pdf_document_service import generate_order_documents

        with db.begin_nested():
            generate_order_documents(db, orden=orden, cotizacion=cotizacion, propuesta=propuesta)
    except Exception:
        logger.warning("No se pudieron generar los PDF de la operación %s", orden.id)

    # Sin propuesta v3 no hay pagos por etapas: la Operación sigue con su pago único.
    pago_unico = not (datos_v3 and propuesta.total_cop)
    conversacion_id = _abrir_chat(db, cotizacion, propuesta, orden, usuario, pago_unico=pago_unico)

    nombre = db.query(Importador.nombre_empresa).filter(Importador.id == propuesta.importador_id).scalar() or "La importadora"
    _avisar_comprador(
        db, cotizacion, "Conexión abierta",
        (f"{nombre} confirmó tu elección para {cotizacion.nombre_producto}. Ya pueden ver sus datos de contacto "
         "y hablar por el chat. El pago va directo a la importadora, por etapas."),
        # `conversacion_id` abre el chat directo desde la notificación.
        {"orden_id": str(orden.id), "evento": "conexion",
         **({"conversacion_id": conversacion_id} if conversacion_id else {})},
    )
    from services.tier_service import recalcular_tier_best_effort

    recalcular_tier_best_effort(db, cotizacion.solicitante_id)
    return orden


MENSAJE_INICIAL_CHAT = (
    "Conexión abierta. Este chat es para coordinar la Operación: pagos por etapas, documentos, despacho y "
    "entrega. Todo mensaje y archivo queda con fecha y hora. Paga solo a la Cuenta Registrada de la "
    "importadora: un cambio de cuenta nunca se hace por chat."
)


def _abrir_chat(db: Session, cotizacion: Cotizacion, propuesta: Propuesta, orden, usuario: dict, *,
                pago_unico: bool = False) -> Optional[str]:
    from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat
    from models.usuario import Usuario

    cuentas = [f[0] for f in db.query(Usuario.id).filter(Usuario.importador_id == propuesta.importador_id).all()]
    dueño = db.query(Usuario).filter(Usuario.importador_id == propuesta.importador_id,
                                     Usuario.rol == "importador").first()
    responsable = cotizacion.asesor_asignado_id if cotizacion.asesor_asignado_id in cuentas else None
    responsable = responsable or (str(dueño.id) if dueño else None)
    if not responsable:
        return None
    conversacion = db.query(ConversacionChat).filter(ConversacionChat.cotizacion_id == cotizacion.id).first()
    if conversacion is None:
        conversacion = ConversacionChat(id=str(uuid4()), cotizacion_id=cotizacion.id,
                                        solicitante_id=cotizacion.solicitante_id,
                                        importador_usuario_id=responsable)
        db.add(conversacion)
        db.flush()
    else:
        conversacion.importador_usuario_id = responsable
    conversacion.orden_id = orden.id
    db.add(MensajeChat(
        id=str(uuid4()), conversacion_id=conversacion.id, remitente_id=responsable,
        contenido=MENSAJE_INICIAL_CHAT, tipo=TipoMensajeChat.sistema,
        metadata_json={"tipo_evento": "conexion_abierta", "orden_id": str(orden.id),
                       "cotizacion_id": str(cotizacion.id)},
    ))
    if pago_unico:
        from services.formulario_propuesta import monto_a_pagar

        monto = monto_a_pagar(propuesta.condiciones_adicionales) or f"US${(propuesta.precio_ofrecido_usd or 0):,.2f}"
        db.add(MensajeChat(
            id=str(uuid4()), conversacion_id=conversacion.id, remitente_id=responsable,
            contenido=(f"Solicitud de pago: realiza el pago acordado de {monto} y sube el comprobante en la "
                       "sección «Pago» de la Operación. Cuando la importadora confirme el pago, la Operación "
                       "pasa a producción."),
            tipo=TipoMensajeChat.sistema,
            metadata_json={"tipo_evento": "solicitud_pago_orden", "orden_id": str(orden.id),
                           "monto_usd": propuesta.precio_ofrecido_usd},
        ))
    return str(conversacion.id)
