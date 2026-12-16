"""Confirmar antes de cerrar con la factura (services/factura_orden.py).

Adjuntar no cierra ni avisa; cierra un administrador con número, valor y fecha, una
sola vez. El comprador ve la factura cuando la operación queda cerrada.
"""
import json
from datetime import datetime, timedelta

import pytest

from conftest import auth_headers_for
from models.documental import Archivo
from models.notificacion import Notificacion
from models.orden import EstadoOrden, FacturaOrden, HistorialEstadosOrden, SoporteEtapaOrden
from services.documental_service import MENSAJE_ARCHIVO_FACTURA
from tests.test_pagos_orden import _archivo, escenario  # noqa: F401 (fixture)
from utils.dias_habiles import ahora_colombia

TOTAL = 25_000_000


@pytest.fixture()
def recibida(db_session, escenario):  # noqa: F811
    """Operación entregada, con el recibido confirmado: falta la factura."""
    orden = escenario["orden"]
    orden.flujo_operativo_v2 = True
    orden.condiciones_adicionales = json.dumps({
        "schema": "propuesta-v2", "totales": {"subtotal_cop": 21_008_403, "total_cop": TOTAL}, "formulario": {},
    })
    orden.estado = EstadoOrden.entregado.value
    orden.entregado_en = orden.recibido_confirmado_en = datetime.utcnow()
    orden.fecha_creacion = datetime.utcnow() - timedelta(days=10)
    db_session.commit()
    return {**escenario, "h_admin": auth_headers_for(escenario["dueño"]), "h_comprador": auth_headers_for(escenario["cliente"])}


def _subir(client, headers, nombre="factura.pdf", contenido=b"%PDF-1.4 factura", tipo="application/pdf",
           origen="factura-operacion"):
    return client.post("/documentos/archivos/upload", files={"archivo": (nombre, contenido, tipo)},
                       data={"origen": origen}, headers=headers)


def _adjuntar(client, e, **kwargs):
    r = _subir(client, e["h_admin"], **kwargs)
    assert r.status_code == 201, r.text
    archivo_id = r.json()["id"]
    r = client.post(f"/ordenes/{e['orden'].id}/factura", json={"archivo_id": archivo_id}, headers=e["h_admin"])
    assert r.status_code == 201, r.text
    return archivo_id, r.json()


def _cerrar(client, e, **cambios):
    datos = {"numero": "FE-1024", "valor_cop": TOTAL, "fecha_emision": ahora_colombia().date().isoformat(), **cambios}
    return client.post(f"/ordenes/{e['orden'].id}/cerrar", json=datos, headers=e["h_admin"])


def _avisos(db, usuario):
    return db.query(Notificacion).filter_by(usuario_id=usuario.id).all()


def test_adjuntar_no_cierra_ni_le_avisa_al_comprador(client, db_session, recibida):
    orden = recibida["orden"]
    archivo_id, detalle = _adjuntar(client, recibida)
    assert detalle["estado"] == "entregado" and detalle["factura"]["archivo"]["id"] == archivo_id
    assert detalle["factura"]["puede_cerrar"] is True and detalle["factura"]["total_operacion_cop"] == TOTAL
    # Sin pagos confirmados, la ventana de cierre avisa el saldo.
    assert detalle["factura"]["saldo_pendiente_cop"] == TOTAL
    assert _avisos(db_session, recibida["cliente"]) == []

    # El comprador todavía no la ve ni la descarga.
    assert client.get(f"/ordenes/{orden.id}", headers=recibida["h_comprador"]).json()["factura"] is None
    url = f"/documentos/archivos/{archivo_id}/descargar"
    assert client.get(url, headers=recibida["h_comprador"]).status_code == 403
    assert client.get(url, headers=recibida["h_admin"]).status_code == 200

    # Se cambia por otra y se quita.
    otra, detalle = _adjuntar(client, recibida, nombre="correcta.pdf")
    assert detalle["factura"]["archivo"]["id"] == otra
    assert db_session.query(FacturaOrden).filter_by(orden_id=orden.id).count() == 1
    r = client.delete(f"/ordenes/{orden.id}/factura", headers=recibida["h_admin"])
    assert r.status_code == 200 and r.json()["factura"]["archivo"] is None
    db_session.expire_all()
    assert db_session.get(Archivo, otra).deleted_at is not None
    r = _cerrar(client, recibida)
    assert r.status_code == 409 and r.json()["detail"] == MENSAJE_ARCHIVO_FACTURA


