"""Cuentas de prueba: siguen activas, pero las reales no las ven ni suman en las cifras."""
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.cotizacion import Cotizacion
from models.resena import ResenaImportador
from services import cuentas_prueba

pytestmark = pytest.mark.usefixtures("sin_revision")


def _empresa(db, nombre, *, prueba=False, pais="China"):
    empresa, dueno = crear_empresa_importadora(
        db, nombre_empresa=nombre, email_dueño=f"d_{uuid4().hex[:8]}@example.com", paises_origen=[pais])
    empresa.es_prueba = prueba
    db.commit()
    return empresa, dueno


def _comprador(db, *, prueba=False):
    usuario, headers = crear_usuario_con_token(db)
    usuario.es_prueba = prueba
    db.commit()
    return usuario, headers


def _pedir(client, headers, **extra):
    return client.post("/cotizaciones", json={
        "modalidad": "abierta", "foto_producto": "https://example.com/f.jpg", "nombre_producto": "Camisa",
        "descripcion_cliente": "Camisas de algodón para vender", "pais_importacion": "China",
        "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 100, "incoterm": "FOB", "ciudad_entrega": "Medellín",
        **extra,
    }, headers=headers)


def test_el_directorio_separa_prueba_y_reales(client, db_session):
    real, _ = _empresa(db_session, "Real SAS")
    prueba, dueno_prueba = _empresa(db_session, "Importadora Demo", prueba=True)
    _, h_real = _comprador(db_session)
    _, h_prueba = _comprador(db_session, prueba=True)
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")

    def nombres(headers=None, ruta="/importadores"):
        return {e["nombre_empresa"] for e in client.get(ruta, headers=headers or {}).json()}

    for ruta in ("/importadores", "/importadores/destacados"):
        assert nombres(ruta=ruta) == {"Real SAS"}
        assert nombres(h_real, ruta) == {"Real SAS"}
        assert nombres(h_prueba, ruta) == {"Importadora Demo"}
        assert nombres(auth_headers_for(dueno_prueba), ruta) == {"Importadora Demo"}
        assert nombres(h_admin, ruta) == {"Real SAS", "Importadora Demo"}
    assert client.get(f"/importadores/{prueba.id}").status_code == 404
    assert client.get(f"/importadores/{prueba.id}", headers=h_real).status_code == 404
    assert client.get(f"/importadores/{prueba.id}", headers=h_prueba).status_code == 200
    assert client.get(f"/importadores/{real.id}", headers=h_prueba).status_code == 404


def test_una_dirigida_no_cruza_de_lado(client, db_session):
    real, _ = _empresa(db_session, "Real SAS")
    prueba, _ = _empresa(db_session, "Importadora Demo", prueba=True)
    _, h_real = _comprador(db_session)
    _, h_prueba = _comprador(db_session, prueba=True)
    dirigida = lambda h, e: _pedir(client, h, modalidad="dirigida", importador_id=e.id).status_code  # noqa: E731
    assert dirigida(h_real, prueba) == 404
    assert dirigida(h_prueba, real) == 404
    assert dirigida(h_prueba, prueba) == 201
    assert dirigida(h_real, real) == 201


def test_una_abierta_de_prueba_solo_llega_a_importadoras_de_prueba(client, db_session):
    from services import configuracion

    configuracion.guardar(db_session, configuracion.CLAVE_MODO_ASIGNACION, "automatica")
    db_session.commit()
    try:
        real, _ = _empresa(db_session, "Real SAS")
        prueba, _ = _empresa(db_session, "Importadora Demo", prueba=True)
        _, h_real = _comprador(db_session)
        _, h_prueba = _comprador(db_session, prueba=True)
        from services.asignacion import cotizaciones_asignadas

        de_prueba, de_real = _pedir(client, h_prueba), _pedir(client, h_real)
        assert de_prueba.status_code == de_real.status_code == 201, de_prueba.text
        assert cotizaciones_asignadas(db_session, prueba.id) == {de_prueba.json()["id"]}
        assert cotizaciones_asignadas(db_session, real.id) == {de_real.json()["id"]}
    finally:
        configuracion.guardar(db_session, configuracion.CLAVE_MODO_ASIGNACION, "manual")
        db_session.commit()


def test_el_admin_no_asigna_una_solicitud_real_a_una_empresa_de_prueba(client, db_session):
    prueba, _ = _empresa(db_session, "Importadora Demo", prueba=True)
    _, h_real = _comprador(db_session)
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    cid = _pedir(client, h_real).json()["id"]
    r = client.post(f"/admin/solicitudes-abiertas/{cid}/asignar", json={"importador_ids": [prueba.id]}, headers=h_admin)
    assert r.status_code == 409, r.text
    candidatos = client.get(f"/admin/solicitudes-abiertas/{cid}/candidatos", headers=h_admin).json()["candidatos"]
    assert prueba.id not in {c["importador_id"] for c in candidatos}


