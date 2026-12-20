"""Cotizar por presupuesto y ajustar la cantidad (bloque 1, punto 9).

El comprador pide por cantidad exacta, aproximada o con un presupuesto; la importadora
responde con 1 a 3 escalones; el comprador elige cualquier cantidad dentro de ellos y la
importadora confirma, actualiza el precio o dice que no puede.
"""
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_usuario_con_token
from models.cotizacion import Cotizacion
from models.notificacion import Notificacion
from models.orden import HitoPagoOrden, Orden
from models.propuesta import EstadoPropuesta, Propuesta
from schemas.cotizacion import CotizacionCreate
from services import formulario_propuesta as fp
from tests.test_formulario_propuesta import escenario  # noqa: F401 (fixture)
from tests.test_propuesta_en_bodega import BOTELLA, _enviar, _fotos, formato_unico, limpiar  # noqa: F401

# Los escalones del artefacto: 500 a $15.900, 650 a $14.900 y 800 a $13.900 (con IVA).
# Aquí van sin IVA, como las líneas: 13.361, 12.521 y 11.681 dan esos precios con el 19 %.
ESCALONES = [{"cantidad": 500}, {"cantidad": 650, "precio_unidad": 12_521}, {"cantidad": 800, "precio_unidad": 11_681}]
LINEAS_500 = {"producto": 8000, "flete_internacional": 2000, "aranceles": 1700, "transporte_bodega": 600, "servicio": 1061}


def _con_escalones(**cambios):
    return {**BOTELLA, "cantidad": 500, "lineas": LINEAS_500,
            "escalones": [{**ESCALONES[0], "lineas": LINEAS_500}, *ESCALONES[1:]], **cambios}


def _solicitud(**cambios):
    base = dict(
        pais_importacion="China", nombre_producto="Botella de vidrio 1 L", descripcion_cliente="Botella de vidrio con tapa",
        linea_producto="Hogar", tipo_calidad="estandar", fotos_producto=["https://x.co/a.jpg"], modalidad="abierta",
    )
    return CotizacionCreate(**{**base, **cambios})


# ---------- la solicitud ----------

def test_la_solicitud_pide_cantidad_o_presupuesto():
    assert _solicitud(cantidad_minima=600, modo_cantidad="aprox").cantidad_minima == 600
    # Con presupuesto la cantidad es opcional («No sé»), y el rango se guarda.
    s = _solicitud(modo_cantidad="presupuesto", presupuesto_min_cop=8_000_000, presupuesto_max_cop=10_000_000)
    assert (s.cantidad_minima, s.presupuesto_min_cop, s.presupuesto_max_cop) == (None, 8_000_000, 10_000_000)
    # Sin presupuesto no se guarda el rango aunque venga.
    s = _solicitud(cantidad_minima=600, presupuesto_min_cop=1, presupuesto_max_cop=2)
    assert s.presupuesto_min_cop is None and s.presupuesto_max_cop is None
    for cambios, mensaje in [
        ({}, "Indica una cantidad mayor a cero"),
        ({"cantidad_minima": 2.5}, "Indica una cantidad mayor a cero"),
        ({"modo_cantidad": "presupuesto", "presupuesto_min_cop": 8_000_000}, "Escribe cuánto quieres invertir"),
        ({"modo_cantidad": "presupuesto", "presupuesto_min_cop": 9_000_000, "presupuesto_max_cop": 8_000_000},
         "El valor «hasta» debe ser mayor que «desde»."),
    ]:
        with pytest.raises(ValueError, match=mensaje):
            _solicitud(**cambios)


def test_una_solicitud_por_presupuesto_se_guarda_sin_cantidad(client, db_session):
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    r = client.post("/cotizaciones", headers=comprador, json={
        "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Botella de vidrio 1 L",
        "descripcion_cliente": "Botella de vidrio con tapa de bambú", "linea_producto": "Hogar",
        "tipo_calidad": "estandar", "modo_cantidad": "presupuesto",
        "presupuesto_min_cop": 8_000_000, "presupuesto_max_cop": 10_000_000,
    })
    assert r.status_code == 201, r.text
    c = db_session.query(Cotizacion).filter_by(id=r.json()["id"]).one()
    assert (c.modo_cantidad, c.cantidad_minima, c.presupuesto_min_cop, c.presupuesto_max_cop) == (
        "presupuesto", None, 8_000_000, 10_000_000)
    assert r.json()["presupuesto_max_cop"] == 10_000_000


# ---------- los escalones ----------

