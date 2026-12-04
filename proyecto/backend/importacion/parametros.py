"""Parámetros del flujo de Importación, editables desde el panel admin.

Los valores por defecto son las recomendaciones del documento «Flujos en
pantallas»; lo marcado «Por confirmar» queda aquí para que el equipo lo cambie
sin redesplegar. Se guardan en `configuracion_plataforma` con el prefijo
`importacion.`.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from services import configuracion

PREFIJO = "importacion."

# nombre → (por defecto, mínimo, máximo, descripción)
NUMERICOS: Dict[str, tuple] = {
    "propuestas_abierta": (2, 1, 10, "Propuestas que recibe una solicitud abierta (A)"),
    "max_solicitudes_en_curso": (2, 0, 20, "Solicitudes en curso por comprador; 0 = sin límite (AH)"),
    "dias_propuestas": (3, 1, 15, "Días hábiles para recibir propuestas desde la publicación"),
    "dias_revision": (1, 1, 10, "Días hábiles del equipo para revisar una solicitud (H)"),
    "dias_confirmar": (2, 1, 10, "Días hábiles de la importadora para confirmar una elección"),
    "dias_respuesta": (1, 1, 5, "Días hábiles para responder una aclaración o pregunta"),
    "dias_acuse_dirigida": (1, 1, 5, "Días hábiles para acusar recibo de una dirigida"),
    "sin_confirmar_max": (3, 1, 10, "Elecciones sin confirmar en 12 meses que sacan de la rotación"),
    "dias_fuera_rotacion": (30, 1, 180, "Días fuera de la rotación"),
    "dias_reporte_faltantes_min": (3, 1, 30, "Mínimo de días hábiles para reportar faltantes"),
}

LUGARES_RECEPCION_POR_DEFECTO = [
    "Bodega propia",
    "Local comercial",
    "Oficina",
    "Vivienda",
    "Recojo en la bodega de la importadora",
]


def numero(db: Session, nombre: str) -> int:
    defecto, minimo, maximo, _ = NUMERICOS[nombre]
    valor = configuracion.obtener(db, PREFIJO + nombre)
    try:
        entero = int(valor) if valor is not None else defecto
    except (TypeError, ValueError):
        entero = defecto
    return max(minimo, min(maximo, entero))


def lugares_recepcion(db: Session) -> List[str]:
    valor = configuracion.obtener(db, PREFIJO + "lugares_recepcion")
    if valor:
        try:
            lista = [str(x).strip() for x in json.loads(valor) if str(x).strip()]
            if lista:
                return lista
        except (TypeError, ValueError):
            pass
    return list(LUGARES_RECEPCION_POR_DEFECTO)


def todos(db: Session) -> Dict[str, Any]:
    return {
        "numericos": {
            nombre: {"valor": numero(db, nombre), "minimo": d[1], "maximo": d[2], "descripcion": d[3]}
            for nombre, d in NUMERICOS.items()
        },
        "lugares_recepcion": lugares_recepcion(db),
    }


def guardar(db: Session, cambios: Dict[str, Any], usuario_id: str) -> None:
    for nombre, valor in cambios.items():
        if nombre == "lugares_recepcion":
            lista = [str(x).strip()[:60] for x in (valor or []) if str(x).strip()]
            if not lista:
                raise ValueError("Deja al menos un lugar de recepción")
            configuracion.guardar(db, PREFIJO + nombre, json.dumps(lista, ensure_ascii=False), usuario_id)
            continue
        if nombre not in NUMERICOS:
            raise ValueError(f"Parámetro desconocido: {nombre}")
        _, minimo, maximo, descripcion = NUMERICOS[nombre]
        entero = int(valor)
        if not minimo <= entero <= maximo:
            raise ValueError(f"{descripcion}: entre {minimo} y {maximo}")
        configuracion.guardar(db, PREFIJO + nombre, str(entero), usuario_id)
