import sys
import os
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

TEST_RUN_ID = uuid4().hex
TEST_RUN_DIR = Path(tempfile.mkdtemp(prefix=f"zarpi-pytest-{TEST_RUN_ID[:8]}-"))
DB_DIR = TEST_RUN_DIR / "sqlite"
DB_DIR.mkdir()
DATABASE_PATH = DB_DIR / f"test-{TEST_RUN_ID}.db"
TEST_STORAGE_DIR = TEST_RUN_DIR / "files"
TEST_STORAGE_DIR.mkdir()

# Sobrescribir destinos antes de importar módulos de la aplicación.
os.environ["DATABASE_URL"] = f"sqlite:///{DATABASE_PATH}"
os.environ["BACKUP_DIR"] = str(TEST_STORAGE_DIR / "backups")
os.environ["ZARPI_TEST_STORAGE_DIR"] = str(TEST_STORAGE_DIR)
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-use-only!!"

# Secreto de eventos de Wompi usado en tests para firmar webhooks simulados
os.environ.setdefault("WOMPI_EVENTS_SECRET", "test_events_secret_for_ci")
# Límites de rate limiting altos en tests para no interferir con corridas repetidas de login/register
os.environ.setdefault("RATE_LIMIT_LOGIN", "1000/minute")
os.environ.setdefault("RATE_LIMIT_REGISTER", "1000/minute")
os.environ.setdefault("RATE_LIMIT_FORGOT_PASSWORD", "1000/minute")
os.environ.setdefault("RATE_LIMIT_OTP", "1000/minute")
os.environ.setdefault("LOGIN_TARDIO_HORAS", "72")
os.environ.setdefault("OTP_EXPIRE_MINUTES", "10")
# Los tests anteriores a la asignación manual esperan el reparto automático a
# todas las empresas que encajan; los de asignación fijan el modo y el cupo.
os.environ.setdefault("ASIGNACION_COTIZACIONES", "automatica")
os.environ.setdefault("ASIGNACION_CUPO_POR_SOLICITUD", "1000")

import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine, Column, String, Boolean, DateTime, Text, Integer, Float, JSON
from sqlalchemy.orm import sessionmaker

# Agregar el directorio del proyecto al path para imports
sys.path.insert(0, os.path.dirname(__file__))

from utils.security import hash_password, create_access_token

# Usar SQLite propio de esta ejecución (más rápido y no requiere MySQL).
SQLALCHEMY_DATABASE_URL = os.environ["DATABASE_URL"]

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Sobrescribir la función get_db de database.py para usar SQLite en lugar de MySQL
def override_get_db():
    """Sobrescribe la dependencia get_db para usar SQLite"""
    try:
        yield TestingSessionLocal()
    finally:
        pass

# Importar Base desde database (después de sobrescribir DATABASE_URL)
from database import Base, get_db as _get_db
import database as app_database
import config

_APPLICATION_MONGO_URL = config.MONGO_URL


class MongoTestInfrastructureBlocked(RuntimeError):
    """La suite Mongo requiere un destino aislado autorizado explícitamente."""


_AUTHORIZED_TEST_MONGO_URL = None


def mongo_test_database(module: str):
    """Obtiene una base propia de la ejecución; nunca usa la URL de la aplicación."""
    global _AUTHORIZED_TEST_MONGO_URL

    if os.getenv("ZARPI_TEST_MONGO_ISOLATED") != "1":
        raise MongoTestInfrastructureBlocked(
            "Integración Mongo bloqueada: define ZARPI_TEST_MONGO_ISOLATED=1 "
            "solo para una instancia dedicada y desechable."
        )
    mongo_url = os.getenv("ZARPI_TEST_MONGO_URL", "").strip()
    if not mongo_url:
        raise MongoTestInfrastructureBlocked(
            "Integración Mongo bloqueada: falta ZARPI_TEST_MONGO_URL."
        )
    if mongo_url == _APPLICATION_MONGO_URL:
        raise MongoTestInfrastructureBlocked(
            "Integración Mongo bloqueada: ZARPI_TEST_MONGO_URL no puede ser "
            "la URL Mongo normal de la aplicación."
        )
    if not module.replace("_", "").isalnum():
        raise ValueError("Nombre de módulo Mongo de pruebas inválido.")

    from utils import mongo as cliente_mongo

    if cliente_mongo._cliente is not None and _AUTHORIZED_TEST_MONGO_URL != mongo_url:
        raise MongoTestInfrastructureBlocked(
            "Integración Mongo bloqueada: ya se inicializó un cliente antes "
            "de autorizar el destino de pruebas."
        )

    _AUTHORIZED_TEST_MONGO_URL = mongo_url
    config.MONGO_URL = mongo_url
    nombre_db = f"zarpi_test_{module}_{TEST_RUN_ID[:12]}"
    if module == "liquidaciones":
        config.MONGO_DB = nombre_db
    else:
        config.MONGO_DB_MAQUILAS = nombre_db
    return cliente_mongo.cliente()[nombre_db]


