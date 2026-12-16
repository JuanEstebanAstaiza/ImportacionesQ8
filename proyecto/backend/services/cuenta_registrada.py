"""Cuenta Registrada de una importadora: la única a la que se le paga.

Del documento (C6 Conexión): «Cuenta Registrada (banco, titular, certificación
verificada)» y el aviso del chat de que un cambio de cuenta nunca se hace por
chat. Reglas:

- La registra o cambia solo la cuenta dueña de la empresa.
- Zarpi la verifica contra la certificación bancaria del expediente: al aprobar
  el alta, o después, desde el admin. Cualquier cambio de banco, tipo, titular
  o número la deja otra vez «por verificar» y queda en la bitácora.
- El número va cifrado. Completo lo ven la empresa, el admin y el comprador de
  una operación con Conexión; en el resto, solo los últimos 4 dígitos.
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from models.importador import CuentaRegistrada
from services.eventos import registrar_evento
from utils.cifrado import cifrar, descifrar

TIPOS_CUENTA = {"ahorros": "Ahorros", "corriente": "Corriente"}


def de_empresa(db: Session, importador_id: Optional[str]) -> Optional[CuentaRegistrada]:
    if not importador_id:
        return None
    return db.query(CuentaRegistrada).filter(CuentaRegistrada.importador_id == str(importador_id)).first()


def guardar(db: Session, importador_id: str, datos: Dict, usuario: dict) -> CuentaRegistrada:
    """Crea o cambia la cuenta. No hace commit."""
    numero = "".join(ch for ch in str(datos["numero_cuenta"]) if ch not in " -.")
    if not (numero.isascii() and numero.isdigit()):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="El número de cuenta solo admite dígitos.")
    if not 6 <= len(numero) <= 20:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="El número de cuenta debe tener entre 6 y 20 dígitos.")
    banco = datos["banco"].strip()
    titular = datos["titular"].strip()
    tipo = datos["tipo_cuenta"]
    if not banco or not titular or tipo not in TIPOS_CUENTA:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Completa banco, tipo de cuenta y titular.")
    cuenta = de_empresa(db, importador_id)
    if cuenta is not None and (
        cuenta.banco == banco and cuenta.tipo_cuenta == tipo and cuenta.titular == titular
        and descifrar(cuenta.numero_cifrado) == numero
    ):
        return cuenta
    anterior = None
    if cuenta is None:
        cuenta = CuentaRegistrada(importador_id=str(importador_id))
        db.add(cuenta)
    else:
        anterior = {"banco": cuenta.banco, "tipo_cuenta": cuenta.tipo_cuenta, "ultimos_digitos": cuenta.ultimos_digitos}
    cuenta.banco = banco
    cuenta.tipo_cuenta = tipo
    cuenta.titular = titular
    cuenta.numero_cifrado = cifrar(numero)
    cuenta.ultimos_digitos = numero[-4:]
    cuenta.verificada_por = None
    cuenta.verificada_en = None
    cuenta.fecha_actualizacion = datetime.utcnow()
    registrar_evento(
        db, "cuenta_registrada_cambiada", importador_id=str(importador_id), usuario=usuario,
        datos={"anterior": anterior, "nueva": {"banco": banco, "tipo_cuenta": tipo, "ultimos_digitos": numero[-4:]}},
    )
    return cuenta


def verificar(db: Session, importador_id: str, admin: dict) -> CuentaRegistrada:
    """El admin la compara con la certificación bancaria. No hace commit."""
    cuenta = de_empresa(db, importador_id)
    if cuenta is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La empresa no tiene Cuenta Registrada.")
    cuenta.verificada_por = str(admin["user_id"])
    cuenta.verificada_en = datetime.utcnow()
    registrar_evento(
        db, "cuenta_registrada_verificada", importador_id=str(importador_id), usuario=admin,
        datos={"banco": cuenta.banco, "ultimos_digitos": cuenta.ultimos_digitos},
    )
    return cuenta


def a_dict(cuenta: Optional[CuentaRegistrada], *, completa: bool) -> Optional[Dict]:
    if cuenta is None:
        return None
    return {
        "banco": cuenta.banco,
        "tipo_cuenta": cuenta.tipo_cuenta,
        "titular": cuenta.titular,
        "ultimos_digitos": cuenta.ultimos_digitos,
        "numero_cuenta": descifrar(cuenta.numero_cifrado) if completa else None,
        "verificada": cuenta.verificada_en is not None,
        "verificada_en": cuenta.verificada_en.isoformat() if cuenta.verificada_en else None,
        "actualizada_en": cuenta.fecha_actualizacion.isoformat() if cuenta.fecha_actualizacion else None,
    }