def test_cada_escalon_tiene_su_precio_y_las_lineas_se_reparten():
    f = fp.FormularioPropuesta(**_con_escalones())
    assert [e.cantidad for e in f.escalones] == [500, 650, 800]
    assert [e.precio_unidad for e in f.escalones] == [13_361, 12_521, 11_681]
    # Las líneas de cada escalón suman su precio; el producto se lleva el redondeo.
    for e in f.escalones:
        assert sum(getattr(e.lineas, x) for x in fp.LINEAS) == e.precio_unidad
    t = fp.calcular(f)
    assert (t["unitario_cop"], t["total_cop"]) == (15_900, 15_900 * 500)
    # Con 720 unidades vale el precio del escalón de 650.
    f = fp.FormularioPropuesta(**_con_escalones(cantidad=720))
    t = fp.calcular(f)
    assert (t["unitario_cop"], t["total_cop"]) == (14_900, 10_728_000)
    assert fp.calcular_empaque(f)["cajas"] == 8


def test_los_escalones_se_validan():
    for cambios, mensaje in [
        ({"escalones": [*ESCALONES[:1], {"cantidad": 500, "precio_unidad": 1}]}, "cantidad distinta"),
        ({"escalones": [*ESCALONES, {"cantidad": 900, "precio_unidad": 1}]}, "hasta 3 escalones"),
        ({"cantidad": 400}, "menor que la del primer escalón"),
    ]:
        with pytest.raises(ValueError, match=mensaje):
            fp.FormularioPropuesta(**_con_escalones(**cambios))
    sin_precio = _con_escalones(escalones=[ESCALONES[0], {"cantidad": 650}])
    assert fp.falta_para_enviar(fp.FormularioPropuesta(**sin_precio)) == fp.MENSAJE_ESCALON_PRECIO


def test_el_rango_va_del_primer_escalon_al_doble_del_ultimo():
    f = fp.FormularioPropuesta(**_con_escalones()).model_dump(mode="json")
    assert fp.rango_de_cantidad(f) == (500, 1600)
    # El mínimo del proveedor manda si es mayor.
    assert fp.rango_de_cantidad({**f, "pide_minimo": True, "cantidad_minima": 600}) == (600, 1600)
    # Sin escalones, la cantidad cotizada es el único.
    sin = fp.FormularioPropuesta(**BOTELLA).model_dump(mode="json")
    assert fp.rango_de_cantidad(sin) == (650, 1300)


# ---------- el comprador elige la cantidad ----------

@pytest.fixture()
def propuesta(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    r = _enviar(client, dueño, cotizacion, {**_con_escalones(), "fotos": _fotos(db_session, dueño)})
    assert r.status_code == 201, r.text
    return db_session.query(Propuesta).filter_by(id=r.json()["id"]).one(), dueño, cliente, cotizacion


def _elegir(client, propuesta, cliente, cantidad):
    return client.post(f"/propuestas/{propuesta.id}/pre-aceptar", headers=auth_headers_for(cliente),
                       json={"aceptar": True, "cantidad": cantidad})


def test_elegir_otra_cantidad_crea_una_version_con_su_precio(client, db_session, propuesta):
    p, dueño, cliente, cotizacion = propuesta
    r = _elegir(client, p, cliente, 720)
    assert r.status_code == 200, r.text
    db_session.refresh(p)
    datos = fp.leer(p.condiciones_adicionales)
    assert (p.cantidad, p.revisiones, p.version_elegida, p.preaceptada_por_solicitante) == (720, 1, 2, True)
    assert datos["totales"]["total_cop"] == 10_728_000 and datos["empaque"]["cajas"] == 8
    assert datos["cantidad_del_comprador"] == 720
    # La versión anterior queda en el historial.
    versiones = client.get(f"/propuestas/{p.id}/versiones", headers=auth_headers_for(cliente)).json()
    assert [v["cantidad"] for v in versiones] == [720, 500] and versiones[0]["elegida"]
    # Confirmada, la operación nace con esa cantidad y su anticipo.
    assert client.post(f"/propuestas/{p.id}/pre-aceptar", headers=auth_headers_for(dueño),
                       json={"aceptar": True}).status_code == 200
    orden = db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).one()
    hitos = db_session.query(HitoPagoOrden).filter_by(orden_id=orden.id).order_by(HitoPagoOrden.numero).all()
    assert [h.monto_cop for h in hitos] == [5_364_000, 5_364_000]


