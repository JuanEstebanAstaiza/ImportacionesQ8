"""Cambios en el equipo de una importadora: roles, desactivar y reactivar.

Siempre queda al menos un administrador activo. Desactivar cierra las sesiones
de la persona al momento y no borra nada: su trabajo en curso pasa a un
administrador y su historial se conserva.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion
from models.importador import Importador
from models.orden import Orden
from models.usuario import Usuario
from services import permisos_empresa as permisos
from services.session_service import invalidar_sesiones_usuario

MENSAJE_ULTIMO_ADMIN = "Debe quedar al menos un administrador en la empresa."
MENSAJE_SIN_ROL = "Elige al menos un rol."


def miembro(db: Session, importador_id: str, usuario_id: str) -> Usuario:
    """La persona, con la empresa bloqueada: dos cambios a la vez no dejan la empresa sin administrador."""
    db.query(Importador.id).filter(Importador.id == str(importador_id)).with_for_update().first()
    usuario = db.query(Usuario).filter(
        Usuario.id == str(usuario_id),
        Usuario.importador_id == str(importador_id),
        Usuario.rol.in_(permisos.ROLES_USUARIO_EMPRESA),
    ).populate_existing().first()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Persona del equipo no encontrada")
    return usuario


def _exigir_otro_administrador(db: Session, usuario: Usuario) -> None:
    if usuario.rol != "importador" or not usuario.activo:
        return
    if not any(u.id != usuario.id for u in permisos.administradores_de(db, usuario.importador_id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MENSAJE_ULTIMO_ADMIN)


def validar_roles(roles: Iterable[str]) -> list[str]:
    elegidos = {str(r).strip().lower() for r in roles or []}
    if not elegidos:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=MENSAJE_SIN_ROL)
    if elegidos - set(permisos.ROLES_EMPRESA):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Ese rol no existe.")
    return [r for r in permisos.ROLES_EMPRESA if r in elegidos]


def aplicar_roles(usuario: Usuario, roles: list[str]) -> None:
    """El administrador ya lo puede todo: sus otros roles no se guardan."""
    if permisos.ADMINISTRADOR in roles:
        usuario.rol = "importador"
        usuario.roles_empresa = None
    else:
        usuario.rol = "asesor"
        usuario.roles_empresa = permisos.escribir_roles(roles)


def cambiar_roles(db: Session, importador_id: str, usuario_id: str, roles: Iterable[str], actor: dict) -> Usuario:
    elegidos = validar_roles(roles)
    usuario = miembro(db, importador_id, usuario_id)
    antes = permisos.roles_de(usuario)
    if permisos.ADMINISTRADOR not in elegidos:
        _exigir_otro_administrador(db, usuario)
    aplicar_roles(usuario, elegidos)
    despues = permisos.roles_de(usuario)
    if antes != despues:
        _evento(db, "equipo_roles", usuario, actor, {"antes": antes, "despues": despues})
    return usuario


def desactivar(db: Session, importador_id: str, usuario_id: str, actor: dict) -> dict:
    usuario = miembro(db, importador_id, usuario_id)
    sin_cambios = {"cotizaciones_reasignadas": 0, "ordenes_reasignadas": 0, "conversaciones_reasignadas": 0}
    if not usuario.activo:
        return {"usuario": usuario, **sin_cambios}
    _exigir_otro_administrador(db, usuario)
    usuario.activo = False
    usuario.desactivado_en = datetime.utcnow()
    usuario.desactivado_por = str(actor["user_id"])
    invalidar_sesiones_usuario(db, usuario)
    destino = next((u for u in permisos.administradores_de(db, importador_id) if u.id != usuario.id), None)
    if destino is None:
        # La empresa no tiene administrador activo (lo desactivó Zarpi): nadie puede recibir su trabajo.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MENSAJE_ULTIMO_ADMIN)
    traspaso = traspasar_trabajo(
        db, desde_usuario_id=str(usuario.id), hacia_usuario=destino,
        motivo="la persona del equipo fue desactivada",
    )
    _evento(db, "equipo_desactivado", usuario, actor)
    return {"usuario": usuario, **traspaso}


def reactivar(db: Session, importador_id: str, usuario_id: str, actor: dict) -> Usuario:
    usuario = miembro(db, importador_id, usuario_id)
    if not usuario.activo:
        usuario.activo = True
        usuario.desactivado_en = None
        usuario.desactivado_por = None
        _evento(db, "equipo_reactivado", usuario, actor)
    return usuario


def _evento(db: Session, tipo: str, usuario: Usuario, actor: dict, datos: Optional[dict] = None) -> None:
    from services.eventos import registrar_evento

    registrar_evento(
        db, tipo, importador_id=str(usuario.importador_id), usuario=actor,
        datos={"miembro_id": str(usuario.id), "miembro": usuario.nombre or usuario.email, **(datos or {})},
    )


def traspasar_trabajo(
    db: Session,
    *,
    desde_usuario_id: str,
    hacia_usuario: Usuario,
    motivo: str,
    solo_cotizacion_id: Optional[str] = None,
) -> dict:
    """Mueve solicitudes, operaciones y conversaciones de una cuenta a otra.

    Sin esto, los avisos de una persona desactivada seguirían llegándole a ella y
    nadie en la empresa se enteraría de que el comprador escribió."""
    from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat

    hacia_id = str(hacia_usuario.id)
    hilos = db.query(ConversacionChat).filter(ConversacionChat.importador_usuario_id == desde_usuario_id)
    if solo_cotizacion_id:
        # Reasignación puntual: solo esa cotización y su conversación.
        cotizaciones = 0
        ordenes = db.query(Orden).filter(
            Orden.asesor_asignado_id == desde_usuario_id,
            Orden.cotizacion_id == solo_cotizacion_id,
        ).update({Orden.asesor_asignado_id: hacia_id}, synchronize_session=False)
        conversaciones = hilos.filter(ConversacionChat.cotizacion_id == solo_cotizacion_id).all()
    else:
        cotizaciones = db.query(Cotizacion).filter(
            Cotizacion.asesor_asignado_id == desde_usuario_id
        ).update({Cotizacion.asesor_asignado_id: hacia_id}, synchronize_session=False)
        ordenes = db.query(Orden).filter(
            Orden.asesor_asignado_id == desde_usuario_id
        ).update({Orden.asesor_asignado_id: hacia_id}, synchronize_session=False)
        conversaciones = hilos.all()

    for conversacion in conversaciones:
        conversacion.importador_usuario_id = hacia_id
        # Traza visible para el comprador: su interlocutor cambió.
        db.add(MensajeChat(
            id=str(uuid4()),
            conversacion_id=conversacion.id,
            remitente_id=hacia_id,
            contenido=f"Esta conversación fue reasignada a {hacia_usuario.nombre or hacia_usuario.email} ({motivo}).",
            tipo=TipoMensajeChat.sistema.value,
        ))

    return {
        "cotizaciones_reasignadas": int(cotizaciones or 0),
        "ordenes_reasignadas": int(ordenes or 0),
        "conversaciones_reasignadas": len(conversaciones),
    }
