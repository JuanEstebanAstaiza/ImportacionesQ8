import asyncio
import logging

from fastapi import Depends, FastAPI, Request, status
from utils.dependencies import get_db
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from slowapi.errors import RateLimitExceeded

from config import CORS_ORIGINS, APP_ENV
from routers.auth import router as auth_router
from routers.entrada import router as entrada_router
from routers.importadores import router as importadores_router
from routers.cotizaciones import router as cotizaciones_router, propuestas_router
from routers.ordenes import router as ordenes_router
from routers.juntar_operaciones import router as juntar_operaciones_router
from routers.comisiones import router as comisiones_router
from routers.pagos import router as pagos_router, creditos_router
from routers.usuarios import router as usuarios_router, asesores_router, cotizantes_router
from routers.chat import router as chat_router, ws_router as chat_ws_router
from routers.admin import router as admin_router
from routers.asignacion import router as asignacion_router, trm_router
from routers.legal import router as legal_router
from routers.organizaciones import router as organizaciones_router
from routers.disputas import router as disputas_router
from routers.referidos import router as referidos_router
from routers.resenas import router as resenas_router
from routers.cursos import router as cursos_router
from routers.notificaciones import router as notificaciones_router
from routers.documentos import router as documentos_router
from routers.ayuda import router as ayuda_router
from routers.landing import router as landing_router
from routers.tendencias import router as tendencias_router
from routers.catalogos import router as catalogos_router
from routers.tipografia import router as tipografia_router
from routers.tendencias_virales import router as tendencias_virales_router
from routers.reto import router as reto_router
from routers.comprobantes import router as comprobantes_router
from routers.planes import router as planes_router
from routers.condiciones_propuesta import router as condiciones_propuesta_router
from routers.videos_zarpi import router as videos_zarpi_router
from liquidaciones.router import router as liquidaciones_router
from maquilas.router import router as maquilas_router
from utils.limiter import limiter
from utils.security_middleware import (
    SecurityHeadersMiddleware,
    MantenimientoMiddleware,
    RequestSizeLimitMiddleware,
    TrailingSlashNormalizationMiddleware,
)

logger = logging.getLogger("importacionesq8")

async def _recalcular_tiers_periodicamente(intervalo_minutos: int) -> None:
    """Pasada periódica de tiers por umbrales. Es idempotente, así que no pasa
    nada si varios workers la ejecutan a la vez."""
    from database import SessionLocal
    from services.tier_service import recalcular_tiers_todos

    def _pasada() -> None:
        db = SessionLocal()
        try:
            resultado = recalcular_tiers_todos(db)
            logger.info("Recálculo periódico de tiers: %s", resultado)
        except Exception:
            db.rollback()
            logger.exception("Falló el recálculo periódico de tiers")
        finally:
            db.close()

    while True:
        await asyncio.to_thread(_pasada)
        await asyncio.sleep(intervalo_minutos * 60)


async def _tarea_tendencias_periodica(intervalo_horas: int) -> None:
    """Tarea diaria de Tendencias. Corre en cada worker, pero un candado en
    Redis deja que solo uno la ejecute en cada vuelta."""
    import config
    from database import SessionLocal
    from services.tendencias_virales import tarea_diaria

    def _pasada() -> None:
        try:
            if config.redis_client is not None and not config.redis_client.set(
                    "lock:tendencias_tarea", "1", nx=True, ex=max(intervalo_horas * 3600 - 60, 60)):
                return
        except Exception:
            logger.warning("Sin Redis para el candado de la tarea de Tendencias; se ejecuta igual")
        db = SessionLocal()
        try:
            logger.info("Tarea de Tendencias: %s", tarea_diaria(db))
        except Exception:
            db.rollback()
            logger.exception("Falló la tarea diaria de Tendencias")
        finally:
            db.close()

    while True:
        await asyncio.to_thread(_pasada)
        await asyncio.sleep(intervalo_horas * 3600)


