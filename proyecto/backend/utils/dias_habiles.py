"""Días hábiles de Colombia: sin sábados, domingos ni festivos.

Los plazos del flujo de Importación (3 días hábiles para recibir propuestas, 2
para confirmar una elección, 1 para revisar o responder) se cuentan aquí. La
base guarda fechas en UTC sin zona; Colombia está en UTC-5 todo el año (sin
horario de verano), así que la conversión es un desplazamiento fijo.

Festivos (Ley 51 de 1983, «Ley Emiliani»):
- fijos: 1 ene, 1 may, 20 jul, 7 ago, 8 dic, 25 dic;
- trasladables al lunes siguiente: 6 ene, 19 mar, 29 jun, 15 ago, 12 oct,
  1 nov, 11 nov;
- según la Pascua: Jueves y Viernes Santo; Ascensión (+43 días), Corpus
  Christi (+64) y Sagrado Corazón (+71), ya trasladados al lunes.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import FrozenSet, Optional

DESFASE_COLOMBIA = timedelta(hours=-5)

_FIJOS = ((1, 1), (5, 1), (7, 20), (8, 7), (12, 8), (12, 25))
_TRASLADABLES = ((1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11))
# Días desde el domingo de Pascua; los tres últimos ya caen en lunes.
_SEGUN_PASCUA = (-3, -2, 43, 64, 71)


def domingo_de_pascua(anio: int) -> date:
    """Algoritmo anónimo gregoriano (Meeus/Jones/Butcher)."""
    a = anio % 19
    b, c = divmod(anio, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(anio, mes, dia)


def _al_lunes(dia: date) -> date:
    return dia + timedelta(days=(7 - dia.weekday()) % 7)


@lru_cache(maxsize=64)
def festivos(anio: int) -> FrozenSet[date]:
    pascua = domingo_de_pascua(anio)
    dias = {date(anio, mes, dia) for mes, dia in _FIJOS}
    dias |= {_al_lunes(date(anio, mes, dia)) for mes, dia in _TRASLADABLES}
    dias |= {pascua + timedelta(days=n) for n in _SEGUN_PASCUA}
    return frozenset(dias)


def es_habil(dia: date) -> bool:
    return dia.weekday() < 5 and dia not in festivos(dia.year)


def a_hora_colombia(momento_utc: datetime) -> datetime:
    return momento_utc + DESFASE_COLOMBIA


def a_utc(momento_colombia: datetime) -> datetime:
    return momento_colombia - DESFASE_COLOMBIA


def sumar_dias_habiles(dia: date, cantidad: int) -> date:
    """El día hábil número `cantidad` después de `dia` (sin contar `dia`)."""
    actual = dia
    restantes = max(0, int(cantidad))
    while restantes:
        actual += timedelta(days=1)
        if es_habil(actual):
            restantes -= 1
    return actual


def limite_habil(desde_utc: datetime, cantidad: int) -> datetime:
    """Fin del día (hora Colombia) del día hábil número `cantidad` contado desde
    `desde_utc`, devuelto en UTC sin zona como el resto de fechas de la base.

    Publicada un viernes con 3 días hábiles: vence el miércoles siguiente a las
    23:59:59 de Colombia (si no hay festivos de por medio)."""
    dia_local = a_hora_colombia(desde_utc).date()
    ultimo = sumar_dias_habiles(dia_local, cantidad)
    return a_utc(datetime.combine(ultimo, time(23, 59, 59)))


def dias_habiles_entre(desde_utc: datetime, hasta_utc: datetime) -> int:
    """Días hábiles completos que hay después del día de `desde_utc` hasta el
    día de `hasta_utc`, ambos en hora de Colombia. 0 si `hasta` no es posterior."""
    inicio = a_hora_colombia(desde_utc).date()
    fin = a_hora_colombia(hasta_utc).date()
    cuenta = 0
    actual = inicio
    while actual < fin:
        actual += timedelta(days=1)
        if es_habil(actual):
            cuenta += 1
    return cuenta


def extender_limite(limite_utc: Optional[datetime], dias_habiles: int) -> Optional[datetime]:
    """Corre un límite `dias_habiles` días hábiles hacia adelante (p. ej. lo que
    duró una aclaración pendiente en una solicitud dirigida)."""
    if limite_utc is None or dias_habiles <= 0:
        return limite_utc
    dia_local = a_hora_colombia(limite_utc).date()
    nuevo = sumar_dias_habiles(dia_local, dias_habiles)
    return a_utc(datetime.combine(nuevo, time(23, 59, 59)))
