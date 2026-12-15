"""Invitar personas al equipo y dejar visto quién hizo qué (Fase 2 del informe)."""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_asesor_equipo, crear_empresa_importadora, crear_usuario_con_token
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.orden import EstadoOrden, HistorialEstadosOrden, Orden
from models.registro import ConsentimientoRegistro, InvitacionEquipoImportador
from models.usuario import Usuario
from services.eventos import evento_pedido

CLAVE = "Clave123"


@pytest.fixture()
def correos(monkeypatch):
    enviados = []

    def enviar(para, asunto, texto, html=None, **_):
        enviados.append({"para": para, "asunto": asunto, "texto": texto, "html": html,
                         "token": texto.rsplit("token=", 1)[-1]})
        return True

    monkeypatch.setattr("utils.email.enviar_correo", enviar)
    return enviados


@pytest.fixture()
def empresa(db_session):
    importador, admin = crear_empresa_importadora(db_session, nombre_empresa="IMPORTADORA DEMO", nombre_dueño="Julián Ruiz",
                                                  email_dueño="julian@example.com")
    return importador, admin, auth_headers_for(admin)


def _invitar(client, h, **cambios):
    return client.post("/importadores/invitaciones", headers=h, json={
        "nombre": "Ana Li", "email": "Ana@Example.com", "roles": ["operaciones", "cotizador"], **cambios})


def _aceptar(client, token, **cambios):
    return client.post("/auth/aceptar-invitacion", json={"token": token, "password": CLAVE, "acepta_terminos": True, **cambios})


def test_de_la_invitacion_a_trabajar(client, db_session, empresa, correos):
    importador, _admin, h = empresa
    r = _invitar(client, h)
    assert r.status_code == 201, r.text
    datos = r.json()
    assert datos["roles"] == ["cotizador", "operaciones"] and datos["estado"] == "pendiente" and datos["correo_enviado"]
    horas = (datetime.fromisoformat(datos["expira_en"]) - datetime.fromisoformat(datos["fecha_creacion"])).total_seconds() / 3600
    assert horas == 72
    correo = correos[0]
    assert correo["para"] == "ana@example.com"
    assert correo["asunto"] == "Julián Ruiz te invitó al equipo de IMPORTADORA DEMO en Zarpi"
    assert "Aceptar invitación" in correo["html"] and "zarpi-wordmark" in correo["html"]

    vista = client.post("/auth/invitacion", json={"token": correo["token"]}).json()
    assert vista == {"empresa": "IMPORTADORA DEMO", "invitador": "Julián Ruiz", "nombre": "Ana Li",
                     "email": "ana@example.com", "roles": ["cotizador", "operaciones"]}

    # Sin aceptar los textos o con una contraseña débil no entra, y el enlace sigue sirviendo.
    assert _aceptar(client, correo["token"], acepta_terminos=False).status_code == 422
    assert _aceptar(client, correo["token"], password="soloLetras").status_code == 422
    r = _aceptar(client, correo["token"])
    assert r.status_code == 200, r.text
    ana = db_session.query(Usuario).filter(Usuario.email == "ana@example.com").one()
    assert (ana.nombre, ana.rol, ana.roles_equipo) == ("Ana Li", "asesor", ["cotizador", "operaciones"])
    tipos = {c.tipo: c.aceptado for c in db_session.query(ConsentimientoRegistro).filter_by(usuario_id=ana.id)}
    assert tipos == {"terminos_uso": True, "tratamiento_datos": True, "promociones": False}
    entrada = client.post("/auth/login", json={"email": "ana@example.com", "password": CLAVE, "rol": "importador"})
    assert entrada.status_code == 200, entrada.text

    # Un solo uso.
    repetida = _aceptar(client, correo["token"])
    assert repetida.status_code == 400
    assert repetida.json()["detail"] == "Esta invitación ya no sirve. Pídele a Julián Ruiz que te la reenvíe."

    equipo = client.get("/importadores/equipo", headers=h).json()
    assert [p["nombre"] for p in equipo["personas"]] == ["Julián Ruiz", "Ana Li"] and equipo["invitaciones"] == []
    assert [(a["persona"], a["texto"]) for a in equipo["actividad"]] == [
        ("Ana Li", "aceptó la invitación"), ("Julián Ruiz", "invitó a Ana Li")]


