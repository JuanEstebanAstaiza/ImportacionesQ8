"""Pago del cliente a la empresa importadora por cada orden.

La orden nace como «anticipo pendiente» (`cotizacion_aceptada`, código ORD) y
cada una tiene su carpeta de pagos en la gestión documental del cliente:
«Pagos/Operaciones/ORD-XXXXXXXX · <producto>». Ahí el cliente sube el
comprobante de la transferencia y lo envía a la empresa. La empresa (la cuenta
dueña o el asesor asignado, los mismos que mueven el estado) lo confirma o lo
rechaza con un motivo. Hasta que hay un comprobante confirmado la orden no
puede pasar a producción (`routers/ordenes.py::actualizar_estado_orden`).

Con el módulo «Pagos en Importaciones» apagado el pago es opcional: subir y
confirmar comprobantes sigue disponible, pero no frena las etapas, y la
comisión de cada hito se causa al dejar su etapa (`comisiones.causar_fracciones_por_etapa`).

La plataforma no recibe ese dinero: solo deja el registro y el aviso a las dos
partes, igual que en la negociación.
"""
from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.documental import Archivo
from models.orden import (
    ComprobantePagoOrden, EstadoComprobanteOrden, EstadoOrden, HitoPagoOrden,
    Orden, SoporteEtapaOrden,
)
from models.usuario import Usuario
from services import permisos_empresa
from services.documental_service import ensure_folder_path

logger = logging.getLogger("importacionesq8")

TIPOS_ARCHIVO = ("imagen", "documento")
MENSAJE_FALTA_PAGO = (
    "Antes de avanzar, confirma los pagos acordados para esta etapa en la sección «Pago» de la operación."
)
ESTADOS_OPERATIVOS = tuple(estado.value for estado in EstadoOrden if estado != EstadoOrden.cancelada)
SIGUIENTE_ESTADO = {
    "cotizacion_aceptada": "en_produccion",
    "en_produccion": "transito_internacional",
    "transito_internacional": "aduana_nacionalizacion",
    "aduana_nacionalizacion": "bodega_local",
    "bodega_local": "entregado",
    # Cerrar exige la factura electrónica como soporte de la etapa «cerrada».
    "entregado": "cerrada",
}
# Los nombres de las etapas del documento «Flujos en pantallas» (O1): los mismos en la
# línea de tiempo, el historial, los correos y el panel de la importadora.
ETAPAS = {
    "cotizacion_aceptada": "Anticipo pendiente",
    "en_produccion": "En producción",
    "transito_internacional": "En tránsito",
    "aduana_nacionalizacion": "En aduana",
    "bodega_local": "En bodega / En ruta",
    "entregado": "Entregado · por facturar",
    "cerrada": "Cerrada",
    "cancelada": "Cancelada",
}


def pagos_obligatorios(db: Session) -> bool:
    """Módulo «Pagos en Importaciones»: encendido, cada etapa espera sus pagos confirmados."""
    from services import modulos

    return modulos.activo(db, "pagos_importaciones")


def _error(codigo: int, mensaje: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=mensaje)


def _estado(orden: Orden) -> str:
    return orden.estado.value if isinstance(orden.estado, EstadoOrden) else str(orden.estado)


def codigo(orden: Orden) -> str:
    prefijo = "OP" if getattr(orden, "operacion_desde", None) else "ORD"
    return f"{prefijo}-{str(orden.id)[:8].upper()}"


def etiqueta_etapa(orden: Orden) -> str:
    estado = _estado(orden)
    if estado == EstadoOrden.cotizacion_aceptada.value and getattr(orden, "operacion_desde", None):
        return "Anticipo pagado"
    return ETAPAS.get(estado, estado)


def pasar_a_operacion(db: Session, orden: Orden) -> None:
    """ORD → OP: se confirma el anticipo (o, con pagos apagados, se marca la primera etapa).

    El número no cambia; la carpeta de pagos del cliente se renombra para que el
    código que ve en la gestión documental sea el mismo que en la operación.
    """
    if orden.operacion_desde:
        return
    anterior = codigo(orden)
    orden.operacion_desde = datetime.utcnow()
    nuevo = codigo(orden)
    from models.documental import Carpeta

    padre = ensure_folder_path(db, owner_user_id=orden.solicitante_id, segments=["Pagos", "Operaciones"])
    carpetas = db.query(Carpeta).filter(
        Carpeta.owner_user_id == orden.solicitante_id,
        Carpeta.parent_id == padre,
        Carpeta.deleted_at.is_(None),
        Carpeta.nombre.like(f"{anterior}%"),
    ).all()
    for carpeta in carpetas:
        carpeta.nombre = nuevo + carpeta.nombre[len(anterior):]


def _producto(db: Session, orden: Orden) -> Optional[str]:
    from models.cotizacion import Cotizacion

    return db.query(Cotizacion.nombre_producto).filter(Cotizacion.id == orden.cotizacion_id).scalar()


def carpeta_de_pagos(db: Session, orden: Orden) -> Optional[str]:
    """La carpeta de pagos de la operación en la gestión documental del cliente
    (se crea si falta: las órdenes anteriores a este módulo no la tienen)."""
    producto = (_producto(db, orden) or "").strip()
    nombre = f"{codigo(orden)} · {producto[:120]}" if producto else codigo(orden)
    return ensure_folder_path(
        db, owner_user_id=orden.solicitante_id, segments=["Pagos", "Operaciones", nombre],
    )


