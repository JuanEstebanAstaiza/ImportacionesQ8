"""Cierre con factura en Maquilas y Liquidaciones (reglas puras, sin Mongo)."""
from types import SimpleNamespace

from liquidaciones import servicio as liquidaciones
from maquilas import pedidos


def test_maquilas_entregado_espera_la_factura():
    pedido = {"estado": "entregado", "hitos": [], "etapas": []}
    assert pedidos.ETIQUETAS["entregado"] == "Entregado · por facturar"
    assert pedidos.aviso_para(pedido, "maquiladora") == "Sube la factura electrónica para cerrar el pedido."
    assert "factura" in pedidos.aviso_para(pedido, "cliente")
    assert "cerrado" in pedidos.ESTADOS_ENTREGADOS


def _db_liquidaciones(operacion):
    cambios = []

    def update_one(filtro, cambio):
        if operacion.get("estado") != filtro.get("estado"):
            return SimpleNamespace(modified_count=0)
        operacion.update(cambio["$set"])
        cambios.append(cambio)
        return SimpleNamespace(modified_count=1)

    return SimpleNamespace(operaciones=SimpleNamespace(find_one=lambda *_: operacion, update_one=update_one)), cambios


def test_liquidaciones_se_cierra_con_entrega_y_factura(monkeypatch):
    monkeypatch.setattr(liquidaciones.chat_reserva, "avisar_en_chat", lambda *a, **k: None)
    avisos = []
    monkeypatch.setattr(liquidaciones.avisos, "avisar", lambda *a, **k: avisos.append(k))
    operacion = {"_id": "op-1", "estado": "vendida", "estado_entrega": "recibido", "facturas": [],
                 "lote": {"nombre": "Lote"}, "cuenta_vendedor": "empresa:v", "cuenta_comprador": "usuario:c"}
    db, cambios = _db_liquidaciones(operacion)

    # Entregado sin factura: por facturar, no se cierra.
    assert liquidaciones._por_facturar(operacion) is True
    assert liquidaciones._cerrar_si_completa(db, None, "op-1") is False and not cambios

    operacion["facturas"] = [{"id": "factura-1"}]
    assert liquidaciones._cerrar_si_completa(db, None, "op-1") is True
    assert operacion["estado"] == "cerrada" and {a["cuenta"] for a in avisos} == {"empresa:v", "usuario:c"}
    assert liquidaciones._por_facturar(operacion) is False


def test_liquidaciones_con_factura_pero_sin_entrega_sigue_abierta():
    operacion = {"_id": "op-2", "estado": "vendida", "estado_entrega": "despachado", "facturas": [{"id": "f"}]}
    db, cambios = _db_liquidaciones(operacion)
    assert liquidaciones._cerrar_si_completa(db, None, "op-2") is False and not cambios