async def _devolver_solicitudes_periodicamente(intervalo_minutos: int) -> None:
    """Devuelve al saldo las solicitudes que llevan 72 horas sin propuestas. El
    candado en Redis deja que un solo worker la corra en cada vuelta (y el
    UPDATE condicional evita devolver dos veces aunque no haya Redis)."""
    import config
    from database import SessionLocal
    from services.tokens_cotizacion import devolver_sin_propuestas

    def _pasada() -> None:
        try:
            if config.redis_client is not None and not config.redis_client.set(
                    "lock:devolucion_solicitudes", "1", nx=True, ex=max(intervalo_minutos * 60 - 30, 30)):
                return
        except Exception:
            logger.warning("Sin Redis para el candado de la devolución de solicitudes; se ejecuta igual")
        db = SessionLocal()
        try:
            resultado = devolver_sin_propuestas(db)
            if resultado["devueltas"]:
                logger.info("Devolución de solicitudes sin propuestas: %s", resultado)
        except Exception:
            db.rollback()
            logger.exception("Falló la devolución de solicitudes sin propuestas")
        finally:
            db.close()

    while True:
        await asyncio.to_thread(_pasada)
        await asyncio.sleep(intervalo_minutos * 60)


async def _vencer_plazos_periodicamente() -> None:
    from database import SessionLocal
    from datetime import datetime
    from services.cierre_sin_eleccion import revisar_pendientes
    from services.plazo_eleccion import vencer_elecciones
    from services.plazo_solicitud import vencer_solicitudes
    from services.recepcion_operacion import revisar_pendientes as confirmar_recibidos_vencidos
    from services.revision_solicitud import avisar_revisiones_atrasadas
    def _pasada() -> None:
        db = SessionLocal()
        try:
            ahora = datetime.utcnow()
            solicitudes = vencer_solicitudes(db, ahora)
            elecciones = vencer_elecciones(db, ahora)
            avisos, cierres = revisar_pendientes(db, ahora)
            recibidos = confirmar_recibidos_vencidos(db, ahora)
            revisiones = avisar_revisiones_atrasadas(db, ahora)
            if solicitudes or elecciones or avisos or cierres or recibidos or revisiones:
                logger.info("Plazos vencidos: %s solicitudes, %s elecciones; sin elección: %s avisos, %s cerradas; "
                            "%s recibidos confirmados solos; %s revisiones atrasadas", solicitudes, elecciones,
                            avisos, cierres, recibidos, revisiones)
        except Exception:
            db.rollback()
            logger.exception("Falló la revisión de plazos vencidos")
        finally:
            db.close()

    while True:
        await asyncio.to_thread(_pasada)
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestiona el inicio y parada de la aplicación"""
    print("Iniciando servidor Zarpi...")
    try:
        from database import init_db
        init_db()
    except Exception as e:
        logger.exception("No se pudo inicializar la base de datos: %s", e)

    # Base aparte del módulo Liquidaciones. Si Mongo no está, el resto de la
    # plataforma arranca igual; solo ese módulo falla hasta que vuelva.
    try:
        from liquidaciones.db import asegurar_indices
        await asyncio.to_thread(asegurar_indices)
    except Exception as e:
        logger.warning("No se pudieron asegurar los índices de Liquidaciones (MongoDB): %s", e)
    try:
        from maquilas.db import asegurar_indices as asegurar_indices_maquilas
        await asyncio.to_thread(asegurar_indices_maquilas)
    except Exception as e:
        logger.warning("No se pudieron asegurar los índices de Maquilas (MongoDB): %s", e)

    import config

    tarea_tiers = None
    if config.TIER_RECALCULO_MINUTOS > 0:
        tarea_tiers = asyncio.create_task(_recalcular_tiers_periodicamente(config.TIER_RECALCULO_MINUTOS))

    tarea_tendencias = None
    if config.TENDENCIAS_TAREA_HORAS > 0:
        tarea_tendencias = asyncio.create_task(_tarea_tendencias_periodica(config.TENDENCIAS_TAREA_HORAS))

    tarea_devolucion = None
    if config.DEVOLUCION_SOLICITUDES_MINUTOS > 0:
        tarea_devolucion = asyncio.create_task(
            _devolver_solicitudes_periodicamente(config.DEVOLUCION_SOLICITUDES_MINUTOS))

    tarea_elecciones = None
    if config.APP_ENV != "test":
        tarea_elecciones = asyncio.create_task(_vencer_plazos_periodicamente())

    yield

    if tarea_elecciones:
        tarea_elecciones.cancel()
    if tarea_devolucion:
        tarea_devolucion.cancel()
    if tarea_tiers:
        tarea_tiers.cancel()
    if tarea_tendencias:
        tarea_tendencias.cancel()
    print("Apagando servidor Zarpi...")

# Crear la aplicación FastAPI
_docs = None if APP_ENV == "production" else "/docs"
_redoc = None if APP_ENV == "production" else "/redoc"
_openapi = None if APP_ENV == "production" else "/openapi.json"
app = FastAPI(
    title="Zarpi API",
    description="API REST para la plataforma Zarpi",
    version="1.0.0",
    lifespan=lifespan,
    redirect_slashes=False,
    docs_url=_docs,
    redoc_url=_redoc,
    openapi_url=_openapi,
)

# Refuerza el comportamiento también en el router raíz para evitar 307 automáticos.
app.router.redirect_slashes = False

# Configurar CORS (métodos/headers acotados — sin wildcard inseguro con credenciales)
default_dev_origins = [
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
]
configured_origins = [o.strip() for o in CORS_ORIGINS if o.strip() and o.strip() != "*"]
allow_origins = sorted(set(default_dev_origins + configured_origins))

# Permite DevTunnels y LAN de desarrollo sin abrir todos los orígenes.
allow_origin_regex = r"^https?://((localhost|127\.0\.0\.1)(:\d+)?|192\.168\.\d{1,3}\.\d{1,3}(:\d+)?|[a-z0-9-]+\.devtunnels\.ms)$"

# ORDEN DE LOS MIDDLEWARES
# `add_middleware` va apilando hacia fuera: el ÚLTIMO registrado es el más
# externo y por tanto el primero que ve la petición y el último que toca la
# respuesta. De abajo hacia arriba, la cadena resultante es:
#
#   CORS → normalización de slash → headers de seguridad → tope de body → mantenimiento → gzip → router
#
# CORS queda de lo más externo a propósito. Antes estaba por dentro del tope de
# body, así que su 413 salía SIN `Access-Control-Allow-Origin`: el navegador no
# mostraba "archivo demasiado grande" sino un error de CORS, y la causa real
# quedaba oculta. Cualquier respuesta corta que genere un middleware interno
# tiene que seguir siendo legible desde el browser.

# Comprime respuestas JSON grandes (catálogos, temarios, listas) → menos ancho de banda
# bajo 100–1000 clientes concurrentes. Umbral 500 bytes.
app.add_middleware(GZipMiddleware, minimum_size=500)

# 503 mientras se restaura una copia de seguridad desde el panel (ver
# services/mantenimiento.py): nadie escribe sobre tablas que se están recargando.
app.add_middleware(MantenimientoMiddleware)

# Blindaje HTTP (orden: size limit antes de handlers pesados; headers al final de la cadena de salida)
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# Normaliza la ruta antes de que el rate limiting o el router la vean. Todas las
# rutas se registran sin slash final; esto hace que `/importadores/` resuelva
# igual que `/importadores`.
app.add_middleware(TrailingSlashNormalizationMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_origin_regex=allow_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Origin",
        "Cache-Control",
        "Pragma",
        "X-Requested-With",
    ],
    expose_headers=["WWW-Authenticate", "Content-Disposition"],
)

# Configurar rate limiting (fuerza bruta en /auth/login, abuso en /auth/register)
app.state.limiter = limiter

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"success": False, "error": "Demasiados intentos. Intenta de nuevo más tarde."}
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Los errores de validación de Pydantic son seguros de exponer (no filtran internals).
    # Pydantic v2 incluye en `ctx` la excepción original (ej. ValueError de un
    # `model_validator`), que no es serializable a JSON directamente: se sanea con
    # `jsonable_encoder(..., exclude={"ctx"})` para quedarnos solo con el mensaje.
    errores_serializables = [
        {k: v for k, v in error.items() if k != "ctx"}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=jsonable_encoder({"success": False, "error": "Datos de solicitud inválidos", "detail": errores_serializables})
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Handler global: cualquier excepción no controlada se registra en logs con el
    detalle completo, pero al cliente solo se le informa un mensaje genérico para
    no filtrar stack traces, rutas de archivos, queries SQL ni otros detalles internos.
    """
    logger.exception("Error no controlado procesando %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"success": False, "error": "Error interno del servidor"}
    )

