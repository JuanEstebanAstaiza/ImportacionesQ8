from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache


_COLOMBIA = timezone(timedelta(hours=-5))


def ahora_colombia() -> datetime:
    return datetime.now(_COLOMBIA)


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


def es_dia_habil(dia: date) -> bool:
    return dia.weekday() < 5 and dia not in festivos_colombia(dia.year)


def horas_habiles(inicio_utc: datetime, fin_utc: datetime) -> float:
    """Horas entre dos momentos (UTC sin zona) que caen en días hábiles de Colombia.

    Un sábado, un domingo o un festivo no suman: lo recibido el viernes en la
    tarde no amanece «urgente» el lunes.
    """
    if fin_utc <= inicio_utc:
        return 0.0
    desde = inicio_utc.replace(tzinfo=timezone.utc).astimezone(_COLOMBIA) if inicio_utc.tzinfo is None else inicio_utc.astimezone(_COLOMBIA)
    hasta = fin_utc.replace(tzinfo=timezone.utc).astimezone(_COLOMBIA) if fin_utc.tzinfo is None else fin_utc.astimezone(_COLOMBIA)
    total = 0.0
    dia = desde.date()
    while dia <= hasta.date():
        if es_dia_habil(dia):
            inicio_dia = datetime.combine(dia, time(0), _COLOMBIA)
            fin_dia = inicio_dia + timedelta(days=1)
            tramo = min(hasta, fin_dia) - max(desde, inicio_dia)
            total += max(tramo.total_seconds(), 0) / 3600
        dia += timedelta(days=1)
    return total


_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def fecha_colombia_texto(momento_utc: datetime) -> str:
    """«15 de diciembre de 2026», el día en Colombia de un momento en UTC sin zona."""
    if momento_utc.tzinfo is None:
        momento_utc = momento_utc.replace(tzinfo=timezone.utc)
    dia = momento_utc.astimezone(_COLOMBIA).date()
    return f"{dia.day} de {_MESES[dia.month - 1]} de {dia.year}"
