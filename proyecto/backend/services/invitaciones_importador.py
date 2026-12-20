"""Invitaciones al equipo de una importadora.

La persona recibe un correo, crea su contraseña y entra con los roles que le
pusieron. El enlace sirve una vez y vence a las 72 horas. Reenviar crea otro
enlace y deja sin efecto el anterior.
"""
import logging
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Iterable, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

import config
from models.importador import Importador
from models.registro import InvitacionEquipoImportador, RevisionAltaImportador
from models.usuario import Usuario
from services import equipo_importadora, perfiles, permisos_empresa as permisos
from utils.security import generar_token_seguro, hash_password, hash_token, password_cumple_politica

logger = logging.getLogger("importacionesq8")

HORAS_VIGENCIA_INVITACION = 72
MENSAJE_OTRA_EMPRESA = "Este correo ya pertenece a otra empresa en Zarpi."
MENSAJE_OTRA_CUENTA = "Este correo ya tiene una cuenta en Zarpi que no es de importadora. Pídele otro correo para el equipo."
MENSAJE_YA_EN_EQUIPO = "Esta persona ya está en tu equipo."
MENSAJE_SIN_NOMBRE = "Escribe el nombre de la persona."
MENSAJE_SIN_CONSENTIMIENTO = "Acepta los Términos y la Política de datos para unirte."

# Lo que se ve en Equipo y se puede reenviar o cancelar. Las aceptadas ya son personas del equipo.
ESTADOS_ABIERTOS = ("pendiente", "vencida", "error_envio")


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _roles(valor: Optional[str]) -> list[str]:
    """Roles de la invitación. A diferencia de `permisos.leer_roles`, aquí cabe el administrador."""
    if permisos.ADMINISTRADOR in (valor or "").split(","):
        return [permisos.ADMINISTRADOR]
    return permisos.leer_roles(valor)


def _error(codigo: int, mensaje: str) -> HTTPException:
    return HTTPException(status_code=codigo, detail=mensaje)


def _nombre(usuario: Optional[Usuario]) -> str:
    return permisos.nombre_visible(usuario) or "quien te invitó"


def _mensaje_no_sirve(db: Session, invitacion: Optional[InvitacionEquipoImportador]) -> str:
    quien = None
    if invitacion is not None:
        quien = db.query(Usuario).filter(Usuario.id == invitacion.creada_por_usuario_id).first()
    return f"Esta invitación ya no sirve. Pídele a {_nombre(quien)} que te la reenvíe."


def estado_visible(invitacion: InvitacionEquipoImportador) -> str:
    if invitacion.estado == "pendiente" and invitacion.expira_en <= _ahora_utc():
        return "vencida"
    return invitacion.estado


def a_dict(invitacion: InvitacionEquipoImportador, correo_enviado: Optional[bool] = None) -> dict:
    return {
        "id": invitacion.id,
        "email": invitacion.email,
        "nombre": invitacion.nombre,
        "roles": _roles(invitacion.roles),
        "estado": estado_visible(invitacion),
        "fecha_creacion": invitacion.fecha_creacion,
        "expira_en": invitacion.expira_en,
        "correo_enviado": correo_enviado,
    }


def listar(db: Session, importador_id: str) -> list[dict]:
    filas = db.query(InvitacionEquipoImportador).filter(
        InvitacionEquipoImportador.importador_id == str(importador_id),
        InvitacionEquipoImportador.estado.in_(ESTADOS_ABIERTOS),
    ).order_by(InvitacionEquipoImportador.fecha_creacion.desc()).limit(100).all()
    return [a_dict(i) for i in filas]


def _validar_correo(db: Session, importador_id: str, email: str) -> None:
    """Un correo, una cuenta. Solo vuelve por invitación quien ya fue de este mismo equipo."""
    usuario = perfiles.cuenta(db, email, perfiles.EMPRESA)
    if usuario is None:
        return
    if usuario.rol not in permisos.ROLES_USUARIO_EMPRESA:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_OTRA_CUENTA)
    if str(usuario.importador_id) != str(importador_id):
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_OTRA_EMPRESA)
    if usuario.activo:
        raise _error(status.HTTP_409_CONFLICT, MENSAJE_YA_EN_EQUIPO)
    equipo_importadora.exigir_reactivable(db, usuario)


