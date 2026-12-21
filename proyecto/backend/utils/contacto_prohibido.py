"""Filtro de datos de contacto antes de la Conexión.

Hasta que la importadora confirma la elección (la Conexión), comprador e
importadora solo se comunican por la plataforma. Todo texto libre que cruza de
un lado al otro antes de ese momento pasa por aquí:

- `contiene_contacto` decide si un texto trae contacto (preguntas y aclaraciones
  se rechazan con 422).
- `filtrar` devuelve el texto con cada dato tapado y la lista de lo encontrado,
  para que la importadora lea el resto de la solicitud y el equipo vea qué se ocultó.
- `advertencia_cuenta_bancaria` no oculta nada: detecta un número de cuenta (9 a 20
  dígitos) o el fraude de «cambié de cuenta, consígname aquí» en el chat ya abierto.

Los números distinguen teléfonos de precios y cantidades: «$12.500.000»,
«1.000.000 unidades» o «2500 kg» no son contacto; «300 123 4567» sí.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

OCULTO = "[dato de contacto oculto]"

# Cualquier arroba cuenta: correos, usuarios y «escríbeme a juan @ ...». Es más
# estricto que buscar correos completos, a propósito.
_ARROBA = re.compile(r"[\w.+-]*\s*(?:@|\(at\)|\[at\]|\barroba\b)\s*[\w.-]*", re.IGNORECASE)
_ENLACE = re.compile(
    r"\b(?:https?|ftp)\s*:\s*/\S*|\bwww\s*\.\S*"
    r"|\b(?:wa\.me|t\.me|bit\.ly|linktr\.ee)/\S*"
    r"|\b[\w-]+(?:\.[\w-]+)*\s*(?:\.|\bpunto\b)\s*"
    r"(?:com|co|net|org|io|me|link|ly|app|es|shop|store|info|biz|online|site)\b(?:/\S*)?",
    re.IGNORECASE,
)
_RED = re.compile(
    r"\b(?:whats\s*app|whatsapp|wasap|wpp|telegram|instagram|insta|facebook|tik\s*tok|signal|"
    r"messenger|linkedin|wechat|twitter)\b",
    re.IGNORECASE,
)
# Secuencias de dígitos con separadores comunes (espacios, guiones, puntos, paréntesis).
_DIGITOS = re.compile(r"\+?\d[\d\s()./\-]{5,}\d")
_MILES = re.compile(r"^\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?$")
_UNIDAD_SIGUIENTE = re.compile(
    r"\s*(?:pesos|cop|usd|d[oó]lares|unidades|unds?|uds|piezas|pares|kg|kilos|gramos|g|mts?|metros|"
    r"cm|mm|m3|cajas|litros|ml|toneladas|ton)\b",
    re.IGNORECASE,
)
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


def _normalizar(texto: str) -> str:
    """Forma compatible y sin caracteres invisibles (los de ancho cero parten números)."""
    return "".join(c for c in unicodedata.normalize("NFKC", texto) if unicodedata.category(c) != "Cf")


def _es_telefono(fragmento: str, texto: str, inicio: int) -> bool:
    digitos = re.sub(r"\D", "", fragmento)
    if len(digitos) < 7:
        return False
    limpio = fragmento.strip()
    previo = texto[max(0, inicio - 3):inicio]
    # Precios y cantidades: separador de miles (1.200.000), signo $ o unidad detrás.
    if _MILES.match(limpio) or "$" in previo or _UNIDAD_SIGUIENTE.match(texto, inicio + len(fragmento)):
        return False
    return True


def _telefonos_en_letras(texto: str) -> List[Tuple[int, int]]:
    """Rangos de 7 o más dígitos escritos seguidos, en letras o mezclados con cifras."""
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


def _rangos(texto: str) -> List[Tuple[int, int, str]]:
    rangos: List[Tuple[int, int, str]] = []

    def marcar(tipo: str, inicio: int, fin: int):
        if fin <= inicio:
            return
        for a, b, _ in rangos:
            if inicio < b and fin > a:
                return
        rangos.append((inicio, fin, tipo))

    for m in _ARROBA.finditer(texto):
        marcar("correo", m.start(), m.end())
    for m in _ENLACE.finditer(texto):
        marcar("enlace", m.start(), m.end())
    for m in _DIGITOS.finditer(texto):
        if _es_telefono(m.group(), texto, m.start()):
            marcar("telefono", m.start(), m.end())
    for inicio, fin in _telefonos_en_letras(texto):
        marcar("telefono", inicio, fin)
    for m in _RED.finditer(texto):
        marcar("red", m.start(), m.end())
    return sorted(rangos)


def filtrar(texto: Optional[str]) -> ResultadoFiltro:
    """Texto con los datos de contacto reemplazados por `OCULTO` y la lista de lo encontrado."""
    if not texto:
        return ResultadoFiltro(texto or "")
    normalizado = _normalizar(texto)
    rangos = _rangos(normalizado)
    if not rangos:
        return ResultadoFiltro(texto)
    partes, hallazgos, cursor = [], [], 0
    for inicio, fin, tipo in rangos:
        partes.append(normalizado[cursor:inicio])
        partes.append(OCULTO)
        hallazgos.append({"tipo": tipo, "valor": normalizado[inicio:fin].strip()})
        cursor = fin
    partes.append(normalizado[cursor:])
    return ResultadoFiltro("".join(partes), hallazgos)


def filtrar_texto(texto: Optional[str]) -> Optional[str]:
    if texto is None:
        return None
    return filtrar(texto).texto


def contiene_contacto(texto: str) -> bool:
    return bool(texto) and bool(_rangos(_normalizar(texto)))


_CUENTA = re.compile(
    r"\b(?:cuenta|consigna\w*|transfer\w*|deposit\w*|nequi|daviplata|bancolombia|davivienda|"
    r"banco|ahorros|corriente|llave)\b",
    re.IGNORECASE,
)
_CAMBIO = re.compile(r"\b(?:cambi\w*|nueva|otra|actualiz\w*|diferente|ahora)\b", re.IGNORECASE)
_NUMERO_LARGO = re.compile(r"\d[\d\s\-]{5,}\d")


def advertencia_cuenta_bancaria(texto: Optional[str]) -> bool:
    """`True` si trae un número de 9 a 20 dígitos (cuenta, Nequi) o habla de cambiar la cuenta de pago."""
    if not texto:
        return False
    texto = _normalizar(texto)
    for m in _NUMERO_LARGO.finditer(texto):
        # Los montos no son cuentas: «$ 12500000000» o «120000000 pesos».
        if "$" in texto[max(0, m.start() - 3):m.start()] or _UNIDAD_SIGUIENTE.match(texto, m.end()):
            continue
        if 9 <= len(re.sub(r"\D", "", m.group())) <= 20:
            return True
    if not (_CUENTA.search(texto) and _CAMBIO.search(texto)):
        return False
    return any(len(re.sub(r"\D", "", m.group())) >= 6 for m in _NUMERO_LARGO.finditer(texto))
