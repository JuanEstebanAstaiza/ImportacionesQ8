from dotenv import load_dotenv
import os
import warnings
import redis
from datetime import timedelta

load_dotenv()

APP_ENV = os.getenv("APP_ENV", "development").lower()

# Solo development/test: auto-verificar email en registro (campañas de carga).
# En production se ignora siempre aunque la env esté en true.
LOAD_TEST_AUTO_VERIFY = (
    APP_ENV != "production"
    and os.getenv("LOAD_TEST_AUTO_VERIFY", "false").lower() == "true"
)

DATABASE_URL = os.getenv("DATABASE_URL")

SECRET_KEY = os.getenv("SECRET_KEY")
_INSECURE_SECRET_MARKERS = (
    None,
    "",
    "cambiar-por-un-secreto-aleatorio-de-al-menos-32-caracteres",
    "clave-secreta-para-desarrollo-cambiar-en-produccion-2024",
)
if SECRET_KEY in _INSECURE_SECRET_MARKERS or (SECRET_KEY and len(SECRET_KEY) < 32):
    if APP_ENV == "production":
        raise RuntimeError(
            "SECRET_KEY insegura o ausente. En producción debe ser un valor aleatorio "
            "de al menos 32 caracteres (ej. `python -c \"import secrets; print(secrets.token_hex(32))\"`)."
        )
    if APP_ENV not in ("test",):
        warnings.warn(
            "SECRET_KEY insegura o corta: válido solo en development/test. "
            "Genera una nueva antes de desplegar.",
            UserWarning,
            stacklevel=1,
        )
    if not SECRET_KEY:
        SECRET_KEY = "dev-insecure-secret-key-do-not-use-in-production!!"

ALGORITHM = os.getenv("ALGORITHM", "HS256")
# TTL corto por defecto (OWASP): renovar vía /auth/refresh
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
ACCESS_TOKEN_EXPIRE = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")

WOMPI_PUBLIC_KEY = os.getenv("WOMPI_PUBLIC_KEY")
WOMPI_SECRET_KEY = os.getenv("WOMPI_SECRET_KEY")
WOMPI_EVENTS_SECRET = os.getenv("WOMPI_EVENTS_SECRET")
# En production debe ser false y usarse la API real de Wompi
WOMPI_SIMULATE = os.getenv("WOMPI_SIMULATE", "true" if APP_ENV != "production" else "false").lower() == "true"

