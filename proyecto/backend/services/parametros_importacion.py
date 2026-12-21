"""Plazos, cupos y opciones del flujo de Importación que el admin edita sin desplegar.

Se guardan en `configuracion_plataforma` con la clave `importacion.<nombre>`; si
no existe, vale el valor por defecto de aquí (una base nueva funciona sin
sembrar nada). Cada cambio queda en `cambios_configuracion_plataforma` con el
valor anterior, el nuevo, quién y cuándo.

Un cambio aplica a lo que ocurra después: los plazos ya fijados en una
solicitud, una elección o una fracción conservan su fecha.
"""
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from models.configuracion import CambioConfiguracionPlataforma
from services import configuracion

PREFIJO = "importacion."


@dataclass(frozen=True)
class Numero:
    defecto: int
    minimo: int
    maximo: int
    etiqueta: str
    ayuda: str
    grupo: str
    sufijo: str = "días hábiles"


NUMEROS: Dict[str, Numero] = {
    "dias_revision_solicitud": Numero(
        1, 1, 10, "Revisión de una solicitud", "Plazo que Zarpi se da para revisar y publicar una solicitud nueva (se le muestra al comprador).",
        "Plazos"),
    "dias_propuestas": Numero(
        3, 1, 15, "Plazo para propuestas", "Desde que se publica la solicitud; al terminar sin propuestas pasa a «Vencida».",
        "Plazos"),
    "dias_responder_pregunta": Numero(
        1, 1, 5, "Responder una pregunta", "Tiempo de la importadora para responder una pregunta del comprador sobre su propuesta.",
        "Plazos"),
    "dias_confirmar_eleccion": Numero(
        2, 1, 10, "Confirmar la elección", "Tiempo de la importadora para confirmar cuando el comprador la elige; vencido, se cancela sola.",
        "Plazos"),
    "dias_pagar_fraccion": Numero(
        2, 1, 15, "Pagar una fracción de comisión", "Desde el pago del comprador (o la etapa, con los pagos apagados); vencida, bloquea nuevas Conexiones.",
        "Plazos"),
    "dias_revision_expediente": Numero(
        5, 1, 20, "Revisar el expediente de una importadora", "Plazo que se le muestra a la importadora mientras el equipo revisa su alta.",
        "Plazos"),
    "dias_cierre_sin_eleccion": Numero(
        5, 1, 30, "Cierre sin elección", "Días después del plazo de propuestas sin que el comprador elija; se le avisa un día antes y la solicitud queda «Cerrada sin elección».",
        "Plazos"),
    "dias_confirmar_recibido": Numero(
        5, 1, 15, "Confirmar el recibido", "Desde «Entregado»: el comprador confirma que lo recibió completo o reporta una novedad; sin respuesta se confirma solo.",
        "Plazos"),
    "dias_objetar_fotos": Numero(
        2, 1, 10, "Revisar las fotos del lote", "Desde que la importadora las sube antes del despacho: el comprador dice si algo no se ve como la propuesta. No tiene que aprobarlas.",
        "Plazos", "días calendario"),
    "abiertas_por_comprador": Numero(
        2, 1, 10, "Solicitudes abiertas en curso por comprador", "Cuántas solicitudes abiertas puede tener a la vez un comprador.",
        "Cupos", "solicitudes"),
    "propuestas_por_abierta": Numero(
        2, 1, 10, "Propuestas por solicitud abierta", "Cupos de propuesta: una propuesta ocupa cupo al enviarse completa.",
        "Cupos", "propuestas"),
    "rotacion_fallos": Numero(
        3, 2, 10, "Elecciones sin confirmar para salir de la rotación", "Al llegar a este número en la ventana, la importadora queda fuera de la rotación; un fallo antes recibe aviso.",
        "Rotación", "elecciones"),
    "rotacion_meses": Numero(
        12, 1, 24, "Ventana de la rotación", "Meses hacia atrás en que se cuentan las elecciones sin confirmar.",
        "Rotación", "meses"),
    "rotacion_dias_fuera": Numero(
        30, 1, 180, "Tiempo fuera de la rotación", "Días calendario que la importadora queda sin recibir solicitudes abiertas.",
        "Rotación", "días"),
}

# Opciones de «¿Dónde lo recibes?» en la nueva solicitud. El documento las deja por
# confirmar con comercio exterior: estas son un punto de partida editable.
LISTAS: Dict[str, Dict[str, Any]] = {
    "lugares_recepcion": {
        "defecto": [
            "Bodega o local comercial",
            "Oficina",
            "Domicilio",
            "Lo recojo en la bodega de la importadora",
        ],
        "etiqueta": "Opciones de «¿Dónde lo recibes?»",
        "ayuda": "Las que el comprador elige al crear la solicitud.",
        "max_items": 12,
        "max_largo": 80,
    },
}


# Interruptores. `cerrar_cupo_al_elegir` es la decisión J del documento, aún abierta:
# apagado, la solicitud sigue recibiendo propuestas hasta llenar el cupo aunque el
# comprador ya haya elegido una.
SINO: Dict[str, Dict[str, Any]] = {
    "cerrar_cupo_al_elegir": {
        "defecto": False,
        "etiqueta": "Cerrar el cupo libre al elegir",
        "ayuda": "Encendido: cuando el comprador elige una propuesta, la solicitud abierta deja de recibir propuestas aunque quede cupo.",
        "grupo": "Cupos",
    },
}


class ParametroInvalido(ValueError):
    pass