def test_las_metricas_del_admin_no_cuentan_lo_de_prueba(client, db_session):
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    _empresa(db_session, "Real SAS")
    comprador, h = _comprador(db_session)
    _pedir(client, h)
    antes = client.get("/admin/metricas", headers=h_admin).json()
    r = client.get(f"/admin/usuarios/{comprador.id}/prueba", headers=h_admin)
    assert r.json() == {"solicitudes": 1, "propuestas": 0, "operaciones": 0, "lotes": 0}
    r = client.put(f"/admin/usuarios/{comprador.id}/prueba", json={"es_prueba": True}, headers=h_admin)
    assert r.status_code == 200 and r.json()["cuenta_prueba"] is True and r.json()["activo"] is True
    marcada = client.get("/admin/metricas", headers=h_admin).json()
    assert marcada["total_cotizaciones"] == antes["total_cotizaciones"] - 1
    # Quitar la marca no borra nada: solo vuelve a contar.
    client.put(f"/admin/usuarios/{comprador.id}/prueba", json={"es_prueba": False}, headers=h_admin)
    assert client.get("/admin/metricas", headers=h_admin).json() == antes


def test_marcar_la_cuenta_de_una_importadora_marca_a_la_empresa_y_su_equipo(client, db_session):
    from conftest import crear_asesor_equipo

    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    empresa, dueno = _empresa(db_session, "Importadora Demo")
    asesor = crear_asesor_equipo(db_session, empresa.id, f"a_{uuid4().hex[:6]}@example.com")
    r = client.put(f"/admin/usuarios/{dueno.id}/prueba", json={"es_prueba": True}, headers=h_admin)
    assert r.status_code == 200 and r.json()["cuenta_prueba"] is True
    db_session.expire_all()
    assert empresa.es_prueba is True
    assert client.get("/usuarios/me", headers=auth_headers_for(asesor)).json()["cuenta_prueba"] is True
    r = client.put(f"/admin/importadores/{empresa.id}/prueba", json={"es_prueba": False}, headers=h_admin)
    assert r.status_code == 200 and r.json()["es_prueba"] is False
    assert client.get("/usuarios/me", headers=auth_headers_for(asesor)).json()["cuenta_prueba"] is False


def test_solo_el_admin_marca_y_el_equipo_no_se_marca(client, db_session):
    admin, h_admin = crear_usuario_con_token(db_session, rol="admin")
    usuario, h = _comprador(db_session)
    assert client.put(f"/admin/usuarios/{usuario.id}/prueba", json={"es_prueba": True}, headers=h).status_code == 403
    assert client.put(f"/admin/usuarios/{admin.id}/prueba", json={"es_prueba": True}, headers=h_admin).status_code == 400


def test_una_resena_de_prueba_no_mueve_la_nota_de_una_empresa_real(client, db_session):
    from models.orden import Orden

    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    empresa, _ = _empresa(db_session, "Real SAS")
    autor, _ = _comprador(db_session)
    cotizacion = Cotizacion(id=str(uuid4()), solicitante_id=autor.id, importador_id=empresa.id, modalidad="dirigida",
                            foto_producto="x", nombre_producto="Camisa", descripcion_cliente="Camisas",
                            pais_importacion="China", linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=1, incoterm="FOB",
                            estado="orden_activa")
    db_session.add(cotizacion)
    db_session.commit()
    orden = Orden(id=str(uuid4()), cotizacion_id=cotizacion.id, solicitante_id=autor.id, importador_id=empresa.id,
                  estado="cerrada", precio_acordado_usd=1)
    db_session.add(orden)
    db_session.commit()
    db_session.add(ResenaImportador(importador_id=empresa.id, orden_id=orden.id, autor_usuario_id=autor.id,
                                    calificacion=1))
    db_session.commit()
    assert client.get(f"/resenas/importador/{empresa.id}/resumen").json()["total"] == 1
    client.put(f"/admin/usuarios/{autor.id}/prueba", json={"es_prueba": True}, headers=h_admin)
    assert client.get(f"/resenas/importador/{empresa.id}/resumen").json()["total"] == 0
    db_session.refresh(empresa)
    assert empresa.calificacion_promedio == 0
    assert cuentas_prueba.marcas(db_session, [orden]) == {orden.id}
    assert client.get("/admin/metricas", headers=h_admin).json()["ordenes_en_disputa"] == 0
