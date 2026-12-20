import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.comision import CambioConfigComision, ComisionOrden, EventoComision, FraccionComision, ObjecionComision
from models.documental import Archivo
from services import parametros_importacion
from models.orden import ComprobantePagoOrden, EstadoComprobanteOrden, Orden
from utils.dias_habiles import fin_dias_habiles

logger = logging.getLogger("importacionesq8")

IVA_PORCENTAJE = Decimal("19.00")

# Tramos editables desde Admin › Comisiones. Cada tramo cobra su tasa solo sobre
# la parte del subtotal que cae dentro de él; el último no lleva tope. Los del
# Anexo 1.3 (5 % hasta $20 M, 3 % hasta $100 M, 2 % sobre $100 M) son el valor
# inicial y uno de los accesos rápidos, no una constante del código.
CLAVE_TRAMOS = "comisiones.tramos"
CLAVE_IVA = "comisiones.iva_pct"
# Cuenta de Zarpi a la que la importadora paga su comisión (la edita el admin).
CLAVE_CUENTA_PAGO = "comisiones.cuenta_pago"
TIPOS_CUENTA_PAGO = {"ahorros", "corriente"}
MAX_TRAMOS = 10
# Con cuántos días de anticipación avisa el panel de la importadora.
DIAS_AVISO_VENCIMIENTO = 3
TASA_MAXIMA = Decimal("50")
IVA_MAXIMO = Decimal("30")
TRAMOS_POR_DEFECTO = [
    {"hasta_cop": 20_000_000, "tasa_pct": 5},
    {"hasta_cop": 100_000_000, "tasa_pct": 3},
    {"hasta_cop": None, "tasa_pct": 2},
]
ACCESOS_RAPIDOS = [
    {"clave": "anexo_1_3", "nombre": "Tramos del Anexo 1.3 (5 % · 3 % · 2 %)", "tramos": TRAMOS_POR_DEFECTO},
    {"clave": "plano_3", "nombre": "3 % sobre todo el valor", "tramos": [{"hasta_cop": None, "tasa_pct": 3}]},
    {"clave": "plano_5", "nombre": "5 % sobre todo el valor", "tramos": [{"hasta_cop": None, "tasa_pct": 5}]},
]
ESTADO_FACTURA_PENDIENTE = "pendiente_revision_juridica"
ESTADO_FRACCION_PENDIENTE = "pendiente"
ESTADO_FRACCION_PAGADA = "pagada"
# La operación se canceló (recreación aprobada): la fracción no se cobra.
ESTADO_FRACCION_ANULADA = "anulada"
ESTADO_OBJECION_PENDIENTE = "pendiente"
ESTADO_OBJECION_RESUELTA = "resuelta"


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _redondear(valor: Decimal) -> int:
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _numero(valor: Decimal):
    """Una tasa como número JSON: 5 y no 5.0, 2.5 si lleva decimales."""
    return int(valor) if valor == valor.to_integral_value() else float(valor)


def _cifra(valor: int) -> str:
    return f"{valor // 1_000_000}_millones" if valor % 1_000_000 == 0 else f"{valor}_cop"


def _etiqueta_tramo(desde: int, hasta: Optional[int]) -> str:
    if hasta is None:
        return "todo_el_valor" if desde == 0 else f"excedente_{_cifra(desde)}"
    if desde == 0:
        return f"hasta_{_cifra(hasta)}"
    if desde % 1_000_000 == 0 and hasta % 1_000_000 == 0:
        return f"entre_{desde // 1_000_000}_y_{hasta // 1_000_000}_millones"
    return f"entre_{desde}_y_{hasta}_cop"


def validar_tramos(tramos: list) -> list[dict]:
    """Normaliza los tramos: topes enteros crecientes, el último sin tope, tasas de 0 a 50 %."""
    if not isinstance(tramos, list) or not tramos:
        raise ValueError("Define al menos un tramo.")
    if len(tramos) > MAX_TRAMOS:
        raise ValueError(f"Puedes definir hasta {MAX_TRAMOS} tramos.")
    limpios = []
    anterior = 0
    for indice, tramo in enumerate(tramos):
        if not isinstance(tramo, dict):
            raise ValueError("Cada tramo necesita tope y tasa.")
        try:
            tasa = Decimal(str(tramo.get("tasa_pct")))
        except Exception:
            raise ValueError("Cada tramo necesita una tasa numérica.")
        if not tasa.is_finite() or tasa < 0 or tasa > TASA_MAXIMA:
            raise ValueError("Cada tasa debe estar entre 0 y 50 %.")
        hasta = tramo.get("hasta_cop")
        if indice == len(tramos) - 1:
            if hasta not in (None, "", 0):
                raise ValueError("El último tramo no lleva tope: cubre todo lo que sigue.")
            hasta = None
        else:
            if isinstance(hasta, bool) or not isinstance(hasta, int) or hasta <= anterior:
                raise ValueError("Los topes de los tramos deben ser enteros e ir de menor a mayor.")
            anterior = hasta
        limpios.append({"hasta_cop": hasta, "tasa_pct": _numero(tasa.quantize(Decimal("0.01")))})
    return limpios