def test_cerrar_valida_numero_valor_y_fecha(client, db_session, recibida):
    _adjuntar(client, recibida)
    hoy = ahora_colombia().date()
    casos = [
        ({"numero": "   "}, "Escribe el número de la factura."),
        ({"numero": "F" * 31}, "Escribe el número de la factura."),
        ({"valor_cop": 20_000_000},
         "La factura dice $20.000.000 y la operación $25.000.000. Corrige el valor o sube la factura correcta."),
        ({"valor_cop": TOTAL + 2},
         "La factura dice $25.000.002 y la operación $25.000.000. Corrige el valor o sube la factura correcta."),
        ({"fecha_emision": (hoy + timedelta(days=1)).isoformat()}, "Revisa la fecha de emisión."),
        ({"fecha_emision": (hoy - timedelta(days=12)).isoformat()}, "Revisa la fecha de emisión."),
    ]
    for cambio, mensaje in casos:
        r = _cerrar(client, recibida, **cambio)
        assert r.status_code == 422 and r.json()["detail"] == mensaje, (cambio, r.text)
    db_session.refresh(recibida["orden"])
    assert recibida["orden"].estado == EstadoOrden.entregado.value
    # Un peso de diferencia es el redondeo del IVA.
    assert _cerrar(client, recibida, valor_cop=TOTAL + 1).status_code == 200


def test_cerrar_dos_veces_cierra_y_avisa_una_sola(client, db_session, recibida):
    orden, cliente = recibida["orden"], recibida["cliente"]
    recibida["dueño"].nombre, recibida["dueño"].apellido = "Juan", "Pérez"
    db_session.commit()
    archivo_id, _ = _adjuntar(client, recibida)
    r = _cerrar(client, recibida, numero="  FE  1024 ")
    assert r.status_code == 200, r.text
    detalle = r.json()
    assert detalle["estado"] == "cerrada" and detalle["etapa"] == "Cerrada"
    assert detalle["cerrada_en"] and detalle["cerrada_por"] == "Juan Pérez"
    assert detalle["factura"]["numero"] == "FE 1024" and detalle["factura"]["puede_cerrar"] is False

    r = _cerrar(client, recibida, numero="OTRA")
    assert r.status_code == 200 and r.json()["factura"]["numero"] == "FE 1024"
    db_session.expire_all()
    assert db_session.query(HistorialEstadosOrden).filter_by(orden_id=orden.id, estado_nuevo="cerrada").count() == 1
    avisos = _avisos(db_session, cliente)
    assert [n.titulo for n in avisos] == [f"Tu operación ORD-{orden.id[:8].upper()} se cerró"]
    assert "FE 1024" in avisos[0].mensaje and "$25.000.000" in avisos[0].mensaje

    panel = client.get("/importadores/panel", headers=recibida["h_admin"]).json()
    assert panel["pedidos_entregados"] == 1 and panel["operaciones_cerradas"] == 1

    # Cerrada, el comprador la ve, sin el nombre de quien la cerró; y ya no se cambia.
    vista = client.get(f"/ordenes/{orden.id}", headers=recibida["h_comprador"]).json()
    assert vista["factura"]["numero"] == "FE 1024" and vista["factura"]["valor_cop"] == TOTAL
    assert vista["cerrada_por"] is None and vista["factura"]["subida_por"] is None
    assert client.get(f"/documentos/archivos/{archivo_id}/descargar", headers=recibida["h_comprador"]).status_code == 200
    assert [p["orden_id"] for p in client.get("/resenas/pendientes", headers=recibida["h_comprador"]).json()] == [orden.id]
    assert client.delete(f"/ordenes/{orden.id}/factura", headers=recibida["h_admin"]).status_code == 409
    assert client.delete(f"/documentos/archivos/{archivo_id}", headers=recibida["h_admin"]).status_code == 409


