from sqlalchemy import BigInteger, Column, String, Integer, Float, Date, DateTime, Text, JSON, ForeignKey, Boolean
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
    en_revision = "en_revision"
    devuelta = "devuelta"
    rechazada_revision = "rechazada_revision"
    dirigida = "dirigida"
    abierta = "abierta"
    propuestas_recibidas = "propuestas_recibidas"
    cotizacion_aceptada = "cotizacion_aceptada"
    orden_activa = "orden_activa"
    cancelada = "cancelada"  # Semana 4: anulada por error tras una SolicitudRecreacion aprobada
    rechazada = "rechazada"  # La empresa a la que iba dirigida la rechazó (ver motivo_rechazo)
    vencida = "vencida"
    # Decisión E: tenía propuestas y el comprador no eligió (ver services/cierre_sin_eleccion.py).
    cerrada_sin_eleccion = "cerrada_sin_eleccion"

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
    # De la segunda referencia en adelante: [{id, nombre, descripcion, cantidad, fotos, enlace}].
    referencias_extra = Column(JSON, nullable=True)
    # «Lo que no puede cambiar»: lo que la propuesta tiene que respetar sí o sí.
    no_puede_cambiar = Column(String(300), nullable=True)
    linea_producto = Column(String(100), nullable=False)
    tipo_calidad = Column(String(20), nullable=False)
    modalidad_importacion = Column(String(20), nullable=True)
    # Float: en metros cúbicos se piden fracciones (2,5 m³). En unidades el
    # esquema de entrada exige un entero.
    # Vacía solo si el comprador cotiza por presupuesto y no sabe la cantidad.
    cantidad_minima = Column(Float, nullable=True)
    # Cómo pide la cantidad: «exacta», «aprox» (orientativa: la final se elige en la
    # propuesta) o «presupuesto» (rango en pesos, puesto en su bodega con IVA).
    modo_cantidad = Column(String(12), nullable=False, default="exacta", server_default="exacta")
    presupuesto_min_cop = Column(BigInteger, nullable=True)
    presupuesto_max_cop = Column(BigInteger, nullable=True)
    unidad_cantidad = Column(String(10), nullable=False, default="unidades", server_default="unidades")  # "unidades" o "m3"
    precio_objetivo_usd = Column(Float, nullable=True)
    moneda_precio_objetivo = Column(String(10), nullable=False, default="USD", server_default="USD")
    incoterm = Column(String(50), nullable=False, default="DDP", server_default="DDP")
    notas_adicionales = Column(Text, nullable=True)
    tiene_proveedor = Column(Boolean, nullable=True)
    cotizacion_proveedor_archivo_id = Column(String(36), nullable=True)
    # Campos de la nueva solicitud (documento, C1). «¿Dónde lo recibes?» es una de
    # las opciones del parámetro `lugares_recepcion` y se exige al publicar; los
    # demás son «Más detalles (opcional)».
    lugar_recepcion = Column(String(80), nullable=True)
    medidas = Column(String(300), nullable=True)
    color = Column(String(120), nullable=True)
    fecha_requerida = Column(Date, nullable=True)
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

    # --- Cerrada sin elección (decisión E) ---
    # Motivo del comprador (services/cierre_sin_eleccion.MOTIVOS_CIERRE) o
    # "sin_respuesta" si se cerró sola. Lo ve Zarpi, no las importadoras.
    motivo_cierre = Column(String(20), nullable=True)
    motivo_cierre_detalle = Column(Text, nullable=True)
    cerrada_en = Column(DateTime, nullable=True)
    # Cuándo se le avisó al comprador que la solicitud se iba a cerrar.
    aviso_cierre_en = Column(DateTime, nullable=True)

    fecha_creacion = Column(DateTime, default=datetime.utcnow)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    fecha_publicacion = Column(DateTime, nullable=True)
    fecha_limite_propuestas = Column(DateTime, nullable=True)
    plazo_suspendido_en = Column(DateTime, nullable=True)
    plazo_restante_segundos = Column(Float, nullable=True)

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
        import config
        session = object_session(self)
        if self.unidad_cobrada == "gratis":
            return False
        if session is not None:
            from services import configuracion

            gratuidad_configurada = configuracion.obtener(
                session,
                "modulos.gratuidad_cotizaciones",
            )
            if gratuidad_configurada is not None:
                if gratuidad_configurada == "1":
                    return False
            elif config.COTIZACIONES_GRATIS_LANZAMIENTO:
                return False
        elif config.COTIZACIONES_GRATIS_LANZAMIENTO:
            return False
        if self.desbloqueada_por_puntos:
            return False
        tier = self.tier_solicitante_creacion or self.solicitante_tier
        return ORDEN_TIERS_COTIZANTE.get(tier, 0) < ORDEN_TIERS_COTIZANTE.get(self.tier_minimo_requerido, 0)

    @property
    def propuestas_enviadas(self):
        """Cupos que ocupa una abierta: sus propuestas ya enviadas (un borrador no cuenta).

        `None` en las dirigidas, que no tienen cupo. El tope es el parámetro
        `propuestas_por_abierta` (services/parametros_importacion.py).
        """
        session = object_session(self)
        if self.modalidad != "abierta" or session is None or self.id is None:
            return None
        from sqlalchemy import func
        from models.propuesta import EstadoPropuesta, Propuesta

        return session.query(func.count(Propuesta.id)).filter(
            Propuesta.cotizacion_id == self.id, Propuesta.estado != EstadoPropuesta.borrador.value,
        ).scalar() or 0

    @property
    def importadoras_cotizando(self):
        """Cuántas la tienen y todavía no le han enviado propuesta; `None` si ya no recibe.

        Es para el comprador: a una importadora no se le dice cuántas compiten.
        """
        session = object_session(self)
        estado = getattr(self.estado, "value", self.estado)
        if session is None or self.id is None or estado not in (
            EstadoCotizacion.abierta.value, EstadoCotizacion.dirigida.value, EstadoCotizacion.propuestas_recibidas.value,
        ):
            return None
        from models.propuesta import EstadoPropuesta, Propuesta
        from models.recepcion_cotizacion import RecepcionCotizacion

        respondieron = {i for (i,) in session.query(Propuesta.importador_id).filter(
            Propuesta.cotizacion_id == self.id, Propuesta.estado != EstadoPropuesta.borrador.value)}
        if self.modalidad != "abierta":
            return 0 if respondieron else 1
        tienen = {i for (i,) in session.query(RecepcionCotizacion.importador_id).filter(
            RecepcionCotizacion.cotizacion_id == self.id, RecepcionCotizacion.entregada.is_(True),
            RecepcionCotizacion.rechazada_en.is_(None))}
        return len(tienen - respondieron)

    @property
    def cupo_propuestas(self):
        """Tope de propuestas de una abierta (parámetro vigente); `None` en las dirigidas."""
        session = object_session(self)
        if self.modalidad != "abierta" or session is None:
            return None
        from services import parametros_importacion

        return parametros_importacion.numero(session, "propuestas_por_abierta")

    @property
    def estado_publico(self) -> str:
        """El único juego de estados que ve el comprador (C0/C2 del documento).

        En revisión · Devuelta para completar · Publicada · Con propuestas ·
        Elegida, por confirmar · Conectada · Cerrada sin elección · Vencida sin
        propuestas; más los finales que el documento no nombra (rechazada en la
        revisión, rechazada por la importadora de una dirigida, cancelada).
        """
        estado = getattr(self.estado, "value", self.estado)
        if estado in (EstadoCotizacion.creada.value, EstadoCotizacion.en_revision.value):
            return "en_revision"
        if estado in (EstadoCotizacion.abierta.value, EstadoCotizacion.dirigida.value):
            return "publicada"
        if estado == EstadoCotizacion.propuestas_recibidas.value:
            from services.cierre_sin_eleccion import eleccion_en_curso

            return "elegida_por_confirmar" if eleccion_en_curso(self) else "con_propuestas"
        if estado in (EstadoCotizacion.cotizacion_aceptada.value, EstadoCotizacion.orden_activa.value):
            # Cerrada la operación, la solicitud lo dice también (revisión 9 dic:
            # seguía diciendo «Operación activa» después de cerrar con factura).
            orden_estado = getattr(getattr(self.orden, "estado", None), "value", getattr(self.orden, "estado", None))
            if orden_estado == "cerrada":
                return "operacion_cerrada"
            return "conectada"
        if estado == EstadoCotizacion.vencida.value:
            return "vencida_sin_propuestas"
        if estado == EstadoCotizacion.rechazada_revision.value:
            return "rechazada"
        if estado == EstadoCotizacion.rechazada.value:
            return "rechazada_por_importadora"
        return estado  # devuelta, cerrada_sin_eleccion, cancelada

    @property
    def cierre_sin_eleccion_en(self):
        """Cuándo se cierra sola si el comprador no elige (decisión E); `None` si no corre."""
        session = object_session(self)
        if session is None:
            return None
        from services.cierre_sin_eleccion import fechas_cierre

        fechas = fechas_cierre(session, self)
        return fechas[1] if fechas else None

    @property
    def conversacion_id(self):
        if object_session(self) is None:
            return None
        if self.conversacion and not self.conversacion.orden_id:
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
            return None

        from models.usuario import Usuario

        usuario = None
        if self.asesor_asignado_id:
            usuario = session.query(Usuario).filter(
                Usuario.id == self.asesor_asignado_id,
                Usuario.importador_id == propuesta.importador_id,
            ).first()
        if usuario is None:
            from services.permisos_empresa import cuenta_duena

            usuario = cuenta_duena(session, propuesta.importador_id)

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
