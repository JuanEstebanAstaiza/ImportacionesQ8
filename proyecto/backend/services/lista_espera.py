"""Lista de espera de apertura.

Con Admin › Módulos › Registro público apagado, quien se registra crea su cuenta,
entra y navega, pero queda en la lista de espera: no publica solicitudes hasta
que el registro se abra (se liberan todas) o el equipo lo deje entrar antes.
"""
from __future__ import annotations

from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.usuario import Usuario

MENSAJE_EN_ESPERA = (
    "Tu cuenta está en la lista de espera de apertura. Te avisaremos por correo cuando "
    "puedas publicar solicitudes."
)

_TITULO_LIBERADA = "Ya puedes publicar solicitudes"
_MENSAJE_LIBERADA = (
    "Tu cuenta salió de la lista de espera. Ya puedes publicar tu primera solicitud de importación."
)


def exigir_fuera_de_espera(usuario: Usuario) -> None:
    if getattr(usuario, "en_lista_espera", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_EN_ESPERA)


def _avisar(db: Session, usuario_id: str) -> None:
    from services.notificacion_service import notificar

    notificar(
        db,
        usuario_id=usuario_id,
        tipo="sistema",
        titulo=_TITULO_LIBERADA,
        mensaje=_MENSAJE_LIBERADA,
        enlace_relativo="/",
        whatsapp=False,
    )


def dejar_entrar(db: Session, usuario: Usuario) -> bool:
    """Saca una cuenta de la lista y le avisa. Devuelve False si no estaba en ella."""
    if not usuario.en_lista_espera:
        return False
    usuario.en_lista_espera = False
    db.flush()
    _avisar(db, str(usuario.id))
    return True


def liberar_todas(db: Session) -> int:
    """Al abrir el registro, todas las cuentas que esperaban quedan habilitadas."""
    ids: List[str] = [
        str(fila[0])
        for fila in db.query(Usuario.id).filter(Usuario.en_lista_espera.is_(True)).all()
    ]
    if not ids:
        return 0
    db.query(Usuario).filter(Usuario.id.in_(ids)).update(
        {Usuario.en_lista_espera: False}, synchronize_session=False
    )
    db.flush()
    for usuario_id in ids:
        _avisar(db, usuario_id)
    return len(ids)
