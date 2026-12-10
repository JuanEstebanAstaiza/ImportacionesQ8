"""Recepción y cierre de la operación (revisión del 9 dic, puntos 50 y 51).

Al marcar «Entregado» el comprador confirma que lo recibió completo o reporta una
novedad; sin respuesta en el plazo se confirma solo. La operación se cierra sola
con el recibido y la factura electrónica, llegue primero cualquiera de los dos.
"""
from datetime import datetime, timedelta
from uuid import uuid4

from conftest import auth_headers_for
from models.notificacion import Notificacion
from models.orden import EstadoOrden
from models.usuario import Usuario
from services import recepcion_operacion
from tests.test_pagos_orden import _archivo, escenario  # noqa: F401 (fixture)
from utils.security import hash_password


def _entregada(db_session, escenario):
    orden = escenario["orden"]
    orden.estado = EstadoOrden.entregado.value
    orden.entregado_en = datetime.utcnow()
    db_session.commit()
    return orden


def _subir_factura(client, db_session, orden, dueño):
    factura = _archivo(db_session, dueño.id, "factura-electronica.pdf")
    r = client.post(f"/ordenes/{orden.id}/soportes", json={"archivo_id": factura.id, "estado": "cerrada"},
                    headers=auth_headers_for(dueño))
    assert r.status_code == 201, r.text
    return r.json()


def _titulos(db_session, usuario_id):
    return [n.titulo for n in db_session.query(Notificacion).filter_by(usuario_id=usuario_id).all()]


def test_la_factura_espera_el_recibido_y_confirmarlo_cierra(client, db_session, escenario):
    orden, cliente, dueño = _entregada(db_session, escenario), escenario["cliente"], escenario["dueño"]
    h_cliente = auth_headers_for(cliente)

    recepcion = client.get(f"/ordenes/{orden.id}", headers=h_cliente).json()["recepcion"]
    assert recepcion["puede_confirmar"] is True and recepcion["puede_reportar"] is True
    assert recepcion["confirmar_hasta"] is not None

    # La factura llega antes que el recibido: queda adjunta, pero no cierra.
    assert _subir_factura(client, db_session, orden, dueño)["operacion_cerrada"] is False
    detalle = client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(dueño)).json()
    assert detalle["estado"] == "entregado" and "comprador" in detalle["recepcion"]["falta_para_cerrar"]
    r = client.put(f"/ordenes/{orden.id}/estado", json={"estado": "cerrada"}, headers=auth_headers_for(dueño))
    assert r.status_code == 409 and "comprador" in r.json()["detail"]
    # Sin recibido no se pide la valoración.
    assert client.get("/resenas/pendientes", headers=h_cliente).json() == []

    r = client.post(f"/ordenes/{orden.id}/recibido", headers=h_cliente)
    assert r.status_code == 200 and r.json()["cerrada"] is True
    detalle = client.get(f"/ordenes/{orden.id}", headers=h_cliente).json()
    assert detalle["estado"] == "cerrada" and detalle["recepcion"]["recibido_confirmado_en"]
    assert detalle["recepcion"]["recibido_automatico"] is False
    assert "Tu operación quedó cerrada" in _titulos(db_session, cliente.id)
    assert [p["orden_id"] for p in client.get("/resenas/pendientes", headers=h_cliente).json()] == [orden.id]
    # Ya confirmado, no se confirma otra vez.
    assert client.post(f"/ordenes/{orden.id}/recibido", headers=h_cliente).status_code == 409


def test_el_recibido_primero_y_la_factura_cierra_al_subirla(client, db_session, escenario):
    orden, cliente, dueño = _entregada(db_session, escenario), escenario["cliente"], escenario["dueño"]

    r = client.post(f"/ordenes/{orden.id}/recibido", headers=auth_headers_for(cliente))
    assert r.status_code == 200 and r.json()["cerrada"] is False
    assert any(t.startswith("Pedido recibido") for t in _titulos(db_session, dueño.id))
    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=auth_headers_for(dueño)).json()
    assert pagos["recibido_confirmado"] is True and pagos["puede_subir_soporte"] is True

    assert _subir_factura(client, db_session, orden, dueño)["operacion_cerrada"] is True
    db_session.refresh(orden)
    assert orden.estado == EstadoOrden.cerrada.value


