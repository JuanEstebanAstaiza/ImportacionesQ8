"""Operación (paso 10, pantalla O1): etapas con soporte, pagos por hitos y cierre.

Los dos lados ven lo mismo: cuánto vale (en pesos, con el IVA explícito), en
qué etapa va, qué soporte se subió y qué pago está habilitado. Zarpi no mueve
dinero: la importadora registra cada pago recibido con su comprobante y el
comprador lo confirma u observa.

Una Operación del flujo nuevo es la que tiene hitos de pago. Las órdenes
anteriores siguen con su pago único (`services/pagos_orden.py`).
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from models.importacion import EstadoHito, HitoPagoOperacion
from models.orden import DocumentoOrden, EstadoOrden

O = EstadoOrden

# Una sola lista de etapas, con los mismos nombres en la línea de tiempo, el
# historial, los correos y el panel de la importadora.
ETAPAS = [
    (O.cotizacion_aceptada.value, "Conexión abierta"),
    (O.anticipo_pagado.value, "Anticipo pagado"),
    (O.en_produccion.value, "En producción"),
    (O.transito_internacional.value, "En tránsito"),
    (O.aduana_nacionalizacion.value, "En aduana"),
    (O.bodega_local.value, "En bodega / En ruta"),
    (O.entregado.value, "Entregado"),
    (O.cerrada.value, "Cerrada"),
]
ETIQUETAS = dict(ETAPAS)
ORDEN_ETAPAS = [e for e, _ in ETAPAS]
TRANSICIONES = {a: [b] for a, b in zip(ORDEN_ETAPAS, ORDEN_ETAPAS[1:])}

# Tipos de soporte y qué exige cada etapa para marcarse.
TIPOS_SOPORTE = {
    "orden_proveedor": "Orden al proveedor (sin precios)",
    "foto_produccion": "Fotos o video de producción",
    "guia_embarque": "BL o guía aérea",
    "lista_empaque": "Lista de empaque",
    "declaracion_importacion": "Declaración de importación con levante",
    "aviso_arribo": "Aviso de arribo o despacho",
    "acta_entrega": "Acta de entrega firmada",
    "foto_entrega": "Fotos de la entrega",
    "factura_electronica": "Factura electrónica por el total",
    "certificacion": "Declaración o certificación",
    "otro": "Otro documento",
}
SOPORTE_REQUERIDO = {
    O.anticipo_pagado.value: ["orden_proveedor"],
    O.en_produccion.value: ["foto_produccion"],
    O.transito_internacional.value: ["guia_embarque", "lista_empaque"],
    O.aduana_nacionalizacion.value: ["declaracion_importacion"],
    O.bodega_local.value: ["aviso_arribo"],
    O.entregado.value: ["acta_entrega", "foto_entrega"],
    O.cerrada.value: ["factura_electronica"],
}
# Al llegar a la etapa se habilita el pago de ese momento.
HABILITA_PAGO = {O.transito_internacional.value: "embarque", O.bodega_local.value: "entrega"}


def _estado(valor) -> str:
    return getattr(valor, "value", valor)


def es_nueva(db: Session, orden) -> bool:
    return db.query(HitoPagoOperacion.id).filter(HitoPagoOperacion.orden_id == orden.id).first() is not None


def hitos_de(db: Session, orden_id: str) -> List[HitoPagoOperacion]:
    return (db.query(HitoPagoOperacion).filter(HitoPagoOperacion.orden_id == orden_id)
            .order_by(HitoPagoOperacion.numero).all())


def crear_hitos(db: Session, orden, hitos_propuesta: List[dict], total_cop: float) -> List[HitoPagoOperacion]:
    """Hitos de la Operación a partir de los pagos por etapas de la propuesta.
    El de «al confirmar» queda habilitado de una vez. No hace commit."""
    porcentajes = [float(h["porcentaje"]) for h in hitos_propuesta]
    montos = [round(total_cop * p / 100) for p in porcentajes[:-1]]
    montos.append(round(total_cop) - sum(montos))
    creados = []
    for numero, (hito, monto) in enumerate(zip(hitos_propuesta, montos), start=1):
        momento = hito["momento"]
        creado = HitoPagoOperacion(
            orden_id=orden.id, numero=numero, nombre=hito["nombre"][:60], porcentaje=float(hito["porcentaje"]),
            monto_cop=float(monto), momento=momento,
            estado=EstadoHito.PENDIENTE if momento == "conexion" else EstadoHito.BLOQUEADO,
        )
        db.add(creado)
        creados.append(creado)
    db.flush()
    return creados


def soportes_de(db: Session, orden_id: str) -> List[DocumentoOrden]:
    return db.query(DocumentoOrden).filter(DocumentoOrden.orden_id == orden_id).all()


def faltantes_para(db: Session, orden, etapa: str) -> List[str]:
    """Qué falta para marcar `etapa`: soportes y pagos que la condicionan."""
    tipos = {d.tipo for d in soportes_de(db, orden.id)}
    faltan = [TIPOS_SOPORTE[t] for t in SOPORTE_REQUERIDO.get(etapa, []) if t not in tipos]
    hitos = hitos_de(db, orden.id)
    if etapa == O.anticipo_pagado.value:
        primero = next((h for h in hitos if h.momento == "conexion"), None)
        if primero and primero.estado != EstadoHito.CONFIRMADO:
            faltan.append(f"Que el comprador confirme el pago «{primero.nombre}»")
    if etapa == O.cerrada.value:
        sin_confirmar = [h.nombre for h in hitos if h.estado != EstadoHito.CONFIRMADO]
        if sin_confirmar:
            faltan.append("Que el comprador confirme todos los pagos (" + ", ".join(sin_confirmar) + ")")
    return faltan


def validar_transicion(db: Session, orden, nueva: str) -> Optional[str]:
    """Mensaje de error, o None si se puede pasar a `nueva`."""
    actual = _estado(orden.estado)
    if nueva not in TRANSICIONES.get(actual, []):
        siguiente = TRANSICIONES.get(actual, [])
        return (f"La siguiente etapa es «{ETIQUETAS.get(siguiente[0], siguiente[0])}»" if siguiente
                else "Esta Operación ya está cerrada")
    faltan = faltantes_para(db, orden, nueva)
    if faltan:
        return f"Para marcar «{ETIQUETAS[nueva]}» falta: " + "; ".join(faltan)
    return None


def al_cambiar_etapa(db: Session, orden, nueva: str, ahora: Optional[datetime] = None) -> List[HitoPagoOperacion]:
    """Efectos de llegar a una etapa: habilitar el pago que corresponde y cerrar.
    Devuelve los hitos que se habilitaron (para avisar al comprador)."""
    ahora = ahora or datetime.utcnow()
    habilitados = []
    momento = HABILITA_PAGO.get(nueva)
    if momento:
        for hito in hitos_de(db, orden.id):
            if hito.momento == momento and hito.estado == EstadoHito.BLOQUEADO:
                hito.estado = EstadoHito.PENDIENTE
                habilitados.append(hito)
    if nueva == O.cerrada.value:
        orden.cerrada_en = ahora
    return habilitados


def registrar_pago(db: Session, hito: HitoPagoOperacion, *, usuario_id: str, comprobante_url: str,
                   nota: Optional[str], ahora: Optional[datetime] = None) -> None:
    if hito.estado not in (EstadoHito.PENDIENTE, EstadoHito.OBSERVADO):
        raise ValueError("Este pago no está habilitado para registrarse" if hito.estado == EstadoHito.BLOQUEADO
                         else "Este pago ya fue registrado")
    hito.estado = EstadoHito.REGISTRADO
    hito.comprobante_url = comprobante_url
    hito.nota = (nota or "").strip()[:500] or None
    hito.observacion = None
    hito.registrado_por = usuario_id
    hito.registrado_en = ahora or datetime.utcnow()


def confirmar_pago(db: Session, hito: HitoPagoOperacion, *, usuario_id: str, confirmar: bool,
                   observacion: Optional[str], ahora: Optional[datetime] = None) -> None:
    from importacion import comision

    if hito.estado != EstadoHito.REGISTRADO:
        raise ValueError("La importadora todavía no registra este pago")
    ahora = ahora or datetime.utcnow()
    if confirmar:
        hito.estado = EstadoHito.CONFIRMADO
        hito.confirmado_por = usuario_id
        hito.confirmado_en = ahora
        comision.al_confirmar_pago(db, hito, ahora)
    else:
        texto = (observacion or "").strip()
        if len(texto) < 5:
            raise ValueError("Cuéntale a la importadora qué está mal con este pago")
        hito.estado = EstadoHito.OBSERVADO
        hito.observacion = texto[:500]


def etiqueta_pago(hito: HitoPagoOperacion) -> str:
    """«Anticipo confirmado» y no «Pago confirmado» cuando es un pago parcial."""
    estados = {
        EstadoHito.BLOQUEADO: "por habilitar", EstadoHito.PENDIENTE: "pendiente",
        EstadoHito.REGISTRADO: "registrado, por confirmar", EstadoHito.CONFIRMADO: "confirmado",
        EstadoHito.OBSERVADO: "observado",
    }
    return f"{hito.nombre} {estados.get(hito.estado, hito.estado)}"


def vista(db: Session, orden, *, es_comprador: bool) -> Dict:
    from importacion.comision import codigo_operacion
    from models.cotizacion import Cotizacion
    from models.orden import HistorialEstadosOrden

    hitos = hitos_de(db, orden.id)
    total = float(orden.total_cop or 0)
    pagado = sum(h.monto_cop for h in hitos if h.estado == EstadoHito.CONFIRMADO)
    cotizacion = db.query(Cotizacion).filter(Cotizacion.id == orden.cotizacion_id).first()
    actual = _estado(orden.estado)
    siguiente = (TRANSICIONES.get(actual) or [None])[0]
    historial = (db.query(HistorialEstadosOrden).filter(HistorialEstadosOrden.orden_id == orden.id)
                 .order_by(HistorialEstadosOrden.fecha_cambio).all())
    cantidad = float(orden.cantidad or (cotizacion.cantidad_minima if cotizacion else 0) or 0)
    return {
        "id": orden.id,
        "codigo": codigo_operacion(orden.id),
        "cotizacion_id": orden.cotizacion_id,
        "producto": cotizacion.nombre_producto if cotizacion else None,
        "estado": actual,
        "etapa": ETIQUETAS.get(actual, actual),
        "etapas": [{"estado": e, "nombre": n,
                    "fecha": next((h.fecha_cambio for h in historial if h.estado_nuevo == e), None)}
                   for e, n in ETAPAS],
        "siguiente": {"estado": siguiente, "nombre": ETIQUETAS[siguiente],
                      "falta": faltantes_para(db, orden, siguiente)} if siguiente else None,
        "moneda": "COP",
        "cantidad": cantidad,
        "subtotal_cop": orden.subtotal_cop,
        "iva_cop": orden.iva_cop,
        "total_cop": orden.total_cop,
        "unitario_mas_iva_cop": round(orden.subtotal_cop / cantidad) if orden.subtotal_cop and cantidad else None,
        "unitario_con_iva_cop": round(orden.total_cop / cantidad) if orden.total_cop and cantidad else None,
        "propuesta_version": orden.propuesta_version,
        "pagado_cop": pagado,
        "avance_pago_pct": round(pagado * 100 / total, 1) if total else 0,
        "hitos": [{
            "id": h.id, "numero": h.numero, "nombre": h.nombre, "porcentaje": h.porcentaje,
            "monto_cop": h.monto_cop, "momento": h.momento, "estado": h.estado, "etiqueta": etiqueta_pago(h),
            "comprobante_url": h.comprobante_url, "nota": h.nota, "observacion": h.observacion,
            "registrado_en": h.registrado_en, "confirmado_en": h.confirmado_en,
        } for h in hitos],
        "soportes": [{
            "id": d.id, "tipo": d.tipo, "tipo_nombre": TIPOS_SOPORTE.get(d.tipo, d.tipo), "etapa": d.etapa,
            "nombre": d.nombre, "url": d.url, "fecha": d.fecha_subida,
        } for d in soportes_de(db, orden.id)],
        "tipos_soporte": TIPOS_SOPORTE,
        "soporte_requerido": SOPORTE_REQUERIDO,
        "cerrada_en": orden.cerrada_en,
        "pide_calificacion": actual in (O.entregado.value, O.cerrada.value) and es_comprador,
    }
