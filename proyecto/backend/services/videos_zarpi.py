"""Videos de Zarpi: un espacio por lugar, con versión 9:16 (celular) y 16:9 (computador).

Los archivos viven en YouTube, Vimeo o Bunny. El reproductor se arma aquí con el identificador
validado del enlace, así nunca se incrusta una página cualquiera.
"""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import parse_qs, urlparse

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.usuario import Usuario
from models.video_zarpi import VideoZarpi
from services import enlaces_video

# lugar -> (nombre en el admin, dónde se ve, si lleva botón, título inicial, pie, botón)
LUGARES: dict[str, tuple] = {
    "inicio": ("Inicio", "Inicio público, en «Cómo funciona»", True,
               "Importar de China es más fácil", "Juan Pablo, fundador de Zarpi · 30 s", "Cotiza gratis"),
    "importadoras": ("Para importadoras", "Página pública /importadoras", True,
                     "Cómo registrar tu empresa", "Cómo registrar tu empresa · 30 s", "Registrar mi empresa"),
    "panel_comprador": ("Cómo usar Zarpi", "Panel del comprador, hasta su primera solicitud, y en «Ver cómo»", False,
                        "Cómo usar Zarpi", "Pide tu primera cotización paso a paso.", None),
    "dashboard_importadora": ("Primeros pasos", "Panel y Expediente de la importadora, mientras le falten documentos", False,
                              "Primeros pasos en Zarpi",
                              "Cómo registrar tu empresa y completar el expediente · 30 s", None),
    "operar_importadora": ("Cómo cotizar y operar", "Panel de la importadora ya aprobada y su pantalla de Solicitudes", False,
                           "Cómo cotizar y operar", "Responde solicitudes y lleva la operación · 30 s", None),
}

HOSTS_VIMEO = {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}
HOSTS_BUNNY = {"iframe.mediadelivery.net", "player.mediadelivery.net", "video.bunnycdn.com"}
RE_VIMEO = re.compile(r"^/(?:video/|channels/[\w-]+/)?(\d{6,12})(?:/([0-9a-f]{6,20}))?/?$")
RE_BUNNY = re.compile(r"^/(?:embed|play)/(\d{1,10})/([0-9a-f-]{36})/?$", re.I)
INVALIDO = "Pega el enlace de un video de YouTube, Vimeo o Bunny."


def reproductor(url: Optional[str]) -> Optional[dict]:
    """{proveedor, embed_url, portada} de un enlace; ValueError si no es de un video admitido."""
    if not url:
        return None
    partes = urlparse(url if re.match(r"^https?://", url, re.I) else f"https://{url}")
    host = (partes.hostname or "").lower()
    if host in enlaces_video.HOSTS_YOUTUBE or host in ("www.youtube-nocookie.com", "youtube-nocookie.com"):
        normal = partes.geturl().replace("youtube-nocookie.com", "youtube.com", 1)
        try:
            id_video = enlaces_video.normalizar(normal).id_video
        except enlaces_video.EnlaceInvalido as exc:
            raise ValueError(str(exc)) from exc
        return {
            "proveedor": "youtube",
            "embed_url": f"https://www.youtube-nocookie.com/embed/{id_video}"
                         "?autoplay=1&playsinline=1&rel=0&enablejsapi=1&cc_load_policy=1&hl=es",
            "portada": f"https://i.ytimg.com/vi/{id_video}/hqdefault.jpg",
        }
    if host in HOSTS_VIMEO:
        m = RE_VIMEO.match(partes.path)
        if m:
            privado = m.group(2) or (parse_qs(partes.query).get("h") or [""])[0]
            sello = f"h={privado}&" if re.fullmatch(r"[0-9a-f]{6,20}", privado or "") else ""
            return {"proveedor": "vimeo", "portada": None,
                    "embed_url": f"https://player.vimeo.com/video/{m.group(1)}?{sello}autoplay=1&playsinline=1&dnt=1"}
    if host in HOSTS_BUNNY:
        m = RE_BUNNY.match(partes.path)
        if m:
            return {"proveedor": "bunny", "portada": None,
                    "embed_url": f"https://iframe.mediadelivery.net/embed/{m.group(1)}/{m.group(2).lower()}?autoplay=true"}
    raise ValueError(INVALIDO)