def test_solo_el_comprador_de_la_operacion_confirma_o_reporta(client, db_session, escenario):
    orden, dueño = escenario["orden"], escenario["dueño"]
    otro = Usuario(id=str(uuid4()), email="otro_comprador@example.com", password_hash=hash_password("123456789"),
                   rol="solicitante", perfil_completo=True, fecha_creacion=datetime.utcnow())
    db_session.add(otro)
    db_session.commit()
    h_cliente = auth_headers_for(escenario["cliente"])

    # Antes de «Entregado» no hay nada que confirmar.
    assert client.post(f"/ordenes/{orden.id}/recibido", headers=h_cliente).status_code == 409
    _entregada(db_session, escenario)
    assert client.post(f"/ordenes/{orden.id}/recibido", headers=auth_headers_for(dueño)).status_code == 403
    assert client.post(f"/ordenes/{orden.id}/recibido", headers=auth_headers_for(otro)).status_code == 403
    assert client.post(f"/ordenes/{orden.id}/novedad", json={"motivo": "Llegaron 20 termos abollados"},
                       headers=auth_headers_for(otro)).status_code == 403
    recepcion = client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(dueño)).json()["recepcion"]
    assert recepcion["puede_confirmar"] is False and recepcion["puede_reportar"] is False


def test_la_novedad_detiene_el_plazo_y_sin_respuesta_se_confirma_solo(client, db_session, escenario):
    orden, cliente, dueño = _entregada(db_session, escenario), escenario["cliente"], escenario["dueño"]
    h_cliente = auth_headers_for(cliente)

    assert client.post(f"/ordenes/{orden.id}/novedad", json={"motivo": "corto"}, headers=h_cliente).status_code == 422
    r = client.post(f"/ordenes/{orden.id}/novedad", json={"motivo": "Llegaron 20 termos abollados"}, headers=h_cliente)
    assert r.status_code == 201, r.text
    assert any(t.startswith("Novedad en la entrega") for t in _titulos(db_session, dueño.id))
    assert client.post(f"/ordenes/{orden.id}/novedad", json={"motivo": "Otra novedad más larga"},
                       headers=h_cliente).status_code == 409
    recepcion = client.get(f"/ordenes/{orden.id}", headers=h_cliente).json()["recepcion"]
    assert recepcion["novedad_abierta"] is True and recepcion["puede_reportar"] is False
    assert recepcion["puede_confirmar"] is True

    # Con la novedad abierta el plazo no corre.
    mucho_despues = datetime.utcnow() + timedelta(days=60)
    assert recepcion_operacion.revisar_pendientes(db_session, mucho_despues) == 0

    # Resuelta la novedad, el plazo cuenta desde el reporte; vencido, se confirma solo.
    db_session.refresh(orden)
    orden.en_disputa = False
    db_session.commit()
    assert recepcion_operacion.revisar_pendientes(db_session, datetime.utcnow()) == 0
    assert recepcion_operacion.revisar_pendientes(db_session, mucho_despues) == 1
    db_session.refresh(orden)
    assert orden.recibido_automatico is True and orden.recibido_confirmado_en is not None
    assert orden.estado == EstadoOrden.entregado.value  # falta la factura
    assert "Dimos por recibida tu operación" in _titulos(db_session, cliente.id)


def test_marcar_entregado_avisa_el_plazo_al_comprador(client, db_session, escenario):
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    orden.estado = EstadoOrden.bodega_local.value
    db_session.commit()
    r = client.put(f"/ordenes/{orden.id}/estado", json={"estado": "entregado"}, headers=auth_headers_for(dueño))
    assert r.status_code == 200, r.text
    db_session.refresh(orden)
    assert orden.entregado_en is not None
    aviso = db_session.query(Notificacion).filter_by(usuario_id=cliente.id, titulo="¿Recibiste tu pedido completo?").one()
    assert "antes del final del" in aviso.mensaje


def test_la_importadora_ve_a_su_cliente_y_el_comprador_no_se_ve_a_si_mismo(client, db_session, escenario):
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    cliente.nombre, cliente.apellido, cliente.ciudad, cliente.whatsapp = "Paula", "Gómez", "Medellín", "3001234567"
    db_session.commit()
    vista_empresa = client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(dueño)).json()
    assert vista_empresa["cliente"] == {
        "nombre": "Paula Gómez", "negocio": None, "ciudad": "Medellín", "email": cliente.email,
        "telefono": None, "whatsapp": "3001234567",
    }
    assert client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(cliente)).json()["cliente"] is None
