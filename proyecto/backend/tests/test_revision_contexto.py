"""Z1: el equipo ve quién pide, hace cuánto llegó, los contactos que se ocultan
al publicar y el historial de acciones de la solicitud."""
from conftest import crear_usuario_con_token
from models.usuario import Usuario


def test_contexto_de_revision(client, db_session, monkeypatch):
    from services import modulos

    monkeypatch.setattr(modulos, "activo", lambda db, modulo: modulo == "cotizaciones_abiertas")
    comprador, h_comprador = crear_usuario_con_token(db_session, rol="solicitante", nombre="Laura Compras")
    _, h_admin = crear_usuario_con_token(db_session, rol="admin", nombre="Ana Revisora")
    db_session.query(Usuario).filter(Usuario.id == comprador.id).update({"ciudad": "Pereira"})
    db_session.commit()
    creada = client.post("/cotizaciones", json={
        "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Termos",
        "descripcion_cliente": "Termos de acero; escríbeme al 3001234567 o a laura@correo.com",
        "linea_producto": "Hogar", "tipo_calidad": "estandar", "cantidad_minima": 100,
        "foto_producto": "/imagen.png", "ciudad_entrega": "Pereira", "lugar_recepcion": "Oficina", "tiene_proveedor": False,
    }, headers=h_comprador)
    assert creada.status_code == 201, creada.text
    ruta = f"/cotizaciones/revision/{creada.json()['id']}/contexto"

    assert client.get(ruta, headers=h_comprador).status_code == 403
    contexto = client.get(ruta, headers=h_admin).json()
    assert contexto["comprador"]["nombre"] == "Laura Compras" and contexto["comprador"]["ciudad"] == "Pereira"
    assert contexto["llego_en"]
    valores = {c["valor"] for c in contexto["contactos_detectados"]}
    assert any("3001234567" in v for v in valores) and any("laura@correo.com" in v for v in valores)
    assert {c["campo"] for c in contexto["contactos_detectados"]} == {"Descripción"}

    r = client.post(f"/cotizaciones/{creada.json()['id']}/revision",
                    json={"accion": "devolver", "mensaje": "Quita el teléfono y el correo."}, headers=h_admin)
    assert r.status_code == 200, r.text
    historial = client.get(ruta, headers=h_admin).json()["historial"]
    devolucion = [h for h in historial if h["estado_nuevo"] == "devuelta"]
    assert devolucion and devolucion[-1]["quien"] == "Ana Revisora" and devolucion[-1]["fecha"]
