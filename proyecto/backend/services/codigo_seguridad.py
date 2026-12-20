"""Código de 6 dígitos para confirmar un cambio delicado (la cuenta adonde llega la plata).

Llega al correo y al WhatsApp de quien lo pide, vence a los 10 minutos y queda atado a los
datos que se van a guardar: si cambian, hay que pedir otro. A los 5 intentos fallidos el
cambio se frena una hora, aunque se pidan códigos nuevos.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timedelta
from typing import Callable, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

import config
from models.otp import CodigoOtp, PropositoOtp
from models.usuario import Usuario
from services.otp_service import invalidar_otps_pendientes, validar_limite_reenvio
from utils.security import generar_otp, hash_token

MINUTOS_VIGENCIA = 10
MINUTOS_BLOQUEO = 60
PROPOSITOS = (PropositoOtp.cuenta_empresa.value, PropositoOtp.cuenta_zarpi.value)


def huella(datos: dict) -> str:
    """Resumen de los datos que confirma el código."""
    return hashlib.sha256(json.dumps(datos, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def correo_enmascarado(correo: str) -> str:
    local, _, dominio = (correo or "").partition("@")
    return f"{local[:1]}•••@{dominio}"


def _ultimo(db: Session, usuario_id: str, proposito: str, *, bloquear: bool = False) -> Optional[CodigoOtp]:
    consulta = db.query(CodigoOtp).filter(
        CodigoOtp.usuario_id == str(usuario_id), CodigoOtp.proposito == proposito,
    ).order_by(CodigoOtp.fecha_creacion.desc(), CodigoOtp.id)
    return (consulta.with_for_update() if bloquear else consulta).first()


def _exigir_sin_bloqueo(fila: Optional[CodigoOtp]) -> None:
    ahora = datetime.utcnow()
    if fila is not None and fila.bloqueado_hasta and fila.bloqueado_hasta > ahora:
        minutos = max(1, -(-int((fila.bloqueado_hasta - ahora).total_seconds()) // 60))
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Demasiados intentos. Puedes volver a intentarlo en {minutos} min. Avisamos a los administradores.",
        )


def emitir(db: Session, usuario: Usuario, proposito: str, contexto: str, *, asunto: str) -> dict:
    """Genera y envía el código. Hace commit: el código existe aunque el correo tarde."""
    if proposito not in PROPOSITOS:
        raise ValueError(f"Propósito inválido: {proposito}")
    anterior = _ultimo(db, usuario.id, proposito, bloquear=True)
    _exigir_sin_bloqueo(anterior)
    validar_limite_reenvio(db, str(usuario.id), proposito)
    ahora = datetime.utcnow()
    # Pedir otro código no regala intentos: se arrastran los fallidos de la última hora.
    fallidos = 0
    if anterior is not None and anterior.bloqueado_hasta is None and anterior.fecha_creacion >= ahora - timedelta(hours=1):
        fallidos = anterior.intentos or 0
    invalidar_otps_pendientes(db, str(usuario.id), proposito)
    codigo = generar_otp()
    fila = CodigoOtp(
        usuario_id=str(usuario.id), proposito=proposito, otp_hash=hash_token(codigo), contexto_hash=contexto,
        expira_en=ahora + timedelta(minutes=MINUTOS_VIGENCIA), intentos=fallidos, usado=False,
        fecha_creacion=ahora,
    )
    db.add(fila)
    db.commit()

    from utils.email import enviar_correo_codigo_cambio

    if not enviar_correo_codigo_cambio(usuario.email, codigo, asunto, MINUTOS_VIGENCIA):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="No pudimos enviar el código a tu correo. Inténtalo de nuevo en un minuto.")
    return {
        "correo": correo_enmascarado(usuario.email),
        "whatsapp": _por_whatsapp(usuario, codigo, asunto),
        "vence_en": fila.expira_en.isoformat() + "Z",
        "reenviar_en_segundos": config.OTP_REENVIO_ESPERA_SEGUNDOS,
    }


def _por_whatsapp(usuario: Usuario, codigo: str, asunto: str) -> Optional[str]:
    """Últimos 4 dígitos del número al que se mandó, o None si no hay WhatsApp configurado."""
    from services.whatsapp_service import enviar_whatsapp, normalizar_numero_whatsapp, whatsapp_configurado

    numero = usuario.whatsapp or usuario.telefono
    indicativo = usuario.indicativo_pais_telefono
    destino = normalizar_numero_whatsapp(numero, indicativo)
    if not whatsapp_configurado() or not destino:
        return None
    texto = (f"Zarpi: tu código para {asunto} es {codigo}. Vence en {MINUTOS_VIGENCIA} minutos. "
             "No se lo des a nadie: Zarpi nunca te lo pide.")
    if config.APP_ENV == "test":
        enviar_whatsapp(numero, texto, indicativo=indicativo)
    else:
        threading.Thread(target=enviar_whatsapp, args=(numero, texto), kwargs={"indicativo": indicativo},
                         name="codigo-whatsapp", daemon=True).start()
    return destino[-4:]


def verificar(db: Session, usuario: Usuario, proposito: str, contexto: str, codigo: str,
              *, al_bloquear: Optional[Callable[[], None]] = None) -> None:
    """Valida el código. Si sirve lo gasta sin commit: queda en la misma transacción que el cambio."""
    fila = _ultimo(db, usuario.id, proposito, bloquear=True)
    _exigir_sin_bloqueo(fila)
    if fila is None or fila.usado or fila.expira_en < datetime.utcnow():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El código venció. Pide uno nuevo.")
    if fila.contexto_hash != contexto:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Los datos cambiaron después de enviar el código. Pide uno nuevo.")
    if fila.otp_hash != hash_token((codigo or "").strip()):
        fila.intentos = (fila.intentos or 0) + 1
        quedan = config.OTP_MAX_INTENTOS - fila.intentos
        if quedan <= 0:
            fila.usado = True
            fila.bloqueado_hasta = datetime.utcnow() + timedelta(minutes=MINUTOS_BLOQUEO)
            if al_bloquear:
                al_bloquear()
            db.commit()
            _exigir_sin_bloqueo(fila)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Código incorrecto. Te queda{'n' if quedan != 1 else ''} {quedan} intento{'s' if quedan != 1 else ''}.")
    fila.usado = True
    fila.intentos = 0
