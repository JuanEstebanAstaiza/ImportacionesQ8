"""Filtro de datos de contacto antes de la Conexión.

Hasta que la importadora confirma la elección (la Conexión), comprador e
importadora solo se comunican por la plataforma (contrato, cl. 7.5 y 11.3 b).
Todo texto libre que cruza de un lado al otro antes de ese momento (la
descripción de la solicitud, las aclaraciones, las preguntas sobre una
propuesta) pasa por aquí: se detectan teléfonos, correos, enlaces y redes, y
se reemplazan por un aviso.

`advertencia_cuenta_bancaria` no oculta nada: detecta el patrón del fraude de
«cambié de cuenta, consígname aquí» en el chat ya abierto, para mostrar la
advertencia de pagar solo a la Cuenta Registrada.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

OCULTO = "[dato de contacto oculto]"

_CORREO = re.compile(
    r"[\w.+-]+(?:@|\s*(?:\(at\)|\[at\]|\barroba\b)\s*)[\w-]+(?:\s*(?:\.|\bpunto\b)\s*[a-z]{2,})+",
    re.IGNORECASE,
)
_ENLACE = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|\b(?:wa\.me|t\.me|bit\.ly|linktr\.ee)/\S*"
    r"|\b[\w-]+(?:\.[\w-]+)*\.(?:com|co|net|org|io|shop|store|me|app|info|biz|online|site|link|ly)(?:\.co)?(?:/\S*)?\b",
    re.IGNORECASE,
)
_USUARIO_RED = re.compile(r"(?<![\w@])@[a-z0-9_.]{3,}", re.IGNORECASE)
_RED = re.compile(
    r"\b(?:whats?app|wasap|wpp|telegram|instagram|insta|facebook|tik\s?tok|signal|messenger|linkedin)\b",
    re.IGNORECASE,
)
# Secuencias de dígitos con separadores comunes (espacios, guiones, puntos, paréntesis).
_DIGITOS = re.compile(r"\+?\d[\d\s().\-]{5,}\d")
_MILES = re.compile(r"^\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?$")
_NUMEROS_EN_LETRAS = {
    "cero": "0", "uno": "1", "una": "1", "dos": "2", "tres": "3", "cuatro": "4",
    "cinco": "5", "seis": "6", "siete": "7", "ocho": "8", "nueve": "9",
}
_PALABRA = re.compile(r"[a-záéíóúñ]+|\d+", re.IGNORECASE)


@dataclass
class ResultadoFiltro:
    texto: str
    hallazgos: List[Dict[str, str]] = field(default_factory=list)

    @property
    def encontro(self) -> bool:
        return bool(self.hallazgos)


_UNIDAD_SIGUIENTE = re.compile(
    r"\s*(?:pesos|cop|usd|d[oó]lares|unidades|und|uds|piezas|pares|kg|kilos|gramos|g|mts?|metros|cm|mm|m3|cajas)\b",
    re.IGNORECASE,
)


def _es_telefono(fragmento: str, texto: str, inicio: int) -> bool:
    digitos = re.sub(r"\D", "", fragmento)
    if len(digitos) < 7:
        return False
    limpio = fragmento.strip()
    previo = texto[max(0, inicio - 3):inicio]
    # Precios y cantidades: separador de miles (1.200.000), signo $ o unidad detrás.
    if _MILES.match(limpio) or "$" in previo or _UNIDAD_SIGUIENTE.match(texto, inicio + len(fragmento)):
        return False
    if len(digitos) >= 10:
        return True
    # 7 a 9 dígitos sin formato de miles: fijo local o número partido.
    return not re.fullmatch(r"\d+", limpio) or len(digitos) in (7, 8)


def _telefonos_en_letras(texto: str) -> List[tuple]:
    """Rangos (inicio, fin) de 7 o más dígitos escritos seguidos, en letras o mezclados."""
    rangos = []
    racha: List[re.Match] = []
    cuenta = 0

    def cerrar():
        if racha and cuenta >= 7 and any(not m.group().isdigit() for m in racha):
            rangos.append((racha[0].start(), racha[-1].end()))

    for match in _PALABRA.finditer(texto):
        palabra = match.group().lower()
        if palabra in _NUMEROS_EN_LETRAS or palabra.isdigit():
            racha.append(match)
            cuenta += 1 if palabra in _NUMEROS_EN_LETRAS else len(palabra)
            continue
        cerrar()
        racha, cuenta = [], 0
    cerrar()
    return rangos


def filtrar(texto: Optional[str]) -> ResultadoFiltro:
    """Devuelve el texto con los datos de contacto reemplazados por `OCULTO` y
    la lista de lo encontrado (tipo y valor original), para el equipo de Zarpi."""
    if not texto:
        return ResultadoFiltro(texto or "")

    rangos: List[tuple] = []

    def marcar(tipo: str, inicio: int, fin: int):
        for a, b, _ in rangos:
            if inicio < b and fin > a:
                return
        rangos.append((inicio, fin, tipo))

    for m in _CORREO.finditer(texto):
        marcar("correo", m.start(), m.end())
    for m in _ENLACE.finditer(texto):
        marcar("enlace", m.start(), m.end())
    for m in _USUARIO_RED.finditer(texto):
        marcar("red", m.start(), m.end())
    for m in _DIGITOS.finditer(texto):
        if _es_telefono(m.group(), texto, m.start()):
            marcar("telefono", m.start(), m.end())
    for inicio, fin in _telefonos_en_letras(texto):
        marcar("telefono", inicio, fin)
    for m in _RED.finditer(texto):
        marcar("red", m.start(), m.end())

    if not rangos:
        return ResultadoFiltro(texto)

    rangos.sort()
    partes, hallazgos, cursor = [], [], 0
    for inicio, fin, tipo in rangos:
        partes.append(texto[cursor:inicio])
        partes.append(OCULTO)
        hallazgos.append({"tipo": tipo, "valor": texto[inicio:fin].strip()})
        cursor = fin
    partes.append(texto[cursor:])
    return ResultadoFiltro("".join(partes), hallazgos)


def filtrar_texto(texto: Optional[str]) -> Optional[str]:
    if texto is None:
        return None
    return filtrar(texto).texto


_CUENTA = re.compile(
    r"\b(?:cuenta|consigna\w*|transfer\w*|deposit\w*|nequi|daviplata|bancolombia|davivienda|"
    r"banco|ahorros|corriente|llave)\b",
    re.IGNORECASE,
)
_CAMBIO = re.compile(r"\b(?:cambi\w*|nueva|otra|actualiz\w*|diferente|ahora)\b", re.IGNORECASE)
_NUMERO_LARGO = re.compile(r"\d[\d\s\-]{5,}\d")


def advertencia_cuenta_bancaria(texto: Optional[str]) -> bool:
    """`True` si el mensaje habla de cambiar la cuenta de pago y trae un número."""
    if not texto:
        return False
    if not (_CUENTA.search(texto) and _CAMBIO.search(texto)):
        return False
    return any(len(re.sub(r"\D", "", m.group())) >= 6 for m in _NUMERO_LARGO.finditer(texto))
