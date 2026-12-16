"""Cifrado simétrico de datos sensibles en reposo (números de cuenta, documentos).

Fernet (AES-128-CBC + HMAC-SHA256) con la clave de `CLAVE_CIFRADO_DATOS`: 32
bytes en base64 url-safe, generada con
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.

Si la variable no está, la clave se deriva de SECRET_KEY: guardar una cuenta no
puede depender de un paso manual en el servidor (16 dic 2026: en producción
faltaba y «Guardar cuenta» respondía 500). Con la variable puesta se cifra con
ella y lo cifrado antes con la derivada se sigue leyendo. Perder o rotar la clave
en uso (o SECRET_KEY, si no hay variable) deja ilegibles los datos guardados.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

import config

logger = logging.getLogger("importacionesq8")


@lru_cache(maxsize=1)
def _fernet() -> MultiFernet:
    """La primera clave cifra; todas descifran."""
    semilla = (config.SECRET_KEY or "zarpi-desarrollo").encode("utf-8")
    derivada = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"cifrado-datos:" + semilla).digest()))
    clave = os.getenv("CLAVE_CIFRADO_DATOS", "").strip()
    if not clave:
        if config.APP_ENV == "production":
            logger.warning("CLAVE_CIFRADO_DATOS no está definida: los datos sensibles se cifran con una "
                           "clave derivada de SECRET_KEY. No rotes SECRET_KEY sin definirla antes.")
        return MultiFernet([derivada])
    try:
        return MultiFernet([Fernet(clave.encode()), derivada])
    except ValueError:
        logger.error("CLAVE_CIFRADO_DATOS no es una clave Fernet válida: se usa la derivada de SECRET_KEY.")
        return MultiFernet([derivada])


def cifrar(texto: str) -> str:
    return _fernet().encrypt(texto.encode("utf-8")).decode("ascii")


def descifrar(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("No se pudo descifrar el dato (clave distinta o dato alterado)") from exc
