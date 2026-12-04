from sqlalchemy import Column, String, Integer, Float, DateTime, Date, Text, JSON, ForeignKey, Boolean
from sqlalchemy.orm import relationship, object_session
from uuid import uuid4
from datetime import datetime
import enum
from database import Base
from models.usuario import ORDEN_TIERS_COTIZANTE, TierCotizante, Usuario

class ModalidadCotizacion(str, enum.Enum):
    dirigida = "dirigida"
    abierta = "abierta"

class NivelPersonalizacion(str, enum.Enum):
    estandar = "estandar"
    personalizacion_marca = "personalizacion_marca"
    personalizacion_diseno_completo = "personalizacion_diseno_completo"

class TipoCalidad(str, enum.Enum):
    economica = "economica"
    estandar = "estandar"
    premium = "premium"

class ModalidadImportacion(str, enum.Enum):
    ecommerce = "ecommerce"
    corporativo = "corporativo"

class EstadoCotizacion(str, enum.Enum):
    creada = "creada"
    dirigida = "dirigida"
    abierta = "abierta"
    propuestas_recibidas = "propuestas_recibidas"
    cotizacion_aceptada = "cotizacion_aceptada"
    orden_activa = "orden_activa"
    cancelada = "cancelada"  # Semana 4: anulada por error tras una SolicitudRecreacion aprobada
    rechazada = "rechazada"  # La empresa a la que iba dirigida la rechazó (ver motivo_rechazo)
    # --- Flujo de Importación de punta a punta ---
    en_revision = "en_revision"                    # el equipo de Zarpi la revisa antes de publicarla
    devuelta = "devuelta"                          # devuelta al comprador para completar
    rechazada_revision = "rechazada_revision"      # el equipo no la publica
    elegida_por_confirmar = "elegida_por_confirmar"  # el comprador eligió; la importadora confirma
    cerrada_sin_eleccion = "cerrada_sin_eleccion"
    vencida_sin_propuestas = "vencida_sin_propuestas"


# Un solo juego de estados para el comprador (documento «Flujos en pantallas»,
# paso 5). Los valores internos anteriores se conservan y se traducen aquí.
ESTADO_PUBLICO = {
    EstadoCotizacion.en_revision.value: "en_revision",
    EstadoCotizacion.devuelta.value: "devuelta",
    EstadoCotizacion.creada.value: "publicada",
    EstadoCotizacion.dirigida.value: "publicada",
    EstadoCotizacion.abierta.value: "publicada",
    EstadoCotizacion.propuestas_recibidas.value: "con_propuestas",
    EstadoCotizacion.elegida_por_confirmar.value: "elegida_por_confirmar",
    EstadoCotizacion.cotizacion_aceptada.value: "conectada",
    EstadoCotizacion.orden_activa.value: "conectada",
    EstadoCotizacion.cerrada_sin_eleccion.value: "cerrada_sin_eleccion",
    EstadoCotizacion.cancelada.value: "cerrada_sin_eleccion",
    EstadoCotizacion.rechazada.value: "cerrada_sin_eleccion",
    EstadoCotizacion.vencida_sin_propuestas.value: "vencida_sin_propuestas",
    EstadoCotizacion.rechazada_revision.value: "rechazada",
}

# Estados en los que la solicitud sigue «abierta» para el límite por comprador.
ESTADOS_EN_CURSO = (
    EstadoCotizacion.en_revision.value, EstadoCotizacion.devuelta.value,
    EstadoCotizacion.creada.value, EstadoCotizacion.dirigida.value, EstadoCotizacion.abierta.value,
    EstadoCotizacion.propuestas_recibidas.value, EstadoCotizacion.elegida_por_confirmar.value,
)
# Estados en los que una importadora puede enviar o editar una propuesta.
ESTADOS_COTIZABLES = (
    EstadoCotizacion.creada.value, EstadoCotizacion.dirigida.value, EstadoCotizacion.abierta.value,
    EstadoCotizacion.propuestas_recibidas.value,
)

