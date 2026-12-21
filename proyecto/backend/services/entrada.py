"""La puerta única de Zarpi: se entra con el correo y el rol sale de la cuenta.

1. `consultar`: si el correo ya tiene cuenta, se pide contraseña o código; si no, los datos para crearla.
2. `pedir_codigo`: entrar con un código al correo, sin contraseña. Se confirma en `/auth/login/verificar-otp`.
3. `con_google`: igual, pero el correo lo confirma Google.
"""
from __future__ import annotations

import secrets
from types import SimpleNamespace
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

import config
from models.otp import PropositoOtp
from models.registro import ConsentimientoRegistro
from models.usuario import ROLES_EQUIPO, Usuario
from schemas.auth import LoginResponse, RegistroPendienteResponse
from services import auth_service, identidad_google, modulos, perfiles
from services.dispositivo_service import hash_dispositivo
from services.documentos_legales import registrar_consentimientos
from services.otp_service import emitir_otp, marcar_login_exitoso, validar_limite_reenvio
from utils.security import hash_password

MENSAJE_SOLO_CONTRASENA = "Esta cuenta entra con contraseña."


def _sin_terminar(usuario: Usuario) -> bool:
    """Se registró como comprador y nunca confirmó el correo: puede volver a empezar."""
    return usuario.rol == "solicitante" and not usuario.email_verificado


def _con_cuenta(db: Session, email: str) -> List[Usuario]:
    return [u for u in perfiles.cuentas(db, email) if not _sin_terminar(u)]


def consultar(db: Session, email: str) -> dict:
    usuario = perfiles.preferida(_con_cuenta(db, email))
    if usuario is None:
        return {"existe": False, "nombre": None}
    nombre = (usuario.nombre or "").split()
    return {"existe": True, "nombre": nombre[0] if nombre and usuario.activo else None}


def _para_entrar(db: Session, email: str) -> Usuario:
    """La cuenta con la que se entra sin contraseña, o el motivo por el que no se puede."""
    usuario = perfiles.preferida(_con_cuenta(db, email))
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No hay una cuenta con ese correo")
    if not usuario.activo:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Cuenta desactivada. Contacta al administrador de tu cuenta")
    if usuario.rol in ROLES_EQUIPO:
        # El equipo de Zarpi siempre usa las dos cosas: contraseña y código.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_SOLO_CONTRASENA)
    return usuario


def pedir_codigo(db: Session, email: str, device_token: Optional[str]) -> dict:
    usuario = _para_entrar(db, email)
    if not usuario.email_verificado:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Escribe tu contraseña para terminar de activar la cuenta.")
    proposito = PropositoOtp.login_tardio.value
    validar_limite_reenvio(db, usuario.id, proposito)
    emitido = emitir_otp(db, usuario, proposito, con_challenge=True, device_hash=hash_dispositivo(device_token))
    if not emitido.enviado:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="No pudimos enviar el código a tu correo. Inténtalo de nuevo en un minuto.")
    return {"challenge_token": emitido.challenge, "reenviar_en_segundos": config.OTP_ENTRADA_ESPERA_SEGUNDOS}


def _crear_comprador(db: Session, email: str, datos, password: str, *, verificado: bool,
                     ip_address: Optional[str], user_agent: Optional[str]) -> Usuario:
    existentes = perfiles.cuentas(db, email)
    if any(not _sin_terminar(u) for u in existentes):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ya tienes cuenta con ese correo. Entra con ella.")
    en_espera = not modulos.activo(db, "registro")
    if not existentes:
        return auth_service.crear_cuenta_solicitante(
            db, SimpleNamespace(
                email=email, password=password, tipo_persona=None, tipo_documento=None, numero_documento=None, nit=None,
                razon_social=None, nombre=datos.nombre, apellido=datos.apellido,
                indicativo_pais_telefono=datos.indicativo_pais_telefono, telefono=datos.telefono,
                codigo_referido=getattr(datos, "codigo_referido", None), acepto_terminos=datos.acepto_terminos,
                acepto_politica_datos=datos.acepto_politica_datos, acepto_promociones=datos.acepto_promociones,
            ),
            email_verificado=verificado, acepto_politica=True, en_lista_espera=en_espera,
            registrar_consentimientos=True, ip_address=ip_address, user_agent=user_agent,
        )
    # Quedó a medias: vale lo que escribe ahora, incluida la contraseña.
    usuario = existentes[0]
    usuario.password_hash = hash_password(password)
    usuario.nombre, usuario.apellido = datos.nombre, datos.apellido
    usuario.indicativo_pais_telefono, usuario.telefono = datos.indicativo_pais_telefono, datos.telefono
    usuario.en_lista_espera = en_espera
    usuario.email_verificado = verificado
    db.query(ConsentimientoRegistro).filter(ConsentimientoRegistro.usuario_id == usuario.id).delete()
    registrar_consentimientos(db, usuario.id, terminos=True, datos=True, promociones=datos.acepto_promociones,
                              ip_address=ip_address, user_agent=user_agent)
    db.commit()
    db.refresh(usuario)
    return usuario