def _encuadre(url: Optional[str], portada: Optional[str]) -> Optional[dict]:
    try:
        datos = reproductor(url)
    except ValueError:
        return None
    return {**datos, "portada": portada or datos["portada"]} if datos else None


def _publico(video: VideoZarpi) -> dict:
    return {
        "titulo": video.titulo, "pie": video.pie, "boton_texto": video.boton_texto,
        "vertical": _encuadre(video.url_vertical, video.portada_vertical),
        "horizontal": _encuadre(video.url_horizontal, video.portada_horizontal),
    }


def publicos(db: Session) -> dict[str, dict]:
    """Lo que se ve: los lugares encendidos que tienen al menos un video."""
    filas = db.query(VideoZarpi).filter(VideoZarpi.activo.is_(True), VideoZarpi.lugar.in_(LUGARES)).all()
    videos = {fila.lugar: _publico(fila) for fila in filas}
    return {lugar: v for lugar, v in videos.items() if v["vertical"] or v["horizontal"]}


def _inicial(lugar: str) -> VideoZarpi:
    _, _, _, titulo, pie, boton = LUGARES[lugar]
    return VideoZarpi(lugar=lugar, titulo=titulo, pie=pie, boton_texto=boton, activo=False)


def _admin(video: VideoZarpi, autor: Optional[str]) -> dict:
    nombre, donde, con_boton, *_ = LUGARES[video.lugar]
    return {
        "lugar": video.lugar, "nombre": nombre, "donde": donde, "con_boton": con_boton,
        "url_vertical": video.url_vertical, "url_horizontal": video.url_horizontal,
        "portada_vertical": video.portada_vertical, "portada_horizontal": video.portada_horizontal,
        "titulo": video.titulo, "pie": video.pie, "boton_texto": video.boton_texto, "activo": bool(video.activo),
        "actualizado_por": autor, "fecha_actualizacion": video.fecha_actualizacion, "vista": _publico(video),
    }


def panel(db: Session) -> list[dict]:
    filas = {v.lugar: (v, nombre or email) for v, nombre, email in db.query(
        VideoZarpi, Usuario.nombre, Usuario.email).outerjoin(Usuario, Usuario.id == VideoZarpi.actualizado_por)}
    return [_admin(*filas.get(lugar, (_inicial(lugar), None))) for lugar in LUGARES]


def guardar(db: Session, lugar: str, datos: dict, usuario_id: str) -> list[dict]:
    if lugar not in LUGARES:
        raise HTTPException(status_code=404, detail="Ese lugar no existe.")
    for campo, formato in (("url_vertical", "celular"), ("url_horizontal", "computador")):
        try:
            reproductor(datos[campo])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Video para {formato}: {exc}") from exc
    if datos["activo"] and not (datos["url_vertical"] or datos["url_horizontal"]):
        raise HTTPException(status_code=400, detail="Pega el enlace del video antes de mostrarlo.")
    video = db.get(VideoZarpi, lugar)
    if video is None:
        video = _inicial(lugar)
        db.add(video)
    for campo, valor in datos.items():
        setattr(video, campo, valor)
    video.actualizado_por = usuario_id
    db.commit()
    return panel(db)


def es_portada(db: Session, archivo_id: str) -> bool:
    """La portada de un video encendido la ve cualquier visitante."""
    patron = f"%/{archivo_id}/%"
    return db.query(VideoZarpi.lugar).filter(
        VideoZarpi.activo.is_(True),
        VideoZarpi.portada_vertical.like(patron) | VideoZarpi.portada_horizontal.like(patron),
    ).first() is not None