class Cotizacion(Base):
    __tablename__ = "cotizaciones"

    # Usar String(36) para UUID portable entre MySQL y SQLite
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    solicitante_id = Column(String(36), nullable=False)
    importador_id = Column(String(36), nullable=True)  # Solo para modalidad dirigida
    modalidad = Column(String(20), nullable=False)  # "dirigida" o "abierta"
    tier_minimo_requerido = Column(String(10), default=TierCotizante.bronze.value, server_default=TierCotizante.bronze.value, nullable=False)
    desbloqueada_por_puntos = Column(Boolean, default=False, server_default="0", nullable=False)
    # Tier del cotizante cuando creó la cotización. El acceso se decide en ese
    # momento: si luego el recálculo lo baja de nivel, lo ya enviado no puede
    # volver a quedar bloqueado. NULL en cotizaciones anteriores a esta columna.
    tier_solicitante_creacion = Column(String(10), nullable=True)
    # Portada: la primera de `fotos_producto`. Se conserva aparte porque es lo
    # que leen los listados y los clientes anteriores a la galería.
    foto_producto = Column(String(500), nullable=True)
    # Galería del producto, en el orden en que el cliente la subió (máx.
    # MAX_FOTOS_PRODUCTO). NULL en cotizaciones anteriores a la galería.
    fotos_producto = Column(JSON, nullable=True)
    pais_importacion = Column(String(100), nullable=False)
    nivel_personalizacion = Column(String(50), nullable=True)
    nombre_producto = Column(String(255), nullable=False)
    descripcion_cliente = Column(Text, nullable=False)
    link_referencia = Column(String(500), nullable=True)
    linea_producto = Column(String(100), nullable=False)
    tipo_calidad = Column(String(20), nullable=False)
    modalidad_importacion = Column(String(20), nullable=True)
    # Float: en metros cúbicos se piden fracciones (2,5 m³). En unidades el
    # esquema de entrada exige un entero.
    cantidad_minima = Column(Float, nullable=False)
    unidad_cantidad = Column(String(10), nullable=False, default="unidades", server_default="unidades")  # "unidades" o "m3"
    precio_objetivo_usd = Column(Float, nullable=True)
    moneda_precio_objetivo = Column(String(10), nullable=False, default="USD", server_default="USD")
    incoterm = Column(String(50), nullable=False, default="DDP", server_default="DDP")
    notas_adicionales = Column(Text, nullable=True)
    # Parte del shipping mark que aporta el cliente (ej. "prendas control"). Se
    # combina con el prefijo de la empresa importadora para rotular las cajas.
    # Ver `utils/shipping_mark.py`.
    shipping_mark_sufijo = Column(String(40), nullable=True)
    # De dónde salió la solicitud: "directa" (formulario), "tendencias" o
    # "catalogo". Permite medir cuántas solicitudes trae cada edición y producto.
    origen = Column(String(20), nullable=False, default="directa", server_default="directa")
    # Tendencias v1 (ediciones semanales, retirada): se conservan por historia.
    tendencia_edicion_id = Column(String(36), nullable=True, index=True)
    tendencia_producto_id = Column(String(36), nullable=True, index=True)
    # Tendencias v2: ficha de la que nace la solicitud.
    tendencia_item_id = Column(String(36), nullable=True, index=True)
    catalogo_producto_id = Column(String(36), nullable=True, index=True)
    # Valores de los campos personalizados definidos por el importador (solo aplica
    # a empresas con solo_cotizaciones_directas=True), como {campo_id: valor}.
    campos_personalizados_valores = Column(JSON, nullable=True)
    # Asesor de la empresa que reclamó esta cotización ("el primero que hace
    # clic se la queda"). NULL mientras nadie de la empresa la ha tomado.
    asesor_asignado_id = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    estado = Column(String(30), default=EstadoCotizacion.creada)

    # --- Créditos y recreación por error (Semana 4) ---
    # Créditos descontados al crear esta cotización (trazabilidad; ver MovimientoCredito).
    costo_creditos = Column(Float, nullable=True)
    # Qué unidad se gastó al crearla con el cobro por cotización encendido:
    # "gratis" (reto), "plan" o "token". Si en 72 horas no recibe propuestas,
    # esa unidad se devuelve al mismo saldo y se marca `unidad_devuelta_en`.
    unidad_cobrada = Column(String(10), nullable=True)
    unidad_devuelta_en = Column(DateTime, nullable=True)
    # Si esta cotización nace como reemplazo de una cancelada por error, referencia
    # a la original (trazabilidad de "recreaciones").
    cotizacion_origen_id = Column(String(36), ForeignKey("cotizaciones.id"), nullable=True)
    cancelada_por_error = Column(String(20), nullable=True)  # NULL, o quien fue responsable: "solicitante"/"importador"
    motivo_cancelacion = Column(Text, nullable=True)
    # Por qué la rechazó la empresa a la que iba dirigida (lo ve el cotizante).
    motivo_rechazo = Column(Text, nullable=True)

    # --- Por qué el cliente eligió una propuesta sobre las demás ---
    # Lo indica al aceptar ("precio", "tiempo", "condiciones" u "otro"). Al
    # cerrarse la orden se copia como motivo de descarte a las propuestas que
    # perdieron y queda en sus eventos `propuesta_descartada`.
    motivo_eleccion = Column(String(20), nullable=True)
    motivo_eleccion_detalle = Column(Text, nullable=True)

    # --- Flujo de Importación de punta a punta (migración 0048) ---
    # Datos del producto que pide el formulario nuevo.
    proveedor_exterior = Column(Boolean, nullable=True)  # ¿ya tiene proveedor afuera?
    # Cotización del proveedor: solo la ven las importadoras que reciben la solicitud.
    cotizacion_proveedor_url = Column(String(500), nullable=True)
    lugar_recepcion = Column(String(60), nullable=True)
    medidas = Column(String(255), nullable=True)
    color = Column(String(120), nullable=True)
    fecha_requerida = Column(Date, nullable=True)
    # Revisión del equipo antes de publicar.
    revisada_por = Column(String(36), nullable=True)
    revisada_en = Column(DateTime, nullable=True)
    mensaje_revision = Column(Text, nullable=True)
    contacto_detectado = Column(JSON, nullable=True)
    publicada_en = Column(DateTime, nullable=True)
    # Cupo y plazo para recibir propuestas (días hábiles desde la publicación).
    propuestas_max = Column(Integer, nullable=True)
    limite_propuestas_en = Column(DateTime, nullable=True)
    # En una dirigida, el plazo se suspende mientras el comprador responde una aclaración.
    plazo_pausado_desde = Column(DateTime, nullable=True)
    # Elección del comprador y confirmación de la importadora (Conexión).
    propuesta_elegida_id = Column(String(36), nullable=True)
    elegida_version = Column(Integer, nullable=True)
    elegida_en = Column(DateTime, nullable=True)
    limite_confirmacion_en = Column(DateTime, nullable=True)
    conexion_en = Column(DateTime, nullable=True)
    cerrada_en = Column(DateTime, nullable=True)
    motivo_cierre = Column(String(255), nullable=True)

    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relaciones
    propuestas = relationship("Propuesta", back_populates="cotizacion")
    orden = relationship("Orden", back_populates="cotizacion", uselist=False)
    conversacion = relationship("ConversacionChat", back_populates="cotizacion", uselist=False)

    # --- Navegación cruzada (Semana 4 - Fase 7) ---
    # Estas properties permiten que `CotizacionResponse` (con `from_attributes`)
    # exponga automáticamente el enlace al chat y el contacto asignado, sin tener
    # que reconstruir la respuesta a mano en cada endpoint que ya hace
    # `return cotizacion`/`return cotizaciones`.

    @property
    def estado_publico(self) -> str:
        return ESTADO_PUBLICO.get(str(self.estado), "publicada")

    @property
    def precio_objetivo_moneda(self):
        return self.moneda_precio_objetivo or "USD"

    @precio_objetivo_moneda.setter
    def precio_objetivo_moneda(self, value):
        self.moneda_precio_objetivo = value or "USD"

    # Ciudad a la que el comprador quiere el producto. Sin columna propia: va en
    # el JSON de campos con una clave reservada (ver formulario_propuesta.py).
    CLAVE_CIUDAD_ENTREGA = "_ciudad_entrega"

    @property
    def ciudad_entrega(self):
        valores = self.campos_personalizados_valores
        if isinstance(valores, dict):
            ciudad = valores.get(self.CLAVE_CIUDAD_ENTREGA)
            return str(ciudad).strip() or None if ciudad else None
        return None

    @property
    def solicitante_tier(self):
        session = object_session(self)
        if session is None:
            return TierCotizante.bronze.value
        solicitante = session.query(Usuario).filter(Usuario.id == self.solicitante_id).first()
        return solicitante.tier if solicitante else TierCotizante.bronze.value

    @property
    def solicitante_puntos_cotizacion(self):
        session = object_session(self)
        if session is None:
            return 0
        solicitante = session.query(Usuario).filter(Usuario.id == self.solicitante_id).first()
        return int(solicitante.puntos_cotizacion or 0) if solicitante else 0

    @property
    def bloqueada(self):
        if self.desbloqueada_por_puntos:
            return False
        tier = self.tier_solicitante_creacion or self.solicitante_tier
        return ORDEN_TIERS_COTIZANTE.get(tier, 0) < ORDEN_TIERS_COTIZANTE.get(self.tier_minimo_requerido, 0)

    @property
    def conversacion_id(self):
        if object_session(self) is None:
            return None
        return str(self.conversacion.id) if self.conversacion else None

    @property
    def shipping_mark(self):
        """Marca de embarque completa, o `None` si todavía no se puede formar.

        El prefijo lo pone la empresa importadora, así que en una cotización
        abierta no existe hasta que una empresa gana la propuesta y queda fijada
        en `importador_id`. La orden guarda su propia copia (`Orden.shipping_mark`)
        para que un cambio posterior de prefijo no reescriba embarques ya
        rotulados.
        """
        session = object_session(self)
        if session is None or not self.importador_id or not self.shipping_mark_sufijo:
            return None

        from models.importador import Importador
        from utils.shipping_mark import componer_shipping_mark

        empresa = session.query(Importador).filter(Importador.id == self.importador_id).first()
        if empresa is None:
            return None
        return componer_shipping_mark(empresa.shipping_mark_prefijo, self.shipping_mark_sufijo)

    @property
    def contacto_asignado(self):
        """Persona de la empresa con la que habla el cliente.

        Es el asesor asignado, antes y después de que la propuesta se acepte:
        quien negoció es quien hace luego el seguimiento del embarque, y
        cambiarle el interlocutor justo al cerrar el trato obligaba al cliente a
        recontar el caso desde cero. Solo se cae a la cuenta dueña cuando nadie
        reclamó la cotización. `None` si todavía no hay propuesta enviada."""
        session = object_session(self)
        if session is None:
            return None

        propuesta = next((p for p in self.propuestas if p.estado == "aceptada"), None)
        if propuesta is None:
            propuesta = next((p for p in self.propuestas if p.estado == "pendiente"), None)
        if propuesta is None:
            return None

        from models.usuario import Usuario

        usuario = None
        if self.asesor_asignado_id:
            usuario = session.query(Usuario).filter(Usuario.id == self.asesor_asignado_id).first()
        if usuario is None:
            usuario = session.query(Usuario).filter(
                Usuario.importador_id == propuesta.importador_id,
                Usuario.rol == "importador"
            ).first()

        if usuario is None:
            return None

        return {
            "usuario_id": str(usuario.id),
            "nombre": usuario.nombre,
            "foto_url": usuario.foto_url,
            "whatsapp": usuario.whatsapp,
        }

    def __repr__(self):
        return f"<Cotizacion(id={self.id}, solicitante_id={self.solicitante_id}, estado={self.estado})>"
