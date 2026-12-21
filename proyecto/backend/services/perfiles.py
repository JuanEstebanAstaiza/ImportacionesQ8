"""Un correo, hasta dos perfiles: comprador y empresa.

Cada perfil es su propia fila de `usuarios` (mismo correo y misma contraseña, otro rol). Así lo
de cada uno —solicitudes, chats, avisos, permisos— queda separado sin tocar el resto de la app.
Las cuentas del equipo de Zarpi y las de maquila tienen un solo perfil.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.usuario import Usuario

COMPRADOR = "comprador"
EMPRESA = "empresa"
COMBINABLES = (COMPRADOR, EMPRESA)


def cuentas(db: Session, email: str) -> List[Usuario]:
    # En minúsculas también: MySQL no distingue, pero así no depende de la base ni pierde el índice.
    limpio = (email or "").strip()
    return db.query(Usuario).filter(Usuario.email.in_({limpio, limpio.lower()})).order_by(Usuario.perfil).all()


def cuenta(db: Session, email: str, perfil: str) -> Optional[Usuario]:
    """La cuenta de ese correo con ese perfil; si no la hay, la que tenga (para decir por qué no sirve)."""
    todas = cuentas(db, email)
    return next((u for u in todas if u.perfil == perfil), todas[0] if todas else None)


def preferida(candidatas: List[Usuario]) -> Optional[Usuario]:
    """Con cuál se entra: la activa que pidió recordar o, si no, la última que usó."""
    if not candidatas:
        return None
    return max(candidatas, key=lambda u: (bool(u.activo), bool(u.recordar_perfil), u.ultimo_login_at or datetime.min))


def hermanas(db: Session, usuario: Usuario) -> List[Usuario]:
    """Los perfiles con los que esta persona puede entrar, el suyo incluido."""
    if usuario.perfil not in COMBINABLES:
        return [usuario]
    return [u for u in cuentas(db, usuario.email)
            if u.perfil in COMBINABLES and u.activo and (u.email_verificado or u.id == usuario.id)]


def resumen(db: Session, usuario: Usuario) -> List[dict]:
    from models.importador import Importador

    filas = []
    for u in hermanas(db, usuario):
        empresa = None
        if u.perfil == EMPRESA and u.importador_id:
            fila = db.query(Importador.nombre_empresa).filter(Importador.id == u.importador_id).first()
            empresa = fila[0] if fila else None
        filas.append({"perfil": u.perfil, "empresa": empresa, "actual": u.id == usuario.id})
    return filas


def debe_elegir(db: Session, usuario: Usuario) -> bool:
    todas = hermanas(db, usuario)
    return len(todas) > 1 and not any(u.recordar_perfil for u in todas)


def cambiar(db: Session, usuario: Usuario, perfil: str, *, recordar: Optional[bool] = None) -> Usuario:
    """La cuenta del otro perfil. `recordar` None: no toca lo elegido antes. Sin commit."""
    todas = hermanas(db, usuario)
    destino = next((u for u in todas if u.perfil == perfil), None)
    if destino is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tu correo no tiene ese perfil")
    recordaba = any(u.recordar_perfil for u in todas)
    for u in todas:
        u.recordar_perfil = u is destino and (recordaba if recordar is None else recordar)
    return destino


def agregar_comprador(db: Session, usuario: Usuario) -> Usuario:
    """Quien ya entra con su empresa también puede comprar, con el mismo correo. Sin commit."""
    if usuario.perfil != EMPRESA:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tu cuenta ya es de comprador")
    if any(u.perfil == COMPRADOR for u in cuentas(db, usuario.email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Tu correo ya tiene perfil de comprador")
    nueva = Usuario(
        id=str(uuid4()), email=usuario.email, password_hash=usuario.password_hash, google_sub=usuario.google_sub,
        rol="solicitante", nombre=usuario.nombre, apellido=usuario.apellido, telefono=usuario.telefono,
        indicativo_pais_telefono=usuario.indicativo_pais_telefono, whatsapp=usuario.whatsapp, foto_url=usuario.foto_url,
        acepto_politica_datos=True, fecha_aceptacion_politica=datetime.utcnow(),
        activo=True, email_verificado=True, perfil_completo=True, es_prueba=usuario.cuenta_prueba,
    )
    db.add(nueva)
    db.flush()
    return nueva


def fijar_contrasena(db: Session, usuario: Usuario, password_hash: str) -> None:
    """La contraseña es del correo: cambia en todos sus perfiles y cierra sus sesiones. Sin commit."""
    from services.session_service import invalidar_sesiones_usuario

    grupo = [u for u in cuentas(db, usuario.email) if u.perfil in COMBINABLES] if usuario.perfil in COMBINABLES else []
    for u in grupo or [usuario]:
        u.password_hash = password_hash
        invalidar_sesiones_usuario(db, u)
