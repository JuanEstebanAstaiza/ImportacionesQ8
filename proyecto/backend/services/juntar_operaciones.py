"""Juntar operaciones (bloque 1, punto 7, fase 6).

La importadora propone juntar operaciones aceptadas del mismo comprador antes del
anticipo; el comprador confirma. La operación más antigua es la base: recibe como
referencias extra las líneas de las demás (su propuesta, sus pagos y su comisión
salen de la suma). Las demás quedan canceladas con `unida_a_orden_id`, así sus
solicitudes siguen enlazadas a la operación que quedó.

El precio de cada línea se conserva exacto: la línea principal de otra operación
pasa a ser una referencia con su precio por unidad sin IVA (la suma de sus
líneas), y el IVA por unidad se redondea igual que antes. Por eso se exige el
mismo IVA en todas.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.comision import ComisionOrden, FraccionComision
from models.cotizacion import Cotizacion
from models.orden import (
    ComprobantePagoOrden, EstadoComprobanteOrden, EstadoOrden, HistorialEstadosOrden, HitoPagoOrden, Orden,
    UnionOperacion,
)
from models.usuario import Usuario
from services import formulario_propuesta as fp
from services.pagos_orden import codigo

MAXIMO_LINEAS = fp.REFERENCIAS_EXTRA_MAXIMAS + 1
PENDIENTE, CONFIRMADA, RECHAZADA, RETIRADA = "pendiente", "confirmada", "rechazada", "retirada"

MENSAJE_POCAS = "Elige al menos dos operaciones para juntar."
MENSAJE_OTRO_COMPRADOR = "Solo se juntan operaciones del mismo comprador."
MENSAJE_ANTICIPO = "{codigo} ya tiene el anticipo pagado. Solo se juntan propuestas sin anticipo."
MENSAJE_PAGO_EN_REVISION = "{codigo} tiene un pago en revisión. Resuélvelo antes de juntar."
MENSAJE_ANTERIOR = "{codigo} es de una propuesta anterior al precio en bodega y no se puede juntar."
MENSAJE_DISPUTA = "{codigo} tiene una disputa abierta."
MENSAJE_NO_ACTIVA = "{codigo} ya no está activa."
MENSAJE_EN_OTRA = "{codigo} ya está en otra propuesta para juntar."
MENSAJE_IVA = "{codigo} tiene otro IVA. Solo se juntan propuestas con el mismo IVA."
MENSAJE_CIUDAD = "{codigo} llega a otra ciudad. Solo se juntan operaciones que llegan a la misma bodega."
MENSAJE_MAXIMO = f"Una operación lleva hasta {MAXIMO_LINEAS} referencias. Junta menos operaciones."
MENSAJE_NO_PENDIENTE = "Esta propuesta para juntar ya no está pendiente."


def _error(codigo_http: int, mensaje: str) -> HTTPException:
    return HTTPException(status_code=codigo_http, detail=mensaje)


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def codigo_solicitud(cotizacion_id: str) -> str:
    return f"COT-{str(cotizacion_id)[:8].upper()}"


def _estado(orden: Orden) -> str:
    return orden.estado.value if hasattr(orden.estado, "value") else str(orden.estado)


def _datos(orden: Orden) -> Optional[dict]:
    datos = fp.leer(orden.condiciones_adicionales)
    return datos if datos and (datos.get("formulario") or {}).get("lineas") else None


def _en_otra_union(db: Session, orden: Orden, salvo: Optional[str]) -> bool:
    for union in db.query(UnionOperacion).filter(
        UnionOperacion.importador_id == orden.importador_id,
        UnionOperacion.estado == PENDIENTE,
    ).all():
        if union.id != salvo and str(orden.id) in (union.ordenes_ids or []):
            return True
    return False


def por_que_no(db: Session, orden: Orden, salvo_union: Optional[str] = None) -> Optional[str]:
    """Por qué esta operación no se puede juntar, o None si se puede."""
    cod = codigo(orden)
    if orden.unida_a_orden_id or _estado(orden) == EstadoOrden.cancelada.value:
        return MENSAJE_NO_ACTIVA.format(codigo=cod)
    if _estado(orden) != EstadoOrden.cotizacion_aceptada.value:
        return MENSAJE_ANTICIPO.format(codigo=cod)
    estados = {c.estado for c in db.query(ComprobantePagoOrden).filter(ComprobantePagoOrden.orden_id == orden.id)}
    if EstadoComprobanteOrden.confirmado.value in estados:
        return MENSAJE_ANTICIPO.format(codigo=cod)
    if EstadoComprobanteOrden.pendiente.value in estados:
        return MENSAJE_PAGO_EN_REVISION.format(codigo=cod)
    if orden.en_disputa:
        return MENSAJE_DISPUTA.format(codigo=cod)
    if _datos(orden) is None:
        return MENSAJE_ANTERIOR.format(codigo=cod)
    if _en_otra_union(db, orden, salvo_union):
        return MENSAJE_EN_OTRA.format(codigo=cod)
    return None


def _lineas_de(datos: dict) -> int:
    return 1 + sum(1 for r in datos["formulario"].get("referencias") or [] if not r.get("no_la_trabajo"))


def revisar(db: Session, ordenes: List[Orden], salvo_union: Optional[str] = None) -> None:
    """Todas se pueden juntar entre sí, o 409 con la primera razón."""
    if len(ordenes) < 2:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, MENSAJE_POCAS)
    if len({str(o.solicitante_id) for o in ordenes}) != 1:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_OTRO_COMPRADOR)
    for orden in ordenes:
        razon = por_que_no(db, orden, salvo_union)
        if razon:
            raise _error(status.HTTP_409_CONFLICT, razon)
    base = _datos(ordenes[0])["formulario"]
    for orden in ordenes[1:]:
        f = _datos(orden)["formulario"]
        if f.get("iva_pct") != base.get("iva_pct") or ("iva" in f.get("incluye", [])) != ("iva" in base.get("incluye", [])):
            raise _error(status.HTTP_409_CONFLICT, MENSAJE_IVA.format(codigo=codigo(orden)))
        if not fp.misma_ciudad(f.get("ciudad_destino"), base.get("ciudad_destino")):
            raise _error(status.HTTP_409_CONFLICT, MENSAJE_CIUDAD.format(codigo=codigo(orden)))
    if sum(_lineas_de(_datos(o)) for o in ordenes) > MAXIMO_LINEAS:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_MAXIMO)


def ordenadas(ordenes: List[Orden]) -> List[Orden]:
    """La base es la más antigua."""
    return sorted(ordenes, key=lambda o: (o.fecha_creacion or datetime.min, str(o.id)))


def _referencia_de(orden: Orden, datos: dict) -> dict:
    """La línea principal de otra operación como referencia extra, a su mismo precio."""
    f = datos["formulario"]
    cotizacion = orden.cotizacion
    return {
        "ref_id": str(orden.id)[:8],
        "nombre": f.get("nombre_principal") or (cotizacion.nombre_producto if cotizacion else None),
        "no_la_trabajo": False,
        "cantidad": f["cantidad"],
        "cantidad_cotizada": f["cantidad"],
        "precio_unidad": sum(int(v or 0) for v in f["lineas"].values()),
        "unidades_por_caja": f.get("unidades_por_caja"),
        "caja_largo_cm": f.get("caja_largo_cm"),
        "caja_ancho_cm": f.get("caja_ancho_cm"),
        "caja_alto_cm": f.get("caja_alto_cm"),
        "caja_peso_kg": f.get("caja_peso_kg"),
    }


def juntar_datos(ordenes: List[Orden]) -> dict:
    """La propuesta de la base con las líneas de las demás. `ordenes` ya ordenadas."""
    base = ordenadas(ordenes)[0]
    datos_base = _datos(base)
    formulario = dict(datos_base["formulario"])
    formulario["escalones"] = []
    if not formulario.get("nombre_principal") and base.cotizacion is not None:
        formulario["nombre_principal"] = base.cotizacion.nombre_producto
    referencias = [r for r in formulario.get("referencias") or [] if not r.get("no_la_trabajo")]
    dias_min, dias_max = formulario.get("dias_min"), formulario.get("dias_max")
    for orden in ordenadas(ordenes)[1:]:
        datos = _datos(orden)
        referencias.append(_referencia_de(orden, datos))
        referencias.extend(r for r in datos["formulario"].get("referencias") or [] if not r.get("no_la_trabajo"))
        otro = datos["formulario"]
        if otro.get("dias_max") and (not dias_max or otro["dias_max"] > dias_max):
            dias_max = otro["dias_max"]
        if otro.get("dias_min") and (not dias_min or otro["dias_min"] > dias_min):
            dias_min = otro["dias_min"]
    formulario["referencias"] = referencias
    formulario["dias_min"], formulario["dias_max"] = dias_min, dias_max
    f = fp.FormularioPropuesta(**formulario)
    return {
        **datos_base,
        "formulario": fp._guardable(f),
        "totales": fp.calcular(f),
        "empaque": fp.calcular_empaque(f),
        "unidas": [codigo(o) for o in ordenadas(ordenes)[1:]],
    }


def vista_previa(datos: dict) -> dict:
    """Lo que el comprador confirma: las líneas, el total, el anticipo y el plazo."""
    f, t = datos["formulario"], datos["totales"]
    lineas = [{"nombre": f.get("nombre_principal") or "Referencia 1", "cantidad": f["cantidad"],
               "total_cop": t.get("principal_total_cop", t["total_cop"])}]
    por_ref = {r["ref_id"]: r for r in t.get("referencias") or []}
    for r in f.get("referencias") or []:
        if r["ref_id"] in por_ref:
            lineas.append({"nombre": r.get("nombre") or "Referencia", "cantidad": r["cantidad"],
                           "total_cop": por_ref[r["ref_id"]]["total_cop"]})
    anticipo_pct = f.get("anticipo_pct")
    anticipo = None
    if anticipo_pct:
        anticipo = int((Decimal(t["total_cop"]) * Decimal(anticipo_pct) / Decimal(100)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))
    empaque = datos.get("empaque")
    return {
        "lineas": lineas,
        "total_cop": t["total_cop"],
        "anticipo_pct": anticipo_pct,
        "anticipo_cop": anticipo,
        "tiempo": fp.texto_tiempo(f),
        "cajas": empaque.get("cajas") if empaque else None,
        "m3_total": empaque.get("m3_total") if empaque else None,
    }


def _ordenes_de(db: Session, union: UnionOperacion) -> List[Orden]:
    ids = [str(i) for i in union.ordenes_ids or []]
    ordenes = db.query(Orden).filter(Orden.id.in_(ids)).all()
    return ordenadas(ordenes)


def _resumen_orden(orden: Orden) -> dict:
    datos = fp.leer(orden.condiciones_adicionales) or {}
    cotizacion = orden.cotizacion
    return {
        "id": str(orden.id),
        "codigo": codigo(orden),
        "cotizacion_id": str(orden.cotizacion_id),
        "cotizacion_codigo": codigo_solicitud(orden.cotizacion_id),
        "producto": cotizacion.nombre_producto if cotizacion else None,
        "total_cop": (datos.get("totales") or {}).get("total_cop"),
        "fecha": orden.fecha_creacion.isoformat() if orden.fecha_creacion else None,
    }


def a_dict(db: Session, union: UnionOperacion) -> dict:
    ordenes = _ordenes_de(db, union)
    previa = None
    if union.estado == PENDIENTE:
        try:
            previa = vista_previa(juntar_datos(ordenes))
        except Exception:  # una de ellas cambió: el comprador verá el error al confirmar
            previa = None
    from services.permisos_empresa import nombre_visible
    from models.importador import Importador

    empresa = db.query(Importador).filter(Importador.id == union.importador_id).first()
    comprador = db.query(Usuario).filter(Usuario.id == union.solicitante_id).first()
    return {
        "id": union.id,
        "estado": union.estado,
        "orden_base_id": union.orden_base_id,
        "ordenes": [_resumen_orden(o) for o in ordenes],
        "vista_previa": previa,
        "empresa": empresa.nombre_empresa if empresa else None,
        "comprador": nombre_visible(comprador),
        "motivo": union.motivo,
        "fecha_creacion": union.fecha_creacion.isoformat() if union.fecha_creacion else None,
        "respondida_en": union.respondida_en.isoformat() if union.respondida_en else None,
    }


# ── Pantalla de la importadora ───────────────────────────────────────────────

def candidatas(db: Session, importador_id: str) -> List[dict]:
    """Operaciones aceptadas de la empresa, por comprador, con si se pueden juntar y por qué no."""
    ordenes = db.query(Orden).filter(
        Orden.importador_id == importador_id,
        Orden.estado == EstadoOrden.cotizacion_aceptada.value,
        Orden.unida_a_orden_id.is_(None),
    ).order_by(Orden.fecha_creacion).all()
    from services.permisos_empresa import nombre_visible

    grupos: Dict[str, dict] = {}
    for orden in ordenes:
        grupo = grupos.get(str(orden.solicitante_id))
        if grupo is None:
            comprador = db.query(Usuario).filter(Usuario.id == orden.solicitante_id).first()
            grupo = grupos[str(orden.solicitante_id)] = {
                "solicitante_id": str(orden.solicitante_id), "comprador": nombre_visible(comprador), "ordenes": []}
        razon = por_que_no(db, orden)
        grupo["ordenes"].append({**_resumen_orden(orden), "se_puede": razon is None, "motivo": razon})
    return list(grupos.values())


def _avisar(db: Session, usuario_ids: List[str], titulo: str, mensaje: str, enlace: str, union: UnionOperacion) -> None:
    from services.notificacion_service import notificar

    for usuario_id in usuario_ids:
        notificar(db, usuario_id=usuario_id, tipo="union_operacion", titulo=titulo, mensaje=mensaje,
                  data={"union_id": union.id, "orden_id": union.orden_base_id}, enlace_relativo=enlace)


def proponer(db: Session, importador_id: str, orden_ids: List[str], usuario: dict) -> UnionOperacion:
    ids = list(dict.fromkeys(str(i) for i in orden_ids))
    ordenes = db.query(Orden).filter(Orden.id.in_(ids), Orden.importador_id == importador_id).all()
    if len(ordenes) != len(ids):
        raise _error(status.HTTP_404_NOT_FOUND, "Alguna de esas operaciones no es de tu empresa.")
    ordenes = ordenadas(ordenes)
    revisar(db, ordenes)
    juntar_datos(ordenes)  # que el resultado sea válido antes de mostrárselo al comprador
    union = UnionOperacion(
        importador_id=importador_id, solicitante_id=str(ordenes[0].solicitante_id),
        orden_base_id=str(ordenes[0].id), ordenes_ids=[str(o.id) for o in ordenes],
        estado=PENDIENTE, propuesta_por=str(usuario["user_id"]), fecha_creacion=_ahora(),
    )
    db.add(union)
    db.flush()
    from models.importador import Importador

    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    codigos = ", ".join(codigo(o) for o in ordenes)
    _avisar(db, [union.solicitante_id], "Te proponen juntar operaciones",
            f"{empresa.nombre_empresa if empresa else 'La importadora'} propone juntar {codigos} en una sola operación: "
            "un total, un anticipo y un embarque. Revísalo antes de pagar el anticipo.",
            f"/ordenes/{union.orden_base_id}", union)
    return union


def _pendiente(db: Session, union_id: str, bloquear: bool = True) -> UnionOperacion:
    consulta = db.query(UnionOperacion).filter(UnionOperacion.id == union_id)
    union = (consulta.with_for_update() if bloquear else consulta).first()
    if union is None:
        raise _error(status.HTTP_404_NOT_FOUND, "No encontramos esa propuesta para juntar.")
    return union


def de_la_empresa(db: Session, union_id: str, importador_id: str) -> UnionOperacion:
    union = _pendiente(db, union_id)
    if union.importador_id != importador_id:
        raise _error(status.HTTP_404_NOT_FOUND, "No encontramos esa propuesta para juntar.")
    return union


def del_comprador(db: Session, union_id: str, usuario_id: str) -> UnionOperacion:
    union = _pendiente(db, union_id)
    if union.solicitante_id != usuario_id:
        raise _error(status.HTTP_404_NOT_FOUND, "No encontramos esa propuesta para juntar.")
    return union


def retirar(db: Session, union: UnionOperacion, usuario: dict) -> None:
    if union.estado != PENDIENTE:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_NO_PENDIENTE)
    union.estado = RETIRADA
    union.respondida_por = str(usuario["user_id"])
    union.respondida_en = _ahora()


def rechazar(db: Session, union: UnionOperacion, usuario: dict, motivo: Optional[str]) -> None:
    if union.estado != PENDIENTE:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_NO_PENDIENTE)
    union.estado = RECHAZADA
    union.respondida_por = str(usuario["user_id"])
    union.respondida_en = _ahora()
    union.motivo = (motivo or "").strip()[:300] or None
    from services.permisos_empresa import administradores_de

    _avisar(db, [str(u.id) for u in administradores_de(db, union.importador_id)],
            "El comprador prefiere no juntar", "Las operaciones siguen por separado."
            + (f" Motivo: {union.motivo}" if union.motivo else ""), "/empresa/operaciones/juntar", union)


def _reajustar_hitos(db: Session, orden: Orden, total: int) -> None:
    """Los hitos de la base con el total nuevo; mismos porcentajes, mismo reparto."""
    hitos = db.query(HitoPagoOrden).filter(HitoPagoOrden.orden_id == orden.id).order_by(HitoPagoOrden.numero).all()
    if not hitos:
        from services.pagos_orden import crear_hitos_pago_orden

        crear_hitos_pago_orden(db, orden)
        return
    saldo = total
    for i, hito in enumerate(hitos):
        monto = saldo if i == len(hitos) - 1 else int(
            (Decimal(total) * Decimal(str(hito.porcentaje)) / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        hito.monto_cop = monto
        saldo -= monto


def _recalcular_comision(db: Session, orden: Orden, actor: str) -> None:
    from services import comisiones

    comision = db.query(ComisionOrden).filter(ComisionOrden.orden_id == orden.id).with_for_update().first()
    if comision is None:
        comisiones.registrar_comision_orden(db, orden, actor)
        return
    if db.query(FraccionComision.id).filter(FraccionComision.comision_id == comision.id).first():
        return  # no pasa: antes del anticipo no hay fracciones
    datos = comisiones._datos_orden(orden)
    if datos is None:
        return
    subtotal, _ = datos
    # Los tramos vigentes hoy: el cálculo es de una operación que cambió antes de su primer pago.
    base, detalle = comisiones.calcular_comision(subtotal, comisiones.configuracion_actual(db)["tramos"])
    iva = comisiones._redondear(Decimal(base) * Decimal(comision.iva_porcentaje) / Decimal(100))
    anterior = comision.total_cop
    comision.subtotal_cop, comision.base_comision_cop = subtotal, base
    comision.calculo_detalle = json.dumps(detalle, ensure_ascii=False)
    comision.iva_total_cop, comision.total_cop = iva, base + iva
    comisiones._evento(db, comision_id=comision.id, actor_user_id=actor, tipo="comision_recalculada",
                       datos={"motivo": "operaciones_juntadas", "total_anterior_cop": anterior,
                              "total_cop": comision.total_cop, "subtotal_cop": subtotal})


def confirmar(db: Session, union: UnionOperacion, usuario: dict) -> Orden:
    if union.estado != PENDIENTE:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_NO_PENDIENTE)
    # Se bloquean para que un pago no entre mientras se juntan.
    ids = [str(i) for i in union.ordenes_ids or []]
    ordenes = ordenadas(db.query(Orden).filter(Orden.id.in_(ids)).with_for_update().all())
    if len(ordenes) != len(union.ordenes_ids or []):
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_NO_ACTIVA.format(codigo="Una de las operaciones"))
    revisar(db, ordenes, salvo_union=union.id)
    datos = juntar_datos(ordenes)
    base, otras = ordenes[0], ordenes[1:]
    actor = str(usuario["user_id"])
    ahora = _ahora()

    base.condiciones_adicionales = json.dumps(datos, ensure_ascii=False)
    base.tiempo_estimado_entrega = fp.texto_tiempo(datos["formulario"])
    _reajustar_hitos(db, base, datos["totales"]["total_cop"])
    _recalcular_comision(db, base, actor)

    from services import comisiones
    from services.eventos import evento_pedido

    for orden in otras:
        previo = _estado(orden)
        orden.estado = EstadoOrden.cancelada.value
        orden.unida_a_orden_id = str(base.id)
        orden.fecha_actualizacion = ahora
        db.add(HistorialEstadosOrden(orden_id=orden.id, estado_anterior=previo,
                                     estado_nuevo=EstadoOrden.cancelada.value, fecha_cambio=ahora, usuario_id=actor))
        evento_pedido(db, orden, estado_anterior=previo, estado_nuevo=EstadoOrden.cancelada.value, usuario=usuario)
        comisiones.anular_por_cancelacion(db, orden, actor, motivo="unida_a_otra_operacion")
        # Otra propuesta pendiente con esta operación ya no se puede confirmar.
        for otra in db.query(UnionOperacion).filter(UnionOperacion.estado == PENDIENTE,
                                                    UnionOperacion.id != union.id).all():
            if str(orden.id) in (otra.ordenes_ids or []):
                otra.estado, otra.respondida_en = RETIRADA, ahora

    union.estado = CONFIRMADA
    union.respondida_por = actor
    union.respondida_en = ahora
    from services.permisos_empresa import administradores_de

    _avisar(db, [str(u.id) for u in administradores_de(db, union.importador_id)],
            f"El comprador juntó las operaciones en {codigo(base)}",
            f"{', '.join(codigo(o) for o in otras)} pasaron a {codigo(base)}: un total de "
            f"${datos['totales']['total_cop']:,} COP".replace(",", ".") + " y un solo anticipo.",
            f"/empresa/operaciones/{base.id}", union)
    return base


def pendientes_del_comprador(db: Session, usuario_id: str) -> List[UnionOperacion]:
    return db.query(UnionOperacion).filter(
        UnionOperacion.solicitante_id == usuario_id, UnionOperacion.estado == PENDIENTE,
    ).order_by(UnionOperacion.fecha_creacion.desc()).all()


def de_la_empresa_todas(db: Session, importador_id: str) -> List[UnionOperacion]:
    return db.query(UnionOperacion).filter(UnionOperacion.importador_id == importador_id).order_by(
        UnionOperacion.fecha_creacion.desc()).limit(30).all()


def unidas_a(db: Session, orden_id: str) -> List[dict]:
    """Las operaciones que se juntaron en esta, con su solicitud: «las solicitudes quedan enlazadas»."""
    return [_resumen_orden(o) for o in ordenadas(
        db.query(Orden).filter(Orden.unida_a_orden_id == str(orden_id)).all())]
