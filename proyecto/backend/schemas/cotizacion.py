from pydantic import AliasChoices, BaseModel, Field, computed_field, field_validator, model_validator
from typing import Optional, List, Dict, Any, Literal
from datetime import date, datetime
import unicodedata

from schemas.importador import ConfianzaImportadora


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").lower().strip()


def validar_pais_origen(v: str) -> str:
    """Se importa desde fuera: Colombia no es un país de origen."""
    if _sin_tildes(v or "") == "colombia":
        raise ValueError("El producto se importa desde otro país: Colombia no es un país de origen.")
    return v


def validar_fecha_requerida(v: Optional[date]) -> Optional[date]:
    if v is not None and v < date.today():
        raise ValueError("La fecha en que lo necesitas ya pasó.")
    return v


def limpiar_opcional(v: Optional[str]) -> Optional[str]:
    v = (v or "").strip()
    return v or None



def _enlace(v: Optional[str]) -> Optional[str]:
    from utils.enlace_referencia import normalizar

    return normalizar(v)


MENSAJE_SIN_REFERENCIA = "Muéstranos el producto: agrega una foto, una captura o un enlace."
MENSAJE_CANTIDAD = "Indica una cantidad mayor a cero; las unidades deben ser enteras."
MENSAJE_PRESUPUESTO = "Escribe cuánto quieres invertir: desde y hasta."
MENSAJE_RANGO = "El valor «hasta» debe ser mayor que «desde»."
PRESUPUESTO_MAXIMO_COP = 100_000_000_000
ModoCantidad = Literal["exacta", "aprox", "presupuesto"]
# Bloque 1 · punto 7: varias referencias en una solicitud. La primera va en los
# campos de siempre; las demás, en `referencias_extra`.
REFERENCIAS_MAXIMAS = 10
MENSAJE_REFERENCIAS = f"Llegaste al máximo de {REFERENCIAS_MAXIMAS} referencias. Crea otra solicitud para las demás."
MENSAJE_REFERENCIA_NOMBRE = "Escribe qué producto es cada referencia."
MENSAJE_REFERENCIA_FOTO = "Muestra cada referencia: agrega una foto, una captura o un enlace."
MENSAJE_REFERENCIAS_PRESUPUESTO = "Con varias referencias, escribe la cantidad de cada una."


class ReferenciaSolicitud(BaseModel):
    """Una referencia más de la solicitud (la segunda en adelante)."""
    id: Optional[str] = Field(None, max_length=12)
    nombre: str = Field(..., max_length=255)
    descripcion: Optional[str] = Field(None, max_length=1000)
    cantidad: Optional[float] = None
    fotos: List[str] = Field(default_factory=list, max_length=10)
    enlace: Optional[str] = Field(None, max_length=500)

    @field_validator("enlace")
    @classmethod
    def enlace_completo(cls, v: Optional[str]) -> Optional[str]:
        return _enlace(v)


def validar_referencias(referencias: List["ReferenciaSolicitud"], modo: str, unidad: str) -> Optional[list]:
    """Las referencias extra limpias para guardar (None si no hay), con un id
    corto que la propuesta usa para cotizar cada una."""
    from uuid import uuid4

    if not referencias:
        return None
    if len(referencias) > REFERENCIAS_MAXIMAS - 1:
        raise ValueError(MENSAJE_REFERENCIAS)
    if modo == "presupuesto":
        raise ValueError(MENSAJE_REFERENCIAS_PRESUPUESTO)
    limpias, ids = [], set()
    for r in referencias:
        nombre = (r.nombre or "").strip()
        if not nombre:
            raise ValueError(MENSAJE_REFERENCIA_NOMBRE)
        cantidad, _, _ = validar_cantidad("exacta", r.cantidad, unidad, None, None)
        fotos = list(dict.fromkeys(u.strip() for u in r.fotos if u and u.strip()))
        if any(len(u) > 500 for u in fotos):
            raise ValueError("La dirección de una foto supera los 500 caracteres")
        if not fotos and not r.enlace:
            raise ValueError(MENSAJE_REFERENCIA_FOTO)
        rid = r.id if r.id and r.id not in ids else uuid4().hex[:8]
        ids.add(rid)
        limpias.append({"id": rid, "nombre": nombre, "descripcion": limpiar_opcional(r.descripcion),
                        "cantidad": cantidad, "fotos": fotos, "enlace": r.enlace})
    return limpias