@pytest.mark.parametrize("cambios,mensaje", [
    ({"nombre": " A "}, "Escribe el nombre de la persona."),
    ({"nombre": "x" * 81}, "Escribe el nombre de la persona."),
    ({"roles": []}, "Elige al menos un rol."),
    ({"roles": ["jefe"]}, "Ese rol no existe."),
])
def test_datos_que_faltan(client, empresa, correos, cambios, mensaje):
    r = _invitar(client, empresa[2], **cambios)
    assert r.status_code == 422 and r.json()["detail"] == mensaje
    assert correos == []


def test_un_correo_es_de_una_sola_cuenta(client, db_session, empresa, correos):
    importador, admin, h = empresa
    _, dueno_ajeno = crear_empresa_importadora(db_session, nombre_empresa="Ajena", email_dueño="ajena@example.com")
    comprador, _ = crear_usuario_con_token(db_session, rol="solicitante")
    for email, mensaje in (
        (dueno_ajeno.email, "Este correo ya pertenece a otra empresa en Zarpi."),
        (comprador.email, "Este correo ya tiene una cuenta en Zarpi que no es de importadora. Pídele otro correo para el equipo."),
        (admin.email, "Esta persona ya está en tu equipo."),
    ):
        r = _invitar(client, h, email=email)
        assert r.status_code == 409 and r.json()["detail"] == mensaje, r.text
    assert correos == []


def test_si_entra_a_otra_empresa_antes_de_aceptar_ya_no_puede(client, db_session, empresa, correos):
    _invitar(client, empresa[2])
    ajena, _ = crear_empresa_importadora(db_session, nombre_empresa="Ajena")
    crear_asesor_equipo(db_session, ajena.id, "ana@example.com")
    r = _aceptar(client, correos[0]["token"])
    assert r.status_code == 409 and "otra empresa" in r.json()["detail"]


def test_reenviar_cancelar_y_vencer(client, db_session, empresa, correos):
    _importador, _admin, h = empresa
    primera = _invitar(client, h).json()
    db_session.query(InvitacionEquipoImportador).update({"expira_en": datetime.utcnow() - timedelta(minutes=1)})
    db_session.commit()
    lista = client.get("/importadores/invitaciones", headers=h).json()
    assert [(i["id"], i["estado"]) for i in lista] == [(primera["id"], "vencida")]
    vencida = client.post("/auth/invitacion", json={"token": correos[0]["token"]})
    assert vencida.status_code == 400 and "Pídele a Julián Ruiz" in vencida.json()["detail"]

    # Reenviar: 72 horas nuevas, mismos datos, y el enlace de antes sigue sin servir.
    r = client.post(f"/importadores/invitaciones/{primera['id']}/reenviar", headers=h)
    assert r.status_code == 200 and r.json()["estado"] == "pendiente" and r.json()["roles"] == primera["roles"]
    lista = client.get("/importadores/invitaciones", headers=h).json()
    assert [i["id"] for i in lista] == [r.json()["id"]]
    assert client.post("/auth/invitacion", json={"token": correos[0]["token"]}).status_code == 400
    assert client.post("/auth/invitacion", json={"token": correos[1]["token"]}).status_code == 200

    # Otra empresa no la toca.
    _, ajeno = crear_empresa_importadora(db_session, nombre_empresa="Ajena")
    url = f"/importadores/invitaciones/{r.json()['id']}"
    assert client.delete(url, headers=auth_headers_for(ajeno)).status_code == 404
    assert client.delete(url, headers=h).status_code == 204
    assert client.get("/importadores/invitaciones", headers=h).json() == []
    assert _aceptar(client, correos[1]["token"]).status_code == 400
    assert client.post(f"{url}/reenviar", headers=h).status_code == 409


def test_si_el_correo_no_sale_se_puede_reenviar(client, empresa, monkeypatch):
    monkeypatch.setattr("utils.email.enviar_correo", lambda *a, **k: False)
    r = _invitar(client, empresa[2]).json()
    assert r["estado"] == "error_envio" and r["correo_enviado"] is False
    monkeypatch.setattr("utils.email.enviar_correo", lambda *a, **k: True)
    r = client.post(f"/importadores/invitaciones/{r['id']}/reenviar", headers=empresa[2]).json()
    assert r["estado"] == "pendiente" and r["correo_enviado"] is True


