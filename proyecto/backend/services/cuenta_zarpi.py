"""La cuenta de Zarpi a la que las importadoras pagan su comisión (Admin › Comisiones).

A esta cuenta pagan todas, así que cambiarla pide la contraseña, un código y una nota, se
avisa a todos los administradores y empieza a regir 24 horas después. Mientras tanto se
sigue mostrando la anterior y cualquier administrador puede cancelar el cambio. El número
va cifrado y en el historial solo quedan los últimos 4 dígitos.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.otp import PropositoOtp
from models.usuario import Usuario
from services import codigo_seguridad, configuracion, cuenta_registrada, historial_cuentas
from utils.cifrado import cifrar, descifrar
from utils.security import verify_password

logger = logging.getLogger("importacionesq8")

CLAVE = "comisiones.cuenta_pago"
CLAVE_PENDIENTE = "comisiones.cuenta_pago_pendiente"
HORAS_DE_ESPERA = 24


def _leer(db: Session, clave: str) -> Optional[dict]:
    crudo = configuracion.obtener(db, clave)
    if not crudo:
        return None
    try:
        datos = json.loads(crudo)
        if isinstance(datos, dict) and datos.get("numero_cifrado"):
            datos["numero_cuenta"] = descifrar(datos.pop("numero_cifrado"))
    except ValueError:
        logger.warning("Cuenta de Zarpi ilegible (%s).", clave)
        return None
    return datos if isinstance(datos, dict) and datos.get("numero_cuenta") else None


def _enmascarada(datos: Optional[dict]) -> str:
    return f"{datos['banco']} · ****{datos['numero_cuenta'][-4:]}" if datos else "Vacía"


def pendiente(db: Session) -> Optional[dict]:
    """El cambio que todavía no rige, si lo hay."""
    datos = _leer(db, CLAVE_PENDIENTE)
    return datos if datos and datetime.fromisoformat(datos["activa_desde"]) > datetime.utcnow() else None


def vigente(db: Session) -> Optional[dict]:
    """La que se muestra para pagar: la nueva apenas se cumplen las 24 horas."""
    nueva = _leer(db, CLAVE_PENDIENTE)
    if nueva and datetime.fromisoformat(nueva["activa_desde"]) <= datetime.utcnow():
        return _publica(nueva)
    return _publica(_leer(db, CLAVE))


def _publica(datos: Optional[dict]) -> Optional[dict]:
    if datos is None:
        return None
    return {k: datos.get(k) for k in ("banco", "tipo_cuenta", "titular", "nit", "numero_cuenta", "instrucciones", "link_epayco")}


def _guardar(db: Session, clave: str, datos: dict, usuario_id: str) -> None:
    cifrados = {k: v for k, v in datos.items() if k != "numero_cuenta"}
    cifrados["numero_cifrado"] = cifrar(datos["numero_cuenta"])
    configuracion.guardar(db, clave, json.dumps(cifrados, ensure_ascii=False), usuario_id)


def _validar(datos: dict, admin: Usuario, password: str) -> dict:
    from services.comisiones import es_link_epayco

    if not verify_password(password or "", admin.password_hash or ""):
        raise HTTPException(status_code=400, detail="La contraseña no es correcta.")
    limpio = {
        "banco": cuenta_registrada.banco_limpio(datos["banco"], datos.get("otro_banco")),
        "tipo_cuenta": datos["tipo_cuenta"],
        "titular": datos["titular"].strip()[:150],
        "nit": (datos.get("nit") or "").strip()[:30] or None,
        "numero_cuenta": cuenta_registrada.numero_limpio(datos["numero_cuenta"], datos["numero_cuenta_repetido"]),
        "instrucciones": (datos.get("instrucciones") or "").strip()[:500] or None,
        "link_epayco": (datos.get("link_epayco") or "").strip()[:500] or None,
    }
    if limpio["link_epayco"] and not es_link_epayco(limpio["link_epayco"]):
        raise HTTPException(status_code=422,
                            detail="El link de pago debe empezar por https:// y ser de ePayco (payco.link o epayco.co).")
    return limpio


def pedir_codigo(db: Session, datos: dict, password: str, admin: Usuario) -> dict:
    limpio = _validar(datos, admin, password)
    return codigo_seguridad.emitir(
        db, admin, PropositoOtp.cuenta_zarpi.value, codigo_seguridad.huella(limpio),
        asunto=f"cambiar la cuenta de Zarpi a {_enmascarada(limpio)}")


def cambiar(db: Session, datos: dict, password: str, codigo: str, nota: str, admin: Usuario,
            desde: Optional[dict] = None) -> dict:
    """Deja el cambio programado para dentro de 24 horas. No hace commit."""
    limpio = _validar(datos, admin, password)
    quien = historial_cuentas.nombre_de(admin)
    actual = vigente(db)

    def bloqueado() -> None:
        historial_cuentas.anotar(db, "bloqueada", usuario_id=admin.id, quien=quien, antes=_enmascarada(actual),
                                 nota="Cinco códigos incorrectos", desde=desde)
        _avisar_a_todos(db, "Frenamos un cambio de la cuenta de Zarpi",
                        f"Desde la sesión de {quien} escribieron mal el código cinco veces. La cuenta no cambió.")

    codigo_seguridad.verificar(db, admin, PropositoOtp.cuenta_zarpi.value, codigo_seguridad.huella(limpio), codigo,
                               al_bloquear=bloqueado)
    if actual:
        # Si el cambio anterior ya regía, pasa a ser la activa antes de programar el nuevo.
        _guardar(db, CLAVE, actual, admin.id)
    activa_desde = datetime.utcnow() + timedelta(hours=HORAS_DE_ESPERA)
    _guardar(db, CLAVE_PENDIENTE, {**limpio, "activa_desde": activa_desde.isoformat()}, admin.id)
    historial_cuentas.anotar(db, "pedida", usuario_id=admin.id, quien=quien, antes=_enmascarada(actual),
                             despues=_enmascarada(limpio), nota=nota, desde=desde)
    cuando = (activa_desde - timedelta(hours=5)).strftime("%d/%m/%Y a las %H:%M")
    _avisar_a_todos(
        db, "Se pidió cambiar la cuenta de Zarpi para comisiones",
        f"{quien} la cambió de {_enmascarada(actual)} a {_enmascarada(limpio)}. Nota: {nota.strip()}\n"
        f"Empieza a regir el {cuando}, hora de Colombia. Si no lo reconoces, cancélalo antes en Comisiones.")
    return panel(db)


def cancelar(db: Session, admin: Usuario, desde: Optional[dict] = None) -> dict:
    """Cualquier administrador frena el cambio antes de que rija. No hace commit."""
    nueva = pendiente(db)
    if nueva is None:
        raise HTTPException(status_code=409, detail="No hay un cambio pendiente por cancelar.")
    configuracion.guardar(db, CLAVE_PENDIENTE, None, admin.id)
    quien = historial_cuentas.nombre_de(admin)
    historial_cuentas.anotar(db, "cancelada", usuario_id=admin.id, quien=quien, antes=_enmascarada(nueva),
                             despues=_enmascarada(vigente(db)), desde=desde)
    _avisar_a_todos(db, "Se canceló el cambio de la cuenta de Zarpi",
                    f"{quien} canceló el cambio a {_enmascarada(nueva)}. Sigue activa {_enmascarada(vigente(db))}.")
    return panel(db)


def _avisar_a_todos(db: Session, titulo: str, mensaje: str) -> None:
    for admin in cuenta_registrada.admins_zarpi(db):
        cuenta_registrada.avisar(db, admin.id, titulo, mensaje, evento="cuenta_zarpi", enlace="/admin/comisiones")


def panel(db: Session) -> dict:
    """Solo para el admin: la activa, la que espera y quién cambió qué."""
    nueva = pendiente(db)
    return {
        "cuenta": vigente(db),
        "pendiente": {**_publica(nueva), "activa_desde": nueva["activa_desde"] + "Z"} if nueva else None,
        "historial": historial_cuentas.listar(db, None),
        "bancos": [*cuenta_registrada.BANCOS, "Otro"],
    }
