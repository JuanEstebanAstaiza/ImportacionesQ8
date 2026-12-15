from fastapi import APIRouter

import config
from services.documentos_legales import VERSIONES

router = APIRouter(prefix="/legal", tags=["Legal"])

# El texto completo de los documentos legales vive en el frontend
# (src/shared/legal/documentos.ts), que lo muestra sin depender de la API.
# Estos endpoints solo publican la versión vigente, un resumen y dónde leerlos.


def _documento(clave: str, titulo: str, contenido: str, ruta: str) -> dict:
    return {
        "titulo": titulo,
        "contenido": contenido,
        "version": VERSIONES[clave].numero,
        "fecha_actualizacion": VERSIONES[clave].desde,
        "url": f"{config.FRONTEND_URL.rstrip('/')}{ruta}",
    }


@router.get("/politica-tratamiento-datos")
async def politica_tratamiento_datos():
    """Versión vigente de la política de tratamiento de datos personales (Ley 1581 de 2012)."""
    return _documento(
        "data",
        "Política de Tratamiento de Datos Personales y Privacidad",
        "Qué datos personales recoge Zarpi, para qué los usa, con quién los comparte "
        "y cómo ejercer los derechos de conocer, actualizar, rectificar y suprimir "
        "conforme a la Ley 1581 de 2012.",
        "/politica-de-datos",
    )


@router.get("/terminos-condiciones")
async def terminos_condiciones():
    """Versión vigente de los términos y condiciones de uso de la plataforma."""
    return _documento(
        "terms",
        "Términos y Condiciones de Uso",
        "Zarpi es una plataforma tecnológica que conecta compradores con empresas "
        "importadoras, vendedores y maquilas. No compra, importa, fabrica ni vende "
        "la mercancía, y no recibe ni custodia su pago.",
        "/terminos",
    )


@router.get("/politica-pagos-reembolsos")
async def politica_pagos_reembolsos():
    """Versión vigente de la política de pagos, cancelaciones y reembolsos."""
    return _documento(
        "payments",
        "Política de Pagos, Cancelaciones y Reembolsos",
        "Qué cobra Zarpi, cómo se paga a través de ePayco y cuándo proceden el "
        "retracto, la reversión del pago y los reembolsos.",
        "/politica-de-pagos",
    )


@router.get("/politica-cookies")
async def politica_cookies():
    """Versión vigente de la política de cookies y almacenamiento local."""
    return _documento(
        "cookies",
        "Política de Cookies, Almacenamiento Local y Tecnologías Similares",
        "Qué guarda Zarpi en el navegador, para qué y cómo borrarlo.",
        "/politica-de-cookies",
    )