RATE_LIMIT_LOGIN = os.getenv("RATE_LIMIT_LOGIN", "5/minute")
RATE_LIMIT_REGISTER = os.getenv("RATE_LIMIT_REGISTER", "10/minute")
RATE_LIMIT_FORGOT_PASSWORD = os.getenv("RATE_LIMIT_FORGOT_PASSWORD", "5/minute")
# Catálogo / escritura general (anti-DDoS de lectura y spam de writes)
RATE_LIMIT_PUBLIC_READ = os.getenv("RATE_LIMIT_PUBLIC_READ", "120/minute")
RATE_LIMIT_PUBLIC_WRITE = os.getenv("RATE_LIMIT_PUBLIC_WRITE", "30/minute")
RATE_LIMIT_CHAT_MESSAGE = os.getenv("RATE_LIMIT_CHAT_MESSAGE", "60/minute")
RATE_LIMIT_NOTIFICACIONES = os.getenv("RATE_LIMIT_NOTIFICACIONES", "90/minute")

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_API_KEY = os.getenv("SMTP_API_KEY") or os.getenv("SMTP_PASSWORD")
SMTP_PASSWORD = SMTP_API_KEY
# Legado: el remitente ahora depende del buzón (EMAIL_FROM_*, abajo). Si está,
# sirve de valor para EMAIL_FROM_NOREPLY.
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER or "no-reply@zarpi.co")
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
# Cómo sale el correo: "resend" (API HTTPS de Resend, puerto 443), "smtp", o
# vacío = automático (API de Resend si SMTP_HOST es de Resend y hay una API key
# "re_…"; si no, SMTP). La API evita los puertos SMTP, que muchos VPS bloquean.
EMAIL_PROVIDER = os.getenv("EMAIL_PROVIDER", "").strip().lower()
RESEND_API_URL = os.getenv("RESEND_API_URL", "https://api.resend.com/emails")
# Buzón que recibe los mensajes del formulario de contacto de la Landing.
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "contacto@zarpi.co")
# Buzón que recibe las solicitudes de la lista privada (registro cerrado); desde
# ahí se le responde a cada persona con el valor del acceso.
LISTA_PRIVADA_EMAIL = os.getenv("LISTA_PRIVADA_EMAIL", "admin@zarpi.co").strip()
# Buzón al que llega copia de cada comprobante de pago que sube un usuario
# (con el comprobante y el concepto adjuntos).
PAGOS_EMAIL = os.getenv("PAGOS_EMAIL", "pagos@zarpi.co").strip()
# Adjuntos más grandes no se mandan por correo: van como enlace a la plataforma.
MAX_ADJUNTO_CORREO_BYTES = int(os.getenv("MAX_ADJUNTO_CORREO_BYTES", str(10 * 1024 * 1024)))
# A dónde llegan las respuestas a los correos de notificaciones@ (por defecto,
# al buzón de contacto, que lo lee una persona).
EMAIL_REPLY_TO = os.getenv("EMAIL_REPLY_TO", CONTACT_EMAIL).strip()
# Remitentes por buzón (del dominio verificado en el proveedor; ver
# utils/email.py::remitente_de). Salvo notificaciones, las respuestas vuelven
# al mismo buzón que envía.
# - No-reply: solo los códigos de acceso (OTP de registro y de inicio de sesión,
#   recuperación de contraseña). Es un alias sin buzón: las respuestas van a EMAIL_REPLY_TO.
EMAIL_FROM_NOREPLY = (os.getenv("EMAIL_FROM_NOREPLY") or os.getenv("SMTP_FROM") or "Zarpi <no-reply@zarpi.co>").strip()
# - Notificaciones: eventos del usuario (códigos, soporte resuelto, aprobaciones
#   del reto…), estado de la plataforma y cambios de términos. Es el de por defecto.
#   (Los códigos de acceso no: salen de no-reply.)
EMAIL_FROM_NOTIFICACIONES = os.getenv("EMAIL_FROM_NOTIFICACIONES", "Zarpi <notificaciones@zarpi.co>").strip()
# - Contacto: lo que tiene que ver con el formulario de contacto.
EMAIL_FROM_CONTACTO = os.getenv("EMAIL_FROM_CONTACTO", "Zarpi <contacto@zarpi.co>").strip()
# - Pagos: comprobantes, retiros del reto, aprobaciones y transferencias.
EMAIL_FROM_PAGOS = os.getenv("EMAIL_FROM_PAGOS", "Zarpi Pagos <pagos@zarpi.co>").strip()
# - Admin: el equipo y los correos directos a empresas (verificación, urgentes).
EMAIL_FROM_ADMIN = os.getenv("EMAIL_FROM_ADMIN", "Zarpi <admin@zarpi.co>").strip()
FRONTEND_URL = os.getenv("FRONTEND_URL", "https://zarpi.co").rstrip("/")
PASSWORD_RESET_EXPIRE_MINUTES = int(os.getenv("PASSWORD_RESET_EXPIRE_MINUTES", "15"))
OTP_EXPIRE_MINUTES = int(os.getenv("OTP_EXPIRE_MINUTES", "10"))
LOGIN_TARDIO_HORAS = int(os.getenv("LOGIN_TARDIO_HORAS", "72"))
RATE_LIMIT_OTP = os.getenv("RATE_LIMIT_OTP", "10/minute")
OTP_MAX_INTENTOS = int(os.getenv("OTP_MAX_INTENTOS", "5"))
OTP_REENVIO_ESPERA_SEGUNDOS = int(os.getenv("OTP_REENVIO_ESPERA_SEGUNDOS", "60"))
# Para entrar o verificar el correo se puede pedir otro antes que para cambiar una cuenta bancaria.
OTP_ENTRADA_ESPERA_SEGUNDOS = int(os.getenv("OTP_ENTRADA_ESPERA_SEGUNDOS", "30"))
OTP_REENVIO_MAXIMO_POR_HORA = int(os.getenv("OTP_REENVIO_MAXIMO_POR_HORA", "5"))
SESION_EQUIPO_MAX_HORAS = 12

# Cobro a quien cotiza (solicitante natural/jurídica). Por defecto OFF:
# el modelo actual cobra solo a empresas importadoras (contrato/suscripción),
# no al usuario que crea cotizaciones. Poner true solo si se reactiva el wallet.
# Cada cuántos minutos se recalculan los tiers de los cotizantes por umbrales.
# 0 lo desactiva (los eventos de negocio siguen recalculando a cada uno).
TIER_RECALCULO_MINUTOS = int(os.getenv("TIER_RECALCULO_MINUTOS", "0" if APP_ENV == "test" else "60"))