def _validar_iva(iva_pct) -> Decimal:
    try:
        iva = Decimal(str(iva_pct)).quantize(Decimal("0.01"))
    except Exception:
        raise ValueError("El IVA debe ser un número.")
    if not iva.is_finite() or iva < 0 or iva > IVA_MAXIMO:
        raise ValueError("El IVA debe estar entre 0 y 30 %.")
    return iva


def configuracion_actual(db: Session) -> dict:
    """Tramos e IVA vigentes. Un valor guardado ilegible vuelve al del Anexo 1.3."""
    from services import configuracion

    tramos = TRAMOS_POR_DEFECTO
    crudo = configuracion.obtener(db, CLAVE_TRAMOS)
    if crudo:
        try:
            tramos = validar_tramos(json.loads(crudo))
        except (TypeError, ValueError):
            logger.warning("Configuración de tramos de comisión ilegible; se usan los del Anexo 1.3.")
    try:
        iva = _validar_iva(configuracion.obtener(db, CLAVE_IVA) or IVA_PORCENTAJE)
    except ValueError:
        iva = IVA_PORCENTAJE
    return {"tramos": [dict(t) for t in tramos], "iva_pct": _numero(iva)}


def guardar_configuracion(
    db: Session, tramos: list, iva_pct, usuario_id: str, nota: Optional[str] = None,
) -> dict:
    """Guarda tramos e IVA y deja el cambio en la bitácora. No hace commit.

    Solo afecta las comisiones que se causen después: cada comisión guarda su cálculo.
    """
    from services import configuracion

    limpios = validar_tramos(tramos)
    iva = _validar_iva(iva_pct)
    anterior = configuracion_actual(db)
    configuracion.guardar(db, CLAVE_TRAMOS, json.dumps(limpios), str(usuario_id))
    configuracion.guardar(db, CLAVE_IVA, str(iva), str(usuario_id))
    db.add(CambioConfigComision(
        id=str(uuid4()),
        tramos=json.dumps(limpios),
        iva_porcentaje=iva,
        tramos_anteriores=json.dumps(anterior["tramos"]),
        iva_porcentaje_anterior=Decimal(str(anterior["iva_pct"])),
        usuario_id=str(usuario_id),
        nota=(nota or "").strip()[:255] or None,
        fecha=_ahora_utc(),
    ))
    return {"tramos": limpios, "iva_pct": _numero(iva)}


def historial_configuracion(db: Session, limite: int = 50) -> list[dict]:
    from models.usuario import Usuario

    filas = db.query(CambioConfigComision).order_by(CambioConfigComision.fecha.desc()).limit(limite).all()
    nombres = dict(db.query(Usuario.id, Usuario.nombre).filter(
        Usuario.id.in_({fila.usuario_id for fila in filas})
    ).all()) if filas else {}
    return [{
        "id": fila.id,
        "fecha": fila.fecha.isoformat(),
        "usuario_id": fila.usuario_id,
        "usuario_nombre": nombres.get(fila.usuario_id),
        "tramos": json.loads(fila.tramos),
        "iva_pct": _numero(Decimal(fila.iva_porcentaje)),
        "tramos_anteriores": json.loads(fila.tramos_anteriores) if fila.tramos_anteriores else None,
        "iva_pct_anterior": (_numero(Decimal(fila.iva_porcentaje_anterior))
                             if fila.iva_porcentaje_anterior is not None else None),
        "nota": fila.nota,
    } for fila in filas]


def calcular_comision(subtotal_cop: int, tramos: Optional[list] = None) -> tuple[int, list[dict]]:
    """Comisión marginal por tramos sobre el subtotal sin IVA, redondeada al peso en cada tramo.

    Sin `tramos` usa los del Anexo 1.3; quien causa una comisión pasa los vigentes.
    """
    if isinstance(subtotal_cop, bool) or not isinstance(subtotal_cop, int) or subtotal_cop < 0:
        raise ValueError("El subtotal debe ser un entero no negativo en COP.")
    tramos = validar_tramos(TRAMOS_POR_DEFECTO if tramos is None else tramos)

    detalle = []
    total = 0
    desde = 0
    for tramo in tramos:
        hasta = tramo["hasta_cop"]
        tasa = Decimal(str(tramo["tasa_pct"]))
        tope = subtotal_cop if hasta is None else min(subtotal_cop, hasta)
        base = max(tope - desde, 0)
        valor = _redondear(Decimal(base) * tasa / Decimal("100"))
        detalle.append({
            "tramo": _etiqueta_tramo(desde, hasta),
            "desde_cop": desde,
            "hasta_cop": hasta,
            "base_cop": base,
            "tasa_pct": tramo["tasa_pct"],
            "comision_cop": valor,
        })
        total += valor
        if hasta is None:
            break
        desde = hasta
    return total, detalle


def simular(subtotal_cop: int, tramos: list, iva_pct) -> dict:
    base, detalle = calcular_comision(subtotal_cop, tramos)
    iva = _validar_iva(iva_pct)
    iva_total = _redondear(Decimal(base) * iva / Decimal("100"))
    return {
        "subtotal_cop": subtotal_cop,
        "base_comision_cop": base,
        "tramos": detalle,
        "iva_pct": _numero(iva),
        "iva_total_cop": iva_total,
        "total_cop": base + iva_total,
    }


