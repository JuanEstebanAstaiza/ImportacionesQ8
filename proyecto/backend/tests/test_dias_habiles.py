from datetime import datetime

import pytest

from utils.dias_habiles import fin_dias_habiles


def test_tres_dias_desde_viernes_vence_miercoles_en_colombia():
    assert fin_dias_habiles(datetime(2026, 11, 27, 15), 3) == datetime(2026, 12, 3, 4, 59, 59)


def test_descuenta_festivo_fijo_y_trasladado():
    assert fin_dias_habiles(datetime(2026, 12, 4, 15), 2) == datetime(2026, 12, 10, 4, 59, 59)
    assert fin_dias_habiles(datetime(2026, 1, 9, 15), 1) == datetime(2026, 1, 14, 4, 59, 59)


def test_semana_santa_y_fecha_local():
    assert fin_dias_habiles(datetime(2026, 4, 2, 2), 1) == datetime(2026, 4, 7, 4, 59, 59)


def test_plazo_invalido():
    with pytest.raises(ValueError):
        fin_dias_habiles(datetime(2026, 1, 1), 0)