# Incluir routers
app.include_router(auth_router)
app.include_router(entrada_router)
app.include_router(importadores_router)
app.include_router(cotizaciones_router)
app.include_router(propuestas_router)
app.include_router(juntar_operaciones_router)  # antes de ordenes: «/ordenes/juntar» no es un {orden_id}
app.include_router(ordenes_router)
app.include_router(comisiones_router)
app.include_router(pagos_router)
app.include_router(creditos_router)
app.include_router(usuarios_router)
app.include_router(asesores_router)
app.include_router(cotizantes_router)
app.include_router(chat_router)
app.include_router(chat_ws_router)
app.include_router(admin_router)
app.include_router(asignacion_router)
app.include_router(trm_router)
app.include_router(legal_router)
app.include_router(organizaciones_router)
app.include_router(disputas_router)
app.include_router(referidos_router)
app.include_router(resenas_router)
app.include_router(cursos_router)
app.include_router(notificaciones_router)
app.include_router(documentos_router)
app.include_router(ayuda_router)
app.include_router(landing_router)
app.include_router(tendencias_router)
app.include_router(catalogos_router)
app.include_router(tipografia_router)
app.include_router(tendencias_virales_router)
app.include_router(reto_router)
app.include_router(comprobantes_router)
app.include_router(planes_router)
app.include_router(condiciones_propuesta_router)
app.include_router(videos_zarpi_router)
app.include_router(liquidaciones_router)
app.include_router(maquilas_router)