def crear_cuenta(db: Session, datos, *, ip_address: Optional[str], user_agent: Optional[str]) -> RegistroPendienteResponse:
    """Cuenta de comprador con cuatro datos. Falta el código que llega al correo."""
    usuario = _crear_comprador(db, str(datos.email).strip().lower(), datos, datos.password, verificado=False,
                               ip_address=ip_address, user_agent=user_agent)
    enviado = emitir_otp(db, usuario, PropositoOtp.verificacion_email.value).enviado
    return RegistroPendienteResponse(
        user_id=str(usuario.id), email=usuario.email, correo_enviado=enviado, en_lista_espera=usuario.en_lista_espera,
        mensaje=("Te enviamos un código de 6 números a tu correo." if enviado
                 else "Creamos tu cuenta, pero no pudimos enviarte el código. Pide uno nuevo en unos minutos."),
    )


def _entrar(db: Session, usuario: Usuario, device_token: Optional[str]) -> LoginResponse:
    auth_service.confiar_dispositivo(db, usuario, hash_dispositivo(device_token))
    marcar_login_exitoso(db, usuario)
    return auth_service._respuesta_login(usuario)


def con_google(db: Session, credencial: str, device_token: Optional[str]) -> dict:
    """Entra si el correo ya tiene cuenta (y la une a Google). Si no, devuelve lo que falta pedir."""
    google = identidad_google.verificar(credencial)
    if not _con_cuenta(db, google.email):
        return {"nuevo": True, "email": google.email, "nombre": google.nombre, "apellido": google.apellido}
    usuario = _para_entrar(db, google.email)
    if not usuario.email_verificado:
        # Google confirma el correo, pero la contraseña la puso alguien que nunca lo demostró.
        usuario.email_verificado = True
        usuario.password_hash = hash_password(secrets.token_urlsafe(32))
    for cuenta in perfiles.hermanas(db, usuario):
        cuenta.google_sub = google.sub
    return {"nuevo": False, "sesion": _entrar(db, usuario, device_token)}


def crear_con_google(db: Session, datos, *, ip_address: Optional[str], user_agent: Optional[str]) -> LoginResponse:
    google = identidad_google.verificar(datos.credencial)
    usuario = _crear_comprador(db, google.email, datos, secrets.token_urlsafe(32), verificado=True,
                               ip_address=ip_address, user_agent=user_agent)
    usuario.google_sub = google.sub
    return _entrar(db, usuario, datos.device_token)


def cambiar_perfil(db: Session, usuario: Usuario, perfil: str, recordar: Optional[bool], sesion_desde) -> LoginResponse:
    destino = perfiles.cambiar(db, usuario, perfil, recordar=recordar)
    marcar_login_exitoso(db, destino)
    return auth_service._respuesta_login(destino, sesion_desde=sesion_desde)


def agregar_comprador(db: Session, usuario: Usuario, *, ip_address: Optional[str], user_agent: Optional[str]) -> List[dict]:
    nueva = perfiles.agregar_comprador(db, usuario)
    nueva.en_lista_espera = not modulos.activo(db, "registro")
    registrar_consentimientos(db, nueva.id, terminos=True, datos=True, ip_address=ip_address, user_agent=user_agent)
    db.commit()
    return perfiles.resumen(db, usuario)
