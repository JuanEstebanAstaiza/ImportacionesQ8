"""Qué puede hacer cada persona del equipo de una importadora.

La persona pertenece a una sola empresa (`usuarios.importador_id`):

- **Administrador**: `rol="importador"`. Puede todo. Puede haber varios.
- **Los demás**: `rol="asesor"` con uno o más roles en `usuarios.roles_empresa`
  (cotizador, operaciones, lectura). Varios roles suman sus permisos.

Los miembros trabajan sobre toda la empresa según su rol: la asignación de una
solicitud solo indica quién la lleva y a quién se le avisa.

Las rutas lo comprueban con `utils.dependencies.requiere("accion")`, que se apoya
en `get_current_user` y por eso relee a la persona en cada petición: quitar un
rol o desactivar a alguien vale desde la siguiente acción.
"""
from __future__ import annotations

from typing import Iterable, List, Optional, Union

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.usuario import Usuario

COTIZADOR = "cotizador"
OPERACIONES = "operaciones"
LECTURA = "lectura"
ADMINISTRADOR = "administrador"

# Roles que se guardan en `roles_empresa`. El administrador es `rol="importador"`.
ROLES_MIEMBRO = (COTIZADOR, OPERACIONES, LECTURA)
ROLES_EMPRESA = (ADMINISTRADOR,) + ROLES_MIEMBRO
# Lo que podían hacer los asesores antes de existir los roles.
ROLES_ASESOR_ANTERIOR = (COTIZADOR, OPERACIONES)

ETIQUETAS_ROL = {
    ADMINISTRADOR: "Administrador",
    COTIZADOR: "Cotizador",
    OPERACIONES: "Operaciones",
    LECTURA: "Solo lectura",
}

# Quién puede cada cosa, además del administrador.
PERMISOS = {
    "ver_solicitudes": {COTIZADOR, OPERACIONES, LECTURA},
    # Crear, editar y enviar propuestas; reclamar o rechazar solicitudes, pedir
    # aclaraciones y responder las preguntas del comprador.
    "propuestas": {COTIZADOR},
    # Confirmar (o no) la propuesta que eligió el comprador: abre la Conexión.
    "confirmar_eleccion": set(),
    # Subir etapas, fotos y documentos; confirmar o rechazar comprobantes de pago.
    "operar": {OPERACIONES},
    "chat": {COTIZADOR, OPERACIONES},
    "ver_pagos": {OPERACIONES, LECTURA},
    # Aceptar cambios de precio o alcance, o pedir anular y recrear la solicitud.
    "aceptar_cambios": set(),
    # Subir la factura y cerrar la operación.
    "cerrar": set(),
    # Mi empresa, Cuenta Registrada, comisiones, reseñas y Equipo.
    "empresa": set(),
}
ACCIONES = tuple(PERMISOS)

MENSAJE_SIN_PERMISO = "Tu rol no permite hacer esto. Pídele acceso a un administrador de tu empresa."
ROLES_USUARIO_EMPRESA = ("importador", "asesor")


def leer_roles(valor: Optional[str]) -> List[str]:
    """Los roles guardados («cotizador,operaciones»), en orden y sin valores desconocidos.

    NULL es una cuenta de equipo creada antes de los roles: conserva lo que podía hacer."""
    if valor is None:
        return list(ROLES_ASESOR_ANTERIOR)
    guardados = {r.strip() for r in valor.split(",")}
    return [r for r in ROLES_MIEMBRO if r in guardados]


def escribir_roles(roles: Iterable[str]) -> str:
    elegidos = set(roles)
    return ",".join(r for r in ROLES_MIEMBRO if r in elegidos)


def roles_de(usuario: Union[Usuario, dict, None]) -> List[str]:
    """Roles dentro de la empresa; vacío si la cuenta no es de una importadora."""
    if usuario is None:
        return []
    if isinstance(usuario, dict):
        rol, empresa, roles = usuario.get("rol"), usuario.get("importador_id"), usuario.get("roles_empresa") or []
    else:
        rol, empresa, roles = usuario.rol, usuario.importador_id, None
    if not empresa:
        return []
    if rol == "importador":
        return [ADMINISTRADOR]
    if rol != "asesor":
        return []
    return list(roles) if roles is not None else leer_roles(usuario.roles_empresa)


def es_administrador(usuario: Union[Usuario, dict, None]) -> bool:
    return ADMINISTRADOR in roles_de(usuario)


def puede(usuario: Union[Usuario, dict, None], accion: str) -> bool:
    permitidos = PERMISOS[accion]
    roles = roles_de(usuario)
    return ADMINISTRADOR in roles or any(r in permitidos for r in roles)


def permisos_de(usuario: Union[Usuario, dict, None]) -> List[str]:
    return [accion for accion in ACCIONES if puede(usuario, accion)]


def exigir(usuario: Union[Usuario, dict, None], accion: str) -> None:
    if not puede(usuario, accion):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=MENSAJE_SIN_PERMISO)


def sesion_de(usuario: Usuario) -> dict:
    """Lo mínimo de `get_current_user` para quien solo tiene el `Usuario` (WebSocket, servicios)."""
    return {
        "user_id": str(usuario.id),
        "rol": usuario.rol,
        "importador_id": usuario.importador_id,
        "roles_empresa": leer_roles(usuario.roles_empresa) if usuario.rol == "asesor" else [],
    }


# ── Personas de la empresa ───────────────────────────────────────────────────

def nombre_visible(usuario: Optional[Usuario]) -> Optional[str]:
    if usuario is None:
        return None
    return " ".join(p for p in (usuario.nombre, usuario.apellido) if p).strip() or usuario.email


def nombres_de(db: Session, importador_id: Optional[str], ids: Iterable[Optional[str]]) -> dict:
    """{id: nombre} de las personas de la empresa, para «Enviada por…» y «Subido por…».

    Solo del lado de la empresa: al comprador no se le dice quién hizo qué."""
    buscados = {str(i) for i in ids if i}
    if not buscados or not importador_id:
        return {}
    return {
        str(u.id): nombre_visible(u)
        for u in db.query(Usuario).filter(Usuario.id.in_(buscados), Usuario.importador_id == str(importador_id))
    }


def miembros_activos(db: Session, importador_id: Optional[str]) -> List[Usuario]:
    if not importador_id:
        return []
    return db.query(Usuario).filter(
        Usuario.importador_id == str(importador_id),
        Usuario.rol.in_(ROLES_USUARIO_EMPRESA),
        Usuario.activo.is_(True),
    ).order_by(Usuario.fecha_creacion.asc(), Usuario.id.asc()).all()


def cuentas_con(db: Session, importador_id: Optional[str], accion: str) -> List[Usuario]:
    """Personas activas de la empresa que pueden hacer `accion`: a quienes se les avisa."""
    return [u for u in miembros_activos(db, importador_id) if puede(u, accion)]


def administradores_de(db: Session, importador_id: Optional[str]) -> List[Usuario]:
    return [u for u in miembros_activos(db, importador_id) if u.rol == "importador"]


def cuenta_duena(db: Session, importador_id: Optional[str]) -> Optional[Usuario]:
    """La cuenta que representa a la empresa: el administrador activo más antiguo.

    Si la empresa se quedó sin administradores activos (los desactivó el equipo de
    Zarpi) devuelve el más antiguo, para no perder el contacto."""
    if not importador_id:
        return None
    return db.query(Usuario).filter(
        Usuario.importador_id == str(importador_id), Usuario.rol == "importador",
    ).order_by(Usuario.activo.desc(), Usuario.fecha_creacion.asc(), Usuario.id.asc()).first()
