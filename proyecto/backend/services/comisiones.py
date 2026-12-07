import json
import logging
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.comision import ComisionOrden, EventoComision, FraccionComision, ObjecionComision
from models.documental import Archivo
from models.orden import ComprobantePagoOrden, EstadoComprobanteOrden, Orden
from utils.dias_habiles import fin_dias_habiles

logger = logging.getLogger("importacionesq8")

IVA_PORCENTAJE = Decimal("19.00")
ESTADO_FACTURA_PENDIENTE = "pendiente_revision_juridica"
ESTADO_FRACCION_PENDIENTE = "pendiente"
ESTADO_FRACCION_PAGADA = "pagada"
ESTADO_OBJECION_PENDIENTE = "pendiente"
ESTADO_OBJECION_RESUELTA = "resuelta"


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _redondear(valor: Decimal) -> int:
    return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calcular_comision(subtotal_cop: int) -> tuple[int, list[dict]]:
    if isinstance(subtotal_cop, bool) or not isinstance(subtotal_cop, int) or subtotal_cop < 0:
        raise ValueError("El subtotal debe ser un entero no negativo en COP.")

    bases = (
        min(subtotal_cop, 20_000_000),
        min(max(subtotal_cop - 20_000_000, 0), 80_000_000),
        max(subtotal_cop - 100_000_000, 0),
    )
    tasas = (Decimal("5"), Decimal("3"), Decimal("2"))
    etiquetas = ("hasta_20_millones", "entre_20_y_100_millones", "excedente_100_millones")
    detalle = []
    total = 0
    for base, tasa, etiqueta in zip(bases, tasas, etiquetas):
        valor = _redondear(Decimal(base) * tasa / Decimal("100"))
        detalle.append({
            "tramo": etiqueta,
            "base_cop": base,
            "tasa_pct": int(tasa),
            "comision_cop": valor,
        })
        total += valor
    return total, detalle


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
    base, detalle = calcular_comision(subtotal)
    iva = _redondear(Decimal(base) * IVA_PORCENTAJE / Decimal("100"))
    comision = ComisionOrden(
        id=str(uuid4()),
        orden_id=str(orden.id),
        importador_id=str(orden.importador_id),
        subtotal_cop=subtotal,
        base_comision_cop=base,
        calculo_detalle=json.dumps(detalle, ensure_ascii=False),
        iva_porcentaje=IVA_PORCENTAJE,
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


def causar_fracciones_pago_confirmado(
    db: Session,
    orden: Orden,
    comprobante_actual: ComprobantePagoOrden,
    actor_user_id: str,
) -> None:
    if comprobante_actual.estado != EstadoComprobanteOrden.confirmado.value:
        return

    comision = db.query(ComisionOrden).filter(
        ComisionOrden.orden_id == orden.id,
    ).with_for_update().first()
    if not comision:
        return

    datos = _datos_orden(orden)
    if datos is None:
        logger.warning("No se fraccionó la comisión de la orden %s: falta el total acordado en COP.", orden.id)
        return
    _, total_acordado = datos
    comprobantes = db.query(ComprobantePagoOrden).filter(
        ComprobantePagoOrden.orden_id == orden.id,
        ComprobantePagoOrden.estado == EstadoComprobanteOrden.confirmado.value,
    ).order_by(ComprobantePagoOrden.revisado_en, ComprobantePagoOrden.id).with_for_update().all()
    comprobantes_validos = []
    for comprobante in comprobantes:
        if comprobante.monto_cop is None or comprobante.monto_cop <= 0 or comprobante.revisado_en is None:
            logger.warning(
                "Se omitió la fracción del comprobante %s: falta un monto positivo o la fecha de confirmación.",
                comprobante.id,
            )
            continue
        comprobantes_validos.append(comprobante)

    asignaciones = distribuir_fracciones_proporcionales(
        comision.base_comision_cop,
        comision.iva_total_cop,
        total_acordado,
        [comprobante.monto_cop for comprobante in comprobantes_validos],
    )
    for comprobante, (base, iva) in zip(comprobantes_validos, asignaciones):
        existente = db.query(FraccionComision).filter(
            FraccionComision.comprobante_id == comprobante.id,
        ).first()
        if existente:
            continue

        fraccion = FraccionComision(
            id=str(uuid4()),
            comision_id=comision.id,
            comprobante_id=comprobante.id,
            monto_recaudado_cop=comprobante.monto_cop,
            base_comision_cop=base,
            iva_cop=iva,
            total_cop=base + iva,
            vence_en=fin_dias_habiles(comprobante.revisado_en, 2),
            estado=ESTADO_FRACCION_PENDIENTE,
            factura_estado=ESTADO_FACTURA_PENDIENTE,
            fecha_creacion=_ahora_utc(),
        )
        db.add(fraccion)
        db.flush()
        _evento(
            db,
            comision_id=comision.id,
            fraccion_id=fraccion.id,
            actor_user_id=str(comprobante.revisado_por or actor_user_id),
            tipo="fraccion_causada",
            datos={
                "comprobante_id": str(comprobante.id),
                "monto_recaudado_cop": comprobante.monto_cop,
                "base_comision_cop": base,
                "iva_cop": iva,
                "vence_en": fraccion.vence_en.isoformat(),
            },
        )

def hay_deuda_vencida(db: Session, importador_id: str, ahora: Optional[datetime] = None) -> bool:
    limite = ahora or _ahora_utc()
    return db.query(FraccionComision.id).join(
        ComisionOrden, ComisionOrden.id == FraccionComision.comision_id,
    ).filter(
        ComisionOrden.importador_id == str(importador_id),
        FraccionComision.estado != ESTADO_FRACCION_PAGADA,
        FraccionComision.total_cop > 0,
        FraccionComision.vence_en <= limite,
    ).first() is not None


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
    for evento in eventos:
        eventos_por_comision.setdefault(evento.comision_id, []).append(evento)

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
                "monto_recaudado_cop": fraccion.monto_recaudado_cop,
                "base_comision_cop": fraccion.base_comision_cop,
                "iva_cop": fraccion.iva_cop,
                "total_cop": fraccion.total_cop,
                "vence_en": fraccion.vence_en.isoformat(),
                "estado": fraccion.estado,
                "factura_estado": fraccion.factura_estado,
                "pagada_en": fraccion.pagada_en.isoformat() if fraccion.pagada_en else None,
                "referencia_pago": fraccion.referencia_pago,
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
