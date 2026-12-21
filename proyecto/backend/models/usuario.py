from sqlalchemy import Column, String, Boolean, DateTime, Float, ForeignKey, Index, Integer
from sqlalchemy.orm import validates
from uuid import uuid4
from datetime import datetime
import enum
from database import Base

# Roles válidos del sistema:
# - "solicitante": cliente final que pide cotizaciones (único rol auto-registrable vía /auth/register)
# - "importador": administrador de una empresa importadora (la cuenta que la registró o alguien de su equipo)
# - "asesor": persona del equipo de una importadora que no es administradora. Lo que puede hacer sale de
#   `roles_empresa` (cotizador, operaciones, lectura): ver services/permisos_empresa.py.
# - "admin": equipo de la plataforma (creado solo por otro admin o por script de seed)
# - "soporte": agente de atención al cliente de la plataforma, creado por un admin. Atiende los
#   tickets de soporte y resuelve incidentes de órdenes, pero NO administra la plataforma: no da
#   de alta empresas ni usuarios, no toca certificaciones ni copias de seguridad.
# - "designer": diseñador de Zarpi, creado por un admin. Pone la portada y las imágenes con la
#   identidad de marca a los productos de Tendencias ya aprobados y los publica. Está en el canal
#   del equipo, pero no atiende soporte ni administra nada.
# - "maquiladora": cuenta de una maquiladora de Zarpi Maquilas (dueño o colaborador). Se registra
#   sola en /maquilas/registro o la crea un admin; su empresa vive en la base del módulo (Mongo,
#   colecciones `maquiladoras` y `miembros`), no en MySQL. Solo usa ese módulo.
ROLES_VALIDOS = ("solicitante", "importador", "asesor", "admin", "soporte", "designer", "maquiladora")

# Cuentas del equipo de la plataforma: comparten la bandeja de soporte y las
# acciones de resolución. Se agrupan aquí para no repetir la pareja por todo el
# código y que añadir un rol interno mañana sea un solo cambio.
ROLES_PLATAFORMA = ("admin", "soporte")

# Cuentas internas de Zarpi: entran al canal del equipo y no eligen rol al
# iniciar sesión. Más amplio que ROLES_PLATAFORMA: el designer está aquí pero
# no en la bandeja de soporte (ahí hay datos de operación de los usuarios).
ROLES_EQUIPO = ROLES_PLATAFORMA + ("designer",)

# Mesa de soporte por niveles: 1 atiende lo corriente, 3 lo que requiere más
# experiencia. Un agente puede atender su nivel y todos los inferiores; nunca
# uno superior, que es justamente lo que evita mandarle un caso difícil a
# alguien que acaba de entrar.
NIVEL_SOPORTE_MINIMO = 1
NIVEL_SOPORTE_MAXIMO = 3

# Un correo entra con uno o dos perfiles (services/perfiles.py): comprador y empresa, cada uno en su fila.
PERFIL_POR_ROL = {"solicitante": "comprador", "importador": "empresa", "asesor": "empresa", "maquiladora": "maquila"}

TIPOS_PERSONA_VALIDOS = ("natural", "juridica")


class TierCotizante(str, enum.Enum):
    bronze = "Bronze"
    silver = "Silver"
    gold = "Gold"
    elite = "Élite"


ORDEN_TIERS_COTIZANTE = {
    TierCotizante.bronze.value: 0,
    TierCotizante.silver.value: 1,
    TierCotizante.gold.value: 2,
    TierCotizante.elite.value: 3,
}

