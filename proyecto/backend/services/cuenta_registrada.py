"""Cuentas inscritas de una importadora: las únicas a las que se le paga.

- Las inscribe un administrador de la empresa y cada una pasa por un código (correo y
  WhatsApp) y por la revisión de Zarpi contra la certificación bancaria.
- El comprador solo ve cuentas verificadas. Mientras la nueva está por verificar, la
  anterior sigue activa.
- Cada operación conserva la cuenta con la que nació (`ordenes.cuenta_id`).
- Todo cambio avisa a todos los administradores, con un enlace para detenerlo, y queda en
  un historial que nadie puede borrar.
- El número va cifrado. Completo lo ven el comprador en la pantalla de pago y el admin al
  compararlo con la certificación; en el resto, solo los últimos 4 dígitos.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from models.documental import Archivo
from models.importador import CuentaRegistrada, EstadoCuenta, Importador
from models.orden import ESTADOS_FINALES, Orden
from models.otp import PropositoOtp
from models.registro import DocumentoExpedienteImportador
from models.usuario import Usuario
from services import codigo_seguridad, historial_cuentas, permisos_empresa
from services.eventos import registrar_evento
from utils.cifrado import cifrar, descifrar
from utils.security import generar_token_seguro, hash_token

TIPOS_CUENTA = {"ahorros": "Ahorros", "corriente": "Corriente"}
BANCOS = (
    "Bancolombia", "Davivienda", "Banco de Bogotá", "BBVA", "Banco de Occidente", "Banco Popular", "AV Villas",
    "Banco Caja Social", "Scotiabank Colpatria", "Banco Agrario", "Itaú", "GNB Sudameris", "Banco Falabella",
    "Banco Pichincha", "Bancoomeva", "Nequi", "Daviplata", "Lulo Bank", "Nu",
)
DIAS_CERTIFICACION = 30
DIAS_PARA_DETENER = 7
VERIFICADA, POR_VERIFICAR = EstadoCuenta.verificada.value, EstadoCuenta.por_verificar.value
REEMPLAZADA, DETENIDA = EstadoCuenta.reemplazada.value, EstadoCuenta.detenida.value
# Las que puede ver el comprador de una operación: la reemplazada sigue valiendo para las que nacieron con ella.
VISIBLES_AL_COMPRADOR = (VERIFICADA, REEMPLAZADA)
AVISO_PAGA_SOLO = ("Paga solo a la cuenta que ves en la operación. Si alguien te da otra por chat, WhatsApp o llamada, "
                   "no pagues y avísale a Zarpi.")


def _error(codigo: int, detalle: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=detalle)


def solo_nit(valor: Optional[str]) -> str:
    """El NIT sin puntos ni dígito de verificación, para comparar «900.123.456-1» con «900123456»."""
    texto = (valor or "").strip()
    if "-" in texto:
        texto = texto.rsplit("-", 1)[0]
    digitos = re.sub(r"\D", "", texto)
    return digitos[:9] if len(digitos) == 10 else digitos


def enmascarada(cuenta: Optional[CuentaRegistrada]) -> Optional[str]:
    return f"{cuenta.banco} · {TIPOS_CUENTA.get(cuenta.tipo_cuenta, '')} · ****{cuenta.ultimos_digitos}" if cuenta else None


# ── Consultas ────────────────────────────────────────────────────────────────

def lista(db: Session, importador_id: str) -> List[CuentaRegistrada]:
    return db.query(CuentaRegistrada).filter(CuentaRegistrada.importador_id == str(importador_id)).order_by(
        CuentaRegistrada.principal.desc(), CuentaRegistrada.fecha_creacion.desc()).all()


def _una(db: Session, importador_id: Optional[str], estado: str) -> Optional[CuentaRegistrada]:
    if not importador_id:
        return None
    return db.query(CuentaRegistrada).filter(
        CuentaRegistrada.importador_id == str(importador_id), CuentaRegistrada.estado == estado,
    ).order_by(CuentaRegistrada.principal.desc(), CuentaRegistrada.fecha_creacion.desc()).first()


def principal(db: Session, importador_id: Optional[str]) -> Optional[CuentaRegistrada]:
    """La verificada que se usa si al crear la operación no se elige otra."""
    return _una(db, importador_id, VERIFICADA)


def por_verificar(db: Session, importador_id: Optional[str]) -> Optional[CuentaRegistrada]:
    return _una(db, importador_id, POR_VERIFICAR)


def de_empresa(db: Session, importador_id: Optional[str]) -> Optional[CuentaRegistrada]:
    """La cuenta de la empresa para su expediente: la verificada o, si no hay, la que está en revisión."""
    return principal(db, importador_id) or por_verificar(db, importador_id)


def de_orden(db: Session, orden: Orden) -> Optional[CuentaRegistrada]:
    """La que paga el comprador: la de su operación; si no tiene o se detuvo, la principal verificada."""
    if orden.cuenta_id:
        propia = db.query(CuentaRegistrada).filter(
            CuentaRegistrada.id == orden.cuenta_id, CuentaRegistrada.importador_id == orden.importador_id,
            CuentaRegistrada.estado.in_(VISIBLES_AL_COMPRADOR)).first()
        if propia:
            return propia
    return principal(db, orden.importador_id)


def para_operacion_nueva(db: Session, importador_id: str, cuenta_id: Optional[str]) -> Optional[str]:
    """La verificada que eligió la importadora al crear la operación, o la principal."""
    if cuenta_id:
        elegida = db.query(CuentaRegistrada.id).filter(
            CuentaRegistrada.id == cuenta_id, CuentaRegistrada.importador_id == str(importador_id),
            CuentaRegistrada.estado == VERIFICADA).first()
        if elegida is None:
            raise _error(409, "Elige una cuenta verificada de tu empresa.")
        return elegida[0]
    cuenta = principal(db, importador_id)
    return cuenta.id if cuenta else None


# ── Inscribir: datos → código → por verificar ────────────────────────────────

def numero_limpio(valor: str, repetido: str) -> str:
    numero = re.sub(r"[ .\-]", "", str(valor))
    if not (numero.isascii() and numero.isdigit()):
        raise _error(422, "El número de cuenta solo admite dígitos.")
    if not 6 <= len(numero) <= 20:
        raise _error(422, "El número de cuenta debe tener entre 6 y 20 dígitos.")
    if numero != re.sub(r"[ .\-]", "", str(repetido)):
        raise _error(422, "Los dos números de cuenta no coinciden.")
    return numero


def banco_limpio(banco: str, otro: Optional[str]) -> str:
    banco = (banco or "").strip()
    if banco == "Otro":
        banco = (otro or "").strip()
        if len(banco) < 2:
            raise _error(422, "Escribe el nombre del banco.")
        return banco[:80]
    if banco not in BANCOS:
        raise _error(422, "Elige el banco de la lista.")
    return banco


def _validar(db: Session, importador: Importador, datos: Dict, usuario_id: str) -> Dict:
    numero = numero_limpio(datos["numero_cuenta"], datos["numero_cuenta_repetido"])
    banco = banco_limpio(datos["banco"], datos.get("otro_banco"))
    titular, tipo = datos["titular"].strip(), datos["tipo_cuenta"]
    if not titular or tipo not in TIPOS_CUENTA:
        raise _error(422, "Completa banco, tipo de cuenta y titular.")
    if not solo_nit(importador.nit):
        raise _error(409, "Primero escribe el NIT de tu empresa en Expediente.")
    if solo_nit(datos["nit_titular"]) != solo_nit(importador.nit):
        raise _error(422, f"El NIT del titular no es el de tu empresa ({importador.nit}). "
                          "La cuenta debe estar a nombre de la empresa, no de otra persona.")
    emitida: date = datos["certificacion_fecha"]
    hoy = (datetime.utcnow() - timedelta(hours=5)).date()
    if emitida > hoy:
        raise _error(422, "La fecha de la certificación no puede ser futura.")
    if (hoy - emitida).days > DIAS_CERTIFICACION:
        raise _error(422, f"La certificación bancaria debe tener menos de {DIAS_CERTIFICACION} días. Pide una nueva a tu banco.")
    archivo = db.query(Archivo).filter(
        Archivo.id == datos["certificacion_archivo_id"], Archivo.owner_user_id == str(usuario_id),
        Archivo.deleted_at.is_(None)).first()
    if archivo is None:
        raise _error(404, "No encontramos la certificación bancaria. Vuelve a subirla.")
    if archivo.extension.lower().lstrip(".") != "pdf":
        raise _error(422, "La certificación bancaria debe ser un PDF.")
    for otra in lista(db, importador.id):
        if otra.estado in (VERIFICADA, POR_VERIFICAR) and otra.banco == banco and descifrar(otra.numero_cifrado) == numero:
            raise _error(409, "Esa cuenta ya está inscrita.")
    return {"banco": banco, "tipo_cuenta": tipo, "titular": titular, "nit_titular": datos["nit_titular"].strip(),
            "numero": numero, "certificacion_archivo_id": archivo.id, "certificacion_fecha": emitida,
            "reemplaza": bool(datos.get("reemplaza", True))}


def _huella(importador: Importador, limpio: Dict) -> str:
    return codigo_seguridad.huella({"empresa": importador.id, **limpio})


def pedir_codigo(db: Session, importador: Importador, datos: Dict, usuario: Usuario) -> dict:
    limpio = _validar(db, importador, datos, usuario.id)
    return codigo_seguridad.emitir(
        db, usuario, PropositoOtp.cuenta_empresa.value, _huella(importador, limpio),
        asunto=f"inscribir la cuenta {limpio['banco']} ****{limpio['numero'][-4:]}")


def inscribir(db: Session, importador: Importador, datos: Dict, codigo: str, usuario: Usuario,
              desde: Optional[dict] = None) -> CuentaRegistrada:
    """Con el código correcto, la cuenta queda por verificar y se avisa a los administradores. No hace commit."""
    limpio = _validar(db, importador, datos, usuario.id)
    quien = historial_cuentas.nombre_de(usuario)
    actual = principal(db, importador.id)

    def bloqueado() -> None:
        historial_cuentas.anotar(db, "bloqueada", importador_id=importador.id, usuario_id=usuario.id, quien=quien,
                                 antes=enmascarada(actual), nota="Cinco códigos incorrectos", desde=desde)
        _avisar_administradores(
            db, importador, "Frenamos un cambio de cuenta de tu empresa",
            f"Desde la sesión de {quien} escribieron mal el código cinco veces al inscribir una cuenta. "
            "La cuenta de tu empresa no cambió. Si no fue alguien de tu equipo, cambien la contraseña y escríbannos por Soporte.",
            evento="cuenta_bloqueada")

    codigo_seguridad.verificar(db, usuario, PropositoOtp.cuenta_empresa.value, _huella(importador, limpio), codigo,
                               al_bloquear=bloqueado)
    token = generar_token_seguro()
    cuenta = CuentaRegistrada(
        importador_id=importador.id, banco=limpio["banco"], tipo_cuenta=limpio["tipo_cuenta"], titular=limpio["titular"],
        nit_titular=limpio["nit_titular"], numero_cifrado=cifrar(limpio["numero"]), ultimos_digitos=limpio["numero"][-4:],
        certificacion_archivo_id=limpio["certificacion_archivo_id"],
        certificacion_fecha=limpio["certificacion_fecha"], estado=POR_VERIFICAR, creada_por=str(usuario.id),
        reemplaza_id=actual.id if actual and limpio["reemplaza"] else None, freno_token_hash=hash_token(token),
    )
    db.add(cuenta)
    db.flush()
    historial_cuentas.anotar(db, "pedida", importador_id=importador.id, cuenta_id=cuenta.id, usuario_id=usuario.id,
                             quien=quien, antes=enmascarada(actual) if cuenta.reemplaza_id else None,
                             despues=enmascarada(cuenta), nota=datos.get("nota"), desde=desde)
    registrar_evento(
        db, "cuenta_registrada_cambiada", importador_id=importador.id, usuario={"user_id": usuario.id, "rol": usuario.rol},
        datos={"anterior": enmascarada(actual), "nueva": enmascarada(cuenta)})
    _completar_expediente(db, importador, cuenta)

    cuando = (datetime.utcnow() - timedelta(hours=5)).strftime("%d/%m/%Y a las %H:%M")
    lugar = ""
    if desde and desde.get("dispositivo"):
        lugar += f" desde {desde['dispositivo']}"
    if desde and desde.get("ip"):
        lugar += f" (IP {desde['ip']})"
    sigue = (f"Hasta que Zarpi la verifique, los pagos siguen llegando a ****{actual.ultimos_digitos}."
             if actual else "Los compradores no la ven hasta que Zarpi la verifique.")
    _avisar_administradores(
        db, importador,
        f"Se pidió cambiar la cuenta de {importador.nombre_empresa}" if cuenta.reemplaza_id
        else f"Se inscribió una cuenta de {importador.nombre_empresa}",
        f"{quien} la pidió el {cuando}, hora de Colombia{lugar}.\n"
        f"Nueva: {cuenta.banco} · ****{cuenta.ultimos_digitos}. {sigue}\n"
        "Si no fuiste tú ni alguien de tu empresa, detenlo ya.",
        evento="cuenta_pedida", enlace=f"/cuenta/detener?token={token}", boton="No fui yo, detener el cambio")
    for admin in admins_zarpi(db):
        avisar(db, admin.id, f"Cuenta por verificar · {importador.nombre_empresa}",
               f"{enmascarada(cuenta)}. Compárala con su certificación bancaria.",
               evento="cuenta_por_verificar", enlace="/admin/empresas/cuentas", whatsapp=False)
    return cuenta


def _completar_expediente(db: Session, importador: Importador, cuenta: CuentaRegistrada) -> None:
    """La certificación también sirve para el expediente de quien apenas lo está llenando."""
    from services import altas_importadores

    tiene = db.query(DocumentoExpedienteImportador.id).filter(
        DocumentoExpedienteImportador.importador_id == importador.id,
        DocumentoExpedienteImportador.tipo == "certificacion_bancaria").first()
    if tiene or importador.estado_expediente not in ("por_completar", "devuelto"):
        return
    altas_importadores.guardar_documento(
        db, importador=importador, usuario_id=cuenta.creada_por, tipo="certificacion_bancaria",
        archivo_id=cuenta.certificacion_archivo_id,
        fecha_emision=datetime.combine(cuenta.certificacion_fecha, datetime.min.time()))


# ── Revisión de Zarpi ────────────────────────────────────────────────────────

def _cuenta(db: Session, cuenta_id: str) -> CuentaRegistrada:
    cuenta = db.query(CuentaRegistrada).filter(CuentaRegistrada.id == cuenta_id).with_for_update().first()
    if cuenta is None:
        raise _error(404, "Cuenta no encontrada.")
    return cuenta


def _empresa(db: Session, cuenta: CuentaRegistrada) -> Importador:
    return db.query(Importador).filter(Importador.id == cuenta.importador_id).first()


def aprobar(db: Session, cuenta_id: str, admin_id: str, desde: Optional[dict] = None) -> CuentaRegistrada:
    """El titular es la misma empresa y los datos son los de la certificación. No hace commit."""
    cuenta = _cuenta(db, cuenta_id)
    if cuenta.estado == VERIFICADA:
        return cuenta
    if cuenta.estado != POR_VERIFICAR:
        raise _error(409, "Esta cuenta ya no está por verificar.")
    importador = _empresa(db, cuenta)
    if cuenta.nit_titular and solo_nit(cuenta.nit_titular) != solo_nit(importador.nit):
        raise _error(409, f"El NIT del titular ({cuenta.nit_titular}) no es el del expediente ({importador.nit or 'sin NIT'}).")
    anterior = principal(db, importador.id)
    reemplazada = None
    if cuenta.reemplaza_id:
        reemplazada = db.query(CuentaRegistrada).filter(
            CuentaRegistrada.id == cuenta.reemplaza_id, CuentaRegistrada.estado == VERIFICADA).first()
    _fijar_operaciones(db, importador.id, anterior or cuenta)
    ahora = datetime.utcnow()
    cuenta.estado = VERIFICADA
    cuenta.verificada_por, cuenta.verificada_en, cuenta.activa_desde = str(admin_id), ahora, ahora
    if reemplazada:
        reemplazada.estado = REEMPLAZADA
    if anterior is None or reemplazada:
        _hacer_principal(db, cuenta)
    db.flush()
    historial_cuentas.anotar(
        db, "verificada", importador_id=importador.id, cuenta_id=cuenta.id, usuario_id=str(admin_id), quien="Zarpi",
        antes=enmascarada(reemplazada), despues=enmascarada(cuenta), desde=desde)
    registrar_evento(db, "cuenta_registrada_verificada", importador_id=importador.id,
                     usuario={"user_id": str(admin_id), "rol": "admin"}, datos={"cuenta": enmascarada(cuenta)})
    _avisar_administradores(
        db, importador, "Zarpi verificó tu cuenta",
        f"{enmascarada(cuenta)} ya se puede usar en tus operaciones nuevas."
        + (" Las que están en curso siguen con la cuenta con la que nacieron." if anterior else ""),
        evento="cuenta_verificada")
    _avisar_compradores(db, importador, cuenta)
    return cuenta


def _fijar_operaciones(db: Session, importador_id: str, cuenta: CuentaRegistrada) -> None:
    """Las operaciones en curso sin una cuenta que el comprador pueda ver quedan con la que ya se les mostraba.

    Se llama antes de cambiar la principal: si no, a mitad de la operación verían otra cuenta.
    """
    visibles = [c.id for c in lista(db, importador_id) if c.estado in VISIBLES_AL_COMPRADOR]
    db.query(Orden).filter(
        Orden.importador_id == importador_id, Orden.estado.notin_(ESTADOS_FINALES),
        or_(Orden.cuenta_id.is_(None), Orden.cuenta_id.notin_(visibles)),
    ).update({Orden.cuenta_id: cuenta.id}, synchronize_session=False)


def _hacer_principal(db: Session, cuenta: CuentaRegistrada) -> None:
    for otra in lista(db, cuenta.importador_id):
        otra.principal = otra.id == cuenta.id


def rechazar(db: Session, cuenta_id: str, admin_id: str, motivo: str, desde: Optional[dict] = None) -> CuentaRegistrada:
    """La empresa sigue con su cuenta anterior. No hace commit."""
    cuenta = _cuenta(db, cuenta_id)
    if cuenta.estado != POR_VERIFICAR:
        raise _error(409, "Esta cuenta ya no está por verificar.")
    cuenta.estado = EstadoCuenta.rechazada.value
    cuenta.motivo_rechazo = motivo.strip()
    importador = _empresa(db, cuenta)
    historial_cuentas.anotar(
        db, "rechazada", importador_id=importador.id, cuenta_id=cuenta.id, usuario_id=str(admin_id), quien="Zarpi",
        despues=enmascarada(cuenta), nota=cuenta.motivo_rechazo, desde=desde)
    actual = principal(db, importador.id)
    _avisar_administradores(
        db, importador, "Zarpi no aprobó tu cuenta nueva",
        f"{enmascarada(cuenta)}: {cuenta.motivo_rechazo}\n"
        + (f"Tus compradores siguen viendo {enmascarada(actual)}." if actual else "Sube otra certificación para inscribirla."),
        evento="cuenta_rechazada")
    return cuenta


def usar_como_principal(db: Session, importador_id: str, cuenta_id: str, usuario: Usuario,
                        desde: Optional[dict] = None) -> CuentaRegistrada:
    """Entre cuentas ya verificadas, cuál llevan por defecto las operaciones nuevas. No hace commit."""
    cuenta = _cuenta(db, cuenta_id)
    if cuenta.importador_id != str(importador_id) or cuenta.estado != VERIFICADA:
        raise _error(409, "Solo una cuenta verificada de tu empresa puede ser la principal.")
    if cuenta.principal:
        return cuenta
    anterior = principal(db, importador_id)
    _fijar_operaciones(db, importador_id, anterior or cuenta)
    _hacer_principal(db, cuenta)
    historial_cuentas.anotar(db, "principal", importador_id=str(importador_id), cuenta_id=cuenta.id,
                             usuario_id=str(usuario.id), quien=historial_cuentas.nombre_de(usuario),
                             antes=enmascarada(anterior), despues=enmascarada(cuenta), desde=desde)
    return cuenta


# ── «No fui yo» ──────────────────────────────────────────────────────────────

def _por_token(db: Session, token: str) -> CuentaRegistrada:
    cuenta = db.query(CuentaRegistrada).filter(
        CuentaRegistrada.freno_token_hash == hash_token(token or "")).with_for_update().first()
    if cuenta is None or cuenta.fecha_creacion < datetime.utcnow() - timedelta(days=DIAS_PARA_DETENER):
        raise _error(404, "Este enlace ya no sirve. Entra a Zarpi y escríbenos por Soporte.")
    return cuenta


def _para_detener(cuenta: CuentaRegistrada) -> dict:
    """Lo que muestra la página del enlace, sin datos que sirvan a quien no es de la empresa."""
    return {"cuenta": f"{cuenta.banco} · ****{cuenta.ultimos_digitos}", "detenida": cuenta.estado == DETENIDA,
            "se_puede_detener": cuenta.estado in (POR_VERIFICAR, VERIFICADA)}


def resumen_para_detener(db: Session, token: str) -> dict:
    return _para_detener(_por_token(db, token))


def detener(db: Session, token: str, desde: Optional[dict] = None) -> dict:
    """Congela la cuenta nueva y avisa a Zarpi. Si ya estaba aprobada, vuelve la anterior. No hace commit."""
    cuenta = _por_token(db, token)
    if cuenta.estado == DETENIDA:
        return _para_detener(cuenta)
    if cuenta.estado not in (POR_VERIFICAR, VERIFICADA):
        raise _error(409, "Esta cuenta ya no se usa: no hay nada que detener.")
    era_activa = cuenta.estado == VERIFICADA
    cuenta.estado = DETENIDA
    cuenta.principal = False
    if era_activa and cuenta.reemplaza_id:
        anterior = db.query(CuentaRegistrada).filter(
            CuentaRegistrada.id == cuenta.reemplaza_id, CuentaRegistrada.estado == REEMPLAZADA).first()
        if anterior:
            anterior.estado = VERIFICADA
            _hacer_principal(db, anterior)
    db.flush()
    importador = _empresa(db, cuenta)
    actual = principal(db, importador.id)
    historial_cuentas.anotar(
        db, "detenida", importador_id=importador.id, cuenta_id=cuenta.id, quien="Enlace «No fui yo» del aviso",
        antes=enmascarada(cuenta), despues=enmascarada(actual), desde=desde)
    for admin in admins_zarpi(db):
        avisar(db, admin.id, f"Urgente: {importador.nombre_empresa} detuvo un cambio de cuenta",
               f"Marcaron «No fui yo» en {enmascarada(cuenta)}{', que ya estaba aprobada' if era_activa else ''}. "
               "Llama a la empresa y revisa quién entró a su cuenta.",
               evento="cuenta_detenida", enlace="/admin/empresas/cuentas")
    _avisar_administradores(
        db, importador, "Detuvimos el cambio de cuenta",
        (f"Tus compradores siguen viendo {enmascarada(actual)}. " if actual else "")
        + "Cambien la contraseña de quien lo pidió y revisen su Equipo. Zarpi ya está al tanto.",
        evento="cuenta_detenida")
    return _para_detener(cuenta)


# ── Avisos ───────────────────────────────────────────────────────────────────

def admins_zarpi(db: Session) -> List[Usuario]:
    return db.query(Usuario).filter(Usuario.rol == "admin", Usuario.activo.is_(True)).all()


def avisar(db: Session, usuario_id: str, titulo: str, mensaje: str, *, evento: str, enlace: str = "/empresa/expediente/cuentas",
           boton: Optional[str] = None, whatsapp: bool = True, data: Optional[dict] = None) -> None:
    from services.notificacion_service import notificar

    notificar(db, usuario_id=str(usuario_id), tipo="sistema", titulo=titulo, mensaje=mensaje,
              data={"evento": evento, **(data or {})}, enlace_relativo=enlace, boton=boton, whatsapp=whatsapp)


def _avisar_administradores(db: Session, importador: Importador, titulo: str, mensaje: str, **kw) -> None:
    """A todos, no solo a quien hizo el cambio."""
    for persona in permisos_empresa.administradores_de(db, importador.id):
        avisar(db, persona.id, titulo, mensaje, **kw)


def _avisar_compradores(db: Session, importador: Importador, cuenta: CuentaRegistrada) -> None:
    from services.pagos_orden import codigo

    for orden in db.query(Orden).filter(
            Orden.importador_id == importador.id, Orden.estado.notin_(ESTADOS_FINALES)).all():
        suya = de_orden(db, orden)
        if suya is None:
            continue
        if suya.id == cuenta.id:
            titulo = f"Cuenta verificada para pagar · {codigo(orden)}"
            detalle = f"Zarpi verificó la cuenta de {importador.nombre_empresa}: {suya.banco} ****{suya.ultimos_digitos}."
        else:
            titulo = f"{codigo(orden)} se sigue pagando a la misma cuenta"
            detalle = (f"{importador.nombre_empresa} tiene una cuenta nueva verificada por Zarpi, pero esta operación se "
                       f"paga a {suya.banco} ****{suya.ultimos_digitos}.")
        avisar(db, orden.solicitante_id, titulo, f"{detalle} {AVISO_PAGA_SOLO}",
               evento="cuenta_empresa_verificada", enlace="/ordenes", data={"orden_id": orden.id})


# ── Salida ───────────────────────────────────────────────────────────────────

def a_dict(cuenta: Optional[CuentaRegistrada], *, completa: bool) -> Optional[Dict]:
    if cuenta is None:
        return None
    return {
        "id": cuenta.id,
        "banco": cuenta.banco,
        "tipo_cuenta": cuenta.tipo_cuenta,
        "titular": cuenta.titular,
        "nit_titular": cuenta.nit_titular,
        "ultimos_digitos": cuenta.ultimos_digitos,
        "numero_cuenta": descifrar(cuenta.numero_cifrado) if completa else None,
        "estado": cuenta.estado,
        "principal": bool(cuenta.principal),
        "motivo_rechazo": cuenta.motivo_rechazo,
        "certificacion_archivo_id": cuenta.certificacion_archivo_id,
        "certificacion_fecha": cuenta.certificacion_fecha.isoformat() if cuenta.certificacion_fecha else None,
        "verificada": cuenta.estado in VISIBLES_AL_COMPRADOR,
        "verificada_en": cuenta.verificada_en.isoformat() if cuenta.verificada_en else None,
        "actualizada_en": cuenta.fecha_actualizacion.isoformat() if cuenta.fecha_actualizacion else None,
        "creada_en": cuenta.fecha_creacion.isoformat() if cuenta.fecha_creacion else None,
    }


def panel_empresa(db: Session, importador: Importador) -> dict:
    """Pantalla «Cuentas inscritas»: solo los últimos 4 dígitos."""
    cuentas = lista(db, importador.id)
    nombres = permisos_empresa.nombres_de(db, importador.id, [c.creada_por for c in cuentas])
    duena = permisos_empresa.cuenta_duena(db, importador.id)
    return {
        "cuentas": [{**a_dict(c, completa=False), "creada_por": nombres.get(str(c.creada_por))} for c in cuentas],
        "historial": historial_cuentas.listar(db, importador.id),
        "bancos": [*BANCOS, "Otro"],
        "nit": importador.nit,
        "titular": (duena.razon_social if duena else None) or importador.nombre_empresa,
    }


def para_revisar(db: Session, estado: str = POR_VERIFICAR) -> list[dict]:
    """Admin › Empresas › Cuentas por verificar: el número completo, para compararlo con la certificación."""
    filas = db.query(CuentaRegistrada, Importador).join(Importador, Importador.id == CuentaRegistrada.importador_id).filter(
        CuentaRegistrada.estado == estado).order_by(CuentaRegistrada.fecha_creacion.asc()).limit(300).all()
    quienes = {str(u.id): historial_cuentas.nombre_de(u) for u in db.query(Usuario).filter(
        Usuario.id.in_([c.creada_por for c, _ in filas if c.creada_por])).all()}
    return [{
        **a_dict(cuenta, completa=True),
        "empresa": {"id": empresa.id, "nombre": empresa.nombre_empresa, "nit": empresa.nit,
                    "es_prueba": bool(empresa.es_prueba)},
        "nit_coincide": bool(cuenta.nit_titular) and solo_nit(cuenta.nit_titular) == solo_nit(empresa.nit),
        "creada_por": quienes.get(str(cuenta.creada_por)),
        "reemplaza": enmascarada(db.get(CuentaRegistrada, cuenta.reemplaza_id)) if cuenta.reemplaza_id else None,
    } for cuenta, empresa in filas]