def test_invitar_a_otro_administrador(client, db_session, empresa, correos):
    _invitar(client, empresa[2], roles=["administrador", "lectura"])
    assert client.post("/auth/invitacion", json={"token": correos[0]["token"]}).json()["roles"] == ["administrador"]
    assert _aceptar(client, correos[0]["token"]).status_code == 200
    ana = db_session.query(Usuario).filter(Usuario.email == "ana@example.com").one()
    assert ana.rol == "importador"
    assert client.get("/importadores/equipo", headers=auth_headers_for(ana)).status_code == 200


def test_quien_ya_fue_del_equipo_vuelve_con_la_invitacion(client, db_session, empresa, correos):
    importador, admin, h = empresa
    ana = crear_asesor_equipo(db_session, importador.id, "ana@example.com", nombre="Ana")
    h_ana = auth_headers_for(ana)
    client.put(f"/importadores/asesores/{ana.id}/estado", json={"activo": False}, headers=h)
    _invitar(client, h, roles=["lectura"])
    assert _aceptar(client, correos[0]["token"]).status_code == 200
    db_session.refresh(ana)
    assert ana.activo and ana.desactivado_en is None and ana.roles_equipo == ["lectura"]
    assert db_session.query(Usuario).filter(Usuario.email == "ana@example.com").count() == 1
    assert client.get("/usuarios/me", headers=h_ana).status_code == 401


def test_la_empresa_no_reactiva_a_quien_desactivo_zarpi(client, db_session, empresa, correos):
    importador, _admin, h = empresa
    ana = crear_asesor_equipo(db_session, importador.id, "ana@example.com")
    _, h_zarpi = crear_usuario_con_token(db_session, rol="admin")
    assert client.put(f"/admin/usuarios/{ana.id}/estado", json={"activo": False}, headers=h_zarpi).status_code == 200
    r = client.put(f"/importadores/asesores/{ana.id}/estado", json={"activo": True}, headers=h)
    assert r.status_code == 409 and "El equipo de Zarpi" in r.json()["detail"]
    assert _invitar(client, h).status_code == 409


def test_quien_hizo_cada_cosa_solo_lo_ve_la_empresa(client, db_session, empresa):
    importador, admin, h = empresa
    comprador, _ = crear_usuario_con_token(db_session, rol="solicitante")
    ana = crear_asesor_equipo(db_session, importador.id, "ana@example.com", nombre="Ana Li")
    c = Cotizacion(
        id=str(uuid4()), solicitante_id=comprador.id, importador_id=importador.id, modalidad="dirigida",
        pais_importacion="China", nombre_producto="Termos de acero", descripcion_cliente="Termos de acero de 500 ml",
        linea_producto="Hogar", tipo_calidad="estandar", cantidad_minima=500, precio_objetivo_usd=3.5,
        incoterm="FOB", estado=EstadoCotizacion.orden_activa.value,
    )
    o = Orden(id=str(uuid4()), cotizacion_id=c.id, importador_id=importador.id, solicitante_id=comprador.id,
              estado=EstadoOrden.en_produccion.value, precio_acordado_usd=1750.0)
    db_session.add_all([c, o])
    db_session.flush()
    db_session.add(HistorialEstadosOrden(orden_id=o.id, estado_anterior="cotizacion_aceptada",
                                         estado_nuevo="en_produccion", usuario_id=ana.id))
    evento_pedido(db_session, o, estado_anterior="cotizacion_aceptada", estado_nuevo="en_produccion",
                  usuario={"user_id": ana.id, "rol": "asesor"}, cotizacion=c)
    db_session.commit()

    for url in ("/ordenes", f"/ordenes/{o.id}"):
        def pasos(quien):
            cuerpo = client.get(url, headers=auth_headers_for(quien)).json()
            return (cuerpo[0] if isinstance(cuerpo, list) else cuerpo)["historial_estados"]

        assert pasos(admin)[0]["por"] == "Ana Li"
        assert pasos(comprador)[0]["por"] is None
    ultima = client.get("/importadores/equipo", headers=h).json()["actividad"][0]
    assert ultima["persona"] == "Ana Li" and ultima["texto"].startswith("pasó la operación O")
