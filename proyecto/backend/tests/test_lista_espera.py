"""Registro público apagado = lista de espera de apertura.

La cuenta se crea, entra y navega, pero no publica solicitudes. Al encender el
registro se liberan todas las que esperaban, y el equipo puede dejar entrar a una
antes desde Usuarios. Las importadoras y el equipo no se ven afectados.
"""
import pytest

from conftest import crear_usuario_con_token, registro_payload
from models.configuracion import CambioConfiguracionPlataforma, ConfiguracionPlataforma
from models.notificacion import Notificacion
from models.usuario import Usuario
from services.lista_espera import MENSAJE_EN_ESPERA

SOLICITUD = {"modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Termo",
             "descripcion_cliente": "Termo de acero 500 ml", "linea_producto": "Hogar",
             "tipo_calidad": "estandar", "cantidad_minima": 100}


@pytest.fixture(autouse=True)
def config_limpia(db_session):
    yield
    db_session.query(ConfiguracionPlataforma).filter(ConfiguracionPlataforma.clave.like("modulos.%")).delete(
        synchronize_session=False)
    db_session.query(CambioConfiguracionPlataforma).delete()
    db_session.commit()


def _modulos(client, admin, **valores):
    r = client.put("/admin/modulos", json=valores, headers=admin)
    assert r.status_code == 200, r.text
    return r.json()


def _en_espera(db_session):
    usuario, headers = crear_usuario_con_token(db_session)
    usuario.en_lista_espera = True
    db_session.commit()
    return usuario, headers


def test_registro_cerrado_deja_la_cuenta_en_espera(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    _modulos(client, admin, registro=False)
    r = client.post("/auth/register", json=registro_payload("espera@example.com"))
    assert r.status_code == 201, r.text
    assert r.json()["en_lista_espera"] is True
    assert db_session.query(Usuario).filter_by(email="espera@example.com").one().en_lista_espera is True


def test_en_espera_entra_pero_no_publica(client, db_session):
    _, headers = _en_espera(db_session)
    me = client.get("/usuarios/me", headers=headers)
    assert me.status_code == 200 and me.json()["en_lista_espera"] is True

    r = client.post("/cotizaciones", json=SOLICITUD, headers=headers)
    assert r.status_code == 403
    assert r.json()["detail"] == MENSAJE_EN_ESPERA


def test_abrir_el_registro_libera_a_todos_y_les_avisa(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    _modulos(client, admin, registro=False)
    primero, headers = _en_espera(db_session)
    segundo, _ = _en_espera(db_session)

    modulos = _modulos(client, admin, registro=True)
    assert modulos["registro"]["activo"] is True

    db_session.expire_all()
    for usuario in (primero, segundo):
        assert db_session.get(Usuario, usuario.id).en_lista_espera is False
        assert db_session.query(Notificacion).filter_by(usuario_id=usuario.id).count() == 1
    assert client.post("/cotizaciones", json=SOLICITUD, headers=headers).status_code == 201


def test_el_admin_deja_entrar_a_una_cuenta_antes(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    esperando, _ = _en_espera(db_session)
    otro, _ = _en_espera(db_session)

    filtrados = client.get("/admin/usuarios", params={"en_lista_espera": True}, headers=admin)
    assert filtrados.status_code == 200
    assert {u["id"] for u in filtrados.json()} == {esperando.id, otro.id}

    r = client.put(f"/admin/usuarios/{esperando.id}/lista-espera", json={"en_lista_espera": False}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["en_lista_espera"] is False
    db_session.expire_all()
    assert db_session.get(Usuario, otro.id).en_lista_espera is True
    assert db_session.query(Notificacion).filter_by(usuario_id=esperando.id).count() == 1

    # Repetir no vuelve a avisar.
    client.put(f"/admin/usuarios/{esperando.id}/lista-espera", json={"en_lista_espera": False}, headers=admin)
    assert db_session.query(Notificacion).filter_by(usuario_id=esperando.id).count() == 1


def test_solo_el_admin_maneja_la_lista(client, db_session):
    esperando, headers = _en_espera(db_session)
    r = client.put(f"/admin/usuarios/{esperando.id}/lista-espera", json={"en_lista_espera": False}, headers=headers)
    assert r.status_code == 403
