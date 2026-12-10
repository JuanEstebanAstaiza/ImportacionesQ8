"""Revisión 9 dic, Fase 7: datos de mercado en Tendencias y vista «Demanda»."""
import json

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token

from models.cotizacion import Cotizacion
from models.tendencias_virales import TendenciaItem
from services import tendencias_virales as svc

PAYLOAD = {
    "pais_importacion": "China", "nombre_producto": "Termos",
    "descripcion_cliente": "Descripción del producto de prueba", "linea_producto": "Textiles",
    "tipo_calidad": "estandar", "cantidad_minima": 300, "incoterm": "FOB",
    "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina",
    "tiene_proveedor": False, "modalidad": "abierta",
}


def _item(db, usuario_id, **extra):
    item = TendenciaItem(url_origen="https://www.tiktok.com/@a/video/1", url_normalizada=f"tiktok:{extra.get('id', '1')}",
                         plataforma="tiktok", enviado_por=usuario_id, rol_remitente="equipo", nombre="Termo viral",
                         categoria="Textil", estado="publicado", **extra)
    db.add(item)
    db.commit()
    return item


def test_la_ficha_trae_los_datos_de_mercado_con_margen(db_session, monkeypatch):
    usuario, _ = crear_usuario_con_token(db_session, rol="admin")
    item = _item(db_session, usuario.id, precio_fob_usd=2.0, precio_venta_cop=20000, cantidad_minima=500,
                 requisitos=json.dumps(["INVIMA"]), tiempo_embarque="35 días")
    monkeypatch.setattr("services.trm.obtener_trm", lambda db: {"valor": 4000.0})
    mercado = svc.datos_mercado(db_session, item)
    assert mercado["requisitos"] == ["INVIMA"]
    assert mercado["margen_fob_pct"] == 60.0  # (20000 - 2 × 4000) / 20000


def test_sin_datos_de_mercado_la_ficha_no_trae_el_bloque(db_session):
    usuario, _ = crear_usuario_con_token(db_session, rol="admin")
    item = _item(db_session, usuario.id, id="sin-datos")
    assert svc.datos_mercado(db_session, item) is None


def test_la_demanda_cuenta_sin_nombres_y_marca_mis_lineas(client, db_session):
    empresa, dueño = crear_empresa_importadora(db_session, nombre_empresa="Demanda SAS", email_dueño="demanda@example.com",
                                               especialidad_producto=["Textil"])
    comprador, headers = crear_usuario_con_token(db_session, rol="solicitante")
    item = _item(db_session, comprador.id, id="demanda")
    creada = client.post("/cotizaciones", json=PAYLOAD, headers=headers)
    assert creada.status_code == 201, creada.text
    db_session.query(Cotizacion).filter(Cotizacion.id == creada.json()["id"]).update(
        {Cotizacion.tendencia_item_id: item.id, Cotizacion.estado: "abierta"})
    db_session.commit()

    respuesta = client.get("/tendencias/demanda", headers=auth_headers_for(dueño))
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    producto = next(p for p in datos["productos"] if p["item_id"] == item.id)
    assert producto["solicitudes"] == 1 and producto["unidades"] == 300
    assert producto["ciudades"] == [{"ciudad": "Medellín", "solicitudes": 1}]
    textil = next(c for c in datos["categorias"] if c["categoria"] == "Textil")
    assert textil["en_mis_lineas"] is True
    texto = json.dumps(datos, ensure_ascii=False)
    assert comprador.email not in texto and (comprador.nombre or "@@") not in texto


def test_el_comprador_no_ve_la_demanda_y_la_empresa_agrega_lineas(client, db_session):
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    assert client.get("/tendencias/demanda", headers=comprador).status_code == 403
    empresa, dueño = crear_empresa_importadora(db_session, nombre_empresa="Lineas SAS", email_dueño="lineas@example.com",
                                               especialidad_producto=["Textil"])
    r = client.post("/tendencias/demanda/lineas", json={"linea": "alimentos"}, headers=auth_headers_for(dueño))
    assert r.status_code == 200, r.text
    assert r.json()["especialidad_producto"] == ["Textil", "Alimentos"]
