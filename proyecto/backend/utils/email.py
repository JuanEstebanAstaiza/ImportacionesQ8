import base64
import logging
import smtplib

import httpx
from html import escape
from email import encoders
from email.mime.base import MIMEBase
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import parseaddr

import config

logger = logging.getLogger("importacionesq8")


# Colores de la marca (frontend/src/styles/theme.css).
COLOR_PRIMARIO = "#4f06eb"
COLOR_ACENTO = "#edf953"
COLOR_TEXTO = "#0f0f0f"


def boton_html(texto: str, url: str) -> str:
    """Botón con enlace directo; tabla para que Outlook lo pinte igual."""
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:24px 0 8px;">'
        f'<tr><td style="background:{COLOR_PRIMARIO};border-radius:10px;">'
        f'<a href="{escape(url, quote=True)}" style="display:inline-block;padding:13px 22px;'
        'font-size:15px;font-weight:bold;color:#ffffff;text-decoration:none;">'
        f'{escape(texto)}</a></td></tr></table>'
        f'<p style="margin:0;font-size:12px;color:#71717a;">Si el botón no abre, copia este enlace: '
        f'<a href="{escape(url, quote=True)}" style="color:{COLOR_PRIMARIO};">{escape(url)}</a></p>'
    )


def construir_html_zarpi(titulo: str, contenido_html: str, *, saludo: str = "") -> str:
    """Envuelve cualquier contenido en la plantilla HTML común de Zarpi.

    El logo va en PNG: Gmail y Outlook no muestran SVG (revisión 9 dic, punto 45).
    `saludo`: nombre de la persona para abrir con «Hola …,».
    """
    logo_url = f"{config.FRONTEND_URL.rstrip('/')}/brand/zarpi-wordmark.png"
    hola = (f'<p style="margin:0 0 14px;font-size:15px;">Hola {escape(saludo)},</p>' if saludo else "")
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;background:#f8f8f3;padding:32px 16px;'
        f'font-family:Arial,Helvetica,sans-serif;color:{COLOR_TEXTO};">'
        '<div style="max-width:600px;margin:0 auto;background:#ffffff;'
        'border:1px solid #e4e4e7;border-radius:14px;overflow:hidden;">'
        f'<div style="height:6px;background:{COLOR_PRIMARIO};"></div>'
        '<div style="padding:22px 28px 18px;border-bottom:1px solid #f0f0ec;">'
        f'<img src="{escape(logo_url, quote=True)}" alt="Zarpi" width="120" height="40" '
        'style="display:block;width:120px;height:auto;border:0;">'
        '</div><div style="padding:26px 28px 28px;font-size:15px;line-height:1.55;">'
        f'{hola}'
        f'<h1 style="margin:0 0 14px;font-size:21px;line-height:1.3;'
        f'color:{COLOR_TEXTO};">{escape(titulo)}</h1>'
        f'{contenido_html}'
        '</div><div style="padding:16px 28px;background:#fafaf7;border-top:1px solid #f0f0ec;'
        'color:#71717a;font-size:12px;line-height:1.5;">'
        'Recibes este correo porque tienes una cuenta en Zarpi. '
        'Las mismas novedades están en la campana de la app.</div></div></body></html>'
    )


# Buzones desde los que sale la plataforma y para qué se usa cada uno.
BUZONES = {
    "notificaciones": "Avisos a usuarios: estado de la plataforma, cambios en los términos, "
                      "soporte resuelto, aprobaciones y demás eventos de su cuenta.",
    "contacto": "Lo que tiene que ver con el formulario de contacto.",
    "pagos": "Pagos: comprobantes, tokens, suscripción a Tendencias y recompensas del reto.",
    "admin": "Campañas que el equipo manda a mano. Ningún aviso automático sale de aquí.",
}
BUZON_POR_DEFECTO = "notificaciones"
# Solo para los códigos de acceso (OTP y recuperación de contraseña); no se
# ofrece en Admin › Correos.
BUZON_CODIGOS = "no-reply"


def remitente_de(buzon: str = BUZON_POR_DEFECTO) -> tuple:
    """(From, Reply-To) de un buzón. Las respuestas a notificaciones@ y a
    no-reply (alias sin buzón) van a EMAIL_REPLY_TO (contacto@, lo lee una
    persona); las demás, al mismo buzón."""
    direcciones = {
        BUZON_CODIGOS: config.EMAIL_FROM_NOREPLY,
        "notificaciones": config.EMAIL_FROM_NOTIFICACIONES,
        "contacto": config.EMAIL_FROM_CONTACTO,
        "pagos": config.EMAIL_FROM_PAGOS,
        "admin": config.EMAIL_FROM_ADMIN,
    }
    if buzon not in direcciones:
        buzon = BUZON_POR_DEFECTO
    de = direcciones[buzon]
    if buzon in (BUZON_POR_DEFECTO, BUZON_CODIGOS):
        return de, config.EMAIL_REPLY_TO or parseaddr(de)[1] or None
    return de, parseaddr(de)[1] or None