def numero(db: Session, clave: str) -> int:
    meta = NUMEROS[clave]
    valor = configuracion.obtener(db, PREFIJO + clave)
    try:
        entero = int(valor) if valor is not None else meta.defecto
    except (TypeError, ValueError):
        return meta.defecto
    return min(meta.maximo, max(meta.minimo, entero))


def sino(db: Session, clave: str) -> bool:
    valor = configuracion.obtener(db, PREFIJO + clave)
    if valor is None:
        return bool(SINO[clave]["defecto"])
    return str(valor).strip().lower() in ("1", "true", "si", "sí")


def lista(db: Session, clave: str) -> List[str]:
    meta = LISTAS[clave]
    valor = configuracion.obtener(db, PREFIJO + clave)
    if valor:
        try:
            datos = json.loads(valor)
            if isinstance(datos, list) and all(isinstance(x, str) for x in datos) and datos:
                return datos
        except ValueError:
            pass
    return list(meta["defecto"])


def todos(db: Session) -> Dict[str, Any]:
    return {
        **{clave: numero(db, clave) for clave in NUMEROS},
        **{clave: lista(db, clave) for clave in LISTAS},
        **{clave: sino(db, clave) for clave in SINO},
    }


def descripcion() -> Dict[str, Any]:
    """Etiquetas, ayudas y rangos: el admin los muestra tal cual y el servidor valida con ellos."""
    return {
        "numeros": [
            {"clave": c, "etiqueta": m.etiqueta, "ayuda": m.ayuda, "grupo": m.grupo, "sufijo": m.sufijo,
             "min": m.minimo, "max": m.maximo, "defecto": m.defecto}
            for c, m in NUMEROS.items()
        ],
        "listas": [
            {"clave": c, "etiqueta": m["etiqueta"], "ayuda": m["ayuda"], "max_items": m["max_items"],
             "max_largo": m["max_largo"], "defecto": m["defecto"]}
            for c, m in LISTAS.items()
        ],
        "sino": [
            {"clave": c, "etiqueta": m["etiqueta"], "ayuda": m["ayuda"], "grupo": m["grupo"], "defecto": m["defecto"]}
            for c, m in SINO.items()
        ],
    }


def _limpiar_lista(clave: str, valor: Any) -> List[str]:
    meta = LISTAS[clave]
    if not isinstance(valor, list):
        raise ParametroInvalido(f"«{meta['etiqueta']}» debe ser una lista.")
    limpia: List[str] = []
    for item in valor:
        texto = str(item or "").strip()
        if not texto:
            continue
        if len(texto) > meta["max_largo"]:
            raise ParametroInvalido(f"Cada opción de «{meta['etiqueta']}» admite hasta {meta['max_largo']} caracteres.")
        if texto.lower() not in {x.lower() for x in limpia}:
            limpia.append(texto)
    if not limpia:
        raise ParametroInvalido(f"«{meta['etiqueta']}» no puede quedar vacía.")
    if len(limpia) > meta["max_items"]:
        raise ParametroInvalido(f"«{meta['etiqueta']}» admite hasta {meta['max_items']} opciones.")
    return limpia


def guardar(db: Session, cambios: Dict[str, Any], usuario_id: str) -> Dict[str, Any]:
    """Valida todo antes de escribir: o se guardan todos los cambios o ninguno."""
    nuevos: Dict[str, str] = {}
    anteriores: Dict[str, str] = {}
    for clave, valor in cambios.items():
        if clave in NUMEROS:
            meta = NUMEROS[clave]
            if isinstance(valor, bool) or not isinstance(valor, int):
                raise ParametroInvalido(f"«{meta.etiqueta}» debe ser un número entero.")
            if not meta.minimo <= valor <= meta.maximo:
                raise ParametroInvalido(f"«{meta.etiqueta}» va de {meta.minimo} a {meta.maximo}.")
            anterior, nuevo = str(numero(db, clave)), str(valor)
        elif clave in LISTAS:
            anterior = json.dumps(lista(db, clave), ensure_ascii=False)
            nuevo = json.dumps(_limpiar_lista(clave, valor), ensure_ascii=False)
        elif clave in SINO:
            if not isinstance(valor, bool):
                raise ParametroInvalido(f"«{SINO[clave]['etiqueta']}» debe ser sí o no.")
            anterior, nuevo = ("1" if sino(db, clave) else "0"), ("1" if valor else "0")
        else:
            raise ParametroInvalido(f"No existe el parámetro «{clave}».")
        if anterior != nuevo:
            nuevos[clave], anteriores[clave] = nuevo, anterior
    for clave, nuevo in nuevos.items():
        configuracion.guardar(db, PREFIJO + clave, nuevo, usuario_id)
        db.add(CambioConfiguracionPlataforma(
            id=str(uuid4()), clave=PREFIJO + clave, valor_anterior=anteriores[clave], valor_nuevo=nuevo,
            usuario_id=str(usuario_id),
        ))
    return todos(db)


def historial(db: Session, limite: int = 30) -> List[Dict[str, Optional[str]]]:
    from models.usuario import Usuario

    filas = (
        db.query(CambioConfiguracionPlataforma, Usuario.nombre)
        .outerjoin(Usuario, Usuario.id == CambioConfiguracionPlataforma.usuario_id)
        .filter(CambioConfiguracionPlataforma.clave.like(PREFIJO + "%"))
        .order_by(CambioConfiguracionPlataforma.fecha.desc())
        .limit(limite)
        .all()
    )
    return [
        {"clave": c.clave[len(PREFIJO):], "anterior": c.valor_anterior, "nuevo": c.valor_nuevo,
         "autor": nombre, "fecha": c.fecha.isoformat() if c.fecha else None}
        for c, nombre in filas
    ]