COBRO_A_SOLICITANTES = os.getenv("COBRO_A_SOLICITANTES", "false").lower() == "true"
# Durante el lanzamiento ninguna de las modalidades de cobro o desbloqueo se aplica.
COTIZACIONES_GRATIS_LANZAMIENTO = os.getenv("COTIZACIONES_GRATIS_LANZAMIENTO", "true").lower() == "true"
# Compatibilidad: el chat y los contactos siempre exigen confirmación mutua.
CHAT_SOLO_TRAS_CONEXION = os.getenv("CHAT_SOLO_TRAS_CONEXION", "true").lower() == "true"
# El canal de aclaraciones previas sigue pendiente de aprobación.
ACLARACIONES_PREVIAS_HABILITADAS = os.getenv("ACLARACIONES_PREVIAS_HABILITADAS", "false").lower() == "true"

# Cada cuántas horas corre la tarea de Tendencias: revisa que los videos
# publicados sigan disponibles, avisa a los inactivos del reto y cierra las
# rondas vencidas. 0 la desactiva (los tests llaman a los servicios).
TENDENCIAS_TAREA_HORAS = int(os.getenv("TENDENCIAS_TAREA_HORAS", "0" if APP_ENV == "test" else "24"))
# Cada cuántos minutos se devuelven las solicitudes que llevan 72 horas sin
# propuestas (services/tokens_cotizacion.py). 0 la desactiva.
DEVOLUCION_SOLICITUDES_MINUTOS = int(os.getenv("DEVOLUCION_SOLICITUDES_MINUTOS", "0" if APP_ENV == "test" else "60"))

CREDITO_COSTO_COTIZACION_ABIERTA = float(os.getenv("CREDITO_COSTO_COTIZACION_ABIERTA", "10"))
CREDITO_COSTO_COTIZACION_DIRIGIDA = float(os.getenv("CREDITO_COSTO_COTIZACION_DIRIGIDA", "5"))

# El cupo diario de cotizaciones de cada empresa se reinicia a medianoche de
# esta zona (Colombia, UTC-5 sin horario de verano). Es un desfase fijo y no un
# nombre IANA para no depender de que la imagen traiga tzdata.
CUPO_COTIZACIONES_UTC_OFFSET_HORAS = int(os.getenv("CUPO_COTIZACIONES_UTC_OFFSET_HORAS", "-5"))

# --- Asignación de cotizaciones abiertas ---
# "manual": el admin decide a qué empresas llega cada abierta (piloto).
# "automatica": el sistema las reparte por encaje. El admin puede cambiarlo
# desde el panel; esto solo es el valor inicial (ver services/configuracion.py).
ASIGNACION_COTIZACIONES = os.getenv("ASIGNACION_COTIZACIONES", "manual").strip().lower()
# Máximo de empresas que reciben una misma solicitud.
ASIGNACION_CUPO_POR_SOLICITUD = int(os.getenv("ASIGNACION_CUPO_POR_SOLICITUD", "3"))

# --- Dólar (pesos por dólar) para guardar los montos en COP ---
# Se consulta en Google Finance (USD/COP) cada TRM_REFRESCO_MINUTOS; si falla, la
# TRM oficial de datos.gov.co (Superfinanciera). Si las dos fallan se usa el valor
# de respaldo que fije el admin, luego la última cotización conocida y, como
# último recurso, TRM_RESPALDO_COP. Ver services/trm.py.
TRM_CONSULTA_AUTOMATICA = os.getenv(
    "TRM_CONSULTA_AUTOMATICA", "false" if APP_ENV == "test" else "true"
).lower() == "true"
TRM_GOOGLE_FINANCE_URL = os.getenv("TRM_GOOGLE_FINANCE_URL", "https://www.google.com/finance/quote/USD-COP")
TRM_URL = os.getenv("TRM_URL", "https://www.datos.gov.co/resource/32sa-8pi3.json")
TRM_REFRESCO_MINUTOS = int(os.getenv("TRM_REFRESCO_MINUTOS", "60"))
TRM_TIMEOUT_SEGUNDOS = float(os.getenv("TRM_TIMEOUT_SEGUNDOS", "4"))
TRM_RESPALDO_COP = float(os.getenv("TRM_RESPALDO_COP", "4000"))
CREDITO_USD_POR_UNIDAD = float(os.getenv("CREDITO_USD_POR_UNIDAD", "0.1"))
CREDITO_BONO_REGISTRO = float(os.getenv("CREDITO_BONO_REGISTRO", "20"))
CREDITO_BONO_REFERIDO = float(os.getenv("CREDITO_BONO_REFERIDO", "10"))
CREDITO_BONO_REFERIDOR = float(os.getenv("CREDITO_BONO_REFERIDOR", "10"))