def distribuir_fracciones_proporcionales(
    base_comision_cop: int,
    iva_total_cop: int,
    total_acordado_cop: int,
    recaudos_cop: list[int],
) -> list[tuple[int, int]]:
    if total_acordado_cop <= 0:
        raise ValueError("El total acordado debe ser mayor que cero.")
    if base_comision_cop < 0 or iva_total_cop < 0:
        raise ValueError("Los importes de comisión e IVA no pueden ser negativos.")
    if any(isinstance(monto, bool) or not isinstance(monto, int) or monto < 0 for monto in recaudos_cop):
        raise ValueError("Cada recaudo debe ser un entero no negativo en COP.")

    resultado = []
    recaudo_acumulado = 0
    base_asignada = 0
    iva_asignado = 0
    for recaudo in recaudos_cop:
        recaudo_acumulado += recaudo
        proporcion = min(recaudo_acumulado, total_acordado_cop)
        base_objetivo = _redondear(
            Decimal(base_comision_cop) * Decimal(proporcion) / Decimal(total_acordado_cop)
        )
        iva_objetivo = _redondear(
            Decimal(iva_total_cop) * Decimal(proporcion) / Decimal(total_acordado_cop)
        )
        resultado.append((base_objetivo - base_asignada, iva_objetivo - iva_asignado))
        base_asignada = base_objetivo
        iva_asignado = iva_objetivo
    return resultado


def _datos_orden(orden: Orden) -> Optional[tuple[int, int]]:
    from services.formulario_propuesta import leer

    propuesta = leer(orden.condiciones_adicionales)
    if not propuesta:
        return None
    totales = propuesta.get("totales") or {}
    subtotal = totales.get("subtotal_cop")
    total = totales.get("total_cop")
    if (
        isinstance(subtotal, bool) or not isinstance(subtotal, int) or subtotal <= 0
        or isinstance(total, bool) or not isinstance(total, int) or total <= 0
    ):
        return None
    return subtotal, total


def _evento(
    db: Session,
    *,
    comision_id: str,
    actor_user_id: str,
    tipo: str,
    datos: dict,
    fraccion_id: Optional[str] = None,
    objecion_id: Optional[str] = None,
) -> None:
    db.add(EventoComision(
        id=str(uuid4()),
        comision_id=comision_id,
        fraccion_id=fraccion_id,
        objecion_id=objecion_id,
        actor_user_id=str(actor_user_id),
        tipo=tipo,
        datos=json.dumps(datos, ensure_ascii=False),
        fecha=_ahora_utc(),
    ))


def registrar_comision_orden(db: Session, orden: Orden, actor_user_id: str) -> Optional[ComisionOrden]:
    existente = db.query(ComisionOrden).filter(ComisionOrden.orden_id == orden.id).with_for_update().first()
    if existente:
        return existente
    from services import modulos

    if modulos.activo(db, "gratuidad_comisiones"):
        return None

    datos = _datos_orden(orden)
    if datos is None:
        logger.warning("No se registró comisión para la orden %s: falta subtotal o total acordado en COP.", orden.id)
        return None

    subtotal, _ = datos
    # La configuración vigente al causarse queda fija en la comisión (detalle e IVA):
    # cambiar los tramos después no altera lo ya causado.
    vigente = configuracion_actual(db)
    iva_porcentaje = Decimal(str(vigente["iva_pct"])).quantize(Decimal("0.01"))
    base, detalle = calcular_comision(subtotal, vigente["tramos"])
    iva = _redondear(Decimal(base) * iva_porcentaje / Decimal("100"))
    comision = ComisionOrden(
        id=str(uuid4()),
        orden_id=str(orden.id),
        importador_id=str(orden.importador_id),
        subtotal_cop=subtotal,
        base_comision_cop=base,
        calculo_detalle=json.dumps(detalle, ensure_ascii=False),
        iva_porcentaje=iva_porcentaje,
        iva_total_cop=iva,
        total_cop=base + iva,
        factura_estado=ESTADO_FACTURA_PENDIENTE,
        fecha_causacion=_ahora_utc(),
    )
    db.add(comision)
    db.flush()
    _evento(
        db,
        comision_id=comision.id,
        actor_user_id=actor_user_id,
        tipo="comision_causada",
        datos={
            "orden_id": str(orden.id),
            "subtotal_cop": subtotal,
            "base_comision_cop": base,
            "iva_total_cop": iva,
        },
    )
    return comision


