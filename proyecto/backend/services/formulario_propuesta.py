"""Formato único de propuesta: el precio por unidad puesto en la bodega del comprador.

Desde el 20 dic 2026 todas las importadoras llenan las mismas cinco líneas, en
pesos por unidad (`LineasPrecio`); el IVA se calcula y la suma es el precio puesto
en bodega, que nadie escribe a mano. Con las líneas van las fotos reales, si es el
mismo producto de la referencia o una alternativa, las especificaciones, qué
incluye, los días hasta la bodega y el anticipo. El comprador ve el desglose.

Las propuestas anteriores (precio en China en USD y total de logística, sin
`lineas`) se siguen leyendo y mostrando con su cálculo de entonces, pero ya no se
envían: al editarlas se llenan las líneas.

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
import re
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
# Las propuestas con precio libre (sin las cinco líneas) ya no se envían. Las pruebas de
# cupos, plazos y permisos, que no tratan del precio, lo apagan en `conftest.py`.
SOLO_FORMATO_UNICO = True

# Lo que el diseño fija para todas las importadoras: no se configura.
VARIACION_MAXIMA_PCT = 10
ANTICIPO_MAXIMO_PCT = 50
FOTOS_MINIMAS = 3
FOTOS_MAXIMAS = 10
MENSAJE_LINEAS = "Completa todas las líneas del precio."
MENSAJE_FOTO = "Sube una foto del producto."
MENSAJE_FOTOS_MINIMAS = f"Sube al menos {FOTOS_MINIMAS} fotos reales del producto."
MENSAJE_FOTO_INVALIDA = "Sube las fotos desde la propuesta: imágenes del producto, y el video en MP4, MOV o WebM."
MENSAJE_MISMO = "Indica si es el mismo producto de la referencia o una alternativa similar."
MENSAJE_QUE_CAMBIA = "Explica qué cambia frente a la referencia y por qué."
MENSAJE_ESPECIFICACIONES = "Escribe al menos una especificación del producto."
MENSAJE_DIAS = "Indica en cuántos días llega a la bodega."
MENSAJE_ANTICIPO = f"El anticipo va de 0 a {ANTICIPO_MAXIMO_PCT} %."
MENSAJE_CONTACTO = (
    "Quita los datos de contacto o enlaces de la propuesta. Se comparten cuando el comprador te elige y confirmas."
)
# Escalones de cantidad (cotizar por presupuesto, 20 dic 2026): hasta tres
# cantidades con su precio por unidad. El primero lleva las cinco líneas; los
# demás, solo el precio, y sus líneas se reparten en la misma proporción.
ESCALONES_MAXIMOS = 3
# Más del doble del último escalón ya no sale de la tabla: se pide el precio.
FACTOR_ULTIMO_ESCALON = 2
MENSAJE_ESCALONES = f"Puedes ofrecer hasta {ESCALONES_MAXIMOS} escalones."
MENSAJE_ESCALON_REPETIDO = "Cada escalón debe tener una cantidad distinta."
MENSAJE_ESCALON_PRECIO = "Escribe el precio por unidad de cada escalón."
MENSAJE_BAJO_PRIMER_ESCALON = "La cantidad no puede ser menor que la del primer escalón."
# Bloque 1 · punto 7: una línea por cada referencia extra de la solicitud.
REFERENCIAS_EXTRA_MAXIMAS = 9
MENSAJE_REF_ESCALONES = "Con varias referencias no se ofrecen escalones."
MENSAJE_REF_FALTA = "Cotiza cada referencia de la solicitud o márcala «No la trabajo»."
MENSAJE_REF_MOTIVO = "Explica por qué no trabajas esa referencia."
MENSAJE_REF_PRECIO = "Escribe la cantidad y el precio por unidad de cada referencia."
MENSAJE_REF_EMPAQUE = "Completa el empaque de cada referencia: unidades por caja y las tres medidas."
MENSAJE_REF_RANGO = "Para esa referencia puedes pedir de {desde} a {hasta} unidades."

# Las cinco líneas del precio, en el orden en que se leen. El texto que ve la
# gente está en `LINEAS_PRECIO` de `calculo.ts`.
LINEAS = ("producto", "flete_internacional", "aranceles", "transporte_bodega", "servicio")
INCLUYE = ("producto", "flete", "nacionalizacion", "iva", "entrega")
# Lo que no se incluye no puede tener valor en su línea.
LINEA_DE_INCLUYE = {"flete": "flete_internacional", "nacionalizacion": "aranceles", "entrega": "transporte_bodega"}
RUTA_ARCHIVO = re.compile(r"^/documentos/archivos/([0-9a-fA-F-]{36})/descargar$")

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

class LineasPrecio(BaseModel):
    """Pesos por unidad, sin IVA. Vacías en un borrador; al enviar se exigen las cinco."""
    producto: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    flete_internacional: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    aranceles: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    transporte_bodega: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    servicio: Optional[int] = Field(None, ge=0, le=1_000_000_000)


class Especificacion(BaseModel):
    nombre: str = Field(..., max_length=40)
    valor: str = Field(..., max_length=120)


class Escalon(BaseModel):
    """Una cantidad y su precio por unidad sin IVA. El servidor llena las líneas."""
    cantidad: float = Field(..., gt=0, le=100_000_000)
    precio_unidad: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    lineas: Optional[LineasPrecio] = None


class ReferenciaPropuesta(BaseModel):
    """Una referencia extra de la solicitud: su cantidad, su precio por unidad sin
    IVA puesto en la bodega del comprador y su empaque, o «No la trabajo»."""
    ref_id: str = Field(..., min_length=1, max_length=12)
    # Lo copia el servidor de la solicitud.
    nombre: Optional[str] = Field(None, max_length=255)
    no_la_trabajo: bool = False
    motivo: Optional[str] = Field(None, max_length=300)
    cantidad: Optional[float] = Field(None, gt=0, le=100_000_000)
    # La que cotizó la importadora; si el comprador cambia `cantidad`, el rango sale de esta.
    cantidad_cotizada: Optional[float] = Field(None, gt=0, le=100_000_000)
    precio_unidad: Optional[int] = Field(None, ge=0, le=1_000_000_000)
    unidades_por_caja: Optional[int] = Field(None, gt=0, le=100_000_000)
    caja_largo_cm: Optional[float] = None
    caja_ancho_cm: Optional[float] = None
    caja_alto_cm: Optional[float] = None
    caja_peso_kg: Optional[float] = None

    @field_validator("caja_largo_cm", "caja_ancho_cm", "caja_alto_cm")
    @classmethod
    def medida_de_la_caja(cls, valor: Optional[float]) -> Optional[float]:
        return _un_decimal(valor, LADO_MAXIMO_CM, MENSAJE_MEDIDAS)

    @field_validator("caja_peso_kg")
    @classmethod
    def peso_de_la_caja(cls, valor: Optional[float]) -> Optional[float]:
        return _un_decimal(valor, PESO_MAXIMO_KG, MENSAJE_PESO)

    @model_validator(mode="after")
    def limpia(self):
        if self.no_la_trabajo:
            self.motivo = _texto(self.motivo, 300)
            self.cantidad = self.cantidad_cotizada = self.precio_unidad = self.unidades_por_caja = None
            self.caja_largo_cm = self.caja_ancho_cm = self.caja_alto_cm = self.caja_peso_kg = None
        else:
            self.motivo = None
        return self

    @property
    def cotizada(self) -> bool:
        return not self.no_la_trabajo and bool(self.cantidad and self.precio_unidad)


def _escalar(base: LineasPrecio, precio: int) -> LineasPrecio:
    """Las líneas del primer escalón llevadas a otro precio, en la misma proporción.
    Se redondea hacia abajo y el resto va al producto, para que sumen exacto.
    Igual que `escalarLineas` en `calculo.ts`."""
    total = sum(getattr(base, x) for x in LINEAS)
    otras = {x: getattr(base, x) * precio // total for x in LINEAS if x != "producto"}
    return LineasPrecio(producto=precio - sum(otras.values()), **otras)


class FormularioPropuesta(BaseModel):
    # La cantidad que se cotiza. Con escalones es la del escalón que se muestra
    # (o la que eligió el comprador) y `lineas` son las de ese escalón.
    cantidad: float = Field(..., gt=0, le=100_000_000)
    escalones: List[Escalon] = Field(default_factory=list)
    # Las referencias extra de la solicitud (la primera es la de `lineas`).
    referencias: List[ReferenciaPropuesta] = Field(default_factory=list, max_length=REFERENCIAS_EXTRA_MAXIMAS)
    # El nombre de la primera referencia; lo pone el servidor cuando hay varias.
    nombre_principal: Optional[str] = Field(None, max_length=255)
    iva_pct: Literal[0, 5, 19] = 19
    # Formato único (ver el encabezado). Sin `lineas`, la propuesta es de las anteriores.
    lineas: Optional[LineasPrecio] = None
    incluye: List[Literal["producto", "flete", "nacionalizacion", "iva", "entrega"]] = Field(
        default_factory=lambda: list(INCLUYE))
    anticipo_pct: Optional[int] = None
    fotos: List[str] = Field(default_factory=list, max_length=FOTOS_MAXIMAS)
    video: Optional[str] = Field(None, max_length=200)
    es_alternativa: Optional[bool] = None
    que_cambia: Optional[str] = Field(None, max_length=500)
    especificaciones: List[Especificacion] = Field(default_factory=list, max_length=12)
    # Precio de las propuestas anteriores al formato único. La TRM de las nuevas la
    # pone el servidor: solo sirve para las métricas en dólares.
    precio_unitario_usd: Optional[float] = Field(None, gt=0, le=1_000_000)
    logistica_valor: Optional[float] = Field(None, ge=0, le=100_000_000_000)
    logistica_moneda: Literal["USD", "COP"] = "USD"
    trm: Optional[float] = Field(None, gt=0, le=100_000)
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
    descargue: str = Field("", max_length=300)
    responsable_operativo: Optional[str] = Field(None, max_length=200)
    agencia: Optional[str] = Field(None, max_length=200)
    entrega_modo: Literal["incluida", "fijo", "cliente"] = "incluida"
    entrega_valor_cop: Optional[float] = Field(None, ge=0, le=10_000_000_000)
    flete_aprox_cop: Optional[float] = Field(None, ge=0, le=10_000_000_000)
    # 4 · Tiempo
    via: Literal["maritimo", "aereo"]
    # En el formato único son el mismo número: los días calendario hasta la bodega.
    dias_min: Optional[int] = Field(None, ge=1, le=730)
    dias_max: Optional[int] = Field(None, ge=1, le=730)
    # 5 · Permisos
    # Sin responder en un borrador; al enviar se exige (revisión 9 dic: guardar a medias).
    requiere_permisos: Optional[bool] = None
    permiso_cual: Optional[str] = Field(None, max_length=200)
    permiso_gestiona: Literal["importadora", "cliente"] = "importadora"
    # Nota y desglose
    nota: Optional[str] = Field(None, max_length=1000)
    compartir_desglose_zarpi: bool = False
    hitos_pago: List[HitoPagoPropuesta] = Field(default_factory=list, max_length=10)

    @field_validator("escalones")
    @classmethod
    def hasta_tres_escalones(cls, valor: List[Escalon]) -> List[Escalon]:
        if len(valor) > ESCALONES_MAXIMOS:
            raise ValueError(MENSAJE_ESCALONES)
        return valor

    @field_validator("caja_largo_cm", "caja_ancho_cm", "caja_alto_cm")
    @classmethod
    def medida_de_la_caja(cls, valor: Optional[float]) -> Optional[float]:
        return _un_decimal(valor, LADO_MAXIMO_CM, MENSAJE_MEDIDAS)

    @field_validator("caja_peso_kg")
    @classmethod
    def peso_de_la_caja(cls, valor: Optional[float]) -> Optional[float]:
        return _un_decimal(valor, PESO_MAXIMO_KG, MENSAJE_PESO)

    @field_validator("anticipo_pct")
    @classmethod
    def anticipo_en_rango(cls, valor: Optional[int]) -> Optional[int]:
        if valor is not None and not 0 <= valor <= ANTICIPO_MAXIMO_PCT:
            raise ValueError(MENSAJE_ANTICIPO)
        return valor

    @field_validator("fotos")
    @classmethod
    def fotos_de_zarpi(cls, valor: List[str]) -> List[str]:
        fotos = list(dict.fromkeys(f.strip() for f in valor if f and f.strip()))
        if any(not RUTA_ARCHIVO.match(f) for f in fotos):
            raise ValueError(MENSAJE_FOTO_INVALIDA)
        return fotos

    @field_validator("video")
    @classmethod
    def video_de_zarpi(cls, valor: Optional[str]) -> Optional[str]:
        valor = (valor or "").strip() or None
        if valor and not RUTA_ARCHIVO.match(valor):
            raise ValueError(MENSAJE_FOTO_INVALIDA)
        return valor

    def _formato_unico(self) -> None:
        """Lo que se desprende de las líneas: entrega, días y calendario de pagos."""
        self.incluye = [x for x in INCLUYE if x in self.incluye or x == "producto"]
        for concepto, linea in LINEA_DE_INCLUYE.items():
            if concepto not in self.incluye:
                setattr(self.lineas, linea, 0)
        if self.escalones:
            self._escalones()
        self.entrega_modo = "incluida" if "entrega" in self.incluye else "cliente"
        self.dias_min = self.dias_max = self.dias_max or self.dias_min
        self.precio_unitario_usd = self.logistica_valor = None
        self.logistica_moneda = "USD"
        self.que_cambia = _texto(self.que_cambia, 500) if self.es_alternativa else None
        self.especificaciones = [
            Especificacion(nombre=e.nombre.strip(), valor=e.valor.strip())
            for e in self.especificaciones if e.nombre.strip() and e.valor.strip()
        ]
        if self.anticipo_pct is None:
            return
        if not self.hitos_pago:
            self.hitos_pago = hitos_del_anticipo(self.anticipo_pct)
        al_aceptar = sum((h.porcentaje for h in self.hitos_pago
                          if h.estado_condicion == ESTADOS_HITO_PAGO[0]), Decimal("0"))
        if al_aceptar != Decimal(self.anticipo_pct):
            raise ValueError("Las etapas de pago tienen que empezar con el anticipo que indicaste.")

    def _escalones(self) -> None:
        """Ordena los escalones, reparte las líneas y deja en `lineas` las del
        escalón que le toca a `cantidad` (el más alto que alcanza)."""
        escalones = sorted(self.escalones, key=lambda e: e.cantidad)
        if len({e.cantidad for e in escalones}) != len(escalones):
            raise ValueError(MENSAJE_ESCALON_REPETIDO)
        if self.cantidad < escalones[0].cantidad:
            raise ValueError(MENSAJE_BAJO_PRIMER_ESCALON)
        base = (escalones[0].lineas or self.lineas).model_copy()
        for concepto, linea in LINEA_DE_INCLUYE.items():
            if concepto not in self.incluye:
                setattr(base, linea, 0)
        completa = all(getattr(base, x) is not None for x in LINEAS) and bool(base.producto)
        escalones[0].lineas = base
        escalones[0].precio_unidad = sum(getattr(base, x) for x in LINEAS) if completa else None
        for e in escalones[1:]:
            e.lineas = _escalar(base, e.precio_unidad) if completa and e.precio_unidad else None
        self.escalones = escalones
        aplica = [e for e in escalones if e.cantidad <= self.cantidad][-1]
        if aplica.lineas is not None:
            self.lineas = aplica.lineas.model_copy()

    @model_validator(mode="after")
    def coherente(self):
        if self.pide_minimo is not True:
            self.cantidad_minima = None
        if self.referencias:
            if len(self.escalones) > 1:
                raise ValueError(MENSAJE_REF_ESCALONES)
            if len({r.ref_id for r in self.referencias}) != len(self.referencias):
                raise ValueError(MENSAJE_REF_FALTA)
        if self.lineas is not None:
            self._formato_unico()
        elif not (self.precio_unitario_usd and self.logistica_valor is not None and self.trm
                  and self.dias_min and self.dias_max):
            raise ValueError(MENSAJE_LINEAS)
        if self.dias_min and self.dias_max and self.dias_max < self.dias_min:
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
        if self.lineas is None and len(self.descargue) < 2:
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


def hitos_del_anticipo(anticipo_pct: int) -> List[HitoPagoPropuesta]:
    """Anticipo al aceptar y saldo al llegar a bodega, la forma de pago más común."""
    hitos = [HitoPagoPropuesta(
        nombre="Saldo", porcentaje=Decimal(100 - anticipo_pct), estado_condicion="bodega_local",
        condicion="Al llegar a la bodega, antes de la entrega",
    )]
    if anticipo_pct:
        hitos.insert(0, HitoPagoPropuesta(
            nombre="Anticipo", porcentaje=Decimal(anticipo_pct), estado_condicion="cotizacion_aceptada",
            condicion="Al aceptar la operación",
        ))
    return hitos


def _forma_de_pago(hitos: List[HitoPagoPropuesta]) -> str:
    return ", ".join(f"{float(h.porcentaje):g} % {h.nombre.lower()}" for h in hitos)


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


def falta_para_enviar(f: FormularioPropuesta | dict) -> Optional[str]:
    """Lo primero que le falta a la propuesta para llegarle al comprador, o None."""
    d = f if isinstance(f, dict) else f.model_dump()
    lineas = d.get("lineas") or {}
    if not lineas and not SOLO_FORMATO_UNICO:
        return falta_de_empaque(d)
    if any(lineas.get(x) is None for x in LINEAS) or not lineas.get("producto"):
        return MENSAJE_LINEAS
    if any(not e.get("precio_unidad") for e in (d.get("escalones") or [])[1:]):
        return MENSAJE_ESCALON_PRECIO
    fotos = d.get("fotos") or []
    if len(fotos) < FOTOS_MINIMAS:
        return MENSAJE_FOTOS_MINIMAS if fotos else MENSAJE_FOTO
    if not isinstance(d.get("es_alternativa"), bool):
        return MENSAJE_MISMO
    if d["es_alternativa"] and len(d.get("que_cambia") or "") < 10:
        return MENSAJE_QUE_CAMBIA
    if not d.get("especificaciones"):
        return MENSAJE_ESPECIFICACIONES
    if not d.get("dias_max"):
        return MENSAJE_DIAS
    if d.get("anticipo_pct") is None:
        return MENSAJE_ANTICIPO
    if d.get("requiere_permisos") is None:
        return "Indica si el producto necesita registros o permisos."
    for r in d.get("referencias") or []:
        if r.get("no_la_trabajo"):
            if len(r.get("motivo") or "") < 5:
                return MENSAJE_REF_MOTIVO
        elif not r.get("cantidad") or not r.get("precio_unidad"):
            return MENSAJE_REF_PRECIO
    falta = falta_de_empaque(d)
    if falta:
        return falta
    for r in d.get("referencias") or []:
        if not r.get("no_la_trabajo") and not (
                r.get("unidades_por_caja") and all(r.get(f"caja_{lado}_cm") for lado in ("largo", "ancho", "alto"))):
            return MENSAJE_REF_EMPAQUE
    return None


def revisar_referencias(f: FormularioPropuesta, de_la_solicitud: Optional[list], para_enviar: bool,
                        nombre_principal: Optional[str] = None) -> None:
    """Las líneas de la propuesta son las referencias extra de la solicitud, en su
    orden y con su nombre. Un borrador puede tenerlas a medias."""
    de_la_solicitud = de_la_solicitud or []
    por_id = {r.ref_id: r for r in f.referencias}
    if set(por_id) - {r["id"] for r in de_la_solicitud}:
        raise CondicionesPropuestaIncompletas(MENSAJE_REF_FALTA)
    if para_enviar and len(por_id) != len(de_la_solicitud):
        raise CondicionesPropuestaIncompletas(MENSAJE_REF_FALTA)
    ordenadas = []
    for r in de_la_solicitud:
        linea = por_id.get(r["id"])
        if linea is None:
            continue
        linea.nombre = r.get("nombre")
        if linea.cotizada and not linea.cantidad_cotizada:
            linea.cantidad_cotizada = linea.cantidad
        ordenadas.append(linea)
    f.referencias = ordenadas
    f.nombre_principal = nombre_principal if ordenadas else None


def exigir_completa(f: FormularioPropuesta | dict) -> None:
    falta = falta_para_enviar(f)
    if falta:
        raise CondicionesPropuestaIncompletas(falta)


def revisar_archivos_y_contacto(db: Session, f: FormularioPropuesta, importador_id: str) -> None:
    """Las fotos y el video los subió alguien de la empresa, y los textos no traen contacto."""
    from models.documental import Archivo
    from models.usuario import Usuario
    from utils.contacto_prohibido import contiene_contacto

    esperados = {RUTA_ARCHIVO.match(ruta).group(1): tipo
                 for ruta, tipo in [(foto, "imagen") for foto in f.fotos] + [(v, "video") for v in (f.video,) if v]}
    if esperados:
        propios = db.query(Archivo.id, Archivo.tipo_recurso).join(Usuario, Usuario.id == Archivo.owner_user_id).filter(
            Archivo.id.in_(esperados), Archivo.deleted_at.is_(None), Usuario.importador_id == importador_id,
        ).all()
        if {a.id: a.tipo_recurso for a in propios} != esperados:
            raise CondicionesPropuestaIncompletas(MENSAJE_FOTO_INVALIDA)
    textos = [f.que_cambia, f.nota, *(f"{e.nombre} {e.valor}" for e in f.especificaciones)]
    if f.lineas is not None and any(contiene_contacto(t) for t in textos if t):
        raise CondicionesPropuestaIncompletas(MENSAJE_CONTACTO)


def es_foto_de_propuesta_visible(db: Session, archivo_id: str, usuario) -> bool:
    """Las fotos que subió la importadora las ven su equipo y el comprador de la
    solicitud, desde que la propuesta se envía."""
    from models.cotizacion import Cotizacion
    from models.propuesta import EstadoPropuesta, Propuesta

    if usuario is None:
        return False
    filas = db.query(Propuesta.importador_id, Propuesta.estado, Cotizacion.solicitante_id).join(
        Cotizacion, Cotizacion.id == Propuesta.cotizacion_id,
    ).filter(Propuesta.condiciones_adicionales.like(f"%{archivo_id}%")).all()
    return any(
        (usuario.importador_id and fila.importador_id == usuario.importador_id)
        or (fila.solicitante_id == usuario.id and fila.estado != EstadoPropuesta.borrador.value)
        for fila in filas
    )


def _empaque_de(cantidad: float, por_caja, largo, ancho, alto, peso) -> Optional[dict]:
    if not por_caja or not (largo and ancho and alto):
        return None
    cajas = math.ceil(cantidad / por_caja)
    volumen = 1
    for lado in (largo, ancho, alto):
        volumen *= _redondear(lado * 10)
    return {
        "cajas": cajas,
        "m3_por_caja": _redondear(volumen / 1e6) / 1e3,
        "m3_total": _redondear(cajas * volumen / 1e7) / 1e2,
        "peso_total_kg": _redondear(cajas * _redondear(peso * 10)) / 10 if peso else None,
    }


def calcular_empaque(f: FormularioPropuesta) -> Optional[dict]:
    """Cajas, volumen y peso del pedido, o None si faltan datos. Mismo cálculo
    que `calcularEmpaque` en `calculo.ts`: las medidas tienen un decimal, así
    que el volumen se calcula con enteros (décimas de centímetro). Con varias
    referencias, la suma de todas las cotizadas y el detalle en `referencias`."""
    principal = _empaque_de(f.cantidad, f.unidades_por_caja, f.caja_largo_cm, f.caja_ancho_cm,
                            f.caja_alto_cm, f.caja_peso_kg)
    if principal is None or not any(r.cotizada for r in f.referencias):
        return principal
    total = dict(principal)
    detalle = []
    for r in f.referencias:
        if not r.cotizada:
            continue
        e = _empaque_de(r.cantidad, r.unidades_por_caja, r.caja_largo_cm, r.caja_ancho_cm,
                        r.caja_alto_cm, r.caja_peso_kg)
        if e is None:
            return None
        detalle.append({"ref_id": r.ref_id, **e})
        total["cajas"] += e["cajas"]
        total["m3_total"] = _redondear((total["m3_total"] + e["m3_total"]) * 100) / 100
        total["peso_total_kg"] = (
            _redondear((total["peso_total_kg"] + e["peso_total_kg"]) * 10) / 10
            if total["peso_total_kg"] is not None and e["peso_total_kg"] is not None else None)
    total["referencias"] = detalle
    return total


def calcular(f: FormularioPropuesta) -> dict:
    """Totales en pesos. Mismo cálculo que `features/propuestas/calculo.ts`."""
    if f.lineas is not None:
        return _calcular_lineas(f)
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


def _calcular_lineas(f: FormularioPropuesta) -> dict:
    """El precio en bodega se cierra por unidad y el total es ese precio por la cantidad."""
    lineas = {x: getattr(f.lineas, x) or 0 for x in LINEAS}
    base = sum(lineas.values())
    iva_unidad = _redondear(base * f.iva_pct / 100) if "iva" in f.incluye else 0
    unidad = base + iva_unidad
    subtotal, iva = _redondear(base * f.cantidad), _redondear(iva_unidad * f.cantidad)
    producto = _redondear(lineas["producto"] * f.cantidad)
    # Varias referencias: cada una a su precio en bodega; el total es la suma.
    referencias = []
    for r in f.referencias:
        if not r.cotizada:
            continue
        iva_r = _redondear(r.precio_unidad * f.iva_pct / 100) if "iva" in f.incluye else 0
        sub_r, iva_total_r = _redondear(r.precio_unidad * r.cantidad), _redondear(iva_r * r.cantidad)
        referencias.append({"ref_id": r.ref_id, "cantidad": r.cantidad, "unitario_sin_iva_cop": r.precio_unidad,
                            "unitario_cop": r.precio_unidad + iva_r, "subtotal_cop": sub_r,
                            "iva_cop": iva_total_r, "total_cop": sub_r + iva_total_r})
    principal_total = subtotal + iva
    subtotal += sum(r["subtotal_cop"] for r in referencias)
    iva += sum(r["iva_cop"] for r in referencias)
    producto += sum(r["subtotal_cop"] for r in referencias)
    total = subtotal + iva
    totales = {
        "producto_cop": producto,
        "subtotal_cop": subtotal,
        "iva_cop": iva,
        "total_cop": total,
        "unitario_sin_iva_cop": base,
        "iva_unitario_cop": iva_unidad,
        "unitario_cop": unidad,
        "unitario_usd": _redondear(unidad / f.trm * 100) / 100 if f.trm else None,
        "total_usd": _redondear(total / f.trm * 100) / 100 if f.trm else None,
    }
    if referencias:
        totales["principal_total_cop"] = principal_total
        totales["referencias"] = referencias
    return totales


def _redondear(valor: float) -> int:
    """Redondeo no negativo equivalente a Math.round del formulario web."""
    return math.floor(valor + 0.5)


def _pesos(n: float) -> str:
    return "$" + f"{round(n):,}".replace(",", ".")


def texto_tiempo(f: FormularioPropuesta | dict) -> str:
    d = f if isinstance(f, dict) else f.model_dump()
    via = VIAS.get(d["via"], d["via"])
    if not d.get("dias_max"):
        return "Por definir"
    if d["dias_min"] == d["dias_max"]:
        desde = "la confirmación" if d.get("anticipo_pct") == 0 else "el anticipo"
        return f"{d['dias_max']} días desde {desde}, {via}"
    return f"De {d['dias_min']} a {d['dias_max']} días desde el anticipo, {via}"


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
    if f.get("lineas") and f.get("entrega_modo") != "cliente":
        return f"Puesto en tu bodega en {ciudad}."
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
    if f.lineas is not None:
        from services.trm import obtener_trm

        f.trm = obtener_trm(db)["valor"]
        # La forma de pago es la de esta propuesta, no la general de la empresa.
        condiciones.forma_pago = _forma_de_pago(f.hitos_pago) or condiciones.forma_pago or "Por definir"
    elif not condiciones.forma_pago:
        raise CondicionesPropuestaIncompletas(
            "Indica la forma de pago en las condiciones de tu empresa antes de enviar la propuesta."
        )
    totales = calcular(f)
    formulario = _guardable(f)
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


def _guardable(f: FormularioPropuesta) -> dict:
    formulario = f.model_dump(mode="json")
    for hito in formulario.get("hitos_pago", []):
        hito["porcentaje"] = float(hito["porcentaje"])
    return formulario


# ── Escalones y cantidad elegida por el comprador ────────────────────────────

def escalones_de(formulario: dict) -> List[dict]:
    """Los escalones de una propuesta del formato único; sin escalones, uno solo:
    la cantidad y las líneas con que se envió."""
    if formulario.get("escalones"):
        return [dict(e) for e in formulario["escalones"]]
    lineas = formulario.get("lineas") or {}
    return [{"cantidad": formulario.get("cantidad"), "lineas": lineas,
             "precio_unidad": sum(lineas.get(x) or 0 for x in LINEAS)}]


def rango_de_cantidad(formulario: dict) -> tuple[float, float]:
    """Lo que el comprador puede pedir sin preguntarle a la importadora: desde el
    primer escalón (o el mínimo del proveedor, si es mayor) hasta el doble del último."""
    escalones = escalones_de(formulario)
    desde = escalones[0]["cantidad"]
    if formulario.get("pide_minimo") and formulario.get("cantidad_minima"):
        desde = max(desde, formulario["cantidad_minima"])
    return desde, escalones[-1]["cantidad"] * FACTOR_ULTIMO_ESCALON


def rango_de_referencia(referencia: dict) -> tuple[float, float]:
    """Lo que el comprador puede pedir de una referencia extra sin preguntar: de lo
    cotizado al doble, como una propuesta de un solo escalón."""
    base = referencia.get("cantidad_cotizada") or referencia.get("cantidad")
    return base, base * FACTOR_ULTIMO_ESCALON


def con_cantidad(datos: dict, cantidad: float, cantidades: Optional[dict] = None) -> dict:
    """La propuesta con otra cantidad: precio del escalón que le toca, totales y
    empaque de nuevo. `cantidades` cambia las de las referencias extra
    ({ref_id: cantidad}). Conserva las condiciones, la vigencia y la TRM con que
    se envió: cambiar la cantidad no es una propuesta nueva."""
    formulario = dict(datos["formulario"])
    formulario["escalones"] = escalones_de(formulario)
    formulario["cantidad"] = cantidad
    if cantidades:
        referencias = []
        for r in formulario.get("referencias") or []:
            r = dict(r)
            if r["ref_id"] in cantidades and not r.get("no_la_trabajo"):
                r["cantidad_cotizada"] = r.get("cantidad_cotizada") or r.get("cantidad")
                r["cantidad"] = cantidades[r["ref_id"]]
            referencias.append(r)
        formulario["referencias"] = referencias
    f = FormularioPropuesta(**formulario)
    return {**datos, "formulario": _guardable(f), "totales": calcular(f), "empaque": calcular_empaque(f)}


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
    iva = "IVA incluido" if "iva" in (datos["formulario"].get("incluye") or INCLUYE) else "sin IVA"
    return f"{_pesos(datos['totales']['total_cop'])} (COP, {iva})"


def precio_en_bodega(texto: Optional[str]) -> Optional[str]:
    """«$14.900 c/u puesto en Medellín», o None en las propuestas anteriores."""
    datos = leer(texto)
    f = (datos or {}).get("formulario") or {}
    if not f.get("lineas"):
        return None
    ciudad = f.get("bodega_ciudad") if f.get("entrega_modo") == "cliente" else f.get("ciudad_destino")
    return f"{_pesos(datos['totales']['unitario_cop'])} c/u puesto en {ciudad}"
