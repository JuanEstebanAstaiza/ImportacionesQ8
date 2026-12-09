"""Módulos › Publicar sin revisión.

Apagado (lo normal) la solicitud nace «en revisión» y el equipo la publica.
Encendido se publica al crearla, con el mismo plazo y reparto, salvo que traiga
la cotización del proveedor: ese archivo lo sigue mirando una persona.
"""
from models.documental import Archivo
from models.evento import Evento
from conftest import crear_usuario_con_token

SOLICITUD = {"modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Termo",
             "descripcion_cliente": "Termo de acero 500 ml", "linea_producto": "Hogar",
             "tipo_calidad": "estandar", "cantidad_minima": 100}


def _encender(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    r = client.put("/admin/modulos", json={"publicar_sin_revision": True}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["publicar_sin_revision"]["activo"] is True


def test_apagado_la_solicitud_espera_la_revision(client, db_session):
    _, headers = crear_usuario_con_token(db_session)
    r = client.post("/cotizaciones", json=SOLICITUD, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["estado"] == "en_revision" and r.json()["fecha_publicacion"] is None


def test_encendido_se_publica_al_crearla(client, db_session):
    _encender(client, db_session)
    _, headers = crear_usuario_con_token(db_session)
    r = client.post("/cotizaciones", json=SOLICITUD, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["estado"] == "abierta"
    assert r.json()["fecha_publicacion"] and r.json()["fecha_limite_propuestas"]
    evento = db_session.query(Evento).filter_by(cotizacion_id=r.json()["id"], tipo="solicitud_publicar").one()
    assert evento.datos["sin_revision"] is True


def test_con_la_cotizacion_del_proveedor_sigue_pasando_por_revision(client, db_session):
    _encender(client, db_session)
    usuario, headers = crear_usuario_con_token(db_session)
    archivo = Archivo(owner_user_id=usuario.id, nombre="cotizacion.pdf", extension="pdf",
                      mime_type="application/pdf", tipo_recurso="documento", origen="manual")
    db_session.add(archivo)
    db_session.commit()
    r = client.post("/cotizaciones", json={**SOLICITUD, "tiene_proveedor": True,
                                           "cotizacion_proveedor_archivo_id": archivo.id}, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["estado"] == "en_revision"