@app.get("/", tags=["Salud"])
async def root():
    """Endpoint de salud - verifica que el servidor está funcionando"""
    return {
        "success": True,
        "message": "API Zarpi funcionando correctamente",
        "version": "1.0.0"
    }

@app.get("/configuracion-publica", tags=["Salud"])
def configuracion_publica(db=Depends(get_db)):
    """Flags que el frontend necesita conocer antes de dibujar la navegación.

    Fuente única de verdad: el frontend no duplica estas banderas en su propio
    `.env`, así que encender o apagar un módulo se hace en un solo sitio.
    """
    import config as app_config
    from utils.security_middleware import MAX_UPLOAD_BYTES

    from services import modulos, parametros_importacion
    from services.whatsapp_service import whatsapp_configurado

    # Los módulos los enciende el admin en tiempo real (configuracion_plataforma).
    modulo_educativo = modulos.activo(db, "academico")
    registro_abierto = modulos.activo(db, "registro")
    gratis_lanzamiento = modulos.activo(db, "gratuidad_cotizaciones")
    cobro_cotizaciones = not gratis_lanzamiento
    solo_con_plan = modulos.activo(db, "solo_con_plan")
    cotizaciones_abiertas = modulos.activo(db, "cotizaciones_abiertas")
    liquidaciones = modulos.activo(db, "liquidaciones")
    maquilas = modulos.activo(db, "maquilas")

    return {
        "modulo_educativo_habilitado": modulo_educativo,
        # Registro público abierto; si no, las cuentas las crea el equipo.
        "registro_abierto": registro_abierto,
        # «Continuar con Google»; vacío, el botón no aparece.
        "google_client_id": app_config.GOOGLE_CLIENT_ID,
        # Solo se promete un aviso por WhatsApp si de verdad puede salir.
        "avisos_whatsapp": whatsapp_configurado(),
        "cobro_cotizaciones": cobro_cotizaciones,
        "cotizaciones_gratis_lanzamiento": gratis_lanzamiento,
        "cursos_gratis": modulos.activo(db, "gratuidad_cursos"),
        "planes_gratis": modulos.activo(db, "gratuidad_planes"),
        "tendencias_gratis": modulos.activo(db, "gratuidad_tendencias"),
        "comisiones_gratis": modulos.activo(db, "gratuidad_comisiones"),
        # Solo publican solicitudes los cotizantes con plan vigente.
        "solo_con_plan": solo_con_plan,
        # Apagadas, el formulario solo ofrece la cotización dirigida.
        "cotizaciones_abiertas": cotizaciones_abiertas,
        # Zarpi Liquidaciones: apagado, desaparece del selector de producto y del panel.
        "modulo_liquidaciones_habilitado": liquidaciones,
        # Zarpi Maquilas: apagado, desaparece del selector, del registro de maquilas y del panel.
        "modulo_maquilas_habilitado": maquilas,
        # Vista pública: apagadas, el selector las muestra en gris y sus páginas no abren.
        "vista_maquilas": maquilas and modulos.activo(db, "vista_maquilas"),
        "vista_marketplace": modulos.activo(db, "vista_marketplace"),
        # Planes en pausa: el sitio público no muestra planes ni recibe inscripciones.
        "venta_planes": modulos.activo(db, "venta_planes"),
        # Sellos de nivel (Bronze…Élite) y «nivel mínimo»: apagados, no se muestran (revisión 9 dic, 30).
        "sellos_tier": modulos.activo(db, "sellos_tier"),
        # Pagos por módulo: encendidos, el comprobante confirmado frena el avance; apagados, es opcional.
        "pagos_importaciones": modulos.activo(db, "pagos_importaciones"),
        "pagos_maquilas": modulos.activo(db, "pagos_maquilas"),
        "pagos_liquidaciones": modulos.activo(db, "pagos_liquidaciones"),
        # Plazos y cupos que el formulario y las pantallas muestran (Admin › Parámetros de Importación).
        "parametros_importacion": {
            clave: valor for clave, valor in parametros_importacion.todos(db).items()
            if clave in ("dias_revision_solicitud", "dias_propuestas", "dias_confirmar_eleccion",
                         "abiertas_por_comprador", "propuestas_por_abierta", "lugares_recepcion")
        },
        "correo_contacto": app_config.CONTACT_EMAIL,
        "notificaciones_whatsapp": app_config.NOTIFICACIONES_WHATSAPP and bool(app_config.OPENWA_API_URL),
        "notificaciones_email": app_config.NOTIFICACIONES_EMAIL,
        # Para que el frontend avise ANTES de subir en vez de dejar que el usuario
        # espere a que se transfiera un vídeo entero y reciba un 413 al final.
        "max_subida_bytes": MAX_UPLOAD_BYTES,
    }


@app.get("/health", tags=["Salud"])
async def health_check():
    """Liveness: el proceso responde (no valida dependencias)."""
    return {"status": "healthy"}

@app.get("/health/ready", tags=["Salud"])
async def readiness_check():
    """
    Readiness: MySQL y Redis deben responder, y MongoDB si Liquidaciones está
    encendido por defecto. Útil para orquestadores (K8s / load balancers) antes
    de enviar tráfico.
    """
    from database import check_database
    from config import MODULO_LIQUIDACIONES_HABILITADO, MODULO_MAQUILAS_HABILITADO, redis_client
    from liquidaciones.db import ping as mongo_ping

    checks = {"database": False, "redis": False, "mongo": False}

    checks["database"] = check_database()

    try:
        checks["redis"] = bool(redis_client and redis_client.ping())
    except Exception:
        checks["redis"] = False

    checks["mongo"] = await asyncio.to_thread(mongo_ping)

    if checks["database"] and checks["redis"] and (checks["mongo"] or not (MODULO_LIQUIDACIONES_HABILITADO or MODULO_MAQUILAS_HABILITADO)):
        return {"status": "ready", "checks": checks}

    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "not_ready", "checks": checks},
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )