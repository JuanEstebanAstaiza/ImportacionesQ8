"""Cupos de propuesta de una abierta e historial de versiones de una propuesta.

- Una abierta recibe hasta `propuestas_por_abierta` propuestas (2 por defecto).
  La propuesta ocupa cupo al enviarse completa; el borrador no. La tercera da 409.
- Al llenarse el cupo, las demás empresas asignadas reciben aviso.
- `cerrar_cupo_al_elegir` (decisión J, apagado por defecto) cierra el cupo libre
  cuando el comprador elige.
- `GET /propuestas/{id}/versiones` devuelve la actual y las anteriores a cada
  edición, sin el desglose privado para el comprador.
"""
import json
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.configuracion import ConfiguracionPlataforma
from models.notificacion import Notificacion
from services import configuracion

pytestmark = pytest.mark.usefixtures("sin_revision")


@pytest.fixture()
def reparto(db_session):
    """Reparto manual con cupo de 3 empresas; deja la configuración como estaba."""
    configuracion.guardar(db_session, configuracion.CLAVE_MODO_ASIGNACION, "manual")
    configuracion.guardar(db_session, configuracion.CLAVE_CUPO_POR_SOLICITUD, "3")
    db_session.commit()
    yield
    db_session.query(ConfiguracionPlataforma).filter(
        (ConfiguracionPlataforma.clave.in_([configuracion.CLAVE_MODO_ASIGNACION, configuracion.CLAVE_CUPO_POR_SOLICITUD]))
        | ConfiguracionPlataforma.clave.like("importacion.%")
    ).delete(synchronize_session=False)
    db_session.commit()


def _empresa(db_session, pais):
    return crear_empresa_importadora(
        db_session,
        nombre_empresa=f"Empresa {uuid4().hex[:6]}",
        email_dueño=f"dueno_{uuid4().hex[:8]}@example.com",
        especialidad_producto=["Textiles"],
        paises_origen=[pais],
    )


def _abierta_con_tres(client, db_session):
    pais = f"P-{uuid4().hex[:6]}"
    empresas = [_empresa(db_session, pais) for _ in range(3)]
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    r = client.post("/cotizaciones", json={
        "modalidad": "abierta", "pais_importacion": pais, "nombre_producto": "Camisetas",
        "descripcion_cliente": "Camisetas de algodón con logo bordado en el pecho",
        "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 500,
    }, headers=comprador)
    assert r.status_code == 201, r.text
    cotizacion_id = r.json()["id"]
    r = client.post(f"/admin/solicitudes-abiertas/{cotizacion_id}/asignar",
                    json={"importador_ids": [str(e.id) for e, _ in empresas]}, headers=admin)
    assert r.status_code == 200, r.text
    return cotizacion_id, empresas, comprador, admin


def _propuesta(cotizacion_id, precio=2000.0, **extra):
    return {"cotizacion_id": cotizacion_id, "precio_ofrecido_usd": precio,
            "tiempo_estimado_entrega": "45 días", "incoterm": "DDP", **extra}


def test_el_cupo_se_ocupa_al_enviar_y_la_tercera_da_409(client, db_session, reparto):
    cotizacion_id, [(a, dueño_a), (b, dueño_b), (c, dueño_c)], comprador, _ = _abierta_con_tres(client, db_session)

    # C deja un borrador: no ocupa cupo.
    borrador = client.post("/propuestas/borrador", json=_propuesta(cotizacion_id, 900), headers=auth_headers_for(dueño_c))
    assert borrador.status_code == 201, borrador.text
    assert client.get(f"/cotizaciones/{cotizacion_id}", headers=comprador).json()["propuestas_enviadas"] == 0

    assert client.post("/propuestas", json=_propuesta(cotizacion_id, 1800), headers=auth_headers_for(dueño_a)).status_code == 201
    # La empresa ve cuántos cupos quedan (no de quién ni a qué precio).
    vista_b = client.get(f"/cotizaciones/{cotizacion_id}", headers=auth_headers_for(dueño_b)).json()
    assert (vista_b["propuestas_enviadas"], vista_b["cupo_propuestas"]) == (1, 2)
    assert client.post("/propuestas", json=_propuesta(cotizacion_id, 1700), headers=auth_headers_for(dueño_b)).status_code == 201

    # Cupo lleno: el borrador de C ya no se envía, y C recibió el aviso.
    r = client.post(f"/propuestas/{borrador.json()['id']}/enviar", headers=auth_headers_for(dueño_c))
    assert r.status_code == 409 and "Ya llegaron las propuestas" in r.json()["detail"]
    avisos = db_session.query(Notificacion).filter(
        Notificacion.usuario_id == str(dueño_c.id), Notificacion.titulo == "Esta solicitud ya recibió sus propuestas",
    ).all()
    assert len(avisos) == 1 and "2 propuestas" in avisos[0].mensaje
    # A y B, que enviaron, no reciben ese aviso.
    assert db_session.query(Notificacion).filter(
        Notificacion.usuario_id.in_([str(dueño_a.id), str(dueño_b.id)]),
        Notificacion.titulo == "Esta solicitud ya recibió sus propuestas",
    ).count() == 0
    assert client.get(f"/cotizaciones/{cotizacion_id}", headers=comprador).json()["propuestas_enviadas"] == 2


def test_el_admin_sube_el_cupo_y_entra_la_tercera(client, db_session, reparto):
    cotizacion_id, [(_, dueño_a), (_, dueño_b), (_, dueño_c)], _, admin = _abierta_con_tres(client, db_session)
    client.put("/admin/parametros-importacion", json={"propuestas_por_abierta": 3}, headers=admin)
    for dueño in (dueño_a, dueño_b, dueño_c):
        assert client.post("/propuestas", json=_propuesta(cotizacion_id), headers=auth_headers_for(dueño)).status_code == 201


def test_cerrar_cupo_al_elegir(client, db_session, reparto):
    cotizacion_id, [(_, dueño_a), (_, dueño_b), _], comprador, admin = _abierta_con_tres(client, db_session)
    enviada = client.post("/propuestas", json=_propuesta(cotizacion_id), headers=auth_headers_for(dueño_a)).json()
    assert client.post(f"/propuestas/{enviada['id']}/pre-aceptar", json={"aceptar": True}, headers=comprador).status_code == 200

    # Apagado (por defecto): el cupo libre sigue abierto aunque ya eligió.
    borrador = client.post("/propuestas/borrador", json=_propuesta(cotizacion_id, 1500), headers=auth_headers_for(dueño_b)).json()
    r = client.put("/admin/parametros-importacion", json={"cerrar_cupo_al_elegir": True}, headers=admin)
    assert r.status_code == 200 and r.json()["valores"]["cerrar_cupo_al_elegir"] is True
    r = client.post(f"/propuestas/{borrador['id']}/enviar", headers=auth_headers_for(dueño_b))
    assert r.status_code == 409 and "ya eligió" in r.json()["detail"]

    client.put("/admin/parametros-importacion", json={"cerrar_cupo_al_elegir": False}, headers=admin)
    assert client.post(f"/propuestas/{borrador['id']}/enviar", headers=auth_headers_for(dueño_b)).status_code == 200


def test_el_interruptor_solo_acepta_si_o_no(client, db_session, reparto):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    r = client.put("/admin/parametros-importacion", json={"cerrar_cupo_al_elegir": 1}, headers=admin)
    assert r.status_code == 422
    datos = client.get("/admin/parametros-importacion", headers=admin).json()
    assert [s["clave"] for s in datos["sino"]] == ["cerrar_cupo_al_elegir"]
    assert datos["valores"]["cerrar_cupo_al_elegir"] is False


def test_versiones_de_una_propuesta(client, db_session, reparto):
    cotizacion_id, [(a, dueño_a), _, (c, dueño_c)], comprador, admin = _abierta_con_tres(client, db_session)
    h_a = auth_headers_for(dueño_a)
    propuesta = client.post("/propuestas", json=_propuesta(cotizacion_id, 2000), headers=h_a).json()
    ruta = f"/propuestas/{propuesta['id']}"
    assert client.put(ruta, json=_propuesta(cotizacion_id, 1900), headers=h_a).status_code == 200
    assert client.put(ruta, json=_propuesta(cotizacion_id, 1850, tiempo_estimado_entrega="40 días"), headers=h_a).status_code == 200
    assert client.post(f"{ruta}/pre-aceptar", json={"aceptar": True}, headers=comprador).status_code == 200

    versiones = client.get(f"{ruta}/versiones", headers=comprador).json()
    assert [(v["version"], v["precio_ofrecido_usd"], v["actual"], v["elegida"]) for v in versiones] == [
        (3, 1850, True, True), (2, 1900, False, False), (1, 2000, False, False),
    ]
    assert versiones[0]["tiempo_estimado_entrega"] == "40 días"
    # Cada versión anterior dice hasta cuándo valió: la siguiente empieza ahí.
    assert versiones[1]["vigente_hasta"] == versiones[0]["vigente_desde"]
    assert versiones[2]["vigente_hasta"] == versiones[1]["vigente_desde"]

    # La empresa dueña y el admin también la ven; otra empresa y otro comprador no.
    assert len(client.get(f"{ruta}/versiones", headers=h_a).json()) == 3
    assert len(client.get(f"{ruta}/versiones", headers=admin).json()) == 3
    assert client.get(f"{ruta}/versiones", headers=auth_headers_for(dueño_c)).status_code == 404
    _, otro = crear_usuario_con_token(db_session, rol="solicitante")
    assert client.get(f"{ruta}/versiones", headers=otro).status_code == 404


def test_las_versiones_no_muestran_el_desglose_al_comprador(client, db_session, reparto, monkeypatch):
    from services import formulario_propuesta

    cotizacion_id, [(_, dueño_a), _, _], comprador, _ = _abierta_con_tres(client, db_session)
    h_a = auth_headers_for(dueño_a)
    propuesta = client.post("/propuestas", json=_propuesta(cotizacion_id, condiciones_adicionales="v1"), headers=h_a).json()
    client.put(f"/propuestas/{propuesta['id']}", json=_propuesta(cotizacion_id, condiciones_adicionales="v2"), headers=h_a)

    # La proyección por rol se aplica a cada versión, la actual y las anteriores.
    vistos = []

    def proyectar(texto, rol):
        vistos.append((texto, rol))
        return json.dumps({"rol": rol})

    monkeypatch.setattr("routers.cotizaciones.proyectar_condiciones_adicionales", proyectar)
    versiones = client.get(f"/propuestas/{propuesta['id']}/versiones", headers=comprador).json()
    assert [v["condiciones_adicionales"] for v in versiones] == [json.dumps({"rol": "solicitante"})] * 2
    assert sorted(t for t, _ in vistos) == ["v1", "v2"]
    assert formulario_propuesta.proyectar_condiciones_adicionales is not proyectar