def validar_cantidad(modo: str, cantidad: Optional[float], unidad: str,
                     desde: Optional[int], hasta: Optional[int]) -> tuple:
    """(cantidad, desde, hasta) ya limpios para el modo. Con presupuesto la cantidad
    es una idea («No sé» la deja vacía); sin presupuesto, el rango no se guarda."""
    if cantidad is not None and (cantidad <= 0 or (unidad == "unidades" and float(cantidad) != int(cantidad))):
        raise ValueError(MENSAJE_CANTIDAD)
    if modo != "presupuesto":
        if cantidad is None:
            raise ValueError(MENSAJE_CANTIDAD)
        return cantidad, None, None
    if not desde or not hasta:
        raise ValueError(MENSAJE_PRESUPUESTO)
    if hasta <= desde:
        raise ValueError(MENSAJE_RANGO)
    return cantidad, desde, hasta

from services.formulario_propuesta import FormularioPropuesta
from utils.shipping_mark import LONGITUD_MAX_SUFIJO, normalizar_segmento

MAX_FOTOS_PRODUCTO = 10


class TextoPreguntaPropuesta(BaseModel):
    texto: str = Field(min_length=1, max_length=2000)

    @field_validator("texto")
    @classmethod
    def validar_texto_pregunta(cls, valor: str) -> str:
        from utils.contacto_prohibido import contiene_contacto

        valor = valor.strip()
        if not valor:
            raise ValueError("Escribe una pregunta o respuesta.")
        if contiene_contacto(valor):
            raise ValueError("No incluyas teléfonos, correos, enlaces ni redes sociales antes de la Conexión.")
        return valor


class TextoAclaracionCotizacion(BaseModel):
    texto: str = Field(min_length=1, max_length=2000)

    @field_validator("texto")
    @classmethod
    def validar_texto_aclaracion(cls, valor: str) -> str:
        return TextoPreguntaPropuesta(texto=valor).texto


class PreguntaPropuestaResponse(BaseModel):
    id: str
    propuesta_id: str
    pregunta: str
    fecha_pregunta: datetime
    respuesta: Optional[str] = None
    fecha_respuesta: Optional[datetime] = None

    @computed_field
    @property
    def responder_hasta(self) -> datetime:
        from utils.dias_habiles import fin_dias_habiles

        return fin_dias_habiles(self.fecha_pregunta, 1)

    @computed_field
    @property
    def estado(self) -> Literal["pendiente", "respondida", "vencida"]:
        if self.respuesta is not None:
            return "respondida"
        return "vencida" if datetime.utcnow() > self.responder_hasta else "pendiente"

    model_config = {"from_attributes": True}


class AclaracionCotizacionResponse(BaseModel):
    id: str
    cotizacion_id: str
    pregunta: str
    fecha_pregunta: datetime
    respuesta: Optional[str] = None
    fecha_respuesta: Optional[datetime] = None

    @computed_field
    @property
    def estado(self) -> Literal["pendiente", "respondida"]:
        return "respondida" if self.respuesta is not None else "pendiente"

    model_config = {"from_attributes": True}


class ResumenCompradorResponse(BaseModel):
    """Quién pide, sin decir quién es: lo que la importadora ve antes de la Conexión.

    Nunca lleva nombre, empresa, documento ni datos de contacto.
    """
    tipo_negocio: Optional[str] = None
    ciudad: Optional[str] = None
    # Si ya importó: por la plataforma (una operación entregada) o, según dijo, por fuera.
    ha_importado: bool = False


class ContactoAsignadoResponse(BaseModel):
    """Contacto de la empresa importadora a cargo de negociar una cotización
    (Semana 4 - Fase 7: navegación cruzada / contacto del asesor asignado)."""
    usuario_id: str
    nombre: Optional[str] = None
    foto_url: Optional[str] = None
    whatsapp: Optional[str] = None

    model_config = {"from_attributes": True}