class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (Index("uq_usuarios_email_perfil", "email", "perfil", unique=True),)

    # Usar String(36) para UUID portable entre MySQL y SQLite
    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email = Column(String(255), nullable=False, index=True)
    # Sale del rol; no se escribe a mano.
    perfil = Column(String(15), default="comprador", server_default="comprador", nullable=False)
    # Con dos perfiles: entra directo a este, sin preguntar.
    recordar_perfil = Column(Boolean, default=False, server_default="0", nullable=False)
    # Identificador de la cuenta de Google con la que entra.
    google_sub = Column(String(64), nullable=True, index=True)
    # Se registró para publicar lotes: su inicio es «Mis lotes».
    vende_lotes = Column(Boolean, default=False, server_default="0", nullable=False)
    password_hash = Column(String(255), nullable=False)
    rol = Column(String(20), nullable=False)  # "solicitante", "importador", "asesor" o "admin"
    # Vincula la cuenta a una empresa importadora (dueño o asesor). NULL para
    # solicitante/admin. Se usa para toda la lógica de autorización de la empresa,
    # en lugar de asumir que Usuario.id == Importador.id.
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=True)
    # Organización solicitante (solo quien cotiza). Si está set, el wallet efectivo
    # es el de la organización (créditos corporativos). Las importadoras no usan esto.
    organizacion_id = Column(
        String(36),
        ForeignKey("organizaciones_solicitantes.id", use_alter=True, name="fk_usuarios_organizacion_id"),
        nullable=True,
        index=True,
    )
    nombre = Column(String(255), nullable=True)
    apellido = Column(String(255), nullable=True)  # Solo persona natural
    telefono = Column(String(30), nullable=True)
    indicativo_pais_telefono = Column(String(6), nullable=True)  # Ej. "+57"
    foto_url = Column(String(500), nullable=True)
    whatsapp = Column(String(20), nullable=True)

    # --- Datos de registro (Semana 4): distinción persona natural / jurídica ---
    # Solo aplica al rol "solicitante"; las cuentas "importador"/"asesor"/"admin" se
    # crean por vías administrativas y no pasan por este formulario.
    tipo_persona = Column(String(10), nullable=True)  # "natural" | "juridica"
    tipo_documento = Column(String(30), nullable=True)  # cédula, pasaporte, cédula de extranjería, etc.
    numero_documento = Column(String(50), nullable=True)  # persona natural
    nit = Column(String(50), nullable=True)  # persona jurídica
    razon_social = Column(String(255), nullable=True)  # persona jurídica (nombre de la empresa)
    nombre_negocio = Column(String(255), nullable=True)
    tipo_negocio = Column(String(120), nullable=True)
    ciudad = Column(String(120), nullable=True)
    en_lista_espera = Column(Boolean, default=False, server_default="0", nullable=False)
    acepto_politica_datos = Column(Boolean, default=False, nullable=False)
    fecha_aceptacion_politica = Column(DateTime, nullable=True)

    # Saldo de créditos personal (solicitante natural). Si pertenece a una
    # organización, el saldo efectivo es OrganizacionSolicitante.creditos_balance.
    creditos_balance = Column(Float, default=0.0, nullable=False)
    tier = Column(String(10), default=TierCotizante.bronze.value, server_default=TierCotizante.bronze.value, nullable=False)
    tier_manual = Column(Boolean, default=False, server_default="0", nullable=False)
    # Categoría de la lista privada (models/categoria_cotizante.py), si tiene.
    categoria_id = Column(String(36), ForeignKey("categorias_cotizante.id"), nullable=True)
    puntos_cotizacion = Column(Integer, default=0, server_default="0", nullable=False)
    # Importaciones que el cotizante declara haber hecho por fuera de la
    # plataforma. Alimenta el desglose "dentro vs. fuera" de su perfil público.
    importaciones_fuera_plataforma = Column(Integer, default=0, server_default="0", nullable=False)

    # Nivel de la mesa de soporte al que pertenece esta cuenta (solo rol
    # "soporte"). Determina qué tickets se le pueden asignar. NULL en el resto.
    nivel_soporte = Column(Integer, nullable=True)
    # Curador de Tendencias: arma y programa las ediciones semanales. Es una
    # capacidad extra, no un rol: la asigna el admin a usuarios existentes.
    es_curador = Column(Boolean, nullable=False, default=False, server_default="0")
    # Cotizaciones gratis ganadas en el reto de Tendencias. Se descuentan cuando
    # se active el cobro por cotización (hoy crear cotizaciones no se cobra).
    cotizaciones_gratis = Column(Integer, nullable=False, default=0, server_default="0")
    # Plan de acceso (models/plan.py): solicitudes de cotización del plan, que
    # solo valen hasta `plan_vence_en`. Se gastan después de las gratis del reto
    # y antes de los tokens comprados sueltos (que no vencen).
    plan_id = Column(String(36), ForeignKey("planes.id"), nullable=True)
    plan_vence_en = Column(DateTime, nullable=True)
    solicitudes_plan = Column(Integer, nullable=False, default=0, server_default="0")

    # Permite desactivar una cuenta (por el dueño de la empresa a un asesor, o
    # por un admin a cualquier cuenta) sin borrar su historial. Una cuenta inactiva
    # no puede iniciar sesión.
    activo = Column(Boolean, default=True, nullable=False)
    # Cuenta de prueba (services/cuentas_prueba.py): sigue activa, pero nadie más la ve ni suma en cifras.
    es_prueba = Column(Boolean, default=False, server_default="0", nullable=False)
    prueba_marcada_por = Column(String(36), nullable=True)
    prueba_marcada_en = Column(DateTime, nullable=True)
    desactivado_en = Column(DateTime, nullable=True)
    desactivado_por = Column(String(36), nullable=True)
    # Roles dentro de la importadora de quien no es administrador («cotizador,operaciones»).
    # Ver services/permisos_empresa.py.
    roles_empresa = Column(String(60), nullable=True)
    # Auto-registro: False hasta OTP de verificación. Cuentas admin/asesor/importador: True.
    email_verificado = Column(Boolean, default=False, nullable=False)
    # Incrementar invalida todos los JWT emitidos antes de un cambio de contraseña
    # o del cierre global de sesiones.
    session_version = Column(Integer, default=0, server_default="0", nullable=False)
    # Último login exitoso (JWT emitido). Si supera LOGIN_TARDIO_HORAS → OTP.
    ultimo_login_at = Column(DateTime, nullable=True)
    perfil_completo = Column(Boolean, default=False)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    @validates("rol")
    def _perfil_del_rol(self, _clave, rol):
        self.perfil = PERFIL_POR_ROL.get(rol, "equipo")
        return rol

    @property
    def perfiles(self) -> list:
        from sqlalchemy.orm import object_session

        from services.perfiles import resumen

        sesion = object_session(self)
        return resumen(sesion, self) if sesion is not None else []

    @property
    def faltan_datos_negocio(self) -> bool:
        """Persona natural o empresa: se pide con la primera solicitud, no al registrarse."""
        return self.rol == "solicitante" and not self.tipo_persona

    @property
    def roles_equipo(self) -> list:
        from services.permisos_empresa import roles_de

        return roles_de(self)

    @property
    def cuenta_prueba(self) -> bool:
        """De prueba por su propia marca o por la de su importadora."""
        from sqlalchemy.orm import object_session

        from services.cuentas_prueba import usuario_es_prueba

        sesion = object_session(self)
        return usuario_es_prueba(sesion, self) if sesion is not None else bool(self.es_prueba)

    @property
    def permisos(self) -> list:
        from services.permisos_empresa import permisos_de

        return permisos_de(self)

    @property
    def plan_vigente(self) -> bool:
        from services.tokens_cotizacion import plan_vigente

        return plan_vigente(self)

    @property
    def solicitudes_plan_vigentes(self) -> int:
        from services.tokens_cotizacion import solicitudes_plan_vigentes

        return solicitudes_plan_vigentes(self)

    def __repr__(self):
        return f"<Usuario(id={self.id}, email={self.email}, rol={self.rol})>"
