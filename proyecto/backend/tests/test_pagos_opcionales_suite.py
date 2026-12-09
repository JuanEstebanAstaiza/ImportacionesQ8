"""Pagos opcionales en Maquilas y Liquidaciones (reglas puras, sin Mongo).

Con el módulo de pagos del producto apagado, un hito o comprobante sin confirmar
no frena la muestra, las etapas, el despacho ni la entrega.
"""
from maquilas import pedidos
from liquidaciones import servicio as liquidaciones


def _pedido(estado="muestra", hitos_pendientes=("anticipo", "contra_muestra", "saldo", "contra_entrega")):
    return {
        "estado": estado,
        "muestras": [],
        "etapas": [{"clave": "despacho", "nombre": "Despacho", "estado": "pendiente"}],
        "hitos": [{"clave": c, "nombre": c.title(), "porcentaje": 25, "estado": "pendiente"} for c in hitos_pendientes],
        "calidad": {"criterios": [], "reportes": []},
    }


def test_maquilas_pagos_encendidos_frenan_y_apagados_no():
    muestra = _pedido("muestra")
    assert pedidos.bloqueo_muestra(muestra) == "Esperando que se confirme el anticipo"
    assert pedidos.bloqueo_muestra(muestra, obligatorio=False) is None
    assert pedidos.aviso_para(muestra, "cliente", obligatorio=False) == "La maquila está preparando la muestra."

    produccion = _pedido("produccion")
    assert pedidos.bloqueo_etapa(produccion) == "Esperando que se confirme el pago contra muestra"
    assert pedidos.bloqueo_etapa(produccion, obligatorio=False) is None

    sin_saldo = _pedido("produccion", hitos_pendientes=("saldo", "contra_entrega"))
    assert pedidos.bloqueo_etapa(sin_saldo).startswith("Antes de despachar")
    assert pedidos.bloqueo_etapa(sin_saldo, obligatorio=False) is None


def test_liquidaciones_comprobante_sin_estado_queda_por_revisar():
    operacion = {"comprobantes_pago": [{"id": "a1"}]}
    assert liquidaciones._estado_comprobante(operacion["comprobantes_pago"][0]) == "enviado"
    assert liquidaciones._pago_confirmado(operacion) is False
    operacion["comprobantes_pago"].append({"id": "a2", "estado": "confirmado"})
    assert liquidaciones._pago_confirmado(operacion) is True
    # Sin sesión SQL (lecturas sin contexto) se asume el comportamiento estricto.
    assert liquidaciones.pagos_obligatorios(None) is True