class CotizacionCreate(BaseModel):
    modalidad: str = Field(..., description="Modalidad de cotización: 'dirigida' o 'abierta'")
    # Se ignora: el servidor toma el tier de la empresa destino. Se conserva
    # para no romper a los clientes que todavía lo envían.
    tier_minimo_requerido: Optional[str] = Field(
        default=None,
        json_schema_extra={"deprecated": True},
        description="Ignorado. El tier exigido lo define la empresa (Importador.tier_minimo_requerido)",
    )

    @field_validator("incoterm")
    @classmethod
    def validar_incoterm(cls, v: str) -> str:
        valor = (v or "DDP").strip().upper()
        return valor or "DDP"
    
    @field_validator("modalidad")
    @classmethod
    def validar_modalidad(cls, v):
        """Validar que la modalidad sea 'dirigida' o 'abierta'"""
        if v not in ("dirigida", "abierta"):
            raise ValueError(f"Modalidad inválida: '{v}'. Debe ser 'dirigida' o 'abierta'")
        return v
    
    @field_validator("tipo_calidad")
    @classmethod
    def validar_tipo_calidad(cls, v):
        """Validar que el tipo de calidad sea válido"""
        if v not in ("economica", "estandar", "premium"):
            raise ValueError(f"Tipo de calidad inválido: '{v}'. Debe ser 'economica', 'estandar' o 'premium'")
        return v
    
    importador_id: Optional[str] = None  # Solo para modalidad dirigida
    # Obsoleto: una sola foto. Se acepta para no romper clientes anteriores y
    # se trata como una galería de un elemento.
    foto_producto: Optional[str] = None
    fotos_producto: Optional[List[str]] = Field(
        default=None,
        description=f"URLs de las fotos del producto, en orden. Máximo {MAX_FOTOS_PRODUCTO}.",
    )
    pais_importacion: str = Field(..., min_length=1, description="País desde donde se importa")
    nivel_personalizacion: Optional[str] = None
    nombre_producto: str = Field(..., min_length=1, max_length=255, description="Nombre del producto a importar")
    descripcion_cliente: str = Field(..., min_length=10, description="Descripción detallada del producto")
    link_referencia: Optional[str] = Field(None, max_length=500)
    no_puede_cambiar: Optional[str] = Field(None, max_length=300, description="Lo que la propuesta tiene que respetar")
    linea_producto: str = Field(..., min_length=1, max_length=100, description="Categoría/línea del producto")
    tipo_calidad: str = Field(..., description="Tipo de calidad: 'economica', 'estandar' o 'premium'")
    modalidad_importacion: Optional[str] = None
    cantidad_minima: Optional[float] = Field(None, description="Cantidad a importar, en `unidad_cantidad`. Vacía solo con presupuesto.")
    modo_cantidad: ModoCantidad = "exacta"
    presupuesto_min_cop: Optional[int] = Field(None, gt=0, le=PRESUPUESTO_MAXIMO_COP)
    presupuesto_max_cop: Optional[int] = Field(None, gt=0, le=PRESUPUESTO_MAXIMO_COP)
    # De la segunda referencia en adelante (máximo 9 más).
    referencias_extra: List[ReferenciaSolicitud] = Field(default_factory=list)
    unidad_cantidad: Literal["unidades", "m3"] = Field(
        default="unidades", description="Unidad de la cantidad: 'unidades' o 'm3' (metros cúbicos)"
    )
    precio_objetivo_usd: Optional[float] = Field(default=None, ge=0, description="Precio objetivo en USD, mayor o igual a cero")
    precio_objetivo_moneda: str = Field(
        default="USD",
        min_length=3,
        max_length=10,
        validation_alias=AliasChoices("precio_objetivo_moneda", "moneda_precio_objetivo"),
        description="Moneda del precio objetivo (USD, EUR, COP, etc.)",
    )
    incoterm: str = Field(default="DDP", min_length=1, max_length=50, description="Incoterm acordado (FOB, CIF, etc.)")
    notas_adicionales: Optional[str] = None
    shipping_mark_sufijo: Optional[str] = Field(
        None,
        max_length=LONGITUD_MAX_SUFIJO,
        description=(
            "Tu parte de la marca de embarque (ej. 'prendas control'). Se une al prefijo "
            "de la empresa importadora para rotular tus cajas: 'ctl-prendascontrol'."
        ),
    )
    campos_personalizados_valores: Optional[Dict[str, Any]] = Field(
        None, description="Valores de los campos personalizados del importador dirigido, si aplica: {campo_id: valor}"
    )
    # A dónde quiere el producto: la empresa arma la entrega de su propuesta
    # con esto.
    ciudad_entrega: Optional[str] = Field(None, max_length=100)
    # «¿Dónde lo recibes?»: una de las opciones del parámetro `lugares_recepcion`.
    lugar_recepcion: Optional[str] = Field(None, max_length=80)
    # «Más detalles (opcional)».
    medidas: Optional[str] = Field(None, max_length=300)
    color: Optional[str] = Field(None, max_length=120)
    fecha_requerida: Optional[date] = None
    tiene_proveedor: Optional[bool] = None
    cotizacion_proveedor_archivo_id: Optional[str] = None
    origen: Literal["directa", "tendencias", "catalogo"] = Field(
        default="directa", description="De dónde sale la solicitud: formulario, Tendencias o catálogo de una empresa"
    )
    tendencia_item_id: Optional[str] = None
    catalogo_producto_id: Optional[str] = None

    @field_validator("pais_importacion")
    @classmethod
    def pais_fuera_de_colombia(cls, v: str) -> str:
        return validar_pais_origen(v)

    @field_validator("lugar_recepcion", "medidas", "color", "no_puede_cambiar")
    @classmethod
    def limpiar_textos_opcionales(cls, v: Optional[str]) -> Optional[str]:
        return limpiar_opcional(v)

    @field_validator("link_referencia")
    @classmethod
    def enlace_completo(cls, v: Optional[str]) -> Optional[str]:
        return _enlace(v)

    @field_validator("fecha_requerida")
    @classmethod
    def fecha_requerida_futura(cls, v: Optional[date]) -> Optional[date]:
        return validar_fecha_requerida(v)

    @field_validator("fotos_producto")
    @classmethod
    def validar_fotos_producto(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        fotos = []
        for url in v:
            url = (url or "").strip()
            if not url:
                continue
            if len(url) > 500:
                raise ValueError("La dirección de una foto supera los 500 caracteres")
            if url not in fotos:
                fotos.append(url)
        if len(fotos) > MAX_FOTOS_PRODUCTO:
            raise ValueError(f"Puedes adjuntar como máximo {MAX_FOTOS_PRODUCTO} fotos del producto")
        return fotos

    @model_validator(mode="after")
    def unificar_fotos(self):
        # Quien envía solo `foto_producto` (clientes anteriores) obtiene una
        # galería de una foto; quien envía la galería, su primera foto de portada.
        if self.fotos_producto is None and self.foto_producto:
            self.fotos_producto = [self.foto_producto.strip()]
        if self.fotos_producto:
            self.foto_producto = self.fotos_producto[0]
        elif self.fotos_producto is not None:
            self.foto_producto = None
        # Lo que viene de Tendencias o de un catálogo ya muestra el producto.
        if self.origen == "directa" and not self.fotos_producto and not self.link_referencia:
            raise ValueError(MENSAJE_SIN_REFERENCIA)
        return self

    @model_validator(mode="after")
    def cantidad_entera_en_unidades(self):
        # Fracciones solo en m³: "2,5 unidades" no se puede despachar.
        self.cantidad_minima, self.presupuesto_min_cop, self.presupuesto_max_cop = validar_cantidad(
            self.modo_cantidad, self.cantidad_minima, self.unidad_cantidad,
            self.presupuesto_min_cop, self.presupuesto_max_cop)
        return self

    def referencias_limpias(self) -> Optional[list]:
        return validar_referencias(self.referencias_extra, self.modo_cantidad, self.unidad_cantidad)

    @model_validator(mode="after")
    def validar_proveedor(self):
        if self.tiene_proveedor is True and not self.cotizacion_proveedor_archivo_id:
            raise ValueError("Adjunta la cotización del proveedor.")
        if self.tiene_proveedor is not True and self.cotizacion_proveedor_archivo_id:
            raise ValueError("Indica que tienes proveedor para adjuntar su cotización.")
        return self

    @field_validator("precio_objetivo_moneda")
    @classmethod
    def validar_moneda_precio_objetivo(cls, v: str) -> str:
        moneda = (v or "USD").strip().upper()
        if not moneda:
            return "USD"
        if len(moneda) < 3 or len(moneda) > 10:
            raise ValueError("La moneda del precio objetivo debe tener entre 3 y 10 caracteres")
        return moneda

    @field_validator("shipping_mark_sufijo")
    @classmethod
    def sufijo_utilizable(cls, v: Optional[str]) -> Optional[str]:
        """Se guarda tal cual lo escribe el cliente, pero tiene que dejar algo
        rotulable: un sufijo de solo signos ("///") produciría un shipping mark
        vacío y es mejor rechazarlo aquí que descubrirlo en el puerto."""
        if v is None:
            return None
        if not v.strip():
            return None
        if not normalizar_segmento(v):
            raise ValueError(
                "El sufijo del shipping mark debe contener al menos una letra o un número"
            )
        return v.strip()

class CotizacionResponse(BaseModel):
    @field_validator("campos_personalizados_valores", mode="before")
    @classmethod
    def sin_claves_reservadas(cls, v):
        # Las que empiezan por "_" son de la plataforma (la ciudad de entrega),
        # no respuestas del formulario de la empresa.
        if isinstance(v, dict):
            return {k: val for k, val in v.items() if not str(k).startswith("_")}
        return v

    id: str
    # Solo se llena en las vistas del admin (services/cuentas_prueba.py).
    es_prueba: bool = False
    solicitante_id: Optional[str]
    importador_id: Optional[str]
    modalidad: str
    tier_minimo_requerido: str = "Bronze"
    desbloqueada_por_puntos: bool = False
    solicitante_tier: str = "Bronze"
    solicitante_puntos_cotizacion: int = 0
    bloqueada: bool = False
    foto_producto: Optional[str]
    fotos_producto: List[str] = Field(default_factory=list, validate_default=True)
    referencias_extra: List[dict] = Field(default_factory=list)
    origen: str = "directa"

    @field_validator("referencias_extra", mode="before")
    @classmethod
    def sin_referencias_extra(cls, v):
        return v or []
    tendencia_item_id: Optional[str] = None
    catalogo_producto_id: Optional[str] = None

    @field_validator("fotos_producto", mode="before")
    @classmethod
    def galeria_o_portada(cls, v, info):
        # Las cotizaciones anteriores a la galería solo tienen `foto_producto`.
        if v:
            return v
        portada = info.data.get("foto_producto")
        return [portada] if portada else []
    pais_importacion: str
    nivel_personalizacion: Optional[str]
    nombre_producto: str
    descripcion_cliente: str
    link_referencia: Optional[str]
    no_puede_cambiar: Optional[str] = None
    linea_producto: str
    tipo_calidad: str
    modalidad_importacion: Optional[str]
    cantidad_minima: Optional[float] = None
    unidad_cantidad: str = "unidades"
    modo_cantidad: str = "exacta"
    presupuesto_min_cop: Optional[int] = None
    presupuesto_max_cop: Optional[int] = None
    precio_objetivo_usd: Optional[float] = Field(default=None, ge=0)
    precio_objetivo_moneda: str = "USD"
    moneda_precio_objetivo: Optional[str] = None
    incoterm: str = "DDP"
    notas_adicionales: Optional[str]

    model_config = {"from_attributes": True}
    shipping_mark_sufijo: Optional[str] = None
    # Marca de embarque ya compuesta ("ctl-prendascontrol"). Es None mientras no
    # se sepa qué empresa importará: en modalidad abierta, hasta que una gane.
    shipping_mark: Optional[str] = None
    campos_personalizados_valores: Optional[Dict[str, Any]] = None
    ciudad_entrega: Optional[str] = None
    lugar_recepcion: Optional[str] = None
    medidas: Optional[str] = None
    color: Optional[str] = None
    fecha_requerida: Optional[date] = None
    tiene_proveedor: Optional[bool] = None
    cotizacion_proveedor_archivo_id: Optional[str] = None
    asesor_asignado_id: Optional[str] = None
    estado: str  # "creada", "dirigida", "abierta", etc.
    costo_creditos: Optional[float] = None
    cotizacion_origen_id: Optional[str] = None
    cancelada_por_error: Optional[str] = None
    motivo_cancelacion: Optional[str] = None
    motivo_rechazo: Optional[str] = None
    motivo_eleccion: Optional[str] = None
    motivo_eleccion_detalle: Optional[str] = None
    # Estado para el comprador (ver `Cotizacion.estado_publico`) y decisión E.
    # La vista de una importadora no los lleva.
    estado_publico: Optional[str] = None
    # Solo en la cola de revisión del equipo (Z1).
    solicitante_nombre: Optional[str] = None
    # Cola de revisión del admin: a qué importadora va una dirigida (revisión 9 dic, 46).
    importador_destino_nombre: Optional[str] = None
    cierre_sin_eleccion_en: Optional[datetime] = None
    motivo_cierre: Optional[str] = None
    motivo_cierre_detalle: Optional[str] = None
    cerrada_en: Optional[datetime] = None
    # --- Navegación cruzada (Fase 7): saltar de la cotización al chat/contacto ---
    conversacion_id: Optional[str] = None
    contacto_asignado: Optional[ContactoAsignadoResponse] = None
    fecha_creacion: datetime
    fecha_actualizacion: datetime
    fecha_publicacion: Optional[datetime] = None
    fecha_limite_propuestas: Optional[datetime] = None
    plazo_suspendido_en: Optional[datetime] = None
    # Abiertas: propuestas ya enviadas (cupos ocupados). El tope está en
    # `/configuracion-publica` → `parametros_importacion.propuestas_por_abierta`.
    propuestas_enviadas: Optional[int] = None
    cupo_propuestas: Optional[int] = None
    # Para el comprador: cuántas la tienen y aún no responden.
    importadoras_cotizando: Optional[int] = None
    # Solo en la vista de una importadora (ver `_vista_para_empresa`).
    resumen_comprador: Optional[ResumenCompradorResponse] = None

    @computed_field
    @property
    def aclaraciones_previas_habilitadas(self) -> bool:
        import config

        return config.ACLARACIONES_PREVIAS_HABILITADAS

    model_config = {"from_attributes": True}

# ==================== Propuesta Schemas ====================

class RevisionCotizacionRequest(BaseModel):
    accion: Literal["publicar", "devolver", "rechazar"]
    categoria: Optional[str] = Field(default=None, max_length=100)
    mensaje: Optional[str] = Field(default=None, max_length=2000)
    proveedor_revisado: bool = False

    @model_validator(mode="after")
    def validar_revision(self):
        self.categoria = (self.categoria or "").strip() or None
        self.mensaje = (self.mensaje or "").strip() or None
        if self.accion == "publicar" and not self.categoria:
            raise ValueError("Selecciona una categoría para publicar.")
        if self.accion != "publicar" and not self.mensaje:
            raise ValueError("Escribe un mensaje para el comprador.")
        return self


class PendienteVencimientoResponse(BaseModel):
    tipo: Literal["recepcion", "eleccion", "pregunta"]
    id: str
    cotizacion_id: str
    producto: str
    fecha_limite: datetime


class ReenvioCotizacionRequest(BaseModel):
    nombre_producto: str = Field(min_length=1, max_length=255)
    descripcion_cliente: str = Field(min_length=10)
    cantidad_minima: Optional[float] = None
    modo_cantidad: ModoCantidad = "exacta"
    presupuesto_min_cop: Optional[int] = Field(None, gt=0, le=PRESUPUESTO_MAXIMO_COP)
    presupuesto_max_cop: Optional[int] = Field(None, gt=0, le=PRESUPUESTO_MAXIMO_COP)
    # Si no viene, las referencias extra no cambian.
    referencias_extra: Optional[List[ReferenciaSolicitud]] = None
    ciudad_entrega: str = Field(min_length=2, max_length=100)
    lugar_recepcion: Optional[str] = Field(None, max_length=80)
    medidas: Optional[str] = Field(None, max_length=300)
    color: Optional[str] = Field(None, max_length=120)
    fecha_requerida: Optional[date] = None
    fotos_producto: List[str] = Field(default_factory=list, max_length=MAX_FOTOS_PRODUCTO)
    link_referencia: Optional[str] = Field(None, max_length=500)
    no_puede_cambiar: Optional[str] = Field(None, max_length=300)
    tiene_proveedor: bool
    cotizacion_proveedor_archivo_id: Optional[str] = None

    @field_validator("link_referencia")
    @classmethod
    def enlace_completo(cls, v: Optional[str]) -> Optional[str]:
        return _enlace(v)

    @field_validator("lugar_recepcion", "medidas", "color", "no_puede_cambiar")
    @classmethod
    def limpiar_textos_opcionales(cls, v: Optional[str]) -> Optional[str]:
        return limpiar_opcional(v)

    @field_validator("fecha_requerida")
    @classmethod
    def fecha_requerida_futura(cls, v: Optional[date]) -> Optional[date]:
        return validar_fecha_requerida(v)

    @model_validator(mode="after")
    def limpiar_campos(self):
        self.nombre_producto = self.nombre_producto.strip()
        self.descripcion_cliente = self.descripcion_cliente.strip()
        self.ciudad_entrega = self.ciudad_entrega.strip()
        self.fotos_producto = [url.strip() for url in self.fotos_producto]
        if not self.nombre_producto or len(self.descripcion_cliente) < 10 or len(self.ciudad_entrega) < 2:
            raise ValueError("Completa el producto, la descripción y la ciudad.")
        if any(not url or len(url) > 500 for url in self.fotos_producto):
            raise ValueError("Las fotos deben tener una dirección válida.")
        if self.tiene_proveedor is True and not self.cotizacion_proveedor_archivo_id:
            raise ValueError("Adjunta la cotización del proveedor.")
        if self.tiene_proveedor is not True and self.cotizacion_proveedor_archivo_id:
            raise ValueError("Indica que tienes proveedor para adjuntar su cotización.")
        return self

class PropuestaCreate(BaseModel):
    cotizacion_id: str  # ID de la cotización a la que responde
    # Con `formulario` (la propuesta rápida), el servidor calcula precio, tiempo,
    # incoterm y condiciones y estos cuatro campos se ignoran. Sin él, son
    # obligatorios (formato anterior).
    formulario: Optional[FormularioPropuesta] = None
    precio_ofrecido_usd: Optional[float] = Field(None, gt=0, description="Precio ofrecido por el importador")
    tiempo_estimado_entrega: Optional[str] = Field(None, min_length=1, max_length=100, description="Tiempo estimado (ej: '45 días')")
    incoterm: Optional[str] = Field(None, min_length=1, max_length=50, description="Incoterm propuesto (FOB, CIF, EXW, DDP, etc.)")
    condiciones_adicionales: Optional[str] = None  # Condiciones adicionales
    cantidad: Optional[float] = Field(
        None, gt=0, description="Cantidad que cubre el precio, en la unidad de la cotización (por defecto, la pedida)"
    )
    moq_unit: Optional[Literal["unidades", "USD"]] = Field(
        None,
        validation_alias=AliasChoices("moqUnit", "moq_unit"),
        description="Unidad del MOQ: 'unidades' o 'USD'",
    )

    @model_validator(mode="after")
    def formulario_o_campos(self):
        if self.formulario is None and not (
            self.precio_ofrecido_usd and self.tiempo_estimado_entrega and self.incoterm
        ):
            raise ValueError("Falta el formulario de la propuesta")
        return self

class EmpresaPropuestaResumen(BaseModel):
    """Lo que el comprador necesita para comparar a quién le compra: no solo
    precio y plazo, también cómo cumple esa empresa."""
    importador_id: str
    nombre_empresa: str
    logo_url: Optional[str] = None
    verificado: bool = False
    calificacion_promedio: float = 0
    total_resenas: int = 0
    pedidos_entregados: int = 0
    pedidos_en_curso: int = 0
    # La misma cabecera del perfil encima de cada propuesta (punto 10).
    confianza: Optional[ConfianzaImportadora] = None


class PropuestaResponse(BaseModel):
    id: str
    cotizacion_id: str
    importador_id: str
    precio_ofrecido_usd: float
    tiempo_estimado_entrega: str
    # Vacío para el comprador en las propuestas del formulario nuevo.
    incoterm: Optional[str] = None
    condiciones_adicionales: Optional[str]
    estado: str  # "borrador", "pendiente", "aceptada", "rechazada"
    creado_por_usuario_id: Optional[str] = None
    preaceptada_por_solicitante: bool = False
    preaceptada_por_empresa: bool = False
    elegida_en: Optional[datetime] = None
    confirmar_hasta: Optional[datetime] = None
    version_elegida: Optional[int] = None
    cantidad: Optional[float] = None
    moq_unit: Optional[Literal["unidades", "USD"]] = None
    fecha_envio: Optional[datetime] = None
    # Veces que la empresa la reescribió tras enviarla, y cuándo fue la última.
    # El comprador necesita verlo: una propuesta ajustada después de llegar ya
    # no es la que comparó al principio.
    revisiones: int = 0
    fecha_modificacion: Optional[datetime] = None
    actualizacion_pedida_en: Optional[datetime] = None
    # Si el comprador pidió precio para otra cantidad, cuál.
    cantidad_pedida: Optional[float] = None
    motivo_descarte: Optional[str] = None
    motivo_descarte_detalle: Optional[str] = None
    # Solo para el comprador: la empresa que la envió y su cumplimiento.
    empresa: Optional[EmpresaPropuestaResumen] = None
    # --- Navegación cruzada (Fase 7): contacto de quien redactó/envió la propuesta ---
    contacto_asesor: Optional[ContactoAsignadoResponse] = None
    # Quién la envió; solo del lado de la importadora.
    enviada_por: Optional[str] = None

    model_config = {"from_attributes": True}

class PropuestaVersionResponse(BaseModel):
    """Una versión de la propuesta: la actual o una anterior a una edición."""
    version: int
    actual: bool
    # La que el comprador eligió (la que vale para la orden), si la hay.
    elegida: bool
    precio_ofrecido_usd: Optional[float] = None
    tiempo_estimado_entrega: Optional[str] = None
    condiciones_adicionales: Optional[str] = None
    cantidad: Optional[float] = None
    moq_unit: Optional[str] = None
    # Desde cuándo estuvo vigente y hasta cuándo (None en la actual).
    vigente_desde: Optional[datetime] = None
    vigente_hasta: Optional[datetime] = None


class RechazoCotizacionRequest(BaseModel):
    """Por qué la empresa no toma la cotización. Le llega al cotizante."""
    motivo: str = Field(..., min_length=10, max_length=1000)


class NoConfirmarPropuestaRequest(BaseModel):
    motivo: str = Field(..., min_length=1, max_length=1000)
    # «No puedo con esa cantidad»: la propuesta sigue en pie y el comprador elige
    # otra cantidad u otra propuesta.
    solo_cantidad: bool = False

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, valor: str) -> str:
        return TextoPreguntaPropuesta(texto=valor).texto


