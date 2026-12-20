"""Persona natural o empresa, NIT, nombre y ciudad del comprador.

El registro solo pide nombre, celular y contraseña; esto se completa una vez, al enviar la
primera solicitud, que es cuando hace falta para cotizar y facturar.
"""
from __future__ import annotations

from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.organizacion import MiembroOrganizacion, OrganizacionSolicitante, RolOrganizacion
from models.usuario import Usuario

MENSAJE_FALTAN = "Antes de enviar tu primera solicitud dinos si compras como persona o como empresa."


def exigir(usuario: Usuario) -> None:
    if usuario.faltan_datos_negocio:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MENSAJE_FALTAN)


def crear_organizacion(db: Session, usuario: Usuario, *, creditos: float = 0.0) -> OrganizacionSolicitante:
    """La empresa del comprador, con él como dueño. Sin commit."""
    org = OrganizacionSolicitante(
        id=str(uuid4()), razon_social=usuario.razon_social, nit=usuario.nit, creditos_balance=creditos,
        owner_usuario_id=usuario.id, activo=True,
    )
    db.add(org)
    db.flush()
    usuario.organizacion_id = org.id
    db.add(MiembroOrganizacion(
        id=str(uuid4()), organizacion_id=org.id, usuario_id=usuario.id, rol_org=RolOrganizacion.owner.value, activo=True,
    ))
    return org


def completar(db: Session, usuario: Usuario, datos) -> None:
    """Sin commit."""
    if not usuario.faltan_datos_negocio:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Ya tenemos estos datos. Para cambiarlos escríbenos por Soporte.")
    usuario.tipo_persona = datos.tipo_persona
    usuario.ciudad = datos.ciudad
    usuario.nombre_negocio = datos.nombre_negocio
    if datos.tipo_persona == "juridica":
        usuario.nit = datos.nit
        usuario.razon_social = datos.nombre_negocio
        if not usuario.organizacion_id:
            crear_organizacion(db, usuario)
    elif datos.numero_documento:
        usuario.tipo_documento = "CC"
        usuario.numero_documento = datos.numero_documento