def _crear_fraccion(
    db: Session,
    comision: ComisionOrden,
    total_acordado: int,
    *,
    monto_cop: int,
    desde: datetime,
    actor_user_id: str,
    comprobante: Optional[ComprobantePagoOrden] = None,
    hito_pago_id: Optional[str] = None,
    etapa: Optional[str] = None,
) -> FraccionComision:
    """Causa la fracción que corresponde a `monto_cop` sobre lo ya causado.

    La parte de la comisión sigue al recaudo acumulado: cada fracción es lo que
    toca al nuevo acumulado menos lo que ya se causó, así la suma cierra exacta
    con la comisión total cuando se recauda el total acordado.
    """
    previas = db.query(FraccionComision).filter(FraccionComision.comision_id == comision.id).all()
    recaudado = sum(f.monto_recaudado_cop for f in previas)
    base_previa = sum(f.base_comision_cop for f in previas)
    iva_previo = sum(f.iva_cop for f in previas)
    proporcion = min(recaudado + monto_cop, total_acordado)
    base = _redondear(
        Decimal(comision.base_comision_cop) * Decimal(proporcion) / Decimal(total_acordado)
    ) - base_previa
    iva = _redondear(
        Decimal(comision.iva_total_cop) * Decimal(proporcion) / Decimal(total_acordado)
    ) - iva_previo
    fraccion = FraccionComision(
        id=str(uuid4()),
        comision_id=comision.id,
        comprobante_id=comprobante.id if comprobante else None,
        hito_pago_id=hito_pago_id,
        etapa=etapa,
        monto_recaudado_cop=monto_cop,
        base_comision_cop=base,
        iva_cop=iva,
        total_cop=base + iva,
        vence_en=fin_dias_habiles(desde, parametros_importacion.numero(db, "dias_pagar_fraccion")),
        estado=ESTADO_FRACCION_PENDIENTE,
        factura_estado=ESTADO_FACTURA_PENDIENTE,
        fecha_creacion=_ahora_utc(),
    )
    db.add(fraccion)
    db.flush()
    datos = {
        "monto_recaudado_cop": monto_cop,
        "base_comision_cop": base,
        "iva_cop": iva,
        "vence_en": fraccion.vence_en.isoformat(),
    }
    if comprobante:
        datos["comprobante_id"] = str(comprobante.id)
    if hito_pago_id:
        datos["hito_pago_id"] = str(hito_pago_id)
    if etapa:
        datos["etapa"] = etapa
    _evento(
        db,
        comision_id=comision.id,
        fraccion_id=fraccion.id,
        actor_user_id=actor_user_id,
        tipo="fraccion_causada" if comprobante else "fraccion_causada_por_etapa",
        datos=datos,
    )
    return fraccion


def _comision_y_total(db: Session, orden: Orden) -> Optional[tuple[ComisionOrden, int]]:
    comision = db.query(ComisionOrden).filter(
        ComisionOrden.orden_id == orden.id,
    ).with_for_update().first()
    if not comision:
        return None
    datos = _datos_orden(orden)
    if datos is None:
        logger.warning("No se fraccionó la comisión de la orden %s: falta el total acordado en COP.", orden.id)
        return None
    return comision, datos[1]


def causar_fracciones_pago_confirmado(
    db: Session,
    orden: Orden,
    comprobante_actual: ComprobantePagoOrden,
    actor_user_id: str,
) -> None:
    if comprobante_actual.estado != EstadoComprobanteOrden.confirmado.value:
        return
    # La sesión no hace autoflush: sin esto la consulta de comprobantes confirmados
    # no ve el que se acaba de confirmar y su fracción quedaría para el siguiente pago.
    db.flush()

    encontrada = _comision_y_total(db, orden)
    if encontrada is None:
        return
    comision, total_acordado = encontrada
    comprobantes = db.query(ComprobantePagoOrden).filter(
        ComprobantePagoOrden.orden_id == orden.id,
        ComprobantePagoOrden.estado == EstadoComprobanteOrden.confirmado.value,
    ).order_by(ComprobantePagoOrden.revisado_en, ComprobantePagoOrden.id).with_for_update().all()
    for comprobante in comprobantes:
        if comprobante.monto_cop is None or comprobante.monto_cop <= 0 or comprobante.revisado_en is None:
            logger.warning(
                "Se omitió la fracción del comprobante %s: falta un monto positivo o la fecha de confirmación.",
                comprobante.id,
            )
            continue
        if db.query(FraccionComision.id).filter(FraccionComision.comprobante_id == comprobante.id).first():
            continue
        # Con los pagos apagados la fracción pudo causarse al pasar la etapa: no se cobra dos veces.
        if comprobante.hito_pago_id:
            ya_causada = db.query(FraccionComision.id).filter(
                FraccionComision.hito_pago_id == comprobante.hito_pago_id,
            ).first()
        else:
            ya_causada = db.query(FraccionComision.id).filter(
                FraccionComision.comision_id == comision.id,
                FraccionComision.etapa.isnot(None),
                FraccionComision.hito_pago_id.is_(None),
            ).first()
        if ya_causada:
            continue
        _crear_fraccion(
            db, comision, total_acordado,
            monto_cop=comprobante.monto_cop,
            desde=comprobante.revisado_en,
            actor_user_id=str(comprobante.revisado_por or actor_user_id),
            comprobante=comprobante,
            hito_pago_id=comprobante.hito_pago_id,
        )


