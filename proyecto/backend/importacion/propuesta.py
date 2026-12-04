"""Propuesta en firme, en pesos y comparable (paso 4, pantalla I3).

Precio cerrado por unidad **antes de IVA**; el sistema calcula subtotal, IVA,
total y precio por unidad con IVA. No se aceptan estimados. Las condiciones de
la cláusula 7.3 se precargan de «Mi empresa» y viajan con cada versión.

Se guarda como `propuestas.condiciones_adicionales` con `schema:
"propuesta-v3"` (el mismo campo que la v2) más columnas propias para los
totales. El desglose de costos va aparte, en `desglose_privado`: nunca sale en
una respuesta al comprador.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from services.filtro_contacto import filtrar

ESQUEMA = "propuesta-v3"

# Qué incluye la propuesta: opciones fijas para que todas se comparen igual.
INCLUYE_OPCIONES: Dict[str, str] = {
    "compra_origen": "Compra en origen",
    "flete_internacional": "Flete internacional",
    "seguro": "Seguro",
    "nacionalizacion": "Nacionalización e impuestos",
    "transporte_ciudad": "Transporte a la ciudad",
    "descargue": "Descargue",
}
MOMENTOS_PAGO = {"conexion": "Al confirmar", "embarque": "Al embarcar", "entrega": "Contra entrega"}
# Topes de costos no recuperables por etapa (contrato, cl. 7.3).
TOPE_CANCELACION = {"antes_compra": 0, "en_produccion": 30, "embarcado": 70}


class HitoPago(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=60)
    porcentaje: float = Field(..., gt=0, le=100)
    momento: Literal["conexion", "embarque", "entrega"]


class CancelacionPct(BaseModel):
    antes_compra: float = Field(0, ge=0, le=0)
    en_produccion: float = Field(30, ge=0, le=30)
    embarcado: float = Field(70, ge=0, le=70)


class Desglose(BaseModel):
    """Opcional y privado: lo ve Zarpi solo si la importadora lo comparte."""
    producto_cop: Optional[float] = Field(None, ge=0)
    flete_cop: Optional[float] = Field(None, ge=0)
    seguro_cop: Optional[float] = Field(None, ge=0)
    nacionalizacion_cop: Optional[float] = Field(None, ge=0)
    transporte_cop: Optional[float] = Field(None, ge=0)
    otros_cop: Optional[float] = Field(None, ge=0)
    nota: Optional[str] = Field(None, max_length=500)


HITOS_POR_DEFECTO = [
    HitoPago(nombre="Anticipo", porcentaje=30, momento="conexion"),
    HitoPago(nombre="Al embarcar", porcentaje=40, momento="embarque"),
    HitoPago(nombre="Contra entrega", porcentaje=30, momento="entrega"),
]


class FormularioPropuestaV3(BaseModel):
    precio_unitario_cop: float = Field(..., gt=0, le=10_000_000_000, description="Precio cerrado por unidad, antes de IVA")
    cantidad: float = Field(..., gt=0, le=100_000_000, description="Unidades cotizadas")
    cantidad_minima: float = Field(..., gt=0, le=100_000_000)
    iva_pct: Literal[0, 5, 19] = 19
    lugar_entrega: str = Field(..., min_length=2, max_length=200)
    dias_entrega: int = Field(..., ge=1, le=730, description="Días hasta la entrega, desde el anticipo")
    hitos_pago: List[HitoPago] = Field(default_factory=lambda: [h.model_copy() for h in HITOS_POR_DEFECTO],
                                       min_length=1, max_length=4)
    incluye: List[str] = Field(..., min_length=1)
    no_incluye_otros: Optional[str] = Field(None, max_length=300)
    permisos: str = Field(..., min_length=2, max_length=300, description="Registros o permisos; «Ninguno» si no aplica")
    supuestos: str = Field(..., min_length=2, max_length=500, description="Lo que puede mover el precio")
    tolerancia_pct: float = Field(..., ge=0, le=20)
    seguro_transporte: str = Field(..., min_length=2, max_length=200)
    dias_reporte_faltantes: int = Field(..., ge=3, le=60)
    cancelacion: CancelacionPct = Field(default_factory=CancelacionPct)
    documentos: str = Field(..., min_length=2, max_length=500, description="Qué documentos entrega y cuándo")
    descargue: str = Field(..., min_length=2, max_length=200, description="Descargue y recepción")
    responsable_operativo: Optional[str] = Field(None, max_length=120)
    agencia_aduanas: Optional[str] = Field(None, max_length=120)
    vigencia_dias: int = Field(..., ge=1, le=90)
    nota: Optional[str] = Field(None, max_length=1000)

    @field_validator("incluye")
    @classmethod
    def opciones_validas(cls, v: List[str]) -> List[str]:
        desconocidas = [x for x in v if x not in INCLUYE_OPCIONES]
        if desconocidas:
            raise ValueError(f"Opciones desconocidas en «incluye»: {', '.join(desconocidas)}")
        return [x for x in INCLUYE_OPCIONES if x in v]

    @model_validator(mode="after")
    def coherente(self):
        if self.cantidad < self.cantidad_minima:
            raise ValueError("La cantidad cotizada no puede ser menor que la cantidad mínima")
        total = round(sum(h.porcentaje for h in self.hitos_pago), 2)
        if total != 100:
            raise ValueError(f"Los pagos por etapas deben sumar 100 % (suman {total:g} %)")
        momentos = [h.momento for h in self.hitos_pago]
        if momentos != sorted(momentos, key=list(MOMENTOS_PAGO).index):
            raise ValueError("Ordena los pagos: al confirmar, al embarcar y contra entrega")
        return self


def calcular(f: FormularioPropuestaV3) -> dict:
    subtotal = round(f.precio_unitario_cop * f.cantidad)
    iva = round(subtotal * f.iva_pct / 100)
    total = subtotal + iva
    return {
        "precio_unitario_cop": round(f.precio_unitario_cop),
        "unitario_con_iva_cop": round(total / f.cantidad),
        "subtotal_cop": subtotal,
        "iva_cop": iva,
        "total_cop": total,
        "hitos": [
            {"nombre": h.nombre, "porcentaje": h.porcentaje, "momento": h.momento,
             "monto_cop": round(total * h.porcentaje / 100)}
            for h in f.hitos_pago
        ],
    }


def _filtrar(texto: Optional[str], hallazgos: list) -> Optional[str]:
    if texto is None:
        return None
    resultado = filtrar(texto)
    hallazgos.extend(resultado.hallazgos)
    return resultado.texto


def armar(f: FormularioPropuestaV3, *, trm: float, ahora: Optional[datetime] = None) -> dict:
    """Campos de `Propuesta` para guardar. Los textos libres pasan por el filtro
    de contacto: antes de la Conexión el comprador no ve teléfonos ni correos."""
    ahora = ahora or datetime.utcnow()
    hallazgos: list = []
    limpio = f.model_copy(deep=True)
    for campo in ("lugar_entrega", "permisos", "supuestos", "seguro_transporte", "documentos", "descargue",
                  "responsable_operativo", "agencia_aduanas", "nota", "no_incluye_otros"):
        setattr(limpio, campo, _filtrar(getattr(limpio, campo), hallazgos))
    totales = calcular(limpio)
    vigencia = ahora + timedelta(days=limpio.vigencia_dias)
    datos = {
        "schema": ESQUEMA,
        "formulario": limpio.model_dump(),
        "totales": totales,
        "incluye": [INCLUYE_OPCIONES[x] for x in limpio.incluye],
        "no_incluye": [v for k, v in INCLUYE_OPCIONES.items() if k not in limpio.incluye]
        + ([limpio.no_incluye_otros] if limpio.no_incluye_otros else []),
        "vigencia_hasta": vigencia.isoformat(timespec="seconds"),
        "contacto_detectado": hallazgos or None,
    }
    return {
        "precio_ofrecido_usd": round(totales["total_cop"] / (trm or 4000), 2),
        "tiempo_estimado_entrega": f"{limpio.dias_entrega} días desde el anticipo",
        "incoterm": "DDP",
        "condiciones_adicionales": json.dumps(datos, ensure_ascii=False, default=str),
        "cantidad": limpio.cantidad,
        "moq_unit": "unidades",
        "subtotal_cop": float(totales["subtotal_cop"]),
        "iva_cop": float(totales["iva_cop"]),
        "total_cop": float(totales["total_cop"]),
        "precio_unitario_cop": float(totales["precio_unitario_cop"]),
        "vigencia_hasta": vigencia,
    }


def leer(texto: Optional[str]) -> Optional[dict]:
    if not texto:
        return None
    try:
        datos = json.loads(texto)
    except (TypeError, ValueError):
        return None
    return datos if isinstance(datos, dict) and datos.get("schema") == ESQUEMA else None


# Campos de la v2 que revelan el costo de la importadora (precio en China,
# logística, TRM): el comprador solo los ve si ella decidió mostrar el desglose.
_PRIVADOS_V2_FORMULARIO = ("precio_unitario_usd", "logistica_valor", "logistica_moneda", "trm", "flete_aprox_cop")
_PRIVADOS_V2_TOTALES = ("producto_usd", "producto_cop", "logistica_cop")


def para_comprador(texto: Optional[str]) -> Optional[str]:
    """`condiciones_adicionales` sin nada privado, para respuestas al comprador."""
    if not texto:
        return texto
    try:
        datos = json.loads(texto)
    except (TypeError, ValueError):
        return texto
    if not isinstance(datos, dict):
        return texto
    if datos.get("schema") == "propuesta-v2":
        formulario = dict(datos.get("formulario") or {})
        if not formulario.get("mostrar_desglose"):
            for clave in _PRIVADOS_V2_FORMULARIO:
                formulario.pop(clave, None)
            totales = {k: v for k, v in (datos.get("totales") or {}).items() if k not in _PRIVADOS_V2_TOTALES}
            datos = {**datos, "formulario": formulario, "totales": totales}
    datos.pop("desglose", None)
    datos.pop("contacto_detectado", None)
    return json.dumps(datos, ensure_ascii=False)


def datos_version(propuesta) -> dict:
    """Lo que el comprador ve de una versión (para `versiones_propuesta`)."""
    datos = leer(propuesta.condiciones_adicionales) or {}
    datos.pop("contacto_detectado", None)
    return datos
