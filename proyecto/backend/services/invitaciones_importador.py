from datetime import datetime, timedelta, timezone
from html import escape
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

import config
from models.registro import InvitacionEquipoImportador, RevisionAltaImportador
from models.usuario import Usuario
from utils.security import generar_token_seguro, hash_password, hash_token, password_cumple_politica


DIAS_VIGENCIA_INVITACION = 7


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def crear_invitacion(
    db: Session,
    *,
    importador_id: str,
    creador_id: str,
    email: str,
    nombre: str | None,
) -> dict:
    email = str(email).strip().lower()
    if db.query(Usuario.id).filter(Usuario.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ese correo ya tiene una cuenta en Zarpi.")

    anteriores = db.query(InvitacionEquipoImportador).filter(
        InvitacionEquipoImportador.importador_id == importador_id,
        InvitacionEquipoImportador.email == email,
        InvitacionEquipoImportador.estado == "pendiente",
    ).all()
    for anterior in anteriores:
        anterior.estado = "reemplazada"

    token = generar_token_seguro()
    ahora = _ahora_utc()
    invitacion = InvitacionEquipoImportador(
        id=str(uuid4()),
        importador_id=importador_id,
        email=email,
        nombre=(nombre or "").strip() or None,
        token_hash=hash_token(token),
        estado="pendiente",
        creada_por_usuario_id=creador_id,
        fecha_creacion=ahora,
        expira_en=ahora + timedelta(days=DIAS_VIGENCIA_INVITACION),
    )
    db.add(invitacion)
    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=importador_id,
        usuario_id=creador_id,
        accion="invitacion_equipo",
        motivo=email,
        fecha_hora=ahora,
    ))
    db.commit()
    db.refresh(invitacion)

    from utils.email import enviar_correo

    enlace = f"{config.FRONTEND_URL}/aceptar-invitacion?token={token}"
    texto = (
        f"Te invitaron a colaborar en Zarpi. Acepta la invitación y crea tu contraseña "
        f"antes de {invitacion.expira_en:%Y-%m-%d %H:%M} UTC: {enlace}"
    )
    nombre_seguro = escape(invitacion.nombre or "Hola")
    enlace_seguro = escape(enlace, quote=True)
    html = (
        f"<p>{nombre_seguro}, te invitaron a colaborar en Zarpi.</p>"
        f'<p><a href="{enlace_seguro}">Aceptar invitación y crear contraseña</a></p>'
        f"<p>El enlace vence el {invitacion.expira_en:%Y-%m-%d %H:%M} UTC.</p>"
    )
    correo_enviado = enviar_correo(
        email,
        "Invitación para colaborar en Zarpi",
        texto,
        html,
    )
    if not correo_enviado:
        invitacion.estado = "error_envio"
        db.commit()

    return {
        "id": invitacion.id,
        "email": invitacion.email,
        "nombre": invitacion.nombre,
        "estado": invitacion.estado,
        "fecha_creacion": invitacion.fecha_creacion,
        "expira_en": invitacion.expira_en,
        "correo_enviado": correo_enviado,
    }


def aceptar_invitacion(db: Session, *, token: str, password: str, nombre: str) -> dict:
    if not password_cumple_politica(password):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La contraseña debe tener al menos 9 caracteres, una letra y un dígito.",
        )
    invitacion = db.query(InvitacionEquipoImportador).filter(
        InvitacionEquipoImportador.token_hash == hash_token(token)
    ).with_for_update().first()
    if not invitacion or invitacion.estado != "pendiente":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La invitación no es válida o ya se utilizó.")
    if invitacion.expira_en <= _ahora_utc():
        invitacion.estado = "vencida"
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La invitación venció. Pide una nueva.")
    if db.query(Usuario.id).filter(Usuario.email == invitacion.email).first():
        invitacion.estado = "revocada"
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ese correo ya tiene una cuenta en Zarpi.")

    usuario = Usuario(
        id=str(uuid4()),
        email=invitacion.email,
        password_hash=hash_password(password),
        rol="asesor",
        importador_id=invitacion.importador_id,
        nombre=nombre.strip(),
        activo=True,
        email_verificado=True,
        perfil_completo=True,
    )
    db.add(usuario)
    db.flush()
    invitacion.estado = "aceptada"
    invitacion.usuario_aceptacion_id = usuario.id
    invitacion.aceptada_en = _ahora_utc()
    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=invitacion.importador_id,
        usuario_id=usuario.id,
        accion="invitacion_aceptada",
        fecha_hora=_ahora_utc(),
    ))
    db.commit()
    return {"mensaje": "Invitación aceptada. Ya puedes iniciar sesión.", "email": usuario.email}