def enviar_correo(destinatario: str, asunto: str, cuerpo_texto: str, cuerpo_html: str = None, *,
                  buzon: str = BUZON_POR_DEFECTO, responder_a: str = None, adjuntos: list = None) -> bool:
    """
    Envía un correo real vía SMTP usando las credenciales configuradas en
    variables de entorno (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_API_KEY`,
    `SMTP_USE_TLS`) y el remitente del buzón. `SMTP_PASSWORD` se conserva como alias antiguo.

    Si no hay `SMTP_HOST` configurado (ej. entorno de desarrollo/tests sin
    credenciales reales), se registra el correo en el log en vez de fallar, para
    no bloquear el flujo de negocio por falta de configuración de correo. En
    producción, `SMTP_HOST` debe estar siempre configurado.

    `buzon` elige el remitente (ver `BUZONES` y `remitente_de`); `responder_a`
    cambia el Reply-To (p. ej. el correo de quien llenó el formulario de contacto).
    `adjuntos`: lista de `(nombre, bytes, tipo MIME)`.

    Devuelve `True` si el correo se envió (o se simuló vía log), `False` si el
    envío SMTP real fue intentado pero falló.
    """
    if not config.SMTP_HOST:
        if config.APP_ENV == "production":
            # En producción no hay "simulado": sin servidor el correo no sale, y
            # quien espera un código tiene que saberlo.
            logger.error(
                "SMTP no configurado en producción (SMTP_HOST vacío): no se envió el correo "
                "a %s (%s). Configura SMTP_HOST, SMTP_USER y SMTP_API_KEY.",
                destinatario, asunto,
            )
            return False
        logger.warning(
            "SMTP no configurado (SMTP_HOST vacío): se omite el envío real. "
            "destinatario=%s asunto=%s adjuntos=%s (cuerpo omitido por seguridad)",
            destinatario, asunto, len(adjuntos or []),
        )
        return True

    de, responder = remitente_de(buzon)
    responder = responder_a or responder
    if usa_api_resend():
        return _enviar_por_resend(destinatario, asunto, cuerpo_texto, cuerpo_html, de=de, responder_a=responder,
                                  adjuntos=adjuntos)

    cuerpo = MIMEMultipart("alternative")
    cuerpo.attach(MIMEText(cuerpo_texto, "plain"))
    if cuerpo_html:
        cuerpo.attach(MIMEText(cuerpo_html, "html"))
    if adjuntos:
        mensaje = MIMEMultipart("mixed")
        mensaje.attach(cuerpo)
        for nombre, contenido, tipo in adjuntos:
            principal, _, secundario = (tipo or "application/octet-stream").partition("/")
            parte = MIMEBase(principal or "application", secundario or "octet-stream")
            parte.set_payload(contenido)
            encoders.encode_base64(parte)
            parte.add_header("Content-Disposition", "attachment", filename=nombre)
            mensaje.attach(parte)
    else:
        mensaje = cuerpo
    mensaje["Subject"] = asunto
    mensaje["From"] = de
    mensaje["To"] = destinatario
    if responder:
        mensaje["Reply-To"] = responder

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as servidor:
            if config.SMTP_USE_TLS:
                servidor.starttls()
            if config.SMTP_USER and config.SMTP_API_KEY:
                servidor.login(config.SMTP_USER, config.SMTP_API_KEY)
            servidor.sendmail(parseaddr(de)[1] or de, [destinatario], mensaje.as_string())
        return True
    except Exception as error:
        logger.exception(
            "Error enviando correo SMTP a %s vía %s:%s (%s: %s). Si es un timeout, el "
            "servidor probablemente bloquea la salida por ese puerto: usa EMAIL_PROVIDER=resend.",
            destinatario, config.SMTP_HOST, config.SMTP_PORT, type(error).__name__, error,
        )
        return False


def usa_api_resend() -> bool:
    """¿Sale por la API HTTPS de Resend en lugar de SMTP?"""
    if config.EMAIL_PROVIDER:
        return config.EMAIL_PROVIDER == "resend"
    return "resend" in (config.SMTP_HOST or "").lower() and (config.SMTP_API_KEY or "").startswith("re_")