def causar_fracciones_por_etapa(db: Session, orden: Orden, estado_saliente: str, actor_user_id: str) -> None:
    """Pagos apagados: al dejar una etapa se causan las fracciones de sus hitos sin comprobante.

    Con el pago opcional nadie tiene que confirmar comprobantes, así que la
    comisión no puede depender de ellos. Cada hito cuya condición ya se cumplió
    (`estado_condicion` hasta la etapa que se deja) causa su fracción por el valor
    acordado, con el mismo vencimiento (parámetro `dias_pagar_fraccion`). Si después confirman su
    comprobante, no se causa otra vez.
    """
    from models.orden import HitoPagoOrden
    from services.pagos_orden import ESTADOS_OPERATIVOS

    db.flush()
    encontrada = _comision_y_total(db, orden)
    if encontrada is None:
        return
    comision, total_acordado = encontrada
    try:
        limite = ESTADOS_OPERATIVOS.index(str(estado_saliente))
    except ValueError:
        return
    ahora = _ahora_utc()
    hitos = db.query(HitoPagoOrden).filter(
        HitoPagoOrden.orden_id == orden.id,
    ).order_by(HitoPagoOrden.numero).all()

    if not hitos:
        # Sin calendario, el total se paga antes de producción: una sola fracción.
        if estado_saliente != ESTADOS_OPERATIVOS[0]:
            return
        if db.query(FraccionComision.id).filter(FraccionComision.comision_id == comision.id).first():
            return
        _crear_fraccion(
            db, comision, total_acordado,
            monto_cop=total_acordado, desde=ahora, actor_user_id=actor_user_id, etapa=estado_saliente,
        )
        return

    for hito in hitos:
        if hito.estado_condicion not in ESTADOS_OPERATIVOS or ESTADOS_OPERATIVOS.index(hito.estado_condicion) > limite:
            continue
        if db.query(FraccionComision.id).filter(FraccionComision.hito_pago_id == hito.id).first():
            continue
        confirmado = db.query(ComprobantePagoOrden.id).filter(
            ComprobantePagoOrden.hito_pago_id == hito.id,
            ComprobantePagoOrden.estado == EstadoComprobanteOrden.confirmado.value,
        ).first()
        if confirmado:
            continue
        _crear_fraccion(
            db, comision, total_acordado,
            monto_cop=hito.monto_cop, desde=ahora, actor_user_id=actor_user_id,
            hito_pago_id=hito.id, etapa=estado_saliente,
        )


def anular_por_cancelacion(db: Session, orden: Orden, actor_user_id: str, motivo: str) -> int:
    """La operación se canceló: las fracciones sin pagar se anulan y no se cobran.

    Lo ya pagado queda como está (su devolución, si la hay, se trata aparte).
    Devuelve cuántas fracciones se anularon. No hace commit.
    """
    comision = db.query(ComisionOrden).filter(ComisionOrden.orden_id == orden.id).first()
    if comision is None:
        return 0
    anuladas = 0
    for fraccion in db.query(FraccionComision).filter(
        FraccionComision.comision_id == comision.id,
        FraccionComision.estado == ESTADO_FRACCION_PENDIENTE,
    ).all():
        fraccion.estado = ESTADO_FRACCION_ANULADA
        anuladas += 1
        _evento(db, comision_id=comision.id, fraccion_id=fraccion.id, actor_user_id=actor_user_id,
                tipo="fraccion_anulada", datos={"motivo": motivo, "total_cop": fraccion.total_cop})
    _evento(db, comision_id=comision.id, actor_user_id=actor_user_id, tipo="comision_anulada",
            datos={"motivo": motivo, "fracciones_anuladas": anuladas})
    return anuladas


def _por_pagar(db: Session, importador_id: str, hasta: datetime) -> list[FraccionComision]:
    return db.query(FraccionComision).join(
        ComisionOrden, ComisionOrden.id == FraccionComision.comision_id,
    ).filter(
        ComisionOrden.importador_id == str(importador_id),
        FraccionComision.estado.notin_((ESTADO_FRACCION_PAGADA, ESTADO_FRACCION_ANULADA)),
        FraccionComision.total_cop > 0,
        FraccionComision.vence_en <= hasta,
    ).order_by(FraccionComision.vence_en).all()


def hay_deuda_vencida(db: Session, importador_id: str, ahora: Optional[datetime] = None) -> bool:
    return bool(_por_pagar(db, importador_id, ahora or _ahora_utc()))


def _pesos(valor: int) -> str:
    return "$" + f"{valor:,}".replace(",", ".")


def bloqueo_por_deuda(db: Session, importador_id: str) -> Optional[dict]:
    """El motivo, con cifras, por el que la empresa no puede confirmar una elección; None si está al día."""
    vencidas = _por_pagar(db, importador_id, _ahora_utc())
    if not vencidas:
        return None
    total = sum(f.total_cop for f in vencidas)
    fecha = _dia_corto(vencidas[0].vence_en)
    que = (f"una comisión vencida de {_pesos(total)} (vencía el {fecha})" if len(vencidas) == 1
           else f"{len(vencidas)} comisiones vencidas por {_pesos(total)} (la primera vencía el {fecha})")
    return {
        "codigo": "comision_vencida",
        "message": f"Tienes {que}. Cuando registres el pago, podrás confirmar esta propuesta.",
        "total_cop": total,
        "vence_en": vencidas[0].vence_en.isoformat(),
    }


def _dia_corto(momento: datetime) -> str:
    """«11 dic» en hora de Colombia."""
    dia = momento - timedelta(hours=5)
    return f"{dia.day} {'ene feb mar abr may jun jul ago sep oct nov dic'.split()[dia.month - 1]}"