def crear_invitacion(
    db: Session,
    *,
    importador_id: str,
    actor: dict,
    email: str,
    nombre: Optional[str],
    roles: Iterable[str],
    reenvio: bool = False,
) -> dict:
    email = str(email).strip().lower()
    nombre = " ".join(str(nombre or "").split())
    if not 2 <= len(nombre) <= 80:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, MENSAJE_SIN_NOMBRE)
    elegidos = equipo_importadora.validar_roles(roles)
    # La empresa queda bloqueada: dos envíos a la vez no dejan dos enlaces vivos.
    empresa = db.query(Importador).filter(Importador.id == str(importador_id)).with_for_update().first()
    _validar_correo(db, importador_id, email)

    for anterior in db.query(InvitacionEquipoImportador).filter(
        InvitacionEquipoImportador.importador_id == str(importador_id),
        InvitacionEquipoImportador.email == email,
        InvitacionEquipoImportador.estado.in_(ESTADOS_ABIERTOS),
    ).all():
        anterior.estado = "reemplazada"

    token = generar_token_seguro()
    ahora = _ahora_utc()
    invitacion = InvitacionEquipoImportador(
        id=str(uuid4()),
        importador_id=str(importador_id),
        email=email,
        nombre=nombre,
        roles=",".join(elegidos),
        token_hash=hash_token(token),
        estado="pendiente",
        creada_por_usuario_id=str(actor["user_id"]),
        fecha_creacion=ahora,
        expira_en=ahora + timedelta(hours=HORAS_VIGENCIA_INVITACION),
    )
    db.add(invitacion)
    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=str(importador_id),
        usuario_id=str(actor["user_id"]),
        accion="invitacion_equipo",
        motivo=email,
        fecha_hora=ahora,
    ))
    _evento(db, "equipo_reinvitado" if reenvio else "equipo_invitado", invitacion, actor, {"roles": elegidos})
    db.commit()
    db.refresh(invitacion)

    invitador = db.query(Usuario).filter(Usuario.id == str(actor["user_id"])).first()
    enviado = _enviar(invitacion, token, _nombre(invitador), empresa.nombre_empresa)
    if not enviado:
        invitacion.estado = "error_envio"
        db.commit()
    return a_dict(invitacion, correo_enviado=enviado)


def _enviar(invitacion: InvitacionEquipoImportador, token: str, invitador: str, empresa: str) -> bool:
    from utils.email import boton_html, construir_html_zarpi, enviar_correo

    enlace = f"{config.FRONTEND_URL}/aceptar-invitacion?token={token}"
    asunto = f"{invitador} te invitó al equipo de {empresa} en Zarpi"
    puede = ", ".join(permisos.ETIQUETAS_ROL[r] for r in _roles(invitacion.roles))
    texto = (
        f"Hola {invitacion.nombre},\n\n{asunto}.\n\nTu rol: {puede}.\n"
        f"Crea tu contraseña para entrar. El enlace sirve una vez y vence en {HORAS_VIGENCIA_INVITACION} horas.\n\n"
        f"Aceptar invitación: {enlace}"
    )
    html = construir_html_zarpi(
        asunto,
        f"<p>Tu rol: <strong>{escape(puede)}</strong>.</p>"
        f"<p>Crea tu contraseña para entrar. El enlace sirve una vez y vence en {HORAS_VIGENCIA_INVITACION} horas.</p>"
        + boton_html("Aceptar invitación", enlace),
        saludo=invitacion.nombre or "",
    )
    try:
        return bool(enviar_correo(invitacion.email, asunto, texto, html))
    except Exception:
        logger.exception("No salió el correo de la invitación %s", invitacion.id)
        return False


def _abierta(db: Session, importador_id: str, invitacion_id: str) -> InvitacionEquipoImportador:
    invitacion = db.query(InvitacionEquipoImportador).filter(
        InvitacionEquipoImportador.id == str(invitacion_id),
        InvitacionEquipoImportador.importador_id == str(importador_id),
    ).with_for_update().first()
    if invitacion is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Invitación no encontrada")
    if invitacion.estado not in ESTADOS_ABIERTOS:
        raise _error(status.HTTP_409_CONFLICT, "Esta invitación ya se aceptó o se canceló.")
    return invitacion