def _redis_mock():
    from unittest.mock import MagicMock

    mock = MagicMock()
    mock.hgetall.return_value = {}
    mock.get.return_value = None
    mock.ttl.return_value = 259200
    mock.exists.return_value = False
    mock.smembers.return_value = set()
    mock.ping.return_value = True
    mock.pipeline.return_value = mock
    return mock


# Nunca heredar por accidente un Redis definido en el .env del desarrollador.
# Sin Redis la aplicación usa sus caminos locales (p. ej. el indicador de
# mantenimiento del proceso). Un MagicMock global no sirve: acepta `set()` pero
# su `get()` devuelve None, así que lo escrito «desaparece» y oculta errores.
# Las pruebas que necesitan un Redis simulado piden el fixture `mock_redis_client`.
config.redis_client = None

# Sobrescribir la dependencia get_db globalmente
import utils.dependencies as deps
deps.get_db = override_get_db

# Importar modelos ANTES de crear las tablas
from models.usuario import Usuario
from models.importador import Importador
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import Propuesta, EstadoPropuesta
from models.orden import (
    Orden, HistorialEstadosOrden, DocumentoOrden, EstadoOrden, ComprobantePagoOrden, FotoOrden,
)
from models.comision import CambioConfigComision, ComisionOrden, FraccionComision, ObjecionComision, EventoComision
from models.pago import Pago, EstadoPago
from models.campo_personalizado import CampoPersonalizado
from models.ayuda import ArticuloAyuda
from models.chat import ConversacionChat, LecturaConversacion, MensajeChat
from models.password_reset import PasswordResetToken
from models.credito import MovimientoCredito
from models.solicitud_recreacion import SolicitudRecreacion
from models.jwt_blacklist import JwtBlacklist  # noqa: F401 — registra metadata
from models.otp import CodigoOtp  # noqa: F401
from models.curso import (  # noqa: F401 — registra metadata LMS
    Curso, ModuloCurso, LeccionCurso, RecursoLeccion, CompraCurso, ProgresoLeccion,
    CertificadoCurso,
)
from models.documental import (  # noqa: F401 — registra metadata de gestión documental
    Archivo, ArchivoEtiqueta, Carpeta, CursoRecurso, Etiqueta, Favorito,
    MensajeAdjunto, OrdenDocumento,
)
from models.certificacion import Certificacion, CertificacionImportador  # noqa: F401
from models.video_zarpi import VideoZarpi  # noqa: F401
from models.notificacion import Notificacion  # noqa: F401
from models.recepcion_cotizacion import RecepcionCotizacion  # noqa: F401
from models.evento import Evento  # noqa: F401
from models.configuracion import (  # noqa: F401
    CambioConfiguracionPlataforma, ConfiguracionPlataforma,
)
from models.tendencias import (  # noqa: F401
    AccesoTendencias, CambioTendencias, CierreFabricas, EdicionProducto, EdicionTendencias,
    GuardadoTendencia, ProductoTendencia, SuscripcionAvisoTendencias, Temporada,
)
from models.catalogo import AccesoCatalogo, CatalogoEmpresa, ProductoCatalogo  # noqa: F401
from models.reto import CuentaPago, RetoListaEspera, RetoParticipacion, RetoRonda  # noqa: F401
from models.comprobante import ComprobantePago  # noqa: F401
from models.tendencias_virales import TendenciaItem  # noqa: F401
from models.categoria_cotizante import CategoriaCotizante  # noqa: F401
from models.plan import InscripcionPlan, Plan  # noqa: F401

# Crear tablas en la base de datos de test (después de importar los modelos)
Base.metadata.create_all(bind=engine)

@pytest.fixture(scope="session")
def db_session():
    """Fixture que proporciona una sesión de base de datos para tests"""
    # Eliminar tablas existentes y recrearlas limpias
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()

@pytest.fixture(scope="session")
def test_user_id():
    """ID de usuario de prueba"""
    return str(uuid4())

@pytest.fixture(scope="session")
def admin_user_id():
    """ID de usuario admin de prueba"""
    return str(uuid4())

@pytest.fixture(scope="session")
def importador_user_id():
    """ID de usuario importador de prueba"""
    return str(uuid4())

@pytest.fixture(scope="session")
def importador_id():
    """ID de importador de prueba"""
    return str(uuid4())

@pytest.fixture(scope="session")
def cotizacion_id():
    """ID de cotización de prueba"""
    return str(uuid4())