# --- Notificaciones salientes (además de la notificación in-app) ---
# WhatsApp vía open-wa (https://github.com/open-wa/wa-automate-nodejs): la
# instancia levanta una "EASY API" HTTP local, así que aquí solo se necesita su
# URL base y la api_key con la que se arrancó.
OPENWA_API_URL = os.getenv("OPENWA_API_URL", "").rstrip("/")
OPENWA_API_KEY = os.getenv("OPENWA_API_KEY", "")
OPENWA_SEND_PATH = os.getenv("OPENWA_SEND_PATH", "/sendText")
OPENWA_TIMEOUT_SECONDS = int(os.getenv("OPENWA_TIMEOUT_SECONDS", "10"))
# Indicativo que se antepone a los números guardados sin país (Colombia).
WHATSAPP_INDICATIVO_POR_DEFECTO = os.getenv("WHATSAPP_INDICATIVO_POR_DEFECTO", "57")

NOTIFICACIONES_WHATSAPP = os.getenv("NOTIFICACIONES_WHATSAPP", "true").lower() == "true"
NOTIFICACIONES_EMAIL = os.getenv("NOTIFICACIONES_EMAIL", "true").lower() == "true"

# Módulo educativo (cursos/LMS). Apagarlo deja la API de cursos en 404 y el
# frontend oculta la sección; no borra ningún dato.
MODULO_EDUCATIVO_HABILITADO = os.getenv("MODULO_EDUCATIVO_HABILITADO", "true").lower() == "true"
# Registro público de compradores (el admin lo abre o cierra en Módulos). Abierto: entran y
# cotizan de una vez. Cerrado: la cuenta se crea, pero espera la apertura para publicar.
REGISTRO_PUBLICO_HABILITADO = os.getenv("REGISTRO_PUBLICO_HABILITADO", "true").lower() == "true"
# «Continuar con Google»: id de cliente OAuth web (termina en .apps.googleusercontent.com).
# No es secreto. Vacío, el botón no aparece.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
# Cotizaciones abiertas (repartidas entre importadoras compatibles). El admin las
# puede apagar en Módulos: entonces solo se crean cotizaciones dirigidas.
COTIZACIONES_ABIERTAS = os.getenv("COTIZACIONES_ABIERTAS", "true").lower() == "true"
# Publicar la solicitud al enviarla, sin la revisión del equipo (Admin › Módulos manda sobre esto).
PUBLICAR_SIN_REVISION = os.getenv("PUBLICAR_SIN_REVISION", "false").lower() == "true"
# Solo publican solicitudes los compradores con un plan vigente (Módulos).
PUBLICAR_SOLO_CON_PLAN = os.getenv("PUBLICAR_SOLO_CON_PLAN", "false").lower() == "true"
# Mientras no hay pasarela, cada curso con precio se desbloquea cuando el equipo
# aprueba el comprobante de pago (o da el acceso a mano). Apagado en tests: los
# de cursos se inscriben directo.
PAGO_MANUAL_CURSOS = os.getenv(
    "PAGO_MANUAL_CURSOS", "false" if APP_ENV == "test" else "true").lower() == "true"
# Cada cotización consume 1 token. Apagado en tests: casi todas crean cotizaciones sin saldo.
COBRO_COTIZACIONES_TOKENS = os.getenv(
    "COBRO_COTIZACIONES_TOKENS", "false" if APP_ENV == "test" else "true").lower() == "true"

TRANSLATION_ENABLED = os.getenv("TRANSLATION_ENABLED", "false").lower() == "true"
GOOGLE_TRANSLATE_API_KEY = os.getenv("GOOGLE_TRANSLATE_API_KEY")
GOOGLE_TRANSLATE_PROJECT = os.getenv("GOOGLE_TRANSLATE_PROJECT")
TRANSLATION_IDIOMAS = ("es", "en", "zh-CN")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

try:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=2)
except Exception:
    redis_client = None

# Base del módulo Liquidaciones. Cada módulo de la suite guarda sus datos aparte
# de MySQL (con MySQL solo comparte login y usuarios); ver liquidaciones/db.py.
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "zarpi_liquidaciones")
# Encendido por defecto: el admin lo apaga en Módulos.
MODULO_LIQUIDACIONES_HABILITADO = os.getenv("MODULO_LIQUIDACIONES_HABILITADO", "true").lower() == "true"
# Zarpi Maquilas: otra base de la misma instancia de Mongo (ver maquilas/db.py).
MONGO_DB_MAQUILAS = os.getenv("MONGO_DB_MAQUILAS", "zarpi_maquilas")
MODULO_MAQUILAS_HABILITADO = os.getenv("MODULO_MAQUILAS_HABILITADO", "true").lower() == "true"

COTIZACION_ABIERTA_TTL = 259200  # 72h
# Índice Redis (SET) de cotizaciones abiertas por importador — evita KEYS O(N)
INDICE_COTIZACIONES_ABIERTAS = "indice:cotizaciones_abiertas"

def indice_importador_abiertas(importador_id: str) -> str:
    return f"indice:importador:{importador_id}:abiertas"
