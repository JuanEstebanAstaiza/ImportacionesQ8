"""Días hábiles de Colombia y filtro de datos de contacto (flujo de Importación)."""
from datetime import date, datetime

import pytest

from services.filtro_contacto import OCULTO, advertencia_cuenta_bancaria, filtrar
from utils.dias_habiles import (
    dias_habiles_entre,
    domingo_de_pascua,
    es_habil,
    extender_limite,
    festivos,
    limite_habil,
    sumar_dias_habiles,
)


# --- Días hábiles -------------------------------------------------------------

def test_pascua_conocida():
    assert domingo_de_pascua(2026) == date(2026, 4, 5)
    assert domingo_de_pascua(2027) == date(2027, 3, 28)


def test_festivos_2026_de_colombia():
    f = festivos(2026)
    esperados = {
        date(2026, 1, 1), date(2026, 1, 12), date(2026, 3, 23), date(2026, 4, 2), date(2026, 4, 3),
        date(2026, 5, 1), date(2026, 5, 18), date(2026, 6, 8), date(2026, 6, 15), date(2026, 6, 29),
        date(2026, 7, 20), date(2026, 8, 7), date(2026, 8, 17), date(2026, 10, 12), date(2026, 11, 2),
        date(2026, 11, 16), date(2026, 12, 8), date(2026, 12, 25),
    }
    assert esperados == set(f)


def test_fin_de_semana_y_festivo_no_son_habiles():
    assert not es_habil(date(2026, 12, 5))  # sábado
    assert not es_habil(date(2026, 12, 8))  # Inmaculada Concepción
    assert es_habil(date(2026, 12, 9))


def test_publicada_un_viernes_vence_el_miercoles_al_final_del_dia():
    # Viernes 27 nov 2026, 10:00 en Colombia = 15:00 UTC.
    publicada = datetime(2026, 11, 27, 15, 0)
    limite = limite_habil(publicada, 3)
    # Miércoles 2 dic, 23:59:59 en Colombia = jueves 3 dic 04:59:59 UTC.
    assert limite == datetime(2026, 12, 3, 4, 59, 59)


def test_el_puente_festivo_corre_el_plazo():
    # Viernes 4 dic 2026 + 3 hábiles: lun 7, (mar 8 festivo), mié 9, jue 10.
    assert sumar_dias_habiles(date(2026, 12, 4), 3) == date(2026, 12, 10)


def test_la_noche_en_utc_cuenta_como_el_dia_de_colombia():
    # Viernes 27 nov 23:30 en Colombia es sábado 28 04:30 UTC: sigue siendo viernes.
    assert limite_habil(datetime(2026, 11, 28, 4, 30), 3) == datetime(2026, 12, 3, 4, 59, 59)


def test_dias_habiles_entre_y_extender():
    assert dias_habiles_entre(datetime(2026, 11, 27, 15), datetime(2026, 12, 2, 15)) == 3
    # Miércoles 2 dic + 2 hábiles = viernes 4 dic, fin del día.
    assert extender_limite(datetime(2026, 12, 3, 4, 59, 59), 2) == datetime(2026, 12, 5, 4, 59, 59)


# --- Filtro de contacto -------------------------------------------------------

@pytest.mark.parametrize("texto,tipo", [
    ("Llámame al 310 555 1234 cuando puedas", "telefono"),
    ("mi cel es +57 3105551234", "telefono"),
    ("fijo 604-4445566", "telefono"),
    ("tres uno cero cinco cinco cinco uno dos tres cuatro", "telefono"),
    ("escríbeme a compras@mitienda.com", "correo"),
    ("compras arroba mitienda punto com", "correo"),
    ("mira www.mitienda.co/catalogo", "enlace"),
    ("https://instagram.com/mitienda", "enlace"),
    ("búscame como @mitienda.oficial", "red"),
    ("hablemos por WhatsApp", "red"),
])
def test_detecta_y_oculta_contacto(texto, tipo):
    resultado = filtrar(texto)
    assert resultado.encontro
    assert tipo in {h["tipo"] for h in resultado.hallazgos}
    assert OCULTO in resultado.texto


@pytest.mark.parametrize("texto", [
    "Necesito 5000 unidades de camisetas talla M",
    "Precio objetivo $ 1.200.000 por lote",
    "Presupuesto 1.500.000 pesos, medidas 30 x 40 cm",
    "Quiero 1500000 pesos de mercancía",
    "Tela 100% algodón, color azul Pantone 19-4052",
])
def test_no_toca_precios_ni_medidas(texto):
    resultado = filtrar(texto)
    assert not resultado.encontro, resultado.hallazgos
    assert resultado.texto == texto


def test_texto_vacio():
    assert filtrar(None).texto == ""
    assert not filtrar("").encontro


def test_advertencia_de_cambio_de_cuenta():
    assert advertencia_cuenta_bancaria("Cambiamos de cuenta, consigna a la nueva Bancolombia 123-456789-01")
    assert advertencia_cuenta_bancaria("ahora la cuenta de ahorros es 4567 8901 23")
    assert not advertencia_cuenta_bancaria("Ya hice la transferencia a la cuenta registrada")
    assert not advertencia_cuenta_bancaria("Te envío 300 unidades nuevas")