def reenviar(db: Session, importador_id: str, invitacion_id: str, actor: dict) -> dict:
    anterior = _abierta(db, importador_id, invitacion_id)
    return crear_invitacion(
        db, importador_id=importador_id, actor=actor, email=anterior.email,
        # Las invitaciones de antes de los roles podían no llevar nombre.
        nombre=anterior.nombre or anterior.email.split("@")[0],
        roles=_roles(anterior.roles), reenvio=True,
    )


def cancelar(db: Session, importador_id: str, invitacion_id: str, actor: dict) -> None:
    invitacion = _abierta(db, importador_id, invitacion_id)
    invitacion.estado = "cancelada"
    _evento(db, "equipo_invitacion_cancelada", invitacion, actor)
    db.commit()


def _vigente(db: Session, token: str) -> InvitacionEquipoImportador:
    invitacion = db.query(InvitacionEquipoImportador).filter(
        InvitacionEquipoImportador.token_hash == hash_token(token)
    ).with_for_update().first()
    if invitacion is None or estado_visible(invitacion) != "pendiente":
        raise _error(status.HTTP_400_BAD_REQUEST, _mensaje_no_sirve(db, invitacion))
    return invitacion


def consultar(db: Session, token: str) -> dict:
    """Lo que ve quien abre el enlace, antes de crear su contraseña."""
    invitacion = _vigente(db, token)
    empresa = db.query(Importador).filter(Importador.id == invitacion.importador_id).first()
    invitador = db.query(Usuario).filter(Usuario.id == invitacion.creada_por_usuario_id).first()
    return {
        "empresa": empresa.nombre_empresa if empresa else "",
        "invitador": _nombre(invitador),
        "nombre": invitacion.nombre,
        "email": invitacion.email,
        "roles": _roles(invitacion.roles),
    }


def aceptar_invitacion(
    db: Session,
    *,
    token: str,
    password: str,
    nombre: Optional[str] = None,
    acepta_terminos: bool = False,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> dict:
    from services.documentos_legales import registrar_consentimientos
    from services.session_service import invalidar_sesiones_usuario

    if not password_cumple_politica(password):
        raise _error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "La contraseña debe tener al menos 8 caracteres, una letra y un dígito.",
        )
    if not acepta_terminos:
        raise _error(status.HTTP_422_UNPROCESSABLE_ENTITY, MENSAJE_SIN_CONSENTIMIENTO)
    invitacion = _vigente(db, token)
    _validar_correo(db, invitacion.importador_id, invitacion.email)

    ahora = _ahora_utc()
    usuario = perfiles.cuenta(db, invitacion.email, perfiles.EMPRESA)
    if usuario is None:
        usuario = Usuario(
            id=str(uuid4()),
            email=invitacion.email,
            importador_id=invitacion.importador_id,
            email_verificado=True,
            perfil_completo=True,
        )
    else:
        # Vuelve al equipo: conserva su historial y ninguna sesión de antes sirve.
        invalidar_sesiones_usuario(db, usuario)
        usuario.desactivado_en = None
        usuario.desactivado_por = None
    usuario.nombre = (nombre or "").strip() or invitacion.nombre
    if usuario.password_hash:
        perfiles.fijar_contrasena(db, usuario, hash_password(password))
    else:
        usuario.password_hash = hash_password(password)
    usuario.activo = True
    equipo_importadora.aplicar_roles(usuario, _roles(invitacion.roles))
    db.add(usuario)
    db.flush()

    invitacion.estado = "aceptada"
    invitacion.usuario_aceptacion_id = usuario.id
    invitacion.aceptada_en = ahora
    registrar_consentimientos(
        db, usuario.id, terminos=True, datos=True, ip_address=ip_address, user_agent=user_agent,
    )
    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=invitacion.importador_id,
        usuario_id=usuario.id,
        accion="invitacion_aceptada",
        fecha_hora=ahora,
    ))
    _evento(db, "equipo_unido", invitacion, {"user_id": usuario.id, "rol": usuario.rol})
    db.commit()
    return {"mensaje": "Ya eres parte del equipo. Inicia sesión con tu contraseña.", "email": usuario.email}


def _evento(db: Session, tipo: str, invitacion: InvitacionEquipoImportador, actor: dict, datos: Optional[dict] = None) -> None:
    from services.eventos import registrar_evento

    registrar_evento(
        db, tipo, importador_id=str(invitacion.importador_id), usuario=actor,
        datos={"miembro": invitacion.nombre or invitacion.email, **(datos or {})},
    )
