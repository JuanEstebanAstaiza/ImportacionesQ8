"""Propuesta rápida: dos precios, empaque, entrega, tiempo y permisos.

Reemplaza la calculadora del chat y el formulario de tres pasos. La empresa
escribe el precio por unidad en China (USD) y el total de logística y
nacionalización (USD o COP); el resto sale de sus «Condiciones de tus
propuestas», que se llenan una vez. El cliente recibe un **precio cerrado en
pesos, IVA incluido**, con la entrega, el tiempo, los permisos y las
condiciones a la vista.

Se guarda **sin migración**:

- La propuesta: el formulario y sus totales van como JSON en
  `propuestas.condiciones_adicionales` (`schema: "propuesta-v2"`), que al
  crearse la orden se copia tal cual a `ordenes.condiciones_adicionales`.
  `precio_ofrecido_usd` guarda el total convertido a USD con la TRM de la
  propuesta, para que lo que ya suma en USD (métricas, tier, panel) siga igual.
  Las respuestas ocultan los componentes internos al comprador; Zarpi solo los
  recibe cuando la empresa marca `compartir_desglose_zarpi`.
- Las condiciones de cada empresa: en `configuracion_plataforma`, con la clave
  `empresa.<id>.condiciones_propuesta`. Cada propuesta lleva una copia de las
  condiciones con que se envió: cambiarlas después no altera lo ya enviado.
- La ciudad de entrega del comprador: en `cotizaciones.campos_personalizados_valores`
  bajo la clave reservada `_ciudad_entrega` (ver `models/cotizacion.py`).

El cálculo es el mismo del frontend (`features/propuestas/calculo.ts`): aquí se
rehace para no confiar en los totales que manda el navegador.
"""
from __future__ import annotations

import json
import math
import unicodedata
from datetime import date, timedelta
from typing import List, Literal, Optional
from decimal import Decimal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

ESQUEMA = "propuesta-v2"
CLAVE_CONDICIONES = "empresa.{importador_id}.condiciones_propuesta"
# Topes de la caja y lo que se responde cuando falta un dato del empaque.
LADO_MAXIMO_CM = 300
PESO_MAXIMO_KG = 10_000
MENSAJE_PIDE_MINIMO = "Indica si el proveedor pide cantidad mínima."
MENSAJE_CANTIDAD_MINIMA = "Escribe la cantidad mínima del proveedor."
MENSAJE_UNIDADES_CAJA = "Escribe cuántas unidades van en cada caja."
MENSAJE_MEDIDAS = "Escribe las tres medidas de la caja en centímetros."
MENSAJE_PESO = "El peso debe ser mayor que cero."
# Lo que el diseño fija para todas las importadoras: no se configura.
VARIACION_MAXIMA_PCT = 10

FORMAS_PAGO = {
    "50-50": "50 % de anticipo y 50 % al llegar a bodega",
    "30-70": "30 % de anticipo y 70 % antes del despacho",
    "100": "100 % anticipado",
}
VIAS = {"maritimo": "marítimo", "aereo": "aéreo"}


class CondicionesPropuestaIncompletas(ValueError):
    """Falta un dato para enviar la propuesta; el mensaje dice cuál."""


def _texto(v: Optional[str], largo: int) -> Optional[str]:
    v = (v or "").strip()
    return v[:largo] or None


# ── Condiciones de la empresa (pantalla 3) ───────────────────────────────────

class RangoDias(BaseModel):
    minimo: int = Field(..., ge=1, le=730)
    maximo: int = Field(..., ge=1, le=730)

    @model_validator(mode="after")
    def maximo_no_menor(self):
        if self.maximo < self.minimo:
            raise ValueError("El máximo tiene que ser igual o mayor que el mínimo")
        return self


class CancelacionPropuesta(BaseModel):
    antes_orden: str = Field("Reintegro total.", max_length=300)
    en_fabricacion: str = Field("Se retienen los costos no recuperables acreditados.", max_length=300)
    despachada: str = Field("No se cancela.", max_length=300)


