"""Comisión de Zarpi a la importadora (paso 11, «Mi cuenta con Zarpi»).

Comisión marginal por tramos sobre el Valor Base (subtotal sin IVA de la
propuesta aceptada). Los tramos y el IVA se editan a mano en el admin; los del
Anexo 1.3 (5 % / 3 % / 2 %) son solo el valor inicial y un acceso rápido.
Cada Operación guarda los tramos con que se calculó: cambiarlos después no
altera lo ya causado.

Se paga en fracciones, en la misma proporción en que la importadora recibe cada
pago del comprador, dentro de los 2 días hábiles siguientes (cl. 10). Una
fracción vencida bloquea confirmar nuevas Conexiones hasta pagarla. Todo el
módulo se apaga desde Admin › Módulos (`comision_importacion`).
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from models.importacion import CambioConfigComision, Comision, EstadoComision, FraccionComision
from services import configuracion, modulos
from utils.dias_habiles import limite_habil

CLAVE_TRAMOS = "comision.tramos"
CLAVE_IVA = "comision.iva_pct"
DIAS_PAGO = 2
DIAS_REVISION = 5

# Anexo 1.3: 5 % de los primeros $20 M, 3 % de $20 M a $100 M, 2 % sobre $100 M.
TRAMOS_ANEXO = [
    {"hasta": 20_000_000, "porcentaje": 5.0},
    {"hasta": 100_000_000, "porcentaje": 3.0},
    {"hasta": None, "porcentaje": 2.0},
]
ACCESOS_RAPIDOS = {
    "anexo_1_3": {"nombre": "Tramos del Anexo 1.3 (5 % · 3 % · 2 %)", "tramos": TRAMOS_ANEXO},
    "plano_3": {"nombre": "3 % sobre todo el valor", "tramos": [{"hasta": None, "porcentaje": 3.0}]},
    "plano_5": {"nombre": "5 % sobre todo el valor", "tramos": [{"hasta": None, "porcentaje": 5.0}]},
}


def activa(db: Session) -> bool:
    return modulos.activo(db, "comision_importacion")


def validar_tramos(tramos: List[dict]) -> List[dict]:
    if not tramos:
        raise ValueError("Define al menos un tramo")
    limpios, anterior = [], 0.0
    for i, tramo in enumerate(tramos):
        pct = float(tramo.get("porcentaje"))
        if not 0 <= pct <= 50:
            raise ValueError("Cada porcentaje debe estar entre 0 y 50")
        hasta = tramo.get("hasta")
        ultimo = i == len(tramos) - 1
        if ultimo:
            if hasta not in (None, "", 0):
                raise ValueError("El último tramo no lleva tope: cubre todo lo que sigue")
            hasta = None
        else:
            hasta = float(hasta)
            if hasta <= anterior:
                raise ValueError("Los topes de los tramos deben ir de menor a mayor")
            anterior = hasta
        limpios.append({"hasta": hasta, "porcentaje": pct})
    return limpios


def configuracion_actual(db: Session) -> dict:
    tramos = TRAMOS_ANEXO
    crudo = configuracion.obtener(db, CLAVE_TRAMOS)
    if crudo:
        try:
            tramos = validar_tramos(json.loads(crudo))
        except (TypeError, ValueError):
            tramos = TRAMOS_ANEXO
    try:
        iva = float(configuracion.obtener(db, CLAVE_IVA) or 19)
    except (TypeError, ValueError):
        iva = 19.0
    return {"tramos": tramos, "iva_pct": iva}


def guardar_configuracion(db: Session, tramos: List[dict], iva_pct: float, usuario_id: str,
                          nota: Optional[str] = None) -> dict:
    limpios = validar_tramos(tramos)
    if not 0 <= float(iva_pct) <= 30:
        raise ValueError("El IVA debe estar entre 0 y 30 %")
    configuracion.guardar(db, CLAVE_TRAMOS, json.dumps(limpios), usuario_id)
    configuracion.guardar(db, CLAVE_IVA, str(float(iva_pct)), usuario_id)
    db.add(CambioConfigComision(tramos=limpios, iva_pct=float(iva_pct), usuario_id=usuario_id,
                                nota=(nota or "").strip()[:255] or None))
    return {"tramos": limpios, "iva_pct": float(iva_pct)}


def calcular(valor_base: float, tramos: List[dict]) -> dict:
    """Comisión marginal: cada tramo cobra su porcentaje solo sobre la parte del
    valor que cae dentro de él. Redondeo al peso en cada tramo."""
    detalle, desde, total = [], 0.0, 0
    for tramo in tramos:
        hasta = tramo["hasta"]
        tope = valor_base if hasta is None else min(valor_base, float(hasta))
        base = max(0.0, tope - desde)
        if base > 0:
            valor = round(base * float(tramo["porcentaje"]) / 100)
            detalle.append({"desde": desde, "hasta": hasta, "porcentaje": tramo["porcentaje"],
                            "base": round(base), "valor": valor})
            total += valor
        if hasta is None or valor_base <= float(hasta):
            break
        desde = float(hasta)
    return {"comision_cop": total, "detalle": detalle}


def repartir(comision_cop: float, porcentajes: List[float]) -> List[int]:
    """Fracciones en la proporción de cada pago; la última absorbe el redondeo."""
    montos = [round(comision_cop * p / 100) for p in porcentajes[:-1]]
    montos.append(round(comision_cop) - sum(montos))
    return montos


def causar(db: Session, orden, hitos: List) -> Optional[Comision]:
    """Crea la comisión de una Operación al confirmarse la Conexión. No hace commit."""
    if not activa(db) or orden.subtotal_cop is None:
        return None
    existente = db.query(Comision).filter(Comision.orden_id == orden.id).first()
    if existente:
        return existente
    conf = configuracion_actual(db)
    calculo = calcular(float(orden.subtotal_cop), conf["tramos"])
    comision = Comision(
        orden_id=orden.id, importador_id=orden.importador_id, valor_base_cop=float(orden.subtotal_cop),
        tramos=conf["tramos"], detalle=calculo["detalle"], comision_cop=float(calculo["comision_cop"]),
        iva_pct=conf["iva_pct"], estado=EstadoComision.PENDIENTE,
    )
    db.add(comision)
    db.flush()
    montos = repartir(calculo["comision_cop"], [h.porcentaje for h in hitos])
    for hito, monto in zip(hitos, montos):
        db.add(FraccionComision(
            comision_id=comision.id, hito_id=hito.id, numero=hito.numero, nombre=hito.nombre,
            porcentaje=hito.porcentaje, monto_cop=float(monto),
        ))
    return comision


def al_confirmar_pago(db: Session, hito, ahora: Optional[datetime] = None) -> None:
    """El comprador confirmó un pago: su fracción queda por pagar con 2 días hábiles."""
    fraccion = db.query(FraccionComision).filter(FraccionComision.hito_id == hito.id).first()
    if fraccion and fraccion.estado == "por_causar":
        fraccion.estado = "por_pagar"
        fraccion.vence_en = limite_habil(ahora or datetime.utcnow(), DIAS_PAGO)


def actualizar_estado(db: Session, comision: Comision, ahora: Optional[datetime] = None) -> None:
    """Recalcula el estado general (al leer). No hace commit."""
    ahora = ahora or datetime.utcnow()
    fracciones = db.query(FraccionComision).filter(FraccionComision.comision_id == comision.id).all()
    if comision.estado == EstadoComision.EN_REVISION:
        if comision.limite_revision_en and ahora > comision.limite_revision_en:
            comision.estado = EstadoComision.PENDIENTE  # el equipo no respondió a tiempo: vuelve a correr
        else:
            return
    if fracciones and all(f.estado == "pagada" for f in fracciones):
        comision.estado = EstadoComision.PAGADA
    elif any(f.estado == "por_pagar" and f.vence_en and ahora > f.vence_en for f in fracciones):
        comision.estado = EstadoComision.VENCIDA
    else:
        comision.estado = EstadoComision.PENDIENTE


def bloquea_conexiones(db: Session, importador_id: str, ahora: Optional[datetime] = None) -> bool:
    if not activa(db):
        return False
    ahora = ahora or datetime.utcnow()
    for comision in db.query(Comision).filter(
        Comision.importador_id == importador_id,
        Comision.estado.in_((EstadoComision.PENDIENTE, EstadoComision.VENCIDA)),
    ).all():
        actualizar_estado(db, comision, ahora)
        if comision.estado == EstadoComision.VENCIDA:
            return True
    return False


def vista(db: Session, comision: Comision, ahora: Optional[datetime] = None) -> Dict:
    from models.orden import Orden
    from models.cotizacion import Cotizacion

    actualizar_estado(db, comision, ahora)
    orden = db.query(Orden).filter(Orden.id == comision.orden_id).first()
    producto = None
    if orden:
        producto = db.query(Cotizacion.nombre_producto).filter(Cotizacion.id == orden.cotizacion_id).scalar()
    fracciones = (db.query(FraccionComision).filter(FraccionComision.comision_id == comision.id)
                  .order_by(FraccionComision.numero).all())
    return {
        "id": comision.id,
        "orden_id": comision.orden_id,
        "codigo_operacion": codigo_operacion(comision.orden_id),
        "producto": producto,
        "valor_base_cop": comision.valor_base_cop,
        "tramos": comision.tramos,
        "detalle": comision.detalle,
        "comision_cop": comision.comision_cop,
        "iva_pct": comision.iva_pct,
        "iva_cop": round(comision.comision_cop * comision.iva_pct / 100),
        "estado": comision.estado,
        "objecion": comision.objecion,
        "limite_revision_en": comision.limite_revision_en,
        "fecha_creacion": comision.fecha_creacion,
        "fracciones": [{
            "id": f.id, "numero": f.numero, "nombre": f.nombre, "porcentaje": f.porcentaje,
            "monto_cop": f.monto_cop, "estado": f.estado, "vence_en": f.vence_en, "pagada_en": f.pagada_en,
            "vencida": bool(f.estado == "por_pagar" and f.vence_en and (ahora or datetime.utcnow()) > f.vence_en),
        } for f in fracciones],
    }


def objetar(db: Session, comision: Comision, motivo: str, soporte_url: Optional[str],
            ahora: Optional[datetime] = None) -> None:
    ahora = ahora or datetime.utcnow()
    if comision.estado == EstadoComision.PAGADA:
        raise ValueError("Esta comisión ya está pagada")
    comision.estado = EstadoComision.EN_REVISION
    comision.objecion = motivo.strip()
    comision.objecion_soporte_url = soporte_url
    comision.objetada_en = ahora
    comision.limite_revision_en = limite_habil(ahora, DIAS_REVISION)


def marcar_fraccion_pagada(db: Session, fraccion: FraccionComision, usuario_id: str,
                           ahora: Optional[datetime] = None) -> None:
    fraccion.estado = "pagada"
    fraccion.pagada_en = ahora or datetime.utcnow()
    fraccion.marcada_por = usuario_id


def resolver_objecion(db: Session, comision: Comision, *, nuevo_valor: Optional[float] = None) -> None:
    """El equipo cierra la revisión: con un valor nuevo (se reparten de nuevo las
    fracciones no pagadas) o confirmando el que había."""
    if nuevo_valor is not None:
        fracciones = db.query(FraccionComision).filter(FraccionComision.comision_id == comision.id).all()
        pagado = sum(f.monto_cop for f in fracciones if f.estado == "pagada")
        pendientes = [f for f in fracciones if f.estado != "pagada"]
        restante = max(0.0, float(nuevo_valor) - pagado)
        if pendientes:
            suma_pct = sum(f.porcentaje for f in pendientes) or 1
            montos = repartir(restante, [f.porcentaje * 100 / suma_pct for f in pendientes])
            for f, m in zip(pendientes, montos):
                f.monto_cop = float(m)
        comision.comision_cop = float(nuevo_valor)
    comision.estado = EstadoComision.PENDIENTE
    comision.limite_revision_en = None


def codigo_operacion(orden_id: str) -> str:
    return "OP-" + str(orden_id).replace("-", "")[:8].upper()