def _enviar_por_resend(destinatario: str, asunto: str, cuerpo_texto: str, cuerpo_html: str = None, *,
                       de: str = None, responder_a: str = None, adjuntos: list = None) -> bool:
    """Envío por la API de Resend (HTTPS, puerto 443). Mismo resultado que SMTP,
    pero sin depender de que el servidor deje salir los puertos de correo, y con
    el motivo exacto en el log cuando Resend rechaza el envío (dominio sin
    verificar, API key inválida o sin permiso, remitente mal escrito…)."""
    if not config.SMTP_API_KEY:
        logger.error("Resend sin API key (SMTP_API_KEY vacío): no se envió el correo a %s", destinatario)
        return False
    datos = {"from": de or remitente_de()[0], "to": [destinatario], "subject": asunto, "text": cuerpo_texto}
    if cuerpo_html:
        datos["html"] = cuerpo_html
    if responder_a:
        datos["reply_to"] = responder_a
    if adjuntos:
        datos["attachments"] = [
            {"filename": nombre, "content": base64.b64encode(contenido).decode("ascii")}
            for nombre, contenido, _ in adjuntos
        ]
    try:
        respuesta = httpx.post(
            config.RESEND_API_URL,
            json=datos,
            headers={"Authorization": f"Bearer {config.SMTP_API_KEY}"},
            timeout=10,
        )
    except httpx.HTTPError as error:
        logger.error("No se pudo conectar con Resend para enviar a %s (%s: %s)",
                     destinatario, type(error).__name__, error)
        return False
    if respuesta.is_success:
        return True
    try:
        motivo = respuesta.json().get("message") or respuesta.text
    except ValueError:
        motivo = respuesta.text
    logger.error("Resend rechazó el correo a %s (HTTP %s): %s", destinatario, respuesta.status_code, motivo[:300])
    return False


def enviar_correo_recuperacion_password(destinatario: str, otp: str, token: str) -> bool:
    """Construye y envía el correo de recuperación de contraseña con el OTP y el enlace."""
    enlace = f"{config.FRONTEND_URL}/restablecer-password?token={token}"
    asunto = "Recupera tu contraseña — Zarpi"
    cuerpo_texto = (
        f"Recibimos una solicitud para restablecer tu contraseña.\n\n"
        f"Tu código de verificación (OTP) es: {otp}\n"
        f"Este código y el enlace vencen en {config.PASSWORD_RESET_EXPIRE_MINUTES} minutos.\n\n"
        f"Enlace para restablecer tu contraseña: {enlace}\n\n"
        f"Si no solicitaste este cambio, puedes ignorar este correo."
    )
    cuerpo_html = construir_html_zarpi(
        asunto,
        f"<p>Recibimos una solicitud para restablecer tu contraseña.</p>"
        f"<p>Tu código de verificación es:</p>"
        f'<p style="font-size:30px;font-weight:700;letter-spacing:6px;color:#4f46e5;">{escape(otp)}</p>'
        f"<p>Este código y el enlace vencen en {config.PASSWORD_RESET_EXPIRE_MINUTES} minutos.</p>"
        f'<p><a href="{escape(enlace, quote=True)}" style="color:#4f46e5;">Restablecer contraseña</a></p>',
    )
    return enviar_correo(destinatario, asunto, cuerpo_texto, cuerpo_html, buzon=BUZON_CODIGOS)


def enviar_correo_notificacion(
    destinatario: str,
    titulo: str,
    mensaje: str = "",
    enlace_relativo: str = "",
    buzon: str = BUZON_POR_DEFECTO,
    nombre: str = "",
    boton: str = "",
) -> bool:
    """Réplica por correo de una notificación in-app.

    `enlace_relativo` se resuelve contra `FRONTEND_URL` para que el botón lleve
    directo a la pantalla (la operación, la solicitud…). `nombre`: para el «Hola».
    `buzon`: ver `enviar_correo`.
    """
    base = config.FRONTEND_URL.rstrip("/")
    enlace = f"{base}{enlace_relativo}" if enlace_relativo else base
    primer_nombre = (nombre or "").strip().split(" ")[0]
    cuerpo_texto = (
        (f"Hola {primer_nombre},\n\n" if primer_nombre else "")
        + f"{titulo}\n\n"
        f"{mensaje}\n\n"
        f"{boton or 'Ábrelo en Zarpi'}: {enlace}\n\n"
        f"— Zarpi"
    )
    parrafos = "".join(
        f'<p style="margin:0 0 12px;">{escape(linea)}</p>' for linea in (mensaje or "").split("\n") if linea.strip()
    )
    cuerpo_html = construir_html_zarpi(
        titulo,
        parrafos + boton_html(boton or ("Abrir en Zarpi" if enlace_relativo else "Entrar a Zarpi"), enlace),
        saludo=primer_nombre,
    )
    return enviar_correo(destinatario, f"{titulo} — Zarpi", cuerpo_texto, cuerpo_html, buzon=buzon)