def aviso_vencimientos(db: Session, importador_id: str) -> Optional[dict]:
    """Para el panel de la importadora: lo vencido o, si está al día, lo que vence pronto."""
    ahora = _ahora_utc()
    fracciones = _por_pagar(db, importador_id, ahora + timedelta(days=DIAS_AVISO_VENCIMIENTO))
    if not fracciones:
        return None
    vencidas = [f for f in fracciones if f.vence_en <= ahora]
    elegidas = vencidas or fracciones
    return {
        "vencida": bool(vencidas),
        "cantidad": len(elegidas),
        "total_cop": sum(f.total_cop for f in elegidas),
        "vence_en": elegidas[0].vence_en.isoformat(),
    }


def registrar_objecion(
    db: Session,
    fraccion: FraccionComision,
    *,
    actor_user_id: str,
    motivo: str,
    soporte: Archivo,
) -> ObjecionComision:
    objecion = ObjecionComision(
        id=str(uuid4()),
        fraccion_id=fraccion.id,
        soporte_archivo_id=soporte.id,
        creada_por=str(actor_user_id),
        motivo=motivo.strip(),
        estado=ESTADO_OBJECION_PENDIENTE,
        creada_en=_ahora_utc(),
    )
    db.add(objecion)
    db.flush()
    _evento(
        db,
        comision_id=fraccion.comision_id,
        fraccion_id=fraccion.id,
        objecion_id=objecion.id,
        actor_user_id=actor_user_id,
        tipo="objecion_registrada",
        datos={"soporte_archivo_id": soporte.id},
    )
    return objecion


def cuenta_pago(db: Session) -> Optional[dict]:
    """Cuenta de Zarpi para pagar la comisión; None si el admin no la ha configurado."""
    from services import configuracion

    crudo = configuracion.obtener(db, CLAVE_CUENTA_PAGO)
    if not crudo:
        return None
    try:
        datos = json.loads(crudo)
    except ValueError:
        logger.warning("Cuenta de pago de comisiones ilegible.")
        return None
    return datos if isinstance(datos, dict) and datos.get("numero_cuenta") else None


def _es_link_epayco(link: str) -> bool:
    """Solo ePayco y por https: es el botón con el que las importadoras pagan."""
    try:
        partes = urlsplit(link)
        host = (partes.hostname or "").lower()
    except ValueError:
        return False
    return partes.scheme == "https" and any(
        host == dominio or host.endswith(f".{dominio}") for dominio in ("epayco.co", "epayco.com", "payco.link"))


def guardar_cuenta_pago(db: Session, datos: dict, usuario_id: str) -> dict:
    """Valida y guarda la cuenta de Zarpi. No hace commit."""
    from services import configuracion

    numero = "".join(ch for ch in str(datos.get("numero_cuenta") or "") if ch.isdigit())
    limpio = {
        "banco": str(datos.get("banco") or "").strip()[:80],
        "tipo_cuenta": str(datos.get("tipo_cuenta") or "").strip(),
        "titular": str(datos.get("titular") or "").strip()[:150],
        "nit": str(datos.get("nit") or "").strip()[:30] or None,
        "numero_cuenta": numero,
        "instrucciones": str(datos.get("instrucciones") or "").strip()[:500] or None,
        "link_epayco": str(datos.get("link_epayco") or "").strip()[:500] or None,
    }
    if limpio["link_epayco"] and not _es_link_epayco(limpio["link_epayco"]):
        raise ValueError("El link de pago debe empezar por https:// y ser de ePayco (payco.link o epayco.co).")
    if not limpio["banco"] or not limpio["titular"] or limpio["tipo_cuenta"] not in TIPOS_CUENTA_PAGO:
        raise ValueError("Completa banco, tipo de cuenta y titular.")
    if not 6 <= len(numero) <= 20:
        raise ValueError("El número de cuenta debe tener entre 6 y 20 dígitos.")
    configuracion.guardar(db, CLAVE_CUENTA_PAGO, json.dumps(limpio, ensure_ascii=False), str(usuario_id))
    return limpio


def referencia_fraccion(fraccion: FraccionComision) -> str:
    """Referencia que la importadora escribe al transferir: identifica la fracción."""
    return f"COM-{str(fraccion.id)[:8].upper()}"


def registrar_comprobante(db: Session, fraccion: FraccionComision, *, actor_user_id: str, soporte: Archivo) -> None:
    """La importadora envía el comprobante de pago de la fracción; el admin lo revisa al registrar el pago."""
    from models.usuario import Usuario
    from services.notificacion_service import notificar

    if fraccion.estado != ESTADO_FRACCION_PENDIENTE:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Esta fracción ya no está pendiente de pago.")
    _evento(
        db,
        comision_id=fraccion.comision_id,
        fraccion_id=fraccion.id,
        actor_user_id=actor_user_id,
        tipo="comprobante_enviado",
        datos={"archivo_id": soporte.id, "nombre": soporte.nombre},
    )
    referencia = referencia_fraccion(fraccion)
    for admin in db.query(Usuario).filter(Usuario.rol == "admin", Usuario.activo.is_(True)).all():
        notificar(
            db,
            usuario_id=admin.id,
            tipo="sistema",
            titulo=f"Comprobante de comisión por revisar · {referencia}",
            mensaje=f"Una importadora envió el comprobante de la fracción {referencia} por {_cifra(fraccion.total_cop)} COP.",
            data={"fraccion_id": fraccion.id, "evento": "comprobante_comision_enviado"},
            enlace_relativo="/admin/comisiones",
            whatsapp=False,
        )


def registrar_pago(
    db: Session,
    fraccion: FraccionComision,
    *,
    actor_user_id: str,
    referencia: Optional[str],
) -> None:
    if fraccion.estado == ESTADO_FRACCION_PAGADA:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Esta fracción ya está registrada como pagada.")
    ahora = _ahora_utc()
    fraccion.estado = ESTADO_FRACCION_PAGADA
    fraccion.pagada_en = ahora
    fraccion.pagada_por = str(actor_user_id)
    fraccion.referencia_pago = referencia.strip()[:120] if referencia and referencia.strip() else None
    _evento(
        db,
        comision_id=fraccion.comision_id,
        fraccion_id=fraccion.id,
        actor_user_id=actor_user_id,
        tipo="pago_registrado",
        datos={"referencia": fraccion.referencia_pago, "pagada_en": ahora.isoformat()},
    )


def resolver_objecion(
    db: Session,
    objecion: ObjecionComision,
    *,
    actor_user_id: str,
    resolucion: str,
) -> None:
    if objecion.estado != ESTADO_OBJECION_PENDIENTE:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Esta objeción ya fue resuelta.")
    texto = resolucion.strip()
    if not texto:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Escribe la resolución de la objeción.")
    ahora = _ahora_utc()
    objecion.estado = ESTADO_OBJECION_RESUELTA
    objecion.resolucion = texto
    objecion.resuelta_por = str(actor_user_id)
    objecion.resuelta_en = ahora
    db.flush()
    comision_id = db.query(FraccionComision.comision_id).filter(
        FraccionComision.id == objecion.fraccion_id,
    ).scalar()
    if not comision_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No se encontró la comisión de esta objeción.")
    _evento(
        db,
        comision_id=comision_id,
        fraccion_id=objecion.fraccion_id,
        objecion_id=objecion.id,
        actor_user_id=actor_user_id,
        tipo="objecion_resuelta",
        datos={"resolucion": texto, "resuelta_en": ahora.isoformat()},
    )


