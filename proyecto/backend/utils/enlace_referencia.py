"""El enlace de referencia de una solicitud: un reel, un video, Alibaba o una tienda.

La importadora lo necesita para saber qué producto es, así que no se oculta como
los demás enlaces antes de la Conexión. Sí se ocultan los que sirven para
contactar: chats, acortadores y perfiles de redes.
"""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlparse

INVALIDO = "Pega el enlace completo del producto: un reel, TikTok, Alibaba o la tienda."

_DE_CONTACTO = {
    "wa.me", "whatsapp.com", "t.me", "telegram.me", "telegram.org", "m.me", "signal.me", "line.me",
    "linktr.ee", "beacons.ai", "bio.link", "linkin.bio", "bit.ly", "tinyurl.com", "cutt.ly", "t.co", "goo.gl",
}
# En las redes solo vale una publicación: un perfil es una forma de contacto.
_PUBLICACION = {
    "instagram.com": re.compile(r"^/(?:[\w.]+/)?(?:p|reel|reels|tv)/[\w-]+", re.I),
    "tiktok.com": re.compile(r"^/(?:@[\w.-]+/(?:video|photo)/\d+|t/\w+|\w{6,}/?$)", re.I),
    "facebook.com": re.compile(r"^/(?:reel/|watch|share/|marketplace/item/|[\w.]+/(?:videos|posts)/)", re.I),
    "fb.watch": re.compile(r"^/\w+"),
    "youtube.com": re.compile(r"^/(?:watch|shorts/)", re.I),
    "youtu.be": re.compile(r"^/\w+"),
    "pinterest.com": re.compile(r"^/pin/", re.I),
    "linkedin.com": re.compile(r"^/posts/", re.I),
}


def _es_de(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith(f".{dominio}")


def normalizar(texto: Optional[str]) -> Optional[str]:
    """El enlace con https://, None si viene vacío; ValueError si no es un enlace web."""
    texto = (texto or "").strip()
    if not texto:
        return None
    url = texto if re.match(r"^[a-z][a-z0-9+.-]*:", texto, re.I) else f"https://{texto}"
    try:
        partes = urlparse(url)
        host = partes.hostname or ""
    except ValueError:
        raise ValueError(INVALIDO) from None
    if (partes.scheme.lower() not in ("http", "https") or "." not in host or re.search(r"\s", url)
            or partes.username or len(url) > 500):
        raise ValueError(INVALIDO)
    return url


def se_puede_mostrar(url: Optional[str]) -> bool:
    """Si la importadora puede ver el enlace antes de la Conexión."""
    from utils.contacto_prohibido import contiene_contacto

    try:
        limpio = normalizar(url)
    except ValueError:
        return False
    if not limpio:
        return False
    partes = urlparse(limpio)
    host = partes.hostname.lower()
    if any(_es_de(host, d) for d in _DE_CONTACTO):
        return False
    for dominio, publicacion in _PUBLICACION.items():
        if _es_de(host, dominio):
            return bool(publicacion.match(partes.path))
    # Una tienda o un marketplace: vale, salvo que la dirección lleve un correo.
    return not ("@" in limpio and contiene_contacto(limpio.split("://", 1)[1].split("/", 1)[-1]))