class PropuestaAceptadaRequest(BaseModel):
    importador_id: str  # ID del importador cuya propuesta se acepta

class PreaceptarPropuestaRequest(BaseModel):
    """Marca (o revierte) la pre-aceptación de tu lado sobre una propuesta.

    Cuando ambos lados (solicitante y empresa) quedan en `aceptar=True`, la
    propuesta se finaliza automáticamente: se crea la Orden y el chat se
    traspasa al dueño de la empresa (ver `pre_aceptar_propuesta`).
    """
    aceptar: bool = True
    # Solo el solicitante, al aceptar habiendo otras propuestas: qué lo decidió.
    # Al cerrarse la orden queda como motivo de descarte de las demás.
    motivo_eleccion: Optional[Literal["precio", "tiempo", "condiciones", "otro"]] = None
    motivo_detalle: Optional[str] = Field(None, max_length=500)
    # Solo la empresa, al crear la operación: a cuál de sus cuentas verificadas se paga.
    cuenta_id: Optional[str] = Field(None, max_length=36)
    # Solo el comprador: cuántas unidades quiere (la propuesta se recalcula con el
    # escalón que le toca y la importadora confirma).
    cantidad: Optional[float] = Field(None, gt=0, le=100_000_000)
    # Varias referencias: la cantidad de cada referencia extra ({ref_id: cantidad}).
    cantidades: Optional[Dict[str, float]] = Field(None, max_length=9)