def listar_comisiones(
    db: Session,
    *,
    importador_id: Optional[str] = None,
    admin: bool = False,
) -> list[dict]:
    from models.importador import Importador

    consulta = db.query(ComisionOrden)
    if importador_id is not None:
        consulta = consulta.filter(ComisionOrden.importador_id == str(importador_id))
    comisiones = consulta.order_by(ComisionOrden.fecha_causacion.desc(), ComisionOrden.id).all()
    if not comisiones:
        return []

    comision_ids = [comision.id for comision in comisiones]
    orden_ids = [comision.orden_id for comision in comisiones]
    ordenes = {
        orden.id: orden
        for orden in db.query(Orden).filter(Orden.id.in_(orden_ids)).all()
    }
    importador_ids = list({comision.importador_id for comision in comisiones})
    importadores = {
        importador.id: importador
        for importador in db.query(Importador).filter(Importador.id.in_(importador_ids)).all()
    } if admin else {}
    from services.cuentas_prueba import marcas

    ordenes_prueba = marcas(db, ordenes.values()) if admin else set()
    fracciones = db.query(FraccionComision).filter(
        FraccionComision.comision_id.in_(comision_ids),
    ).order_by(FraccionComision.fecha_creacion).all()
    fracciones_por_comision: dict[str, list[FraccionComision]] = {}
    fraccion_ids = []
    for fraccion in fracciones:
        fracciones_por_comision.setdefault(fraccion.comision_id, []).append(fraccion)
        fraccion_ids.append(fraccion.id)
    objeciones = db.query(ObjecionComision).filter(
        ObjecionComision.fraccion_id.in_(fraccion_ids),
    ).order_by(ObjecionComision.creada_en).all() if fraccion_ids else []
    objeciones_por_fraccion: dict[str, list[ObjecionComision]] = {}
    archivo_ids = set()
    for objecion in objeciones:
        objeciones_por_fraccion.setdefault(objecion.fraccion_id, []).append(objecion)
        archivo_ids.add(objecion.soporte_archivo_id)
    archivos = {
        archivo.id: archivo
        for archivo in db.query(Archivo).filter(Archivo.id.in_(archivo_ids)).all()
    } if archivo_ids else {}
    eventos = db.query(EventoComision).filter(
        EventoComision.comision_id.in_(comision_ids),
    ).order_by(EventoComision.fecha).all()
    eventos_por_comision: dict[str, list[EventoComision]] = {}
    comprobantes_enviados: dict[str, dict] = {}
    for evento in eventos:
        eventos_por_comision.setdefault(evento.comision_id, []).append(evento)
        if evento.tipo == "comprobante_enviado" and evento.fraccion_id:
            datos = json.loads(evento.datos or "{}")
            # El más reciente manda (los eventos vienen en orden de fecha).
            comprobantes_enviados[evento.fraccion_id] = {
                "fecha": evento.fecha.isoformat(),
                "archivo": {
                    "id": datos.get("archivo_id"),
                    "nombre": datos.get("nombre"),
                    "url": f"/documentos/archivos/{datos.get('archivo_id')}/descargar",
                },
            }

    resultado = []
    for comision in comisiones:
        orden = ordenes.get(comision.orden_id)
        fracciones_json = []
        for fraccion in fracciones_por_comision.get(comision.id, []):
            objeciones_json = []
            for objecion in objeciones_por_fraccion.get(fraccion.id, []):
                archivo = archivos.get(objecion.soporte_archivo_id)
                item_objecion = {
                    "id": objecion.id,
                    "motivo": objecion.motivo,
                    "estado": objecion.estado,
                    "creada_en": objecion.creada_en.isoformat() if objecion.creada_en else None,
                    "resolucion": objecion.resolucion,
                    "resuelta_en": objecion.resuelta_en.isoformat() if objecion.resuelta_en else None,
                    "soporte": {
                        "id": objecion.soporte_archivo_id,
                        "nombre": archivo.nombre if archivo else None,
                        "url": f"/documentos/archivos/{objecion.soporte_archivo_id}/descargar",
                    },
                }
                if admin:
                    item_objecion["creada_por"] = objecion.creada_por
                    item_objecion["resuelta_por"] = objecion.resuelta_por
                objeciones_json.append(item_objecion)

            fracciones_json.append({
                "id": fraccion.id,
                "comprobante_id": fraccion.comprobante_id,
                "hito_pago_id": fraccion.hito_pago_id,
                "etapa": fraccion.etapa,
                "monto_recaudado_cop": fraccion.monto_recaudado_cop,
                "base_comision_cop": fraccion.base_comision_cop,
                "iva_cop": fraccion.iva_cop,
                "total_cop": fraccion.total_cop,
                "vence_en": fraccion.vence_en.isoformat(),
                "estado": fraccion.estado,
                "factura_estado": fraccion.factura_estado,
                "pagada_en": fraccion.pagada_en.isoformat() if fraccion.pagada_en else None,
                "referencia_pago": fraccion.referencia_pago,
                # La que la importadora escribe al transferir a la cuenta de Zarpi.
                "referencia": referencia_fraccion(fraccion),
                "comprobante_enviado": comprobantes_enviados.get(fraccion.id),
                "objeciones": objeciones_json,
            })

        item = {
            "id": comision.id,
            "orden_id": comision.orden_id,
            "subtotal_cop": comision.subtotal_cop,
            "base_comision_cop": comision.base_comision_cop,
            "tramos": json.loads(comision.calculo_detalle),
            "iva_porcentaje": float(comision.iva_porcentaje),
            "iva_total_cop": comision.iva_total_cop,
            "total_cop": comision.total_cop,
            "factura_estado": comision.factura_estado,
            "fecha_causacion": comision.fecha_causacion.isoformat(),
            "fracciones": fracciones_json,
            "eventos": [
                {
                    "tipo": evento.tipo,
                    "fecha": evento.fecha.isoformat(),
                    "datos": json.loads(evento.datos),
                    **({"actor_user_id": evento.actor_user_id} if admin else {}),
                }
                for evento in eventos_por_comision.get(comision.id, [])
            ],
        }
        if admin:
            empresa = importadores.get(comision.importador_id)
            item["es_prueba"] = str(comision.orden_id) in ordenes_prueba
            item["importador"] = {
                "id": comision.importador_id,
                "nombre": empresa.nombre_empresa if empresa else "Importadora",
            }
        if orden:
            item["estado_orden"] = orden.estado.value if hasattr(orden.estado, "value") else str(orden.estado)
        resultado.append(item)
    return resultado


def archivo_de_usuario(db: Session, archivo_id: str, user_id: str) -> Optional[Archivo]:
    return db.query(Archivo).filter(
        Archivo.id == str(archivo_id),
        Archivo.owner_user_id == str(user_id),
        Archivo.deleted_at.is_(None),
    ).first()


def fraccion_de_importador(db: Session, fraccion_id: str, importador_id: str) -> Optional[FraccionComision]:
    return db.query(FraccionComision).join(
        ComisionOrden, ComisionOrden.id == FraccionComision.comision_id,
    ).filter(
        FraccionComision.id == str(fraccion_id),
        ComisionOrden.importador_id == str(importador_id),
    ).with_for_update().first()


def fraccion_por_id(db: Session, fraccion_id: str, bloquear: bool = False) -> Optional[FraccionComision]:
    consulta = db.query(FraccionComision).filter(FraccionComision.id == str(fraccion_id))
    if bloquear:
        consulta = consulta.with_for_update()
    return consulta.first()


def objecion_por_id(db: Session, objecion_id: str, bloquear: bool = False) -> Optional[ObjecionComision]:
    consulta = db.query(ObjecionComision).filter(ObjecionComision.id == str(objecion_id))
    if bloquear:
        consulta = consulta.with_for_update()
    return consulta.first()
