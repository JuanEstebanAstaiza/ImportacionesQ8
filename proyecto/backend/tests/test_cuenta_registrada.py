"""Cuentas inscritas de la importadora (C6 Conexión): las únicas a las que se le paga.

- Cada cuenta pasa por un código y por la revisión de Zarpi; mientras tanto sigue la anterior.
- El comprador solo ve cuentas verificadas, completas y solo en su operación.
- Cada operación conserva la cuenta con la que nació.
- Todo cambio avisa a todos los administradores, se puede detener y queda en el historial.
"""
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from conftest import (
    auth_headers_for, crear_empresa_importadora, crear_usuario_con_token, datos_de_cuenta, fijar_codigo, inscribir_cuenta,
)
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.documental import Archivo, MensajeAdjunto
from models.historial_cuenta import HistorialCuenta
from models.importador import CuentaRegistrada
from models.notificacion import Notificacion
from models.orden import EstadoOrden, Orden
from models.otp import CodigoOtp


@pytest.fixture()
def empresa(db_session):
    importador, dueño = crear_empresa_importadora(db_session, nombre_empresa="Pagos SAS")
    importador.nit = "900123456-1"
    importador.estado_expediente = "verificada"
    db_session.commit()
    return importador, dueño


@pytest.fixture()
def admin(db_session):
    return crear_usuario_con_token(db_session, rol="admin")


def _orden(db_session, importador, comprador, cuenta_id=None):
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=comprador.id, importador_id=importador.id, modalidad="dirigida",
        pais_importacion="China", nombre_producto="Termos", descripcion_cliente="Termos de acero de 500 ml",
        linea_producto="Hogar", tipo_calidad="estandar", cantidad_minima=500, estado=EstadoCotizacion.orden_activa,
    )
    db_session.add(cotizacion)
    db_session.flush()
    orden = Orden(
        id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=importador.id, solicitante_id=comprador.id,
        estado=EstadoOrden.cotizacion_aceptada.value, precio_acordado_usd=1750.0, cuenta_id=cuenta_id,
    )
    db_session.add(orden)
    db_session.commit()
    return orden


def _aprobar(client, cuenta, admin):
    r = client.post(f"/admin/cuentas-bancarias/{cuenta['id']}/aprobar", headers=admin[1])
    assert r.status_code == 200, r.text
    return r.json()


