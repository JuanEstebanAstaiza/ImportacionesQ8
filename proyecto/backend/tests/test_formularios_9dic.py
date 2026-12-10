"""Revisión 9 dic, Fase 6: formularios (puntos 39 y 46)."""
from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token

PAYLOAD = {
    "pais_importacion": "China", "nombre_producto": "Termos",
    "descripcion_cliente": "Descripción del producto de prueba", "linea_producto": "Textil",
    "tipo_calidad": "estandar", "cantidad_minima": 10, "incoterm": "FOB",
    "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina",
    "tiene_proveedor": False,
}


def test_la_cola_de_revision_dice_a_que_importadora_va_la_dirigida(client, db_session):
    empresa, _ = crear_empresa_importadora(db_session, nombre_empresa="Destino SAS", email_dueño="destino@example.com",
                                           especialidad_producto=["Textil"])
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    creada = client.post("/cotizaciones", json={**PAYLOAD, "modalidad": "dirigida", "importador_id": str(empresa.id)},
                         headers=comprador)
    assert creada.status_code == 201, creada.text
    cola = client.get("/cotizaciones/revision/pendientes", headers=admin).json()
    fila = next(c for c in cola if c["id"] == creada.json()["id"])
    assert fila["importador_destino_nombre"] == "Destino SAS"


def test_sin_condiciones_la_bodega_toma_la_ciudad_de_la_cuenta(client, db_session):
    empresa, dueño = crear_empresa_importadora(db_session, nombre_empresa="Bodega SAS", email_dueño="bodega@example.com")
    dueño.ciudad = "Cali"
    db_session.commit()
    respuesta = client.get("/condiciones-propuesta", headers=auth_headers_for(dueño))
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["bodega_ciudad"] == "Cali"
    assert respuesta.json()["configuradas"] is False
