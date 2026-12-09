"""Comprador anónimo para la importadora (I2): tipo de negocio, ciudad y si ya importó.

Nunca nombre, empresa, documento ni datos de contacto; el comprador no lo recibe.
"""
from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.usuario import Usuario

PAYLOAD = {
    "pais_importacion": "China", "nombre_producto": "Termos", "linea_producto": "Textiles",
    "descripcion_cliente": "Termos de acero inoxidable de 500 ml con tapa", "tipo_calidad": "estandar",
    "cantidad_minima": 100, "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín",
    "lugar_recepcion": "Oficina", "tiene_proveedor": False,
}


def test_la_importadora_ve_quien_pide_sin_saber_quien_es(client, db_session, sin_revision):
    empresa, dueño = crear_empresa_importadora(db_session)
    comprador, h_comprador = crear_usuario_con_token(db_session, rol="solicitante")
    usuario = db_session.query(Usuario).filter(Usuario.id == comprador.id).first()
    usuario.tipo_negocio = "Tienda en línea, escríbeme al 3001234567"
    usuario.ciudad = "Cali"
    usuario.importaciones_fuera_plataforma = 0
    db_session.commit()

    creada = client.post("/cotizaciones", json={**PAYLOAD, "modalidad": "dirigida", "importador_id": str(empresa.id)},
                         headers=h_comprador)
    assert creada.status_code == 201, creada.text
    ruta = f"/cotizaciones/{creada.json()['id']}"

    vista = client.get(ruta, headers=auth_headers_for(dueño)).json()
    resumen = vista["resumen_comprador"]
    assert resumen == {"tipo_negocio": "Tienda en línea, escríbeme al [dato de contacto oculto]",
                       "ciudad": "Cali", "ha_importado": False}
    assert vista["solicitante_id"] is None
    texto = str(resumen)
    assert all(dato not in texto for dato in (usuario.nombre, usuario.email) if dato)

    # Ya importó por fuera de la plataforma: la importadora lo sabe.
    usuario.importaciones_fuera_plataforma = 2
    db_session.commit()
    assert client.get(ruta, headers=auth_headers_for(dueño)).json()["resumen_comprador"]["ha_importado"] is True

    # El comprador no recibe su propio resumen anónimo.
    assert client.get(ruta, headers=h_comprador).json()["resumen_comprador"] is None