def pago_confirmado(db: Session, orden_id: str) -> bool:
    return db.query(ComprobantePagoOrden.id).filter(
        ComprobantePagoOrden.orden_id == str(orden_id),
        ComprobantePagoOrden.estado == EstadoComprobanteOrden.confirmado.value,
    ).first() is not None


def crear_hitos_pago_orden(db: Session, orden: Orden) -> None:
    """Congela en la orden los hitos ya aceptados, si la propuesta los declara."""
    from services.formulario_propuesta import leer

    propuesta = leer(orden.condiciones_adicionales)
    if not propuesta:
        return
    formulario = propuesta.get("formulario") or {}
    hitos = formulario.get("hitos_pago") or []
    if not hitos:
        return
    total = (propuesta.get("totales") or {}).get("total_cop")
    if not isinstance(total, int) or total <= 0:
        raise _error(status.HTTP_409_CONFLICT, "La propuesta no tiene un total en COP para fijar los pagos acordados.")

    porcentajes = [Decimal(str(hito["porcentaje"])) for hito in hitos]
    if sum(porcentajes, Decimal("0")) != Decimal("100"):
        raise _error(status.HTTP_409_CONFLICT, "Los hitos de pago de la propuesta no suman 100 %.")

    saldo = total
    for numero, (hito, porcentaje) in enumerate(zip(hitos, porcentajes), start=1):
        monto = saldo if numero == len(hitos) else int(
            (Decimal(total) * porcentaje / Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        saldo -= monto
        db.add(HitoPagoOrden(
            orden_id=orden.id,
            numero=numero,
            nombre=str(hito["nombre"]).strip(),
            porcentaje=float(porcentaje),
            monto_cop=monto,
            estado_condicion=str(hito["estado_condicion"]),
            condicion=str(hito["condicion"]).strip(),
        ))
    if saldo != 0:
        raise _error(status.HTTP_409_CONFLICT, "No fue posible distribuir el total entre los hitos acordados.")


# ── Acceso ───────────────────────────────────────────────────────────────────

def texto_primer_pago(db: Session, orden: Orden) -> Optional[str]:
    """«anticipo (50 %) de $12.466.440 COP» para la solicitud de pago al crear la orden.

    Se pide el monto de la primera etapa de pago, no el total (punto 42 de la
    revisión del 9 dic). None si la orden no tiene calendario de pagos.
    """
    hito = db.query(HitoPagoOrden).filter(
        HitoPagoOrden.orden_id == orden.id,
    ).order_by(HitoPagoOrden.numero).first()
    if hito is None:
        return None
    porcentaje = f"{hito.porcentaje:g}" if isinstance(hito.porcentaje, float) else str(hito.porcentaje)
    monto = f" de {_cop(hito.monto_cop)}" if hito.monto_cop else ""
    return f"{hito.nombre.lower() if hito.nombre else 'primer pago'} ({porcentaje} %){monto}"


def orden_visible(db: Session, orden_id: str, current_user: dict) -> Orden:
    """La orden si quien consulta es el cliente, alguien de la empresa o el admin."""
    orden = db.query(Orden).filter(Orden.id == str(orden_id)).first()
    if orden is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Operación no encontrada")
    rol = current_user.get("rol")
    if rol == "admin":
        return orden
    if rol == "solicitante" and orden.solicitante_id == str(current_user.get("user_id")):
        return orden
    if rol in ("importador", "asesor") and orden.importador_id == current_user.get("importador_id"):
        return orden
    raise _error(status.HTTP_403_FORBIDDEN, "No tienes acceso a esta operación")


def puede_revisar(orden: Orden, current_user: dict) -> bool:
    """Confirman o rechazan el pago los mismos que mueven el estado de la orden:
    los administradores y quien tiene el rol de operaciones."""
    return orden.importador_id == current_user.get("importador_id") and permisos_empresa.puede(current_user, "operar")


def puede_subir_soporte(orden: Orden, current_user: dict, etapa: Optional[str]) -> bool:
    """El soporte de una etapa lo sube operaciones; la factura, solo un administrador."""
    accion = "cerrar" if etapa == EstadoOrden.cerrada.value else "operar"
    return (
        etapa is not None
        and orden.importador_id == current_user.get("importador_id")
        and permisos_empresa.puede(current_user, accion)
    )


def puede_ver_archivo(db: Session, archivo_id: str, current_user: dict) -> bool:
    """El comprobante lo ven el cliente, el admin y quien ve los pagos en la empresa
    de la orden. El soporte de una etapa, cualquiera de la empresa."""
    rol, importador_id = current_user.get("rol"), current_user.get("importador_id")
    es_comprobante = True
    fila = (
        db.query(Orden.solicitante_id, Orden.importador_id)
        .join(ComprobantePagoOrden, ComprobantePagoOrden.orden_id == Orden.id)
        .filter(ComprobantePagoOrden.archivo_id == archivo_id)
        .first()
    )
    if fila is None:
        es_comprobante = False
        fila = (
            db.query(Orden.solicitante_id, Orden.importador_id)
            .join(SoporteEtapaOrden, SoporteEtapaOrden.orden_id == Orden.id)
            .filter(SoporteEtapaOrden.archivo_id == archivo_id)
            .first()
        )
    if fila is None:
        return False
    if rol == "admin":
        return True
    if rol == "solicitante":
        return fila.solicitante_id == str(current_user.get("user_id"))
    if rol not in ("importador", "asesor") or not importador_id or fila.importador_id != importador_id:
        return False
    return not es_comprobante or permisos_empresa.puede(current_user, "ver_pagos")


# ── Serialización ────────────────────────────────────────────────────────────

def _iso(valor: Optional[datetime]) -> Optional[str]:
    return valor.isoformat() + "Z" if valor else None


def a_dict(db: Session, c: ComprobantePagoOrden) -> Dict:
    archivo = db.query(Archivo).filter(Archivo.id == c.archivo_id).first()
    return {
        "id": c.id,
        "hito_pago_id": c.hito_pago_id,
        "estado": c.estado,
        "subido_por": c.subido_por,
        "archivo": {
            "id": c.archivo_id,
            "nombre": archivo.nombre if archivo else None,
            "tipo_recurso": archivo.tipo_recurso if archivo else None,
            "url": f"/documentos/archivos/{c.archivo_id}/descargar",
        },
        "monto_cop": c.monto_cop,
        "nota": c.nota,
        "motivo_rechazo": c.motivo_rechazo,
        "revisado_por": c.revisado_por,
        "fecha": _iso(c.fecha_creacion),
        "revisado_en": _iso(c.revisado_en),
    }


def _monto_acordado(db: Session, orden: Orden) -> Optional[str]:
    """El valor a pagar del formulario de la propuesta aceptada («$… (COP, IVA incluido)»)."""
    from models.propuesta import EstadoPropuesta, Propuesta
    from services.formulario_propuesta import monto_a_pagar

    condiciones = orden.condiciones_adicionales
    if not condiciones:
        propuesta = db.query(Propuesta).filter(
            Propuesta.cotizacion_id == orden.cotizacion_id,
            Propuesta.importador_id == orden.importador_id,
            Propuesta.estado == EstadoPropuesta.aceptada.value,
        ).first()
        condiciones = propuesta.condiciones_adicionales if propuesta else None
    try:
        return monto_a_pagar(condiciones)
    except Exception:
        return None


def resumen(db: Session, orden: Orden, current_user: dict) -> Dict:
    from services.formulario_propuesta import leer

    comprobantes = (
        db.query(ComprobantePagoOrden)
        .filter(ComprobantePagoOrden.orden_id == orden.id)
        .order_by(ComprobantePagoOrden.fecha_creacion.desc())
        .all()
    )
    pendiente = any(c.estado == EstadoComprobanteOrden.pendiente.value for c in comprobantes)
    es_cliente = current_user.get("rol") == "solicitante"
    if current_user.get("rol") in permisos_empresa.ROLES_USUARIO_EMPRESA:
        permisos_empresa.exigir(current_user, "ver_pagos")
    # Del lado de la empresa, los datos de la cuenta solo los ve un administrador.
    ve_cuenta = es_cliente or current_user.get("rol") == "admin" or permisos_empresa.es_administrador(current_user)
    propuesta = leer(orden.condiciones_adicionales)
    total_cop = propuesta["totales"].get("total_cop") if propuesta else None
    estado_actual = _estado(orden)
    hitos_db = db.query(HitoPagoOrden).filter(
        HitoPagoOrden.orden_id == orden.id,
    ).order_by(HitoPagoOrden.numero).all()
    hitos_propuesta = ((propuesta or {}).get("formulario") or {}).get("hitos_pago") or []
    if hitos_propuesta and not hitos_db:
        raise _error(status.HTTP_409_CONFLICT, "Falta registrar el calendario de pagos aceptado para esta operación.")

    etapas_pago = []
    if hitos_db:
        for hito in hitos_db:
            recibos = [c for c in comprobantes if c.hito_pago_id == hito.id]
            pago_estado = _estado_hito(recibos)
            etapas_pago.append({
                "id": hito.id,
                "numero": hito.numero,
                "nombre": hito.nombre,
                "porcentaje": hito.porcentaje,
                "monto_cop": hito.monto_cop,
                "estado_condicion": hito.estado_condicion,
                "condicion": hito.condicion,
                "estado": pago_estado,
                "disponible": _indice_estado(hito.estado_condicion) <= _indice_estado(estado_actual)
                    and pago_estado != "confirmado",
            })
        pagado_cop = _monto_confirmado(comprobantes)
        proximo_hito = next(
            (h for h in hitos_db
             if _indice_estado(h.estado_condicion) <= _indice_estado(estado_actual)
             and not any(c.hito_pago_id == h.id and c.estado == EstadoComprobanteOrden.confirmado.value
                         for c in comprobantes)),
            None,
        )
        if proximo_hito:
            recibos = [c for c in comprobantes if c.hito_pago_id == proximo_hito.id]
            puede_subir = es_cliente and not any(c.estado == EstadoComprobanteOrden.pendiente.value for c in recibos) and not pendiente
            monto_hito = proximo_hito.monto_cop
            hito_id = proximo_hito.id
        else:
            puede_subir, monto_hito, hito_id = False, None, None
    else:
        confirmado_legacy = any(
            c.estado == EstadoComprobanteOrden.confirmado.value for c in comprobantes
        )
        pagado_cop = _monto_confirmado(comprobantes)
        hito_id = None
        monto_hito = total_cop if orden.flujo_operativo_v2 else None
        puede_subir = (
            es_cliente and estado_actual == EstadoOrden.cotizacion_aceptada.value
            and not confirmado_legacy and not pendiente
        )

    saldo_pendiente_cop = (
        max(int(total_cop) - pagado_cop, 0)
        if isinstance(total_cop, int) and pagado_cop is not None else None
    )
    confirmado = saldo_pendiente_cop == 0 if saldo_pendiente_cop is not None else any(
        c.estado == EstadoComprobanteOrden.confirmado.value for c in comprobantes
    )
    obligatorios = pagos_obligatorios(db)
    pagos_etapa_confirmados = (
        _pagos_de_etapa_confirmados(db, orden, estado_actual, comprobantes) if obligatorios else True
    )
    siguiente = SIGUIENTE_ESTADO.get(estado_actual)
    tiene_soporte_siguiente = bool(siguiente and soporte_de_etapa_presente(db, orden.id, siguiente))
    puede_avanzar_estado = (
        pagos_etapa_confirmados and tiene_soporte_siguiente
        if orden.flujo_operativo_v2 and siguiente
        else pagos_etapa_confirmados if orden.flujo_operativo_v2
        else not obligatorios or estado_actual != EstadoOrden.cotizacion_aceptada.value
        or pago_confirmado(db, orden.id)
    )
    soportes = db.query(SoporteEtapaOrden).filter(
        SoporteEtapaOrden.orden_id == orden.id,
    ).order_by(SoporteEtapaOrden.fecha_creacion).all()
    quienes = {} if es_cliente else permisos_empresa.nombres_de(
        db, orden.importador_id, [s.subido_por for s in soportes])
    soportes_json = []
    for soporte in soportes:
        archivo = db.query(Archivo).filter(Archivo.id == soporte.archivo_id).first()
        if archivo:
            soportes_json.append({
                "id": soporte.id,
                "estado": soporte.estado,
                "nombre": archivo.nombre,
                "archivo": {
                    "id": archivo.id,
                    "url": f"/documentos/archivos/{archivo.id}/descargar",
                },
                "fecha": _iso(soporte.fecha_creacion),
                "por": quienes.get(str(soporte.subido_por)),
            })
    cuenta = _cuenta_registrada(db, orden)
    # Sin Cuenta Registrada no hay a dónde pagar: el formulario no se ofrece.
    puede_subir = puede_subir and cuenta is not None
    carpeta_id = None
    if es_cliente:
        # La carpeta se crea al nacer la orden; las anteriores la reciben aquí.
        carpeta_id = carpeta_de_pagos(db, orden)
        db.commit()
    return {
        "orden_id": orden.id,
        "codigo": codigo(orden),
        "estado_orden": _estado(orden),
        "etapa": etiqueta_etapa(orden),
        # «Entregado · por facturar»: falta la factura electrónica para cerrar.
        "requiere_factura": estado_actual == EstadoOrden.entregado.value,
        # La operación se cierra sola con la factura y el recibido del comprador.
        "recibido_confirmado": orden.recibido_confirmado_en is not None,
        "pago_confirmado": confirmado,
        # Un solo estado de pagos para el chip, el chat y los avisos.
        "estado_pago": estado_pago(hitos_db, comprobantes, obligatorios),
        "comprobante_por_revisar": pendiente,
        "monto_acordado": _monto_acordado(db, orden),
        # O1: el valor en pesos tal como lo aceptaron, con el IVA separado.
        "valor": _valor_en_pesos(propuesta),
        "total_acordado_cop": total_cop,
        "total_pagado_cop": pagado_cop,
        "saldo_pendiente_cop": saldo_pendiente_cop,
        "hitos_pago": etapas_pago,
        "hito_pago_disponible_id": hito_id,
        "monto_hito_disponible_cop": monto_hito,
        "soportes": soportes_json,
        "estado_siguiente": siguiente,
        "pagos_obligatorios": obligatorios,
        "puede_avanzar_estado": puede_avanzar_estado,
        "flujo_operativo_v2": orden.flujo_operativo_v2,
        "puede_subir_soporte": (
            (orden.flujo_operativo_v2 or siguiente == EstadoOrden.cerrada.value)
            and puede_subir_soporte(orden, current_user, siguiente)
        ),
        "precio_acordado_usd": orden.precio_acordado_usd,
        "carpeta_id": carpeta_id,
        "puede_subir": puede_subir,
        "puede_revisar": puede_revisar(orden, current_user) and pendiente,
        "comprobantes": [a_dict(db, c) for c in comprobantes],
        # «Paga solo a esta cuenta»: la Cuenta Registrada de la importadora.
        "cuenta_registrada": cuenta if ve_cuenta else None,
        "tiene_cuenta_registrada": cuenta is not None,
    }


def _valor_en_pesos(propuesta: Optional[Dict]) -> Optional[Dict]:
    totales = (propuesta or {}).get("totales") or {}
    if not isinstance(totales.get("total_cop"), (int, float)):
        return None
    return {
        "subtotal_cop": totales.get("subtotal_cop"),
        "iva_cop": totales.get("iva_cop"),
        "total_cop": totales.get("total_cop"),
        "unitario_sin_iva_cop": totales.get("unitario_sin_iva_cop"),
        "unitario_con_iva_cop": totales.get("unitario_cop"),
    }


MENSAJE_SIN_CUENTA = (
    "La importadora todavía no registra su cuenta bancaria. "
    "No pagues hasta ver la Cuenta Registrada en la operación."
)


def _tiene_cuenta_registrada(db: Session, orden: Orden) -> bool:
    from services import cuenta_registrada

    return cuenta_registrada.de_empresa(db, orden.importador_id) is not None


def _cuenta_registrada(db: Session, orden: Orden) -> Optional[Dict]:
    from services import cuenta_registrada

    # Quien llega aquí es parte de la operación (o admin): ya hubo Conexión.
    return cuenta_registrada.a_dict(cuenta_registrada.de_empresa(db, orden.importador_id), completa=True)


def estado_pago(hitos: List[HitoPagoOrden], comprobantes: List[ComprobantePagoOrden],
                obligatorios: bool = True) -> Dict[str, str]:
    """Anticipo pendiente · Comprobante en revisión · Anticipo pagado · Saldo pendiente · Pago completo."""
    confirmado = EstadoComprobanteOrden.confirmado.value
    if any(c.estado == EstadoComprobanteOrden.pendiente.value for c in comprobantes):
        return {"clave": "en_revision", "texto": "Comprobante en revisión"}
    if hitos:
        pagados = [h for h in hitos if any(c.hito_pago_id == h.id and c.estado == confirmado for c in comprobantes)]
        if len(pagados) == len(hitos):
            return {"clave": "completo", "texto": "Pago completo"}
        if pagados:
            return {"clave": "parcial", "texto": f"{pagados[-1].nombre} pagado · Saldo pendiente"}
        return {"clave": "pendiente", "texto": f"{hitos[0].nombre} pendiente"}
    if any(c.estado == confirmado for c in comprobantes):
        return {"clave": "completo", "texto": "Pago completo"}
    if not obligatorios:
        return {"clave": "opcional", "texto": "Pago opcional"}
    return {"clave": "pendiente", "texto": "Pago pendiente"}


def _indice_estado(estado: str) -> int:
    try:
        return ESTADOS_OPERATIVOS.index(str(estado))
    except ValueError:
        return -1


def _estado_hito(comprobantes: List[ComprobantePagoOrden]) -> str:
    if any(c.estado == EstadoComprobanteOrden.confirmado.value for c in comprobantes):
        return "confirmado"
    if any(c.estado == EstadoComprobanteOrden.pendiente.value for c in comprobantes):
        return "en_revision"
    if any(c.estado == EstadoComprobanteOrden.rechazado.value for c in comprobantes):
        return "rechazado"
    return "por_pagar"


def _monto_confirmado(comprobantes: List[ComprobantePagoOrden]) -> Optional[int]:
    confirmados = [c for c in comprobantes if c.estado == EstadoComprobanteOrden.confirmado.value]
    if any(c.monto_cop is None for c in confirmados):
        return None
    return sum(c.monto_cop or 0 for c in confirmados)


def _pagos_de_etapa_confirmados(
    db: Session,
    orden: Orden,
    estado_actual: str,
    comprobantes: List[ComprobantePagoOrden],
) -> bool:
    if not orden.flujo_operativo_v2:
        return estado_actual != EstadoOrden.cotizacion_aceptada.value or any(
            c.estado == EstadoComprobanteOrden.confirmado.value for c in comprobantes
        )
    todos_los_hitos = db.query(HitoPagoOrden).filter(
        HitoPagoOrden.orden_id == orden.id,
    ).all()
    if not todos_los_hitos:
        # Sin calendario explícito se conserva el pago total antes de producción.
        return estado_actual != EstadoOrden.cotizacion_aceptada.value or any(
            c.estado == EstadoComprobanteOrden.confirmado.value for c in comprobantes
        )
    hitos = [
        hito for hito in todos_los_hitos
        if _indice_estado(hito.estado_condicion) <= _indice_estado(estado_actual)
    ]
    return all(any(
        c.hito_pago_id == hito.id and c.estado == EstadoComprobanteOrden.confirmado.value
        for c in comprobantes
    ) for hito in hitos)


def pagos_de_etapa_confirmados(db: Session, orden: Orden, estado_actual: str) -> bool:
    comprobantes = db.query(ComprobantePagoOrden).filter(
        ComprobantePagoOrden.orden_id == orden.id,
    ).all()
    return _pagos_de_etapa_confirmados(db, orden, estado_actual, comprobantes)


def soporte_de_etapa_presente(db: Session, orden_id: str, estado: str) -> bool:
    return db.query(SoporteEtapaOrden.id).filter(
        SoporteEtapaOrden.orden_id == str(orden_id),
        SoporteEtapaOrden.estado == estado,
    ).join(Archivo, Archivo.id == SoporteEtapaOrden.archivo_id).filter(
        Archivo.deleted_at.is_(None),
    ).first() is not None


# ── Avisos ───────────────────────────────────────────────────────────────────

def _empresa(db: Session, orden: Orden) -> List[str]:
    """Quienes se enteran del lado de la empresa: los administradores y quien lleva la
    operación. Si quien la lleva no tiene el rol de operaciones (cotizó la solicitud,
    por ejemplo), se enteran todos los de operaciones."""
    cuentas = permisos_empresa.cuentas_con(db, orden.importador_id, "operar")
    asignado = str(orden.asesor_asignado_id or "")
    if any(str(u.id) == asignado for u in cuentas):
        cuentas = [u for u in cuentas if u.rol == "importador" or str(u.id) == asignado]
    return [str(u.id) for u in cuentas]


def _nota_en_chat(db: Session, orden: Orden, remitente_id: str, texto: str, evento: str, datos: Dict) -> None:
    """Constancia en el chat de seguimiento (best-effort, como los cambios de estado)."""
    try:
        from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat

        conversacion = db.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == orden.cotizacion_id
        ).first()
        if conversacion is None:
            return
        db.add(MensajeChat(
            id=str(uuid4()),
            conversacion_id=conversacion.id,
            remitente_id=str(remitente_id),
            contenido=texto,
            tipo=TipoMensajeChat.sistema.value,
            metadata_json={"tipo_evento": evento, "orden_id": str(orden.id), **datos},
        ))
    except Exception:
        logger.warning("No se pudo anotar el pago en el chat de la orden %s", orden.id)


def _cop(valor: Optional[int]) -> str:
    return "$" + f"{int(valor):,}".replace(",", ".") + " COP" if valor else ""


# ── Cliente: enviar comprobante ──────────────────────────────────────────────

def subir(db: Session, orden: Orden, usuario: Usuario, *, archivo_id: str,
          monto_cop: Optional[int], nota: Optional[str], hito_pago_id: Optional[str] = None) -> ComprobantePagoOrden:
    if orden.solicitante_id != usuario.id:
        raise _error(status.HTTP_403_FORBIDDEN, "Solo el cliente de la operación envía el comprobante")
    if not _tiene_cuenta_registrada(db, orden):
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_SIN_CUENTA)
    if db.query(ComprobantePagoOrden.id).filter(
        ComprobantePagoOrden.orden_id == orden.id,
        ComprobantePagoOrden.estado == EstadoComprobanteOrden.pendiente.value,
    ).first():
        raise _error(status.HTTP_409_CONFLICT, "Ya enviaste un comprobante: la empresa lo está revisando")

    hitos = db.query(HitoPagoOrden).filter(
        HitoPagoOrden.orden_id == orden.id,
    ).order_by(HitoPagoOrden.numero).all()
    hito = None
    if hitos:
        if not hito_pago_id:
            raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "Selecciona el hito de pago que estás pagando.")
        hito = next((h for h in hitos if h.id == hito_pago_id), None)
        if hito is None:
            raise _error(status.HTTP_404_NOT_FOUND, "Hito de pago no encontrado")
        estado_actual = _estado(orden)
        if _indice_estado(hito.estado_condicion) > _indice_estado(estado_actual):
            raise _error(status.HTTP_409_CONFLICT, "Este pago todavía no está habilitado por su condición acordada.")
        anterior_pendiente = next(
            (h for h in hitos
             if _indice_estado(h.estado_condicion) <= _indice_estado(estado_actual)
             and not db.query(ComprobantePagoOrden.id).filter(
                 ComprobantePagoOrden.hito_pago_id == h.id,
                 ComprobantePagoOrden.estado == EstadoComprobanteOrden.confirmado.value,
             ).first()),
            None,
        )
        if anterior_pendiente is None or anterior_pendiente.id != hito.id:
            raise _error(status.HTTP_409_CONFLICT, "Completa primero los hitos de pago anteriores.")
        if monto_cop is None or monto_cop != hito.monto_cop:
            raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "El monto debe coincidir con el valor acordado para este hito.")
    else:
        if _estado(orden) != EstadoOrden.cotizacion_aceptada.value or pago_confirmado(db, orden.id):
            raise _error(status.HTTP_409_CONFLICT, "El pago de esta operación ya está confirmado o no está habilitado.")
        if hito_pago_id:
            raise _error(status.HTTP_404_NOT_FOUND, "Hito de pago no encontrado")
        if orden.flujo_operativo_v2:
            total = _total_acordado_cop(db, orden)
            if total is not None and monto_cop != total:
                raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "El monto debe coincidir con el total acordado.")

    archivo = db.query(Archivo).filter(Archivo.id == archivo_id, Archivo.deleted_at.is_(None)).first()
    if archivo is None or archivo.owner_user_id != usuario.id:
        raise _error(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")
    if archivo.tipo_recurso not in TIPOS_ARCHIVO:
        raise _error(status.HTTP_400_BAD_REQUEST, "El comprobante debe ser una imagen o un PDF")
    if db.query(ComprobantePagoOrden.id).filter(ComprobantePagoOrden.archivo_id == archivo.id).first():
        raise _error(status.HTTP_409_CONFLICT, "Ese archivo ya se envió como comprobante")

    archivo.carpeta_id = carpeta_de_pagos(db, orden)
    comprobante = ComprobantePagoOrden(
        orden_id=orden.id,
        hito_pago_id=hito.id if hito else None,
        archivo_id=archivo.id,
        subido_por=usuario.id,
        monto_cop=monto_cop,
        nota=(nota or "").strip()[:500] or None,
        estado=EstadoComprobanteOrden.pendiente.value,
    )
    db.add(comprobante)
    db.flush()

    from services.notificacion_service import notificar

    cliente = " ".join(x for x in (usuario.nombre, usuario.apellido) if x) or usuario.email
    producto = _producto(db, orden)
    monto = _cop(monto_cop)
    for destinatario in _empresa(db, orden):
        notificar(
            db,
            usuario_id=destinatario,
            tipo="orden",
            titulo=f"Comprobante de pago por confirmar · {codigo(orden)}",
            mensaje=(
                f"{cliente} envió el comprobante de pago de la operación"
                f"{f' de {producto}' if producto else ''}{f' por {monto}' if monto else ''}. "
                "Revísalo y confirma el pago desde la operación."
            ),
            data={"orden_id": orden.id, "comprobante_id": comprobante.id, "evento": "comprobante_orden_recibido"},
            enlace_relativo="/ordenes",
            whatsapp=False,
        )
    _nota_en_chat(
        db, orden, usuario.id,
        f"El cliente envió el comprobante de pago{f' por {monto}' if monto else ''}. "
        "La empresa lo revisa y confirma el pago.",
        "comprobante_pago_orden", {"comprobante_id": comprobante.id},
    )
    return comprobante


def agregar_soporte(
    db: Session,
    orden: Orden,
    usuario: Usuario,
    *,
    archivo_id: str,
    estado: str,
) -> SoporteEtapaOrden:
    if not puede_subir_soporte(orden, permisos_empresa.sesion_de(usuario), estado):
        raise _error(status.HTTP_403_FORBIDDEN, permisos_empresa.MENSAJE_SIN_PERMISO)
    estado_actual = _estado(orden)
    if SIGUIENTE_ESTADO.get(estado_actual) != estado:
        raise _error(status.HTTP_409_CONFLICT, "El soporte debe corresponder a la siguiente etapa de la operación.")
    archivo = db.query(Archivo).filter(Archivo.id == archivo_id, Archivo.deleted_at.is_(None)).first()
    if archivo is None or archivo.owner_user_id != usuario.id:
        raise _error(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")
    if archivo.tipo_recurso not in TIPOS_ARCHIVO:
        raise _error(status.HTTP_400_BAD_REQUEST, "El soporte debe ser una imagen o un documento.")
    if db.query(SoporteEtapaOrden.id).filter(SoporteEtapaOrden.archivo_id == archivo.id).first():
        raise _error(status.HTTP_409_CONFLICT, "Ese archivo ya está asociado a un soporte.")
    soporte = SoporteEtapaOrden(
        orden_id=orden.id,
        estado=estado,
        archivo_id=archivo.id,
        subido_por=usuario.id,
    )
    db.add(soporte)
    db.flush()
    from services.notificacion_service import notificar

    producto = _producto(db, orden)
    de_producto = f" de {producto}" if producto else ""
    if estado == EstadoOrden.cerrada.value:
        titulo = f"Factura de tu operación · {codigo(orden)}"
        mensaje = (f"La importadora te envió la factura electrónica de tu operación{de_producto}. "
                   "La encuentras en la operación."
                   + ("" if orden.recibido_confirmado_en else
                      " La operación se cierra cuando confirmes que recibiste el pedido completo."))
        nota = "La empresa adjuntó la factura electrónica de la operación."
    else:
        etapa = ETAPAS.get(estado, estado)
        titulo = f"Nuevo soporte de operación · {codigo(orden)}"
        mensaje = f"La empresa adjuntó el soporte de «{etapa}» de tu operación{de_producto}."
        nota = f"La empresa adjuntó el soporte de la etapa «{etapa}»."
    notificar(
        db,
        usuario_id=orden.solicitante_id,
        tipo="orden",
        titulo=titulo,
        mensaje=mensaje,
        data={"orden_id": orden.id, "soporte_id": soporte.id, "evento": "soporte_etapa_orden"},
        enlace_relativo="/ordenes",
        # Un correo por etapa (revisión 9 dic, 45): el soporte de una etapa solo avisa en la app;
        # el correo sale cuando la empresa marca la etapa y menciona el soporte. La factura sí
        # va por correo: puede llegar antes del recibido y no hay otro aviso en ese momento.
        email=estado == EstadoOrden.cerrada.value,
        whatsapp=estado == EstadoOrden.cerrada.value,
    )
    _nota_en_chat(db, orden, usuario.id, nota, "soporte_etapa_orden", {"soporte_id": soporte.id, "estado": estado})
    if estado == EstadoOrden.cerrada.value:
        # La factura cierra la operación si el comprador ya confirmó el recibido.
        from services.operacion_estado import cerrar_si_completa

        cerrar_si_completa(db, orden, {"user_id": usuario.id, "rol": usuario.rol})
    return soporte


def soporte_a_dict(db: Session, soporte: SoporteEtapaOrden) -> Dict:
    archivo = db.query(Archivo).filter(Archivo.id == soporte.archivo_id).first()
    return {
        "id": soporte.id,
        "estado": soporte.estado,
        "nombre": archivo.nombre if archivo else None,
        "archivo": {
            "id": soporte.archivo_id,
            "url": f"/documentos/archivos/{soporte.archivo_id}/descargar",
        },
        "fecha": _iso(soporte.fecha_creacion),
    }


def _total_acordado_cop(db: Session, orden: Orden) -> Optional[int]:
    from services.formulario_propuesta import leer

    propuesta = leer(orden.condiciones_adicionales)
    if not propuesta:
        return None
    total = (propuesta.get("totales") or {}).get("total_cop")
    return total if isinstance(total, int) else None


# ── Empresa: confirmar o rechazar ────────────────────────────────────────────

def _por_revisar(db: Session, orden: Orden, comprobante_id: str, current_user: dict) -> ComprobantePagoOrden:
    if not puede_revisar(orden, current_user):
        raise _error(status.HTTP_403_FORBIDDEN, permisos_empresa.MENSAJE_SIN_PERMISO)
    c = db.query(ComprobantePagoOrden).filter(
        ComprobantePagoOrden.id == comprobante_id, ComprobantePagoOrden.orden_id == orden.id,
    ).with_for_update().first()
    if c is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Comprobante no encontrado")
    if c.estado != EstadoComprobanteOrden.pendiente.value:
        raise _error(status.HTTP_409_CONFLICT, "Ese comprobante ya fue revisado")
    return c


def confirmar(db: Session, orden: Orden, comprobante_id: str, current_user: dict) -> ComprobantePagoOrden:
    # Serializa los recaudos de una misma orden antes de bloquear el comprobante.
    db.query(Orden).filter(Orden.id == orden.id).with_for_update().first()
    c = _por_revisar(db, orden, comprobante_id, current_user)
    c.estado = EstadoComprobanteOrden.confirmado.value
    c.revisado_por = str(current_user["user_id"])
    c.revisado_en = datetime.utcnow()

    from services.comisiones import causar_fracciones_pago_confirmado

    causar_fracciones_pago_confirmado(db, orden, c, str(current_user["user_id"]))
    # Con el anticipo confirmado la orden pasa a ser operación (ORD → OP).
    pasar_a_operacion(db, orden)

    from services.notificacion_service import notificar

    hito = db.query(HitoPagoOrden).filter(HitoPagoOrden.id == c.hito_pago_id).first() if c.hito_pago_id else None
    que = f"el pago «{hito.nombre}»" if hito else "el pago"
    producto = _producto(db, orden)
    notificar(
        db,
        usuario_id=orden.solicitante_id,
        tipo="orden",
        titulo="La empresa confirmó tu pago",
        mensaje=(
            f"La empresa confirmó {que} de tu operación{f' de {producto}' if producto else ''} "
            f"({codigo(orden)}). Te avisaremos de cada cambio de etapa."
        ),
        data={"orden_id": orden.id, "comprobante_id": c.id, "evento": "pago_orden_confirmado"},
        enlace_relativo="/ordenes",
    )
    db.flush()
    estado = estado_pago(
        db.query(HitoPagoOrden).filter(HitoPagoOrden.orden_id == orden.id).order_by(HitoPagoOrden.numero).all(),
        db.query(ComprobantePagoOrden).filter(ComprobantePagoOrden.orden_id == orden.id).all(),
    )["texto"]
    _nota_en_chat(
        db, orden, current_user["user_id"],
        f"La empresa confirmó {que}. Pagos: {estado}.",
        "pago_orden_confirmado", {"comprobante_id": c.id},
    )
    return c


def rechazar(db: Session, orden: Orden, comprobante_id: str, current_user: dict, motivo: str) -> ComprobantePagoOrden:
    c = _por_revisar(db, orden, comprobante_id, current_user)
    c.estado = EstadoComprobanteOrden.rechazado.value
    c.motivo_rechazo = motivo.strip()[:300]
    c.revisado_por = str(current_user["user_id"])
    c.revisado_en = datetime.utcnow()

    from services.notificacion_service import notificar

    notificar(
        db,
        usuario_id=orden.solicitante_id,
        tipo="orden",
        titulo="Revisa el comprobante de pago",
        mensaje=(
            f"La empresa no pudo confirmar el pago de la operación {codigo(orden)}: {c.motivo_rechazo} "
            "Sube un nuevo comprobante desde la operación."
        ),
        data={"orden_id": orden.id, "comprobante_id": c.id, "evento": "pago_orden_rechazado"},
        enlace_relativo="/ordenes",
    )
    _nota_en_chat(
        db, orden, current_user["user_id"],
        f"La empresa no pudo confirmar el comprobante de pago: {c.motivo_rechazo}",
        "pago_orden_rechazado", {"comprobante_id": c.id},
    )
    return c