def test_sin_codigo_no_se_guarda_y_con_codigo_queda_por_verificar(client, db_session, empresa):
    importador, dueño = empresa
    h = auth_headers_for(dueño)
    datos = datos_de_cuenta(db_session, dueño)
    _, h_asesor = crear_usuario_con_token(db_session, rol="asesor", importador_id=importador.id)

    assert client.put("/importadores/cuenta-registrada", json=datos, headers=h).status_code in (404, 405, 422)
    assert client.post("/importadores/cuentas/codigo", json=datos, headers=h_asesor).status_code == 403
    assert client.post("/importadores/cuentas", json=datos, headers=h).status_code == 422
    assert client.post("/importadores/cuentas", json={**datos, "codigo": "123456"}, headers=h).status_code == 400

    r = client.post("/importadores/cuentas/codigo", json=datos, headers=h)
    assert r.status_code == 200, r.text
    assert dueño.email not in r.text and r.json()["correo"].endswith("@" + dueño.email.split("@")[1])
    assert db_session.query(CuentaRegistrada).count() == 0
    fijar_codigo(db_session, dueño)
    # El código vale para esos datos, no para otros.
    otro = {**datos, "numero_cuenta": "99887766", "numero_cuenta_repetido": "99887766", "codigo": "123456"}
    assert "cambiaron" in client.post("/importadores/cuentas", json=otro, headers=h).json()["detail"]
    r = client.post("/importadores/cuentas", json={**datos, "codigo": "123456"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["estado"] == "por_verificar" and r.json()["numero_cuenta"] is None
    guardada = db_session.query(CuentaRegistrada).one()
    assert "12345678901" not in guardada.numero_cifrado
    # Cada código sirve una vez.
    assert client.post("/importadores/cuentas", json={**datos, "codigo": "123456"}, headers=h).status_code in (400, 409)

    panel = client.get("/importadores/cuentas", headers=h).json()
    assert [c["ultimos_digitos"] for c in panel["cuentas"]] == ["8901"] and "12345678901" not in str(panel)
    assert panel["historial"][0]["accion"] == "pedida" and panel["historial"][0]["despues"].endswith("****8901")
    assert "Bancolombia" in panel["bancos"] and panel["bancos"][-1] == "Otro"


@pytest.mark.parametrize("cambio,mensaje", [
    ({"numero_cuenta_repetido": "12345678902"}, "no coinciden"),
    ({"numero_cuenta": "ABC123456"}, "solo admite dígitos"),
    ({"banco": "Banco Inventado"}, "de la lista"),
    ({"banco": "Otro"}, "nombre del banco"),
    ({"nit_titular": "800999888-2"}, "NIT del titular"),
    ({"certificacion_fecha": (date.today() - timedelta(days=45)).isoformat()}, "menos de 30 días"),
    ({"certificacion_archivo_id": "no-existe"}, "certificación bancaria"),
])
def test_los_datos_se_validan_en_el_backend(client, db_session, empresa, cambio, mensaje):
    _, dueño = empresa
    datos = {**datos_de_cuenta(db_session, dueño), **cambio}
    r = client.post("/importadores/cuentas/codigo", json=datos, headers=auth_headers_for(dueño))
    assert r.status_code in (404, 422) and mensaje in r.json()["detail"], r.text


def test_cinco_codigos_malos_frenan_el_cambio_una_hora(client, db_session, empresa):
    importador, dueño = empresa
    socio, _ = crear_usuario_con_token(db_session, rol="importador", importador_id=importador.id)
    h = auth_headers_for(dueño)
    datos = datos_de_cuenta(db_session, dueño)
    client.post("/importadores/cuentas/codigo", json=datos, headers=h)
    fijar_codigo(db_session, dueño)
    malo = {**datos, "codigo": "000000"}
    assert client.post("/importadores/cuentas", json=malo, headers=h).json()["detail"] == \
        "Código incorrecto. Te quedan 4 intentos."
    # Reenviar al minuto no regala intentos.
    assert client.post("/importadores/cuentas/codigo", json=datos, headers=h).status_code == 429
    db_session.query(CodigoOtp).update({"fecha_creacion": datetime.utcnow() - timedelta(minutes=2)})
    db_session.commit()
    assert client.post("/importadores/cuentas/codigo", json=datos, headers=h).status_code == 200
    fijar_codigo(db_session, dueño)
    for quedan in ("3 intentos", "2 intentos", "1 intento."):
        assert quedan in client.post("/importadores/cuentas", json=malo, headers=h).json()["detail"]
    r = client.post("/importadores/cuentas", json=malo, headers=h)
    assert r.status_code == 423 and "60 min" in r.json()["detail"]
    # Ni con el código bueno ni pidiendo otro.
    assert client.post("/importadores/cuentas", json={**datos, "codigo": "123456"}, headers=h).status_code == 423
    assert client.post("/importadores/cuentas/codigo", json=datos, headers=h).status_code == 423
    assert db_session.query(CuentaRegistrada).count() == 0
    avisados = {n.usuario_id for n in db_session.query(Notificacion).filter(Notificacion.titulo.like("Frenamos%"))}
    assert avisados == {dueño.id, socio.id}
    assert db_session.query(HistorialCuenta).one().accion == "bloqueada"


def test_la_nueva_no_se_ve_hasta_aprobarla_y_la_operacion_conserva_la_suya(client, db_session, empresa, admin):
    importador, dueño = empresa
    comprador, h_comprador = crear_usuario_con_token(db_session)
    _, h_otro = crear_usuario_con_token(db_session)
    sin_cuenta = _orden(db_session, importador, comprador)
    pagos = lambda orden: client.get(f"/ordenes/{orden.id}/pagos", headers=h_comprador).json()  # noqa: E731

    primera = inscribir_cuenta(client, db_session, dueño)
    assert pagos(sin_cuenta)["cuenta_registrada"] is None and pagos(sin_cuenta)["puede_subir"] is False
    r = client.post(f"/ordenes/{sin_cuenta.id}/pagos", json={"archivo_id": "x", "monto_cop": 1000}, headers=h_comprador)
    assert r.status_code == 409 and "cuenta verificada" in r.json()["detail"]

    fila = client.get("/admin/cuentas-bancarias", headers=admin[1]).json()[0]
    assert fila["numero_cuenta"] == "12345678901" and fila["nit_coincide"] is True
    assert client.get("/admin/cuentas-bancarias", headers=auth_headers_for(dueño)).status_code == 403
    _aprobar(client, primera, admin)
    cuenta = pagos(sin_cuenta)["cuenta_registrada"]
    assert cuenta["numero_cuenta"] == "12345678901" and cuenta["verificada"] is True
    assert client.get(f"/ordenes/{sin_cuenta.id}/pagos", headers=h_otro).status_code in (403, 404)

    # Cambio de cuenta: la anterior sigue activa hasta aprobar la nueva.
    segunda = inscribir_cuenta(client, db_session, dueño, numero="55554444", banco="Davivienda")
    nacida = _orden(db_session, importador, comprador)
    assert pagos(nacida)["cuenta_registrada"]["ultimos_digitos"] == "8901"
    _aprobar(client, segunda, admin)
    assert pagos(sin_cuenta)["cuenta_registrada"]["ultimos_digitos"] == "8901"
    assert pagos(nacida)["cuenta_registrada"]["ultimos_digitos"] == "8901"
    estados = {c["ultimos_digitos"]: (c["estado"], c["principal"]) for c in
               client.get("/importadores/cuentas", headers=auth_headers_for(dueño)).json()["cuentas"]}
    assert estados == {"8901": ("reemplazada", False), "4444": ("verificada", True)}
    aviso = db_session.query(Notificacion).filter(
        Notificacion.usuario_id == comprador.id, Notificacion.titulo.like("%misma cuenta%")).first()
    assert "****8901" in aviso.mensaje and "no pagues" in aviso.mensaje


def test_una_operacion_atada_a_una_cuenta_sin_aprobar_no_cambia_a_mitad_de_camino(client, db_session, empresa, admin):
    """Veía la principal porque la suya nunca se aprobó: con cada cambio posterior debe seguir viendo esa misma."""
    importador, dueño = empresa
    comprador, h_comprador = crear_usuario_con_token(db_session)
    _aprobar(client, inscribir_cuenta(client, db_session, dueño), admin)
    pendiente = inscribir_cuenta(client, db_session, dueño, numero="55554444", banco="Davivienda")
    orden = _orden(db_session, importador, comprador, cuenta_id=pendiente["id"])
    ve = lambda: client.get(f"/ordenes/{orden.id}/pagos", headers=h_comprador).json()["cuenta_registrada"]["ultimos_digitos"]  # noqa: E731
    assert ve() == "8901"
    _aprobar(client, pendiente, admin)
    assert ve() == "8901"


def test_varias_cuentas_y_la_operacion_nueva_usa_la_elegida(client, db_session, empresa, admin):
    from services import cuenta_registrada

    importador, dueño = empresa
    h = auth_headers_for(dueño)
    una = _aprobar(client, inscribir_cuenta(client, db_session, dueño), admin)
    otra = _aprobar(client, inscribir_cuenta(client, db_session, dueño, numero="55554444", reemplaza=False), admin)
    pendiente = inscribir_cuenta(client, db_session, dueño, numero="66667777", reemplaza=False)
    elegir = lambda cuenta_id: cuenta_registrada.para_operacion_nueva(db_session, importador.id, cuenta_id)  # noqa: E731
    assert elegir(None) == una["id"] and elegir(otra["id"]) == otra["id"]
    with pytest.raises(HTTPException) as rechazo:
        elegir(pendiente["id"])
    assert rechazo.value.status_code == 409
    assert client.put(f"/importadores/cuentas/{pendiente['id']}/principal", headers=h).status_code == 409
    assert client.put(f"/importadores/cuentas/{otra['id']}/principal", headers=h).status_code == 200
    assert elegir(None) == otra["id"]


def test_rechazar_deja_la_anterior_y_dice_el_motivo(client, db_session, empresa, admin):
    _, dueño = empresa
    _aprobar(client, inscribir_cuenta(client, db_session, dueño), admin)
    nueva = inscribir_cuenta(client, db_session, dueño, numero="55554444")
    r = client.post(f"/admin/cuentas-bancarias/{nueva['id']}/rechazar", headers=admin[1],
                    json={"motivo": "La certificación no está a nombre de Pagos SAS."})
    assert r.status_code == 200 and r.json()["estado"] == "rechazada"
    assert client.post(f"/admin/cuentas-bancarias/{nueva['id']}/aprobar", headers=admin[1]).status_code == 409
    actual = client.get("/importadores/cuenta-registrada", headers=auth_headers_for(dueño)).json()
    assert actual["ultimos_digitos"] == "8901" and actual["numero_cuenta"] is None


@pytest.mark.parametrize("ya_aprobada", [False, True])
def test_no_fui_yo_detiene_la_cuenta_nueva(client, db_session, empresa, admin, monkeypatch, ya_aprobada):
    importador, dueño = empresa
    socio, _ = crear_usuario_con_token(db_session, rol="importador", importador_id=importador.id)
    _aprobar(client, inscribir_cuenta(client, db_session, dueño), admin)
    correos = []
    monkeypatch.setattr("utils.email.enviar_correo",
                        lambda destino, asunto, texto, html=None, **kw: correos.append((destino, asunto, texto)) or True)
    nueva = inscribir_cuenta(client, db_session, dueño, numero="55554444")
    avisos = [c for c in correos if "detener?token=" in c[2]]
    assert {c[0] for c in avisos} == {dueño.email, socio.email}
    assert "55554444" not in str(avisos) and "****4444" in avisos[0][2] and "No fui yo, detener el cambio" in avisos[0][2]
    assert "token=" not in str([(n.mensaje, n.data) for n in db_session.query(Notificacion)])
    token = avisos[0][2].split("detener?token=")[1].split()[0]
    if ya_aprobada:
        _aprobar(client, nueva, admin)

    assert client.post("/importadores/cuentas/detener/consultar", json={"token": "x" * 20}).status_code == 404
    vista = client.post("/importadores/cuentas/detener/consultar", json={"token": token}).json()
    assert vista == {"cuenta": "Bancolombia · ****4444", "detenida": False, "se_puede_detener": True}
    assert client.post("/importadores/cuentas/detener", json={"token": token}).json()["detenida"] is True
    db_session.expire_all()
    assert db_session.get(CuentaRegistrada, nueva["id"]).estado == "detenida"
    assert client.get("/importadores/cuenta-registrada", headers=auth_headers_for(dueño)).json()["ultimos_digitos"] == "8901"
    assert client.post(f"/admin/cuentas-bancarias/{nueva['id']}/aprobar", headers=admin[1]).status_code == 409
    assert db_session.query(Notificacion).filter(
        Notificacion.usuario_id == admin[0].id, Notificacion.titulo.like("Urgente%")).count() == 1


def test_el_historial_no_se_edita_ni_se_borra(client, db_session, empresa):
    _, dueño = empresa
    inscribir_cuenta(client, db_session, dueño)
    fila = db_session.query(HistorialCuenta).one()
    fila.nota = "otra cosa"
    with pytest.raises(ValueError, match="no se edita"):
        db_session.commit()
    db_session.rollback()
    db_session.delete(db_session.query(HistorialCuenta).one())
    with pytest.raises(ValueError, match="no se edita"):
        db_session.commit()
    db_session.rollback()


def test_ni_la_certificacion_ni_lo_enviado_por_chat_se_borran(client, db_session, empresa):
    from models.chat import ConversacionChat, MensajeChat

    _, dueño = empresa
    h = auth_headers_for(dueño)
    cuenta = inscribir_cuenta(client, db_session, dueño)
    r = client.delete(f"/documentos/archivos/{cuenta['certificacion_archivo_id']}", headers=h)
    assert r.status_code == 409 and "certificación" in r.json()["detail"]

    archivo = Archivo(owner_user_id=dueño.id, nombre="a.pdf", extension="pdf", mime_type="application/pdf",
                      tipo_recurso="documento")
    conversacion = ConversacionChat(id=str(uuid4()), solicitante_id=dueño.id, importador_usuario_id=dueño.id)
    db_session.add_all([archivo, conversacion])
    db_session.flush()
    mensaje = MensajeChat(id=str(uuid4()), conversacion_id=conversacion.id, remitente_id=dueño.id, contenido="a", tipo="archivo")
    db_session.add(mensaje)
    db_session.flush()
    db_session.add(MensajeAdjunto(mensaje_id=mensaje.id, archivo_id=archivo.id))
    db_session.commit()
    r = client.delete(f"/documentos/archivos/{archivo.id}", headers=h)
    assert r.status_code == 409 and "registro" in r.json()["detail"]
    rutas = {(m, r.path) for r in client.app.routes for m in getattr(r, "methods", None) or ()}
    assert not [x for x in rutas if x[0] in ("DELETE", "PATCH", "PUT") and "/mensajes" in x[1]]


def test_en_produccion_se_guarda_aunque_falte_la_clave_de_cifrado(client, db_session, monkeypatch, empresa):
    """16 dic 2026: en producción faltaba CLAVE_CIFRADO_DATOS y guardar la cuenta respondía 500."""
    from cryptography.fernet import Fernet
    from utils import cifrado

    _, dueño = empresa
    monkeypatch.delenv("CLAVE_CIFRADO_DATOS", raising=False)
    cifrado._fernet.cache_clear()
    try:
        inscribir_cuenta(client, db_session, dueño)
        cifrada = db_session.query(CuentaRegistrada).one().numero_cifrado
        # Poner la variable después no deja ilegible lo ya guardado; una mal escrita tampoco rompe.
        for clave in (Fernet.generate_key().decode(), "GENERAR"):
            monkeypatch.setenv("CLAVE_CIFRADO_DATOS", clave)
            cifrado._fernet.cache_clear()
            assert cifrado.descifrar(cifrada) == "12345678901"
            assert cifrado.descifrar(cifrado.cifrar("77")) == "77"
    finally:
        cifrado._fernet.cache_clear()


def test_aprobar_el_alta_verifica_la_cuenta(client, db_session, monkeypatch, empresa, admin):
    from services import altas_importadores

    importador, dueño = empresa
    inscribir_cuenta(client, db_session, dueño)
    importador.estado_expediente = "en_revision"
    db_session.commit()
    monkeypatch.setattr(altas_importadores, "construir_expediente",
                        lambda db, importador: {"faltantes": [], "documentos": [], "plazo_revision_hasta": None})

    altas_importadores.decidir_alta(db_session, importador_id=importador.id, admin_id=admin[0].id,
                                    decision="aprobar", motivo=None)
    db_session.commit()
    cuenta = db_session.query(CuentaRegistrada).one()
    assert cuenta.estado == "verificada" and cuenta.principal and cuenta.verificada_por == admin[0].id


# ── La cuenta de Zarpi para recibir comisiones ───────────────────────────────

def test_la_cuenta_de_zarpi_pide_clave_codigo_y_nota_y_espera_24_horas(client, db_session, admin):
    from conftest import cambiar_cuenta_zarpi, datos_cuenta_zarpi
    from models.configuracion import ConfiguracionPlataforma

    usuario, h = admin
    otro_admin, _ = crear_usuario_con_token(db_session, rol="admin")
    _, dueño = crear_empresa_importadora(db_session)
    ruta = "/comisiones/admin/cuenta-pago"
    datos = datos_cuenta_zarpi(db_session, usuario)
    assert client.post(f"{ruta}/codigo", json={**datos, "password": "otra-clave"}, headers=h).status_code == 400
    assert client.put(ruta, json=datos, headers=h).status_code == 422
    assert client.put(ruta, json={**datos, "codigo": "123456", "nota": "Cuenta oficial"}, headers=h).status_code == 400

    panel = cambiar_cuenta_zarpi(client, db_session, admin, activar=False)
    visto = lambda: client.get("/comisiones/cuenta-pago", headers=auth_headers_for(dueño)).json()["cuenta"]  # noqa: E731
    assert panel["cuenta"] is None and panel["pendiente"]["numero_cuenta"] == "1234567890" and visto() is None
    assert panel["historial"][0]["antes"] == "Vacía" and panel["historial"][0]["nota"] == "Cuenta oficial"
    assert {n.usuario_id for n in db_session.query(Notificacion).filter(Notificacion.titulo.like("Se pidió cambiar%"))} \
        == {usuario.id, otro_admin.id}
    crudo = db_session.query(ConfiguracionPlataforma).filter_by(clave="comisiones.cuenta_pago_pendiente").one()
    assert "1234567890" not in crudo.valor

    # Otro administrador lo frena antes de que rija.
    assert client.delete(f"{ruta}/pendiente", headers=auth_headers_for(otro_admin)).json()["pendiente"] is None
    assert visto() is None
    cambiar_cuenta_zarpi(client, db_session, admin)
    assert visto()["numero_cuenta"] == "1234567890"
    # Mientras la siguiente espera, se sigue viendo la activa.
    cambiar_cuenta_zarpi(client, db_session, admin, activar=False, numero_cuenta="999888777", numero_cuenta_repetido="999888777")
    assert visto()["numero_cuenta"] == "1234567890"