def test_fuera_de_los_escalones_se_pide_el_precio(client, db_session, propuesta):
    p, dueño, cliente, _ = propuesta
    for cantidad in (300, 1700):
        r = _elegir(client, p, cliente, cantidad)
        assert r.status_code == 409 and "Pide el precio" in r.json()["detail"]
    assert _elegir(client, p, cliente, 720.5).status_code == 422
    ruta = f"/propuestas/{p.id}/pedir-actualizacion"
    h = auth_headers_for(cliente)
    assert client.post(ruta, headers=h, json={"cantidad": 650}).status_code == 409  # ya tiene precio
    r = client.post(ruta, headers=h, json={"cantidad": 300})
    assert r.status_code == 200 and r.json()["cantidad_pedida"] == 300
    avisos = db_session.query(Notificacion).filter(Notificacion.usuario_id == dueño.id,
                                                   Notificacion.titulo.like("Te piden precio para 300%")).count()
    assert avisos == 1
    client.post(ruta, headers=h, json={"cantidad": 300})  # repetir no avisa dos veces
    assert db_session.query(Notificacion).filter(Notificacion.usuario_id == dueño.id,
                                                 Notificacion.titulo.like("Te piden precio para 300%")).count() == 1
    # La importadora actualiza la misma propuesta con un escalón de 300 y se limpia el pedido.
    nueva = {**_con_escalones(cantidad=300, escalones=[{"cantidad": 300, "lineas": LINEAS_500}, *ESCALONES[1:]]),
             "fotos": _fotos(db_session, dueño)}
    r = client.put(f"/propuestas/{p.id}", headers=auth_headers_for(dueño), json={"cotizacion_id": p.cotizacion_id, "formulario": nueva})
    assert r.status_code == 200, r.text
    db_session.refresh(p)
    assert p.cantidad_pedida is None and p.actualizacion_pedida_en is None and p.cantidad == 300


def test_la_importadora_actualiza_el_precio_o_no_puede(client, db_session, propuesta):
    p, dueño, cliente, cotizacion = propuesta
    assert _elegir(client, p, cliente, 720).status_code == 200
    # Elegida, no se puede cambiar la cantidad sin retirar la elección.
    assert _elegir(client, p, cliente, 800).status_code == 409
    # «No puedo con esa cantidad»: la propuesta sigue en pie y no cuenta como incumplimiento.
    r = client.post(f"/propuestas/{p.id}/no-confirmar", headers=auth_headers_for(dueño),
                    json={"motivo": "El proveedor no tiene stock", "solo_cantidad": True})
    assert r.status_code == 200, r.text
    db_session.refresh(p)
    assert p.estado == EstadoPropuesta.pendiente.value and not p.preaceptada_por_solicitante
    assert db_session.query(Notificacion).filter(
        Notificacion.usuario_id == cliente.id, Notificacion.titulo == "La importadora no puede con 720 unidades").count() == 1
    # Elige 800; la importadora sube el precio: la elección se retira y el comprador vuelve a elegir.
    assert _elegir(client, p, cliente, 800).status_code == 200
    db_session.refresh(p)
    formulario = fp.leer(p.condiciones_adicionales)["formulario"]
    formulario["escalones"][2]["precio_unidad"] = 12_000
    r = client.put(f"/propuestas/{p.id}", headers=auth_headers_for(dueño),
                   json={"cotizacion_id": cotizacion.id, "formulario": formulario})
    assert r.status_code == 200, r.text
    db_session.refresh(p)
    assert not p.preaceptada_por_solicitante and p.cantidad == 800
    assert fp.leer(p.condiciones_adicionales)["totales"]["unitario_cop"] == 14_280
    assert db_session.query(Notificacion).filter(
        Notificacion.usuario_id == cliente.id,
        Notificacion.titulo == "Actualizaron el precio de la propuesta que elegiste").count() == 1


def test_sin_escalones_tambien_se_ajusta_la_cantidad(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    r = _enviar(client, dueño, cotizacion, {**BOTELLA, "fotos": _fotos(db_session, dueño)})
    p = db_session.query(Propuesta).filter_by(id=r.json()["id"]).one()
    assert _elegir(client, p, cliente, 700).status_code == 200
    db_session.refresh(p)
    datos = fp.leer(p.condiciones_adicionales)
    assert datos["totales"]["total_cop"] == 14_899 * 700
    assert [e["cantidad"] for e in datos["formulario"]["escalones"]] == [650]
    assert _elegir(client, p, cliente, 700).status_code == 200  # la misma cantidad otra vez no cambia nada


def test_presupuesto_sin_cantidad_no_rompe_la_asignacion(db_session, escenario):
    from services.asignacion import _criterio_capacidad, _criterio_pedido_minimo

    importador, _, _, _, cotizacion = escenario
    cotizacion.cantidad_minima = None
    importador.pedido_minimo, importador.capacidad_volumen = 100, 1000
    assert _criterio_pedido_minimo(importador, cotizacion)["cumple"] is None
    assert _criterio_capacidad(importador, cotizacion)["cumple"] is None
    db_session.rollback()
