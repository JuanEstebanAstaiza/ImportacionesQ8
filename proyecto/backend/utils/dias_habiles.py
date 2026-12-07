from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache


_COLOMBIA = timezone(timedelta(hours=-5))


def _pascua(ano: int) -> date:
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


def _lunes_siguiente(fecha: date) -> date:
    return fecha + timedelta(days=(7 - fecha.weekday()) % 7)


@lru_cache(maxsize=32)
def festivos_colombia(ano: int) -> frozenset[date]:
    pascua = _pascua(ano)
    fijos = ((1, 1), (5, 1), (7, 20), (8, 7), (12, 8), (12, 25))
    trasladados = ((1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11))
    return frozenset(
        [date(ano, mes, dia) for mes, dia in fijos]
        + [_lunes_siguiente(date(ano, mes, dia)) for mes, dia in trasladados]
        + [pascua + timedelta(days=dias) for dias in (-3, -2, 43, 64, 71)]
    )


def fin_dias_habiles(inicio_utc: datetime, dias: int) -> datetime:
    """Fin del día colombiano, en UTC sin zona, contando desde el día siguiente."""
    if dias < 1:
        raise ValueError("El plazo debe ser de al menos un día hábil")
    if inicio_utc.tzinfo is None:
        inicio_utc = inicio_utc.replace(tzinfo=timezone.utc)
    actual = inicio_utc.astimezone(_COLOMBIA).date()
    while dias:
        actual += timedelta(days=1)
        if actual.weekday() < 5 and actual not in festivos_colombia(actual.year):
            dias -= 1
    return datetime.combine(actual, time(23, 59, 59), _COLOMBIA).astimezone(timezone.utc).replace(tzinfo=None)