def test_sin_el_recibido_no_hay_factura_y_los_caminos_viejos_no_cierran(client, db_session, recibida):
    orden, dueño = recibida["orden"], recibida["dueño"]
    orden.recibido_confirmado_en = None
    db_session.commit()
    archivo = _archivo(db_session, dueño.id, "factura.pdf")
    r = client.post(f"/ordenes/{orden.id}/factura", json={"archivo_id": archivo.id}, headers=recibida["h_admin"])
    assert r.status_code == 409 and "comprador" in r.json()["detail"]
    assert _cerrar(client, recibida).status_code == 409

    orden.recibido_confirmado_en = datetime.utcnow()
    db_session.commit()
    r = client.post(f"/ordenes/{orden.id}/soportes", json={"archivo_id": archivo.id, "estado": "cerrada"},
                    headers=recibida["h_admin"])
    assert r.status_code == 409 and "Factura de la operación" in r.json()["detail"]
    r = client.put(f"/ordenes/{orden.id}/estado", json={"estado": "cerrada"}, headers=recibida["h_admin"])
    assert r.status_code == 409 and "Factura de la operación" in r.json()["detail"]
    db_session.refresh(orden)
    assert orden.estado == EstadoOrden.entregado.value


def test_el_xml_solo_entra_como_factura_y_siempre_se_descarga(client, db_session, recibida):
    xml = {"nombre": "factura.xml", "contenido": b"<Invoice/>", "tipo": "text/xml"}
    assert _subir(client, recibida["h_admin"], origen="manual", **xml).status_code == 422
    r = _subir(client, recibida["h_admin"], nombre="factura.png", contenido=b"x", tipo="image/png")
    assert r.status_code == 422 and r.json()["detail"] == MENSAJE_ARCHIVO_FACTURA
    r = _subir(client, recibida["h_admin"], contenido=b"0" * (10 * 1024 * 1024 + 1))
    assert r.status_code == 422 and r.json()["detail"] == MENSAJE_ARCHIVO_FACTURA

    archivo_id, _ = _adjuntar(client, recibida, **xml)
    r = client.get(f"/documentos/archivos/{archivo_id}/descargar", headers=recibida["h_admin"])
    assert r.status_code == 200
    assert r.headers["content-disposition"].startswith("attachment")
    assert r.headers["content-type"].startswith("application/octet-stream")


def test_la_factura_subida_antes_se_completa_y_la_operacion_en_usd_no_compara(client, db_session, recibida):
    """Como la deja la migración 0070: el archivo está, faltan número, valor y fecha."""
    orden, dueño = recibida["orden"], recibida["dueño"]
    orden.condiciones_adicionales = None
    archivo = _archivo(db_session, dueño.id, "vieja.pdf")
    db_session.add(SoporteEtapaOrden(orden_id=orden.id, estado="cerrada", archivo_id=archivo.id, subido_por=dueño.id))
    db_session.add(FacturaOrden(orden_id=orden.id, archivo_id=archivo.id, subida_por=dueño.id))
    db_session.commit()
    factura = client.get(f"/ordenes/{orden.id}", headers=recibida["h_admin"]).json()["factura"]
    assert factura["archivo"]["nombre"] == "vieja.pdf" and factura["numero"] is None
    assert factura["total_operacion_cop"] is None
    assert client.get(f"/documentos/archivos/{archivo.id}/descargar", headers=recibida["h_comprador"]).status_code == 403
    r = _cerrar(client, recibida, valor_cop=7_000_000)
    assert r.status_code == 200 and r.json()["factura"]["valor_cop"] == 7_000_000