class PedirActualizacionRequest(BaseModel):
    """Sin cantidad: renovar una propuesta vencida. Con cantidad: el precio para
    una cantidad fuera de los escalones."""
    cantidad: Optional[float] = Field(None, gt=0, le=100_000_000)

# ==================== Estado de matching de cotizaciones abiertas ====================

class ImportadorPendienteResponse(BaseModel):
    """Datos mínimos de un importador que aún no respondió a una cotización abierta,
    usados en el panel de "Propuestas Recibidas" (wireframe Pantalla 6)."""
    importador_id: str
    nombre_empresa: str
    logo_url: Optional[str] = None

class MatchingStatusResponse(BaseModel):
    """Estado de difusión de una cotización abierta a la red de importadores."""
    total_matching: int
    respondidos: int
    pendientes: int
    importadores_pendientes: List[ImportadorPendienteResponse]

# ==================== Actualizar schemas/__init__.py exports ====================


class CierreSinEleccionRequest(BaseModel):
    """«Cerrar sin elegir» (decisión E): el comprador dice por qué."""
    motivo: Literal["precio", "tiempo", "condiciones", "ya_no_lo_necesito", "otro"]
    detalle: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _detalle_si_es_otro(self):
        if self.detalle is not None:
            self.detalle = self.detalle.strip() or None
        if self.motivo == "otro" and not self.detalle:
            raise ValueError("Cuéntanos el motivo")
        return self
