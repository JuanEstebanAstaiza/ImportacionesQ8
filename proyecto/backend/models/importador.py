from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from uuid import uuid4
from datetime import datetime
import enum
from database import Base

class EstadoImportador(str, enum.Enum):
    activo = "activo"
    inactivo = "inactivo"

class Importador(Base):
    __tablename__ = "importadores"
    __table_args__ = (UniqueConstraint("nit", name="uq_importadores_nit"),)

    # Usar String(36) para UUID portable entre MySQL y SQLite
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    nombre_empresa = Column(String(255), nullable=False)
    nit = Column(String(50), nullable=True)
    logo_url = Column(String(500), nullable=True)
    especialidad_producto = Column(JSON, nullable=True)  # ["Textiles", "Electrónica"]
    paises_origen = Column(JSON, nullable=True)  # ["China", "Vietnam"]
    calificacion_promedio = Column(Float, default=0.0)
    tiempo_respuesta_promedio = Column(String(10), nullable=False)  # "24h"
    capacidad_volumen = Column(Integer, nullable=True)
    perfil_publico = Column(JSON, nullable=True)
    estado = Column(String(20), default="activo")  # Usar String en lugar de Enum para compatibilidad con SQLite
    # Empresas que optan por un formulario de cotización propio (campos personalizados)
    # quedan fuera del motor de matching de cotizaciones abiertas: solo pueden recibir
    # cotizaciones dirigidas, ya que el formulario estándar es lo único compatible con
    # la difusión simultánea a varios importadores.
    solo_cotizaciones_directas = Column(Boolean, default=False, nullable=False)
    # Badge real de "socio verificado" (Semana 4 - Fase 6), independiente de
    # `estado`: una empresa puede estar activa sin estar verificada. Solo el
    # admin puede fijarlo (`POST /admin/importadores/{id}/verificar`).
    verificado = Column(Boolean, default=False, nullable=False)
    estado_expediente = Column(String(30), default="verificada", server_default="verificada", nullable=False)
    enviado_a_revision_en = Column(DateTime, nullable=True)
    fecha_verificacion = Column(DateTime, nullable=True)
    proxima_verificacion_en = Column(DateTime, nullable=True)
    aviso_reverificacion_en = Column(DateTime, nullable=True)
    # Prefijo fijo de la empresa en el shipping mark de sus embarques (ej. "ctl").
    # Se combina con el sufijo que aporta cada cliente en su cotización para
    # rotular las cajas: "ctl" + "prendas control" → "ctl-prendascontrol".
    # Ver `utils/shipping_mark.py`.
    shipping_mark_prefijo = Column(String(12), nullable=True)
    # Nivel mínimo del cotizante para enviarle una cotización dirigida. Quien
    # esté por debajo gasta 1 punto de cotización para desbloquearla; lo hace
    # cumplir `POST /cotizaciones`, nunca el cliente.
    tier_minimo_requerido = Column(String(10), default="Bronze", server_default="Bronze", nullable=False)
    # Máximo de cotizaciones (dirigidas + abiertas) que la empresa quiere recibir
    # por día. NULL = sin límite. Al llegar al tope, `POST /cotizaciones` rechaza
    # las dirigidas y el matching deja de repartirle abiertas hasta el día
    # siguiente. Ver `services/cupo_cotizaciones.py`.
    limite_cotizaciones_diarias = Column(Integer, nullable=True)
    # Pedido mínimo que la empresa acepta, en "unidades" o "m3". Es uno de los
    # criterios de encaje con los que el admin asigna las solicitudes abiertas.
    pedido_minimo = Column(Float, nullable=True)
    pedido_minimo_unidad = Column(String(10), nullable=True)
    fecha_registro = Column(DateTime, default=datetime.utcnow)
    # Empresa de prueba: la marca cubre a todo su equipo y a lo que crearon (services/cuentas_prueba.py).
    es_prueba = Column(Boolean, default=False, server_default="0", nullable=False)
    prueba_marcada_por = Column(String(36), nullable=True)
    prueba_marcada_en = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<Importador(id={self.id}, nombre_empresa={self.nombre_empresa}, estado={self.estado})>"


class CuentaRegistrada(Base):
    """La única cuenta a la que el comprador le paga a la importadora (Conexión, C6).

    La registra la cuenta dueña de la empresa y Zarpi la verifica contra la
    certificación bancaria del expediente. Cambiarla la deja otra vez «por
    verificar». El número va cifrado (utils/cifrado.py): completo solo lo ven la
    empresa, el admin y el comprador de una operación con Conexión.
    """
    __tablename__ = "cuentas_registradas"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=False, unique=True)
    banco = Column(String(80), nullable=False)
    tipo_cuenta = Column(String(20), nullable=False)  # ahorros | corriente
    titular = Column(String(150), nullable=False)
    numero_cifrado = Column(Text, nullable=False)
    ultimos_digitos = Column(String(4), nullable=False)
    verificada_por = Column(String(36), nullable=True)
    verificada_en = Column(DateTime, nullable=True)
    fecha_actualizacion = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