def enviar_correo_otp(destinatario: str, otp: str, proposito: str) -> bool:
    """Envía OTP de verificación de email o confirmación de inicio de sesión."""
    if proposito == "verificacion_email":
        asunto = "Verifica tu cuenta — Zarpi"
        cuerpo_texto = (
            f"Gracias por registrarte en Zarpi.\n\n"
            f"Tu código de verificación es: {otp}\n"
            f"Caduca en {config.OTP_EXPIRE_MINUTES} minutos.\n\n"
            f"Si no creaste esta cuenta, ignora este correo."
        )
    else:
        asunto = "Confirma tu inicio de sesión — Zarpi"
        cuerpo_texto = (
            f"Se requiere confirmar un inicio de sesión por seguridad.\n\n"
            f"Tu código de verificación es: {otp}\n"
            f"Caduca en {config.OTP_EXPIRE_MINUTES} minutos.\n\n"
            f"Si no fuiste tú, cambia tu contraseña de inmediato."
        )
    cuerpo_html = construir_html_zarpi(
        asunto,
        f'<p style="font-size:30px;font-weight:700;letter-spacing:6px;color:#4f46e5;">{escape(otp)}</p>'
        f"<p>Caduca en {config.OTP_EXPIRE_MINUTES} minutos.</p>",
    )
    if not config.SMTP_HOST and config.APP_ENV in ("development", "local"):
        # Sin servidor de correo en local no hay forma de recibir el código: se
        # deja en el log del backend (`docker logs importacionesq8_backend`).
        # Nunca en producción ni en tests.
        logger.warning("OTP de desarrollo para %s (%s): %s", destinatario, proposito, otp)
    return enviar_correo(destinatario, asunto, cuerpo_texto, cuerpo_html, buzon=BUZON_CODIGOS)


def enviar_correo_codigo_cambio(destinatario: str, codigo: str, asunto: str, minutos: int) -> bool:
    """Código para confirmar un cambio delicado. `asunto`: qué se confirma («inscribir la cuenta …»)."""
    titulo = f"Tu código para {asunto}"
    aviso = (f"Caduca en {minutos} minutos. No se lo des a nadie: Zarpi nunca te lo pide. "
             "Si no pediste este cambio, cambia tu contraseña de inmediato.")
    cuerpo_html = construir_html_zarpi(
        titulo,
        f'<p style="font-size:30px;font-weight:700;letter-spacing:6px;color:#4f46e5;">{escape(codigo)}</p>'
        f"<p>{escape(aviso)}</p>",
    )
    if not config.SMTP_HOST and config.APP_ENV in ("development", "local"):
        logger.warning("Código de desarrollo para %s (%s): %s", destinatario, asunto, codigo)
    return enviar_correo(destinatario, f"{titulo} — Zarpi", f"{titulo}: {codigo}\n\n{aviso}", cuerpo_html,
                         buzon=BUZON_CODIGOS)


def enviar_correo_acceso_nuevo(destinatario: str) -> bool:
    """Avisa de un dispositivo nuevo y dirige al flujo existente de recuperación."""
    enlace = f"{config.FRONTEND_URL}/?security=unknown"
    titulo = "Nuevo inicio de sesión en Zarpi"
    mensaje = (
        "Se verificó un inicio de sesión desde un dispositivo nuevo. "
        "Si no fuiste tú, usa este enlace para cambiar tu contraseña; "
        "el cambio cerrará tus sesiones activas."
    )
    cuerpo_texto = f"{titulo}\n\n{mensaje}\n\nProteger mi cuenta: {enlace}\n\n— Zarpi"
    cuerpo_html = construir_html_zarpi(
        titulo,
        f"<p>{escape(mensaje)}</p>"
        f'<p><a href="{escape(enlace, quote=True)}" style="color:#4f46e5;">Proteger mi cuenta</a></p>',
    )
    return enviar_correo(
        destinatario,
        titulo,
        cuerpo_texto,
        cuerpo_html,
        buzon=BUZON_POR_DEFECTO,
    )