ESTADOS_HITO_PAGO = (
    "cotizacion_aceptada",
    "en_produccion",
    "transito_internacional",
    "aduana_nacionalizacion",
    "bodega_local",
    "entregado",
)


class HitoPagoPropuesta(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100)
    porcentaje: Decimal = Field(..., gt=0, le=100, max_digits=5, decimal_places=2)
    estado_condicion: Literal[
        "cotizacion_aceptada", "en_produccion", "transito_internacional",
        "aduana_nacionalizacion", "bodega_local", "entregado",
    ]
    condicion: str = Field(..., min_length=2, max_length=500)

    @field_validator("nombre", "condicion")
    @classmethod
    def normalizar_texto_hito(cls, valor: str) -> str:
        texto = valor.strip()
        if len(texto) < 2:
            raise ValueError("Completa el nombre y la condición del hito de pago.")
        return texto


class CondicionesPropuesta(BaseModel):
    """«Mi empresa › Condiciones de tus propuestas»."""
    bodega_ciudad: str = Field("", max_length=100)
    bodega_direccion: str = Field("", max_length=200)
    # Ciudades donde la entrega va incluida (la de la bodega y sus vecinas).
    ciudades_entrega_incluida: List[str] = Field(default_factory=list, max_length=30)
    # Para el resto de ciudades, lo que se propone por defecto.
    entrega_otras_ciudades: Literal["cliente", "fijo", "incluida"] = "cliente"
    tiempo_maritimo: RangoDias = Field(default_factory=lambda: RangoDias(minimo=40, maximo=50))
    tiempo_aereo: RangoDias = Field(default_factory=lambda: RangoDias(minimo=15, maximo=20))
    vigencia_dias: int = Field(15, ge=1, le=90)
    iva_pct: Literal[0, 5, 19] = 19
    forma_pago: str = Field("", max_length=500)
    seguro_incluido: bool = True
    tolerancia_pct: float = Field(3, ge=0, le=20)
    dias_reclamo: int = Field(3, ge=3, le=60)
    cancelacion: CancelacionPropuesta = Field(default_factory=CancelacionPropuesta)
    supuestos: str = Field(
        "Cambio de peso o volumen frente a lo informado por el proveedor.", max_length=500,
    )

    @field_validator("forma_pago")
    @classmethod
    def normalizar_forma_pago(cls, valor: str) -> str:
        texto = valor.strip()
        return FORMAS_PAGO.get(texto, texto)

    @field_validator("ciudades_entrega_incluida")
    @classmethod
    def limpiar_ciudades(cls, v: List[str]) -> List[str]:
        vistas, limpias = set(), []
        for ciudad in v:
            c = (ciudad or "").strip()[:100]
            if c and c.lower() not in vistas:
                vistas.add(c.lower())
                limpias.append(c)
        return limpias


def condiciones_de(db: Session, importador_id: str) -> CondicionesPropuesta:
    """Las guardadas, o las de por defecto si la empresa todavía no las llenó."""
    from services.configuracion import obtener

    crudo = obtener(db, CLAVE_CONDICIONES.format(importador_id=importador_id))
    if crudo:
        try:
            return CondicionesPropuesta.model_validate_json(crudo)
        except ValueError:
            pass
    return CondicionesPropuesta()


def tiene_condiciones(db: Session, importador_id: str) -> bool:
    from services.configuracion import obtener

    return bool(obtener(db, CLAVE_CONDICIONES.format(importador_id=importador_id)))


def guardar_condiciones(db: Session, importador_id: str, condiciones: CondicionesPropuesta,
                        usuario_id: Optional[str] = None) -> None:
    from services.configuracion import guardar

    guardar(db, CLAVE_CONDICIONES.format(importador_id=importador_id),
            condiciones.model_dump_json(), usuario_id)


# ── Formulario de la propuesta (pantalla 1) ──────────────────────────────────

class FormularioPropuesta(BaseModel):
    # 1 · Precio
    precio_unitario_usd: float = Field(..., gt=0, le=1_000_000, description="Precio por unidad en China (USD)")
    cantidad: float = Field(..., gt=0, le=100_000_000)
    logistica_valor: float = Field(..., ge=0, le=100_000_000_000,
                                   description="Logística y nacionalización, total del envío")
    logistica_moneda: Literal["USD", "COP"] = "USD"
    trm: float = Field(..., gt=0, le=100_000)
    iva_pct: Literal[0, 5, 19] = 19
    # 2 · Empaque y volumen. Opcional aquí para que un borrador se pueda guardar
    # a medias; al enviar lo exige `exigir_empaque`.
    pide_minimo: Optional[bool] = None
    cantidad_minima: Optional[int] = Field(None, gt=0, le=100_000_000)
    unidades_por_caja: Optional[int] = Field(None, gt=0, le=100_000_000)
    caja_largo_cm: Optional[float] = None
    caja_ancho_cm: Optional[float] = None
    caja_alto_cm: Optional[float] = None
    caja_peso_kg: Optional[float] = None
    # 3 · Entrega
    bodega_ciudad: str = Field(..., min_length=2, max_length=100)
    bodega_direccion: Optional[str] = Field(None, max_length=200)
    ciudad_destino: str = Field(..., min_length=2, max_length=100)
    descargue: str = Field(..., min_length=2, max_length=300)
    responsable_operativo: Optional[str] = Field(None, max_length=200)
    agencia: Optional[str] = Field(None, max_length=200)
    entrega_modo: Literal["incluida", "fijo", "cliente"]
    entrega_valor_cop: Optional[float] = Field(None, ge=0, le=10_000_000_000)
    flete_aprox_cop: Optional[float] = Field(None, ge=0, le=10_000_000_000)
    # 4 · Tiempo
    via: Literal["maritimo", "aereo"]
    dias_min: int = Field(..., ge=1, le=730)
    dias_max: int = Field(..., ge=1, le=730)
    # 5 · Permisos
    requiere_permisos: bool
    permiso_cual: Optional[str] = Field(None, max_length=200)
    permiso_gestiona: Literal["importadora", "cliente"] = "importadora"
    # Nota y desglose
    nota: Optional[str] = Field(None, max_length=1000)
    compartir_desglose_zarpi: bool = False
    hitos_pago: List[HitoPagoPropuesta] = Field(default_factory=list, max_length=10)

    @field_validator("caja_largo_cm", "caja_ancho_cm", "caja_alto_cm")
    @classmethod
    def medida_de_la_caja(cls, valor: Optional[float]) -> Optional[float]:
        return _un_decimal(valor, LADO_MAXIMO_CM, MENSAJE_MEDIDAS)

    @field_validator("caja_peso_kg")
    @classmethod
    def peso_de_la_caja(cls, valor: Optional[float]) -> Optional[float]:
        return _un_decimal(valor, PESO_MAXIMO_KG, MENSAJE_PESO)

    @model_validator(mode="after")
    def coherente(self):
        if self.pide_minimo is not True:
            self.cantidad_minima = None
        if self.dias_max < self.dias_min:
            raise ValueError("El máximo tiene que ser igual o mayor que el mínimo")
        if self.entrega_modo == "fijo" and not (self.entrega_valor_cop or 0) > 0:
            raise ValueError("Falta el valor de la entrega")
        if self.requiere_permisos and len((self.permiso_cual or "").strip()) < 2:
            raise ValueError("Falta cuál permiso o registro necesita el producto")
        if self.hitos_pago:
            if sum((hito.porcentaje for hito in self.hitos_pago), Decimal("0")) != Decimal("100"):
                raise ValueError("Los porcentajes de pago acordados deben sumar 100 %")
            orden_estados = {estado: indice for indice, estado in enumerate(ESTADOS_HITO_PAGO)}
            if any(
                orden_estados[anterior.estado_condicion] > orden_estados[siguiente.estado_condicion]
                for anterior, siguiente in zip(self.hitos_pago, self.hitos_pago[1:])
            ):
                raise ValueError("Los hitos de pago deben seguir el orden de las etapas de la operación")
        self.bodega_ciudad = self.bodega_ciudad.strip()
        self.ciudad_destino = self.ciudad_destino.strip()
        self.descargue = _texto(self.descargue, 300) or ""
        if len(self.descargue) < 2:
            raise ValueError("Indica las condiciones de descargue.")
        self.bodega_direccion = _texto(self.bodega_direccion, 200)
        self.responsable_operativo = _texto(self.responsable_operativo, 200)
        self.agencia = _texto(self.agencia, 200)
        self.permiso_cual = _texto(self.permiso_cual, 200) if self.requiere_permisos else None
        self.nota = _texto(self.nota, 1000)
        if self.entrega_modo != "fijo":
            self.entrega_valor_cop = None
        if self.entrega_modo != "cliente":
            self.flete_aprox_cop = None
        return self


def _un_decimal(valor: Optional[float], maximo: float, mensaje: str) -> Optional[float]:
    if valor is None:
        return None
    redondeado = _redondear(valor * 10) / 10 if 0 < valor <= maximo else 0
    if redondeado <= 0:
        raise ValueError(mensaje)
    return redondeado


def falta_de_empaque(f: FormularioPropuesta | dict) -> Optional[str]:
    """Lo primero que falta de la sección «Empaque y volumen», o None."""
    d = f if isinstance(f, dict) else f.model_dump()
    if not isinstance(d.get("pide_minimo"), bool):
        return MENSAJE_PIDE_MINIMO
    if d["pide_minimo"] and not d.get("cantidad_minima"):
        return MENSAJE_CANTIDAD_MINIMA
    if not d.get("unidades_por_caja"):
        return MENSAJE_UNIDADES_CAJA
    if not all(d.get(f"caja_{lado}_cm") for lado in ("largo", "ancho", "alto")):
        return MENSAJE_MEDIDAS
    return None


def exigir_empaque(f: FormularioPropuesta | dict) -> None:
    """El comprador siempre recibe cuántas cajas son y cuánto ocupan."""
    falta = falta_de_empaque(f)
    if falta:
        raise CondicionesPropuestaIncompletas(falta)


def calcular_empaque(f: FormularioPropuesta) -> Optional[dict]:
    """Cajas, volumen y peso del pedido, o None si faltan datos. Mismo cálculo
    que `calcularEmpaque` en `calculo.ts`: las medidas tienen un decimal, así
    que el volumen se calcula con enteros (décimas de centímetro)."""
    if not f.unidades_por_caja or not (f.caja_largo_cm and f.caja_ancho_cm and f.caja_alto_cm):
        return None
    cajas = math.ceil(f.cantidad / f.unidades_por_caja)
    volumen = 1
    for lado in (f.caja_largo_cm, f.caja_ancho_cm, f.caja_alto_cm):
        volumen *= _redondear(lado * 10)
    return {
        "cajas": cajas,
        "m3_por_caja": _redondear(volumen / 1e6) / 1e3,
        "m3_total": _redondear(cajas * volumen / 1e7) / 1e2,
        "peso_total_kg": (
            _redondear(cajas * _redondear(f.caja_peso_kg * 10)) / 10 if f.caja_peso_kg else None
        ),
    }


def calcular(f: FormularioPropuesta) -> dict:
    """Totales en pesos. Mismo cálculo que `features/propuestas/calculo.ts`."""
    producto_usd = f.precio_unitario_usd * f.cantidad
    producto_cop = producto_usd * f.trm
    logistica_cop = f.logistica_valor * f.trm if f.logistica_moneda == "USD" else f.logistica_valor
    entrega_cop = (f.entrega_valor_cop or 0) if f.entrega_modo == "fijo" else 0
    subtotal = producto_cop + logistica_cop + entrega_cop
    iva = subtotal * f.iva_pct / 100
    total = subtotal + iva
    return {
        "producto_usd": _redondear(producto_usd * 100) / 100,
        "producto_cop": _redondear(producto_cop),
        "logistica_cop": _redondear(logistica_cop),
        "entrega_cop": _redondear(entrega_cop),
        "subtotal_cop": _redondear(subtotal),
        "iva_cop": _redondear(iva),
        "total_cop": _redondear(total),
        "unitario_sin_iva_cop": _redondear(subtotal / f.cantidad),
        "unitario_cop": _redondear(total / f.cantidad),
        "unitario_usd": _redondear(total / f.cantidad / f.trm * 100) / 100,
        "total_usd": _redondear(total / f.trm * 100) / 100,
    }


def _redondear(valor: float) -> int:
    """Redondeo no negativo equivalente a Math.round del formulario web."""
    return math.floor(valor + 0.5)


def _pesos(n: float) -> str:
    return "$" + f"{round(n):,}".replace(",", ".")


def texto_tiempo(f: FormularioPropuesta | dict) -> str:
    d = f if isinstance(f, dict) else f.model_dump()
    return f"De {d['dias_min']} a {d['dias_max']} días desde el anticipo, {VIAS.get(d['via'], d['via'])}"


def misma_ciudad(una: Optional[str], otra: Optional[str]) -> bool:
    """«Bogotá» y «bogota » son la misma. Igual que `mismaCiudad` en `calculo.ts`."""
    def limpia(x: Optional[str]) -> str:
        sin_tildes = unicodedata.normalize("NFD", x or "")
        return " ".join("".join(c for c in sin_tildes if not unicodedata.combining(c)).lower().split())

    return bool(limpia(una)) and limpia(una) == limpia(otra)


def texto_entrega(f: dict) -> str:
    """Hasta dónde llega el precio, en las palabras que lee el comprador. Mismas
    frases que `resumenEntrega` en `calculo.ts`."""
    ciudad = f.get("ciudad_destino")
    if f.get("entrega_modo") == "cliente" and misma_ciudad(f.get("bodega_ciudad"), ciudad):
        return f"Entrega en la bodega de la importadora en {f.get('bodega_ciudad')}."
    if f.get("entrega_modo") == "cliente":
        aprox = f.get("flete_aprox_cop")
        flete = f"el flete, aprox. {_pesos(aprox)}, lo pagas al recibir" if aprox else "el flete lo pagas al recibir"
        return (f"Puesto en la bodega de la importadora en {f.get('bodega_ciudad')}. "
                f"Hasta {ciudad} va por transportadora; {flete}.")
    if f.get("entrega_modo") == "fijo":
        valor = f.get("entrega_valor_cop")
        return f"Entrega en tu dirección en {ciudad}{f' por {_pesos(valor)}' if valor else ''}, que va en la factura."
    return f"Entrega en tu dirección en {ciudad}, todo incluido."


def _vigencia(dias: int) -> str:
    from services.tendencias_calculo import hoy_bogota

    return (hoy_bogota() + timedelta(days=dias)).isoformat()


def renovar_vigencia(texto: Optional[str]) -> Optional[str]:
    """Los días de vigencia cuentan desde que el comprador recibe la propuesta,
    no desde que se guardó el borrador."""
    datos = leer(texto)
    if not datos:
        return texto
    dias = (datos.get("condiciones") or {}).get("vigencia_dias") or CondicionesPropuesta().vigencia_dias
    return json.dumps({**datos, "vigencia_hasta": _vigencia(int(dias))}, ensure_ascii=False)


def vencio_el(texto: Optional[str]) -> Optional[date]:
    """El último día en que se pudo elegir, si ya pasó (hora de Colombia); None si
    sigue vigente o es de las anteriores, que no tienen vigencia."""
    from services.tendencias_calculo import hoy_bogota

    datos = leer(texto)
    try:
        hasta = date.fromisoformat(str(datos["vigencia_hasta"])[:10]) if datos else None
    except (KeyError, ValueError):
        return None
    return hasta if hasta and hasta < hoy_bogota() else None


def incoterm_para(propuesta, rol: Optional[str]) -> Optional[str]:
    """El comprador lee qué incluye y dónde recibe, no la sigla. Las propuestas
    del formato anterior la conservan porque es lo único que dice su alcance."""
    return None if rol == "solicitante" and leer(propuesta.condiciones_adicionales) else propuesta.incoterm


def armar(db: Session, f: FormularioPropuesta, importador_id: str) -> dict:
    """Lo que se guarda en `condiciones_adicionales` y los campos de la propuesta."""
    condiciones = condiciones_de(db, importador_id)
    if not condiciones.forma_pago:
        raise CondicionesPropuestaIncompletas(
            "Indica la forma de pago en las condiciones de tu empresa antes de enviar la propuesta."
        )
    totales = calcular(f)
    formulario = f.model_dump(mode="json")
    for hito in formulario.get("hitos_pago", []):
        hito["porcentaje"] = float(hito["porcentaje"])
    datos = {
        "schema": ESQUEMA,
        "formulario": formulario,
        "totales": totales,
        "empaque": calcular_empaque(f),
        "condiciones": condiciones.model_dump(),
        "vigencia_hasta": _vigencia(condiciones.vigencia_dias),
        "variacion_maxima_pct": VARIACION_MAXIMA_PCT,
    }
    return {
        "precio_ofrecido_usd": totales["total_usd"],
        "tiempo_estimado_entrega": texto_tiempo(f)[:100],
        # Precio puesto en Colombia, con aranceles y nacionalización.
        "incoterm": "DDP",
        "condiciones_adicionales": json.dumps(datos, ensure_ascii=False),
        "cantidad": f.cantidad,
        "moq_unit": "unidades",
    }


def leer(texto: Optional[str]) -> Optional[dict]:
    """Los datos de una propuesta del formato nuevo, o None si es de las anteriores."""
    if not texto:
        return None
    try:
        datos = json.loads(texto)
    except (TypeError, ValueError):
        return None
    if isinstance(datos, dict) and datos.get("schema") == ESQUEMA and isinstance(datos.get("totales"), dict):
        return datos
    return None


def proyectar_datos_propuesta(datos: dict, rol: Optional[str]) -> dict:
    """Devuelve el desglose solo a la empresa y a Zarpi cuando fue compartido."""
    formulario = datos.get("formulario")
    totales = datos.get("totales")
    if not isinstance(formulario, dict) and not isinstance(totales, dict):
        return datos

    if rol in ("importador", "asesor"):
        return datos
    if (
        rol in ("admin", "soporte")
        and isinstance(formulario, dict)
        and formulario.get("compartir_desglose_zarpi") is True
    ):
        return datos

    formulario_publico = formulario
    if isinstance(formulario, dict):
        formulario_publico = dict(formulario)
        for campo in (
            "precio_unitario_usd",
            "logistica_valor",
            "logistica_moneda",
            "trm",
            "compartir_desglose_zarpi",
            "mostrar_desglose",
        ):
            formulario_publico.pop(campo, None)

    totales_publicos = totales
    if isinstance(totales, dict):
        totales_publicos = dict(totales)
        for campo in ("producto_usd", "producto_cop", "logistica_cop", "entrega_cop"):
            totales_publicos.pop(campo, None)

    return {
        **datos,
        "formulario": formulario_publico,
        "totales": totales_publicos,
    }


def proyectar_condiciones_adicionales(texto: Optional[str], rol: Optional[str]) -> Optional[str]:
    """Proyecta el JSON de una propuesta, incluso si conserva el flag histórico."""
    if not texto:
        return texto
    try:
        datos = json.loads(texto)
    except (TypeError, ValueError):
        return texto
    if not isinstance(datos, dict):
        return texto

    proyectados = proyectar_datos_propuesta(datos, rol)
    if proyectados is datos:
        return texto
    return json.dumps(proyectados, ensure_ascii=False)


def monto_a_pagar(texto: Optional[str]) -> Optional[str]:
    """«$21.364.784 (COP, IVA incluido)» para la solicitud de pago, o None."""
    datos = leer(texto)
    if not datos:
        return None
    return f"{_pesos(datos['totales']['total_cop'])} (COP, IVA incluido)"
