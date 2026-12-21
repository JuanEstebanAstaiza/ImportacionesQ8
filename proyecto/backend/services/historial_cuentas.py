"""Quién cambió una cuenta bancaria, cuándo, desde dónde y por qué (models/historial_cuenta.py)."""
from __future__ import annotations

from typing import Optional

from fastapi import Request
from sqlalchemy.orm import Session

from models.historial_cuenta import HistorialCuenta
from models.usuario import Usuario

_NAVEGADORES = (("Edg/", "Edge"), ("OPR/", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox/", "Firefox"),
                ("Chrome/", "Chrome"), ("CriOS", "Chrome"), ("Safari/", "Safari"))
_SISTEMAS = (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows"),
             ("Mac OS", "Mac"), ("Linux", "Linux"))


def origen(request: Optional[Request]) -> dict:
    """Desde dónde se hizo: IP y navegador."""
    if request is None:
        return {"ip": None, "dispositivo": None}
    agente = request.headers.get("user-agent", "")
    partes = [next((nombre for marca, nombre in pares if marca in agente), None) for pares in (_NAVEGADORES, _SISTEMAS)]
    return {
        "ip": request.client.host if request.client else None,
        "dispositivo": " · ".join(p for p in partes if p) or None,
    }


def nombre_de(usuario: Optional[Usuario]) -> str:
    if usuario is None:
        return "Zarpi"
    return " ".join(x for x in (usuario.nombre, usuario.apellido) if x) or usuario.email


def anotar(db: Session, accion: str, *, quien: str, importador_id: Optional[str] = None, usuario_id: Optional[str] = None,
           cuenta_id: Optional[str] = None, antes: Optional[str] = None, despues: Optional[str] = None,
           nota: Optional[str] = None, desde: Optional[dict] = None) -> None:
    """No hace commit."""
    db.add(HistorialCuenta(
        importador_id=importador_id, cuenta_id=cuenta_id, accion=accion, usuario_id=usuario_id, quien=quien[:200],
        antes=antes, despues=despues, nota=(nota or "").strip() or None, **(desde or {})))


def listar(db: Session, importador_id: Optional[str]) -> list[dict]:
    """El de una importadora o, con None, el de la cuenta de Zarpi."""
    filas = db.query(HistorialCuenta)
    filas = filas.filter(HistorialCuenta.importador_id == importador_id) if importador_id \
        else filas.filter(HistorialCuenta.importador_id.is_(None))
    return [
        {"id": f.id, "accion": f.accion, "quien": f.quien, "antes": f.antes, "despues": f.despues, "nota": f.nota,
         "ip": f.ip, "dispositivo": f.dispositivo, "fecha": f.fecha.isoformat() + "Z"}
        for f in filas.order_by(HistorialCuenta.fecha.desc(), HistorialCuenta.id).limit(200)
    ]