@pytest.fixture()
def client(db_session, monkeypatch):
    """Fixture que proporciona un cliente TestClient de FastAPI"""
    from contextlib import asynccontextmanager
    from fastapi.testclient import TestClient
    from main import app
    from utils.dependencies import get_db

    @asynccontextmanager
    async def isolated_lifespan(_app):
        yield

    monkeypatch.setattr(app.router, "lifespan_context", isolated_lifespan)
    
    # Sobrescribir la dependencia get_db para usar la sesión de test
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    
    app.dependency_overrides[get_db] = override_get_db
    
    class Cliente(TestClient):
        """Pone una referencia a las solicitudes de las pruebas que no tratan de ella."""

        def post(self, url, *args, **kwargs):
            datos = kwargs.get("json")
            if url == "/cotizaciones" and isinstance(datos, dict) and not (
                {"fotos_producto", "foto_producto", "link_referencia"} & datos.keys()
            ):
                kwargs["json"] = {**datos, "link_referencia": "https://www.alibaba.com/product-detail/muestra.html"}
            return super().post(url, *args, **kwargs)

    # La mayoría de pruebas envía propuestas con un precio suelto porque trata de cupos,
    # plazos o permisos; la regla se prueba en tests/test_propuesta_en_bodega.py.
    monkeypatch.setattr("services.formulario_propuesta.SOLO_FORMATO_UNICO", False)

    client = Cliente(app)
    
    yield client
    
    client.close()
    # Limpiar dependencias sobrescritas
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def isolate_test_filesystem(tmp_path, monkeypatch):
    """Aísla rutas relativas y almacenamiento local de cada prueba."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ZARPI_TEST_STORAGE_DIR", str(tmp_path))

    import main  # noqa: F401 - importa routers antes de cambiar sus destinos
    from routers import documentos
    from services import backup_service, documental_service, planes, tipografia

    monkeypatch.setattr(documentos, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(
        documentos,
        "LOCAL_STORAGE_ROOTS",
        [tmp_path, tmp_path / "generated_docs", tmp_path / "uploads", tmp_path / "media"],
    )
    monkeypatch.setattr(documentos, "LOCAL_UPLOADS_DIR", tmp_path / "uploads" / "documentos")
    monkeypatch.setattr(backup_service, "BACKEND_DIR", tmp_path)
    monkeypatch.setattr(backup_service, "BACKUPS_DIR", tmp_path / "backups")
    monkeypatch.setattr(planes, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(planes, "DIR_COMPROBANTES", tmp_path / "uploads" / "planes")
    monkeypatch.setattr(tipografia, "CARPETA", tmp_path / "uploads" / "fuentes")
    monkeypatch.setattr(tipografia, "CARPETA_PREVIAS", tmp_path / "uploads" / "fuentes" / "_previas")
    monkeypatch.setattr(documental_service, "BACKEND_ROOT", tmp_path, raising=False)


@pytest.fixture()
def test_user(db_session):
    """Crear un usuario de prueba en la base de datos"""
    user = Usuario(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        email="test@example.com",
        password_hash=hash_password("123456789"),
        rol="solicitante",
        email_verificado=True,
        perfil_completo=False,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user

@pytest.fixture()
def admin_user(db_session):
    """Crear un usuario admin de prueba en la base de datos"""
    user = Usuario(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        email="admin@example.com",
        password_hash=hash_password("123456789"),
        rol="admin",
        email_verificado=True,
        perfil_completo=False,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user

def completar_nit_y_cuenta(db_session, importador, nit="900123456-1"):
    """Lo que Zarpi exige para verificar una empresa, además de su perfil."""
    from models.importador import CuentaRegistrada
    from utils.cifrado import cifrar
    importador.nit = nit
    db_session.add(CuentaRegistrada(
        importador_id=importador.id, banco="Banco", tipo_cuenta="ahorros", titular="Prueba",
        numero_cifrado=cifrar("00001234"), ultimos_digitos="1234"))
    db_session.commit()


CODIGO = "123456"


def fijar_codigo(db_session, usuario, codigo=CODIGO):
    """El código sale por correo y se guarda como hash: aquí se fija el último que pidió."""
    from models.otp import CodigoOtp
    from utils.security import hash_token
    fila = db_session.query(CodigoOtp).filter(CodigoOtp.usuario_id == usuario.id).order_by(
        CodigoOtp.fecha_creacion.desc()).first()
    fila.otp_hash = hash_token(codigo)
    db_session.commit()


def _olvidar_codigos(db_session, usuario):
    """Entre dos códigos hay que esperar un minuto; los tests no esperan."""
    from models.otp import CodigoOtp
    db_session.query(CodigoOtp).filter(CodigoOtp.usuario_id == usuario.id).delete()
    db_session.commit()


def datos_de_cuenta(db_session, dueño, numero="123-456789-01", banco="Bancolombia", **cambios):
    from models.documental import Archivo
    from models.importador import Importador
    archivo = Archivo(owner_user_id=dueño.id, nombre="certificacion.pdf", extension="pdf",
                      mime_type="application/pdf", tipo_recurso="documento")
    db_session.add(archivo)
    db_session.commit()
    nit = db_session.query(Importador.nit).filter(Importador.id == dueño.importador_id).scalar()
    return {"banco": banco, "tipo_cuenta": "ahorros", "titular": "Pagos SAS", "nit_titular": nit or "900123456-1",
            "numero_cuenta": numero, "numero_cuenta_repetido": numero, "certificacion_archivo_id": archivo.id,
            "certificacion_fecha": (datetime.utcnow() - timedelta(days=2)).date().isoformat(), **cambios}


def inscribir_cuenta(client, db_session, dueño, **cambios):
    """Pide el código y confirma: la cuenta queda por verificar."""
    headers = auth_headers_for(dueño)
    datos = datos_de_cuenta(db_session, dueño, **cambios)
    _olvidar_codigos(db_session, dueño)
    r = client.post("/importadores/cuentas/codigo", json=datos, headers=headers)
    assert r.status_code == 200, r.text
    fijar_codigo(db_session, dueño)
    r = client.post("/importadores/cuentas", json={**datos, "codigo": CODIGO}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def datos_cuenta_zarpi(db_session, admin, **cambios):
    admin.password_hash = hash_password("Admin-2026")
    db_session.commit()
    return {"banco": "Bancolombia", "tipo_cuenta": "corriente", "titular": "Zarpi SAS", "nit": "901.000.000-1",
            "numero_cuenta": "123-45678-90", "numero_cuenta_repetido": "1234567890", "password": "Admin-2026", **cambios}


def cambiar_cuenta_zarpi(client, db_session, admin, activar=True, **cambios):
    """Contraseña, código y nota. Con `activar` se adelantan las 24 horas de espera."""
    import json
    from models.configuracion import ConfiguracionPlataforma
    usuario, headers = admin
    datos = datos_cuenta_zarpi(db_session, usuario, **cambios)
    ruta = "/comisiones/admin/cuenta-pago"
    _olvidar_codigos(db_session, usuario)
    r = client.post(f"{ruta}/codigo", json=datos, headers=headers)
    assert r.status_code == 200, r.text
    fijar_codigo(db_session, usuario)
    r = client.put(ruta, json={**datos, "codigo": CODIGO, "nota": "Cuenta oficial"}, headers=headers)
    assert r.status_code == 200, r.text
    if activar:
        fila = db_session.query(ConfiguracionPlataforma).filter_by(clave="comisiones.cuenta_pago_pendiente").one()
        fila.valor = json.dumps({**json.loads(fila.valor), "activa_desde": datetime.utcnow().isoformat()})
        db_session.commit()
    return r.json()


def crear_empresa_importadora(db_session, nombre_empresa="Empresa Importadora Test", **kwargs):
    """
    Helper (no es un fixture) para crear en un solo paso una empresa importadora Y
    su cuenta dueña (rol="importador"), reflejando que ambas cuentas están
    desacopladas vía Usuario.importador_id (Fase 0). Úsalo en los tests que antes
    asumían que Usuario.id == Importador.id.
    """
    importador = Importador(
        id=str(uuid4()),
        nombre_empresa=nombre_empresa,
        logo_url=kwargs.get("logo_url"),
        especialidad_producto=kwargs.get("especialidad_producto", ["Textiles"]),
        paises_origen=kwargs.get("paises_origen", ["China"]),
        calificacion_promedio=kwargs.get("calificacion_promedio", 4.5),
        tiempo_respuesta_promedio=kwargs.get("tiempo_respuesta_promedio", "24h"),
        capacidad_volumen=kwargs.get("capacidad_volumen", 10000),
        solo_cotizaciones_directas=kwargs.get("solo_cotizaciones_directas", False),
        estado=kwargs.get("estado", "activo"),
        verificado=kwargs.get("verificado", False),
        fecha_registro=datetime.utcnow()
    )
    db_session.add(importador)
    db_session.commit()

    dueño = Usuario(
        id=str(uuid4()),
        email=kwargs.get("email_dueño", f"dueño_{importador.id}@example.com"),
        password_hash=hash_password("123456789"),
        rol="importador",
        importador_id=importador.id,
        nombre=kwargs.get("nombre_dueño"),
        activo=True,
        email_verificado=True,
        perfil_completo=True,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(dueño)
    db_session.commit()
    db_session.refresh(importador)
    db_session.refresh(dueño)
    return importador, dueño


def crear_asesor_equipo(db_session, importador_id, email, nombre=None):
    """Crea un miembro ya invitado para tests que necesitan ejercitar su acceso."""
    asesor = Usuario(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password("ClaveSegura1"),
        rol="asesor",
        importador_id=str(importador_id),
        nombre=nombre,
        activo=True,
        email_verificado=True,
        perfil_completo=True,
        fecha_creacion=datetime.utcnow(),
    )
    db_session.add(asesor)
    db_session.commit()
    db_session.refresh(asesor)
    return asesor

def confirmar_pago_orden(db_session, orden):
    """Helper: deja confirmado el pago del cliente de una orden, que es lo que
    exige pasarla a producción (services/pagos_orden.py)."""
    from models.documental import Archivo
    from models.orden import ComprobantePagoOrden

    archivo = Archivo(
        owner_user_id=orden.solicitante_id, nombre="comprobante.pdf", extension="pdf",
        mime_type="application/pdf", tipo_recurso="documento", origen="comprobante-pago",
    )
    db_session.add(archivo)
    db_session.flush()
    db_session.add(ComprobantePagoOrden(
        orden_id=orden.id, archivo_id=archivo.id, subido_por=orden.solicitante_id,
        estado="confirmado", revisado_en=datetime.utcnow(),
    ))
    db_session.commit()


def subir_soporte_etapa(client, db_session, orden_id, usuario, estado):
    """Helper: la importadora adjunta el soporte de una etapa de la Operación.

    En el flujo operativo nuevo cada etapa exige su soporte antes de marcarla
    (`pagos_orden.soporte_de_etapa_presente`).
    """
    from models.documental import Archivo

    archivo = Archivo(
        owner_user_id=usuario.id, nombre=f"soporte-{estado}.pdf", extension="pdf",
        mime_type="application/pdf", tipo_recurso="documento", origen="comprobante-pago",
    )
    db_session.add(archivo)
    db_session.commit()
    r = client.post(f"/ordenes/{orden_id}/soportes", json={"archivo_id": archivo.id, "estado": estado},
                    headers=auth_headers_for(usuario))
    assert r.status_code == 201, r.text
    return archivo


def registro_payload(email, password="ClaveSegura1", rol="solicitante", tipo_persona="natural", **overrides):
    """
    Devuelve un payload válido para POST /auth/register (Semana 4: distingue
    persona natural/jurídica y exige aceptación de política de datos). Los tests
    que solo necesitan una cuenta "solicitante" genérica pueden llamarlo sin
    argumentos extra; `overrides` permite sobrescribir cualquier campo puntual.
    """
    payload = {
        "email": email,
        "password": password,
        "rol": rol,
        "tipo_persona": tipo_persona,
        "indicativo_pais_telefono": "+57",
        "telefono": "3001234567",
        "acepto_terminos": True,
        "acepto_politica_datos": True,
    }
    if tipo_persona == "natural":
        payload.update({
            "tipo_documento": "cedula",
            "numero_documento": "1234567890",
            "nombre": "Nombre",
            "apellido": "Apellido",
        })
    else:  # juridica
        payload.update({
            "nit": "900123456-7",
            "razon_social": "Empresa de Prueba S.A.S.",
        })
    payload.update(overrides)
    return payload


def conectar_conversacion(db_session, conversacion, *, estado="cotizacion_aceptada"):
    """Cuelga una conversación de una Operación nueva de su solicitud.

    El chat de negociación solo existe desde la Conexión (`acceso_chat`): sin
    `orden_id` nadie lo abre. Las pruebas que arman un chat a mano lo conectan así.
    """
    from models.cotizacion import Cotizacion
    from models.orden import Orden

    cotizacion = db_session.query(Cotizacion).filter(Cotizacion.id == conversacion.cotizacion_id).one()
    orden = Orden(
        id=str(uuid4()), cotizacion_id=cotizacion.id,
        importador_id=cotizacion.importador_id or "", solicitante_id=cotizacion.solicitante_id,
        estado=estado, precio_acordado_usd=100.0,
    )
    db_session.add(orden)
    db_session.flush()
    conversacion.orden_id = orden.id
    db_session.flush()
    return orden


@pytest.fixture
def sin_revision(monkeypatch):
    """Módulos › Publicar sin revisión: la solicitud se publica al crearla.

    Para las pruebas de lo que pasa *después* de publicar (reparto, cupos,
    eventos, propuestas). La revisión del equipo tiene sus propias pruebas.
    """
    import config

    monkeypatch.setattr(config, "PUBLICAR_SIN_REVISION", True)


def capturar_otp_envio(monkeypatch):
    """Monkeypatch del envío SMTP de OTP; retorna dict mutable con el último otp."""
    capturado = {}

    def _fake(destinatario, otp, proposito):
        capturado["email"] = destinatario
        capturado["otp"] = otp
        capturado["proposito"] = proposito
        return True

    monkeypatch.setattr("services.otp_service.enviar_correo_otp", _fake)
    monkeypatch.setattr("services.auth_service.enviar_correo_acceso_nuevo", lambda _: True)
    return capturado


def registrar_verificado(client, monkeypatch, email, **kwargs):
    """
    Registra solicitante, captura OTP y verifica email. Devuelve el JSON de
    LoginResponse (con access_token).
    """
    capturado = capturar_otp_envio(monkeypatch)
    password = kwargs.pop("password", "ClaveSegura1")
    device_token = "a" * 64
    r = client.post("/auth/register", json=registro_payload(email, password=password, **kwargs))
    assert r.status_code == 201, r.text
    v = client.post("/auth/verificar-email", json={
        "email": email,
        "otp": capturado["otp"],
        "device_token": device_token,
    })
    assert v.status_code == 200, v.text
    data = v.json()
    assert data.get("access_token")
    data["device_token"] = device_token
    return data


def crear_usuario_con_token(db_session, *, rol="solicitante", email=None, **kwargs):
    """Crea Usuario en BD y devuelve (usuario, headers Authorization). Para tests que mintaban JWT huérfanos."""
    from uuid import uuid4
    email = email or f"{rol}_{uuid4().hex[:8]}@example.com"
    user = Usuario(
        id=str(uuid4()),
        email=email,
        password_hash=hash_password(kwargs.get("password", "ClaveSegura1")),
        rol=rol,
        importador_id=kwargs.get("importador_id"),
        organizacion_id=kwargs.get("organizacion_id"),
        # Sin esto, la primera solicitud pide antes los datos del negocio (tests/test_entrada.py).
        tipo_persona=kwargs.get("tipo_persona", "natural" if rol == "solicitante" else None),
        nombre=kwargs.get("nombre", "Test"),
        activo=True,
        email_verificado=True,
        perfil_completo=True,
        creditos_balance=kwargs.get("creditos_balance", 100.0),
        fecha_creacion=datetime.utcnow(),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user, auth_headers_for(user)


def asignar_en_bd(db_session, cotizacion_id, importador_id, origen="manual"):
    """Asigna una abierta a una empresa directamente en BD (lo que hace el admin
    desde el panel). Para los tests que insertan cotizaciones sin pasar por la API."""
    from models.recepcion_cotizacion import RecepcionCotizacion

    db_session.add(RecepcionCotizacion(
        importador_id=str(importador_id),
        cotizacion_id=str(cotizacion_id),
        modalidad="abierta",
        entregada=True,
        origen=origen,
    ))
    db_session.commit()


def auth_headers_for(usuario):
    """Genera headers de autenticación válidos para un Usuario de prueba, incluyendo
    el claim importador_id si la cuenta pertenece a una empresa."""
    token = create_access_token(str(usuario.id), usuario.rol, importador_id=usuario.importador_id)
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture()
def empresa_con_dueño(db_session):
    """Empresa importadora + cuenta dueña de prueba, ya vinculadas."""
    importador, dueño = crear_empresa_importadora(db_session)
    return importador, dueño

@pytest.fixture()
def importador_user(db_session):
    """
    Cuenta "dueña" (rol="importador") de una empresa de prueba, ya vinculada vía
    importador_id. Se expone también `.empresa` con el Importador asociado.
    """
    importador, dueño = crear_empresa_importadora(db_session, email_dueño="importador@example.com")
    dueño.empresa = importador
    return dueño

@pytest.fixture()
def test_importador(db_session):
    """Crear un importador de prueba en la base de datos"""
    importador = Importador(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        nombre_empresa="Importadora Test",
        logo_url=None,
        especialidad_producto=["Textiles", "Ropa"],
        paises_origen=["China", "Vietnam"],
        calificacion_promedio=4.5,
        tiempo_respuesta_promedio="24h",
        capacidad_volumen=10000,
        estado="activo",
        fecha_registro=datetime.utcnow()
    )
    db_session.add(importador)
    db_session.commit()
    db_session.refresh(importador)
    return importador

@pytest.fixture()
def test_importador_china(db_session):
    """Crear un importador especializado en China"""
    importador = Importador(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        nombre_empresa="China Textiles Co.",
        logo_url=None,
        especialidad_producto=["Textiles"],
        paises_origen=["China"],
        calificacion_promedio=4.8,
        tiempo_respuesta_promedio="12h",
        capacidad_volumen=50000,
        estado="activo",
        fecha_registro=datetime.utcnow()
    )
    db_session.add(importador)
    db_session.commit()
    db_session.refresh(importador)
    return importador

@pytest.fixture()
def test_importador_vietnam(db_session):
    """Crear un importador especializado en Vietnam"""
    importador = Importador(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        nombre_empresa="Vietnam Fashion",
        logo_url=None,
        especialidad_producto=["Textiles", "Calzado"],
        paises_origen=["Vietnam"],
        calificacion_promedio=4.2,
        tiempo_respuesta_promedio="36h",
        capacidad_volumen=20000,
        estado="activo",
        fecha_registro=datetime.utcnow()
    )
    db_session.add(importador)
    db_session.commit()
    db_session.refresh(importador)
    return importador

@pytest.fixture()
def test_cotizacion(db_session):
    """Crear una cotización de prueba en la base de datos"""
    user = Usuario(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        email="cotizador@example.com",
        password_hash=hash_password("123456789"),
        rol="solicitante",
        perfil_completo=False,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    
    cotizacion = Cotizacion(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        solicitante_id=str(user.id),  # Convertir UUID a string para SQLite
        importador_id=None,
        modalidad="abierta",
        foto_producto=None,
        pais_importacion="China",
        nivel_personalizacion="estandar",
        nombre_producto="Camisetas personalizadas",
        descripcion_cliente="Necesito 500 camisetas con mi logo impreso en algodón premium",
        link_referencia=None,
        linea_producto="Textiles",
        tipo_calidad="estandar",
        modalidad_importacion="ecommerce",
        cantidad_minima=500,
        precio_objetivo_usd=3.50,
        incoterm="FOB",
        notas_adicionales=None,
        estado="abierta",
        fecha_creacion=datetime.utcnow(),
        fecha_actualizacion=datetime.utcnow()
    )
    db_session.add(cotizacion)
    db_session.commit()
    db_session.refresh(cotizacion)
    return cotizacion

@pytest.fixture()
def test_cotizacion_dirigida(db_session):
    """Crear una cotización dirigida de prueba en la base de datos"""
    user = Usuario(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        email="cotizador2@example.com",
        password_hash=hash_password("123456789"),
        rol="solicitante",
        perfil_completo=False,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    
    importador = Importador(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        nombre_empresa="Importadora Dirigida",
        logo_url=None,
        especialidad_producto=["Textiles"],
        paises_origen=["China"],
        calificacion_promedio=4.0,
        tiempo_respuesta_promedio="24h",
        capacidad_volumen=5000,
        estado="activo",
        fecha_registro=datetime.utcnow()
    )
    db_session.add(importador)
    db_session.commit()
    
    cotizacion = Cotizacion(
        id=str(uuid4()),  # Convertir UUID a string para SQLite
        solicitante_id=str(user.id),  # Convertir UUID a string para SQLite
        importador_id=str(importador.id),  # Convertir UUID a string para SQLite
        modalidad="dirigida",
        foto_producto=None,
        pais_importacion="China",
        nivel_personalizacion="personalizacion_marca",
        nombre_producto="Pantalones con logo",
        descripcion_cliente="Necesito 1000 pantalones con mi marca bordada",
        link_referencia=None,
        linea_producto="Textiles",
        tipo_calidad="premium",
        modalidad_importacion="corporativo",
        cantidad_minima=1000,
        precio_objetivo_usd=8.00,
        incoterm="CIF",
        notas_adicionales=None,
        estado="dirigida",
        fecha_creacion=datetime.utcnow(),
        fecha_actualizacion=datetime.utcnow()
    )
    db_session.add(cotizacion)
    db_session.commit()
    db_session.refresh(cotizacion)
    return cotizacion

@pytest.fixture()
def auth_headers_test_user(test_user):
    """Headers de autenticación para usuario de prueba (usuario real en BD)."""
    return auth_headers_for(test_user)

@pytest.fixture()
def auth_headers_admin(admin_user):
    """Headers de autenticación para admin (usuario real en BD)."""
    return auth_headers_for(admin_user)

@pytest.fixture()
def mock_redis_client(monkeypatch):
    """Mock del cliente Redis para tests"""
    import config

    redis_mock = _redis_mock()
    monkeypatch.setattr(config, 'redis_client', redis_mock)
    return redis_mock

# Limpiar base de datos de test después de cada test
@pytest.fixture(autouse=True)
def cleanup_test_db(db_session, isolate_test_filesystem):
    """Limpiar la base de datos después de cada test.

    El orden respeta las claves foráneas: hijos antes que padres. Las tablas del
    módulo LMS y de gestión documental tienen que estar aquí; mientras faltaron,
    un test que publicaba un curso hacía fallar el DELETE de `importadores`, y
    como todo el bloque iba en un solo `try` la limpieza entera se revertía en
    silencio y el resto de la sesión heredaba datos ajenos.
    """
    yield
    try:
        db_session.query(PasswordResetToken).delete()
        db_session.query(ArticuloAyuda).delete()
        db_session.query(LecturaConversacion).delete()
        db_session.query(MensajeAdjunto).delete()
        db_session.query(MensajeChat).delete()
        db_session.query(ConversacionChat).delete()
        db_session.query(MovimientoCredito).delete()
        db_session.query(SolicitudRecreacion).delete()

        # Tendencias v2 y reto: las fichas apuntan a participaciones y estas a rondas.
        db_session.query(TendenciaItem).delete()
        db_session.query(ComprobantePago).delete()
        db_session.query(CuentaPago).delete()
        db_session.query(RetoListaEspera).delete()
        db_session.query(RetoParticipacion).delete()
        db_session.query(RetoRonda).delete()

        # Tendencias y catálogos: referencian usuarios, pagos y empresas.
        db_session.query(AccesoTendencias).delete()
        db_session.query(GuardadoTendencia).delete()
        db_session.query(SuscripcionAvisoTendencias).delete()
        db_session.query(CambioTendencias).delete()
        db_session.query(EdicionProducto).delete()
        db_session.query(EdicionTendencias).delete()
        db_session.query(ProductoTendencia).delete()
        db_session.query(Temporada).delete()
        db_session.query(CierreFabricas).delete()
        db_session.query(AccesoCatalogo).delete()
        db_session.query(ProductoCatalogo).delete()
        db_session.query(CatalogoEmpresa).delete()

        from models.historial_cuenta import HistorialCuenta
        from models.importador import CuentaRegistrada
        db_session.query(HistorialCuenta).delete()
        db_session.query(CuentaRegistrada).delete()
        db_session.query(Pago).delete()
        db_session.query(EventoComision).delete()
        db_session.query(CambioConfigComision).delete()
        db_session.query(ObjecionComision).delete()
        db_session.query(FraccionComision).delete()
        db_session.query(ComisionOrden).delete()
        db_session.query(FotoOrden).delete()
        db_session.query(ComprobantePagoOrden).delete()
        db_session.query(OrdenDocumento).delete()
        db_session.query(DocumentoOrden).delete()
        db_session.query(HistorialEstadosOrden).delete()
        db_session.query(Orden).delete()
        db_session.query(Propuesta).delete()
        db_session.query(CampoPersonalizado).delete()
        db_session.query(Cotizacion).delete()

        # LMS: certificados y progreso apuntan a lecciones y cursos.
        db_session.query(CertificadoCurso).delete()
        db_session.query(ProgresoLeccion).delete()
        db_session.query(CompraCurso).delete()
        db_session.query(CursoRecurso).delete()
        db_session.query(RecursoLeccion).delete()
        db_session.query(LeccionCurso).delete()
        db_session.query(ModuloCurso).delete()
        db_session.query(Curso).delete()

        # Gestión documental: etiquetas y favoritos referencian archivos.
        db_session.query(ArchivoEtiqueta).delete()
        db_session.query(Favorito).delete()
        db_session.query(Etiqueta).delete()
        db_session.query(Archivo).delete()
        db_session.query(Carpeta).delete()

        db_session.query(Notificacion).delete()
        db_session.query(InscripcionPlan).delete()
        db_session.query(CambioConfiguracionPlataforma).delete()
        db_session.query(ConfiguracionPlataforma).delete()
        # Los sellos referencian empresas y admins: van antes que ambos.
        db_session.query(CertificacionImportador).delete()
        db_session.query(Certificacion).delete()
        db_session.query(VideoZarpi).delete()
        db_session.query(Importador).delete()
        db_session.query(Usuario).delete()
        db_session.query(CategoriaCotizante).delete()
        db_session.query(Plan).delete()
        db_session.commit()
    except Exception:
        # Si las tablas no existen (ej. test falló antes de crearlas), ignorar
        try:
            db_session.rollback()
        except Exception:
            pass


def pytest_unconfigure(config):
    """Cierra SQLite y elimina solo el directorio temporal creado en esta ejecución."""
    engine.dispose()
    app_database.engine.dispose()
    if TEST_RUN_DIR.name.startswith(f"zarpi-pytest-{TEST_RUN_ID[:8]}-"):
        shutil.rmtree(TEST_RUN_DIR)

# Importar modelos para usar en fixtures
from models.usuario import Usuario
from models.importador import Importador
from models.cotizacion import Cotizacion, EstadoCotizacion