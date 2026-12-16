from datetime import datetime
from uuid import uuid4

from conftest import auth_headers_for, capturar_otp_envio, crear_empresa_importadora, registro_payload
from models.documental import Archivo
from models.importador import Importador
from models.registro import ConsentimientoRegistro
from models.usuario import Usuario
from utils.security import hash_password, verify_password


def _crear_admin(db_session):
    admin = Usuario(
        id=str(uuid4()),
        email=f"admin_{uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ClaveSegura1"),
        rol="admin",
        activo=True,
        email_verificado=True,
        perfil_completo=True,
        fecha_creacion=datetime.utcnow(),
    )
    db_session.add(admin)
    db_session.commit()
    return admin


def _registrar_nit_y_cuenta(client, importador, dueño):
    h = auth_headers_for(dueño)
    r = client.put(f"/importadores/{importador.id}", json={"nit": f"900{uuid4().int % 1000000:06d}-1"}, headers=h)
    assert r.status_code == 200, r.text
    r = client.put("/importadores/cuenta-registrada", headers=h, json={
        "banco": "Banco", "tipo_cuenta": "ahorros", "titular": "Prueba SAS", "numero_cuenta": "00001234"})
    assert r.status_code == 200, r.text


def _adjuntar_documentos_requeridos(client, db_session, importador, dueño):
    archivo = Archivo(
        id=str(uuid4()),
        owner_user_id=dueño.id,
        nombre="documento.pdf",
        extension="pdf",
        mime_type="application/pdf",
        tipo_recurso="documento",
        origen="expediente-importador",
    )
    db_session.add(archivo)
    db_session.commit()
    fecha = datetime.utcnow().date().isoformat()
    for tipo in ("camara_comercio", "rut", "cedula_representante", "certificacion_bancaria"):
        respuesta = client.post(
            "/importadores/expediente/documentos",
            json={
                "tipo": tipo,
                "archivo_id": archivo.id,
                **({"fecha_emision": fecha} if tipo in ("camara_comercio", "certificacion_bancaria") else {}),
            },
            headers=auth_headers_for(dueño),
        )
        assert respuesta.status_code == 200, respuesta.text
    return archivo


def test_registro_comprador_sin_documento_y_consentimientos_separados(client, db_session, monkeypatch):
    capturar_otp_envio(monkeypatch)
    respuesta = client.post(
        "/auth/register",
        json=registro_payload(
            f"comprador_{uuid4().hex[:8]}@example.com",
            numero_documento=None,
            nombre_negocio="Tienda de prueba",
            tipo_negocio="Comercio",
            ciudad="Cali",
            acepto_promociones=False,
        ),
        headers={"user-agent": "Paso11-test"},
    )
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["requiere_verificacion"] is True
    usuario = db_session.query(Usuario).filter(Usuario.id == respuesta.json()["user_id"]).one()
    assert usuario.numero_documento is None
    assert usuario.nombre_negocio == "Tienda de prueba"
    consentimientos = db_session.query(ConsentimientoRegistro).filter(
        ConsentimientoRegistro.usuario_id == usuario.id
    ).all()
    assert {cons.tipo: cons.aceptado for cons in consentimientos} == {
        "terminos_uso": True,
        "tratamiento_datos": True,
        "promociones": False,
    }
    assert all(cons.user_agent == "Paso11-test" for cons in consentimientos)


def test_registro_importadora_crea_empresa_inactiva_y_no_verificada(client, db_session, monkeypatch):
    monkeypatch.setattr("services.otp_service.enviar_correo_otp", lambda *_args, **_kwargs: True)
    correo = f"importadora_{uuid4().hex[:8]}@example.com"
    respuesta = client.post("/auth/register-importador", json={
        "email": correo,
        "password": "ClaveSegura1",
        "nombre_empresa": "Importadora de Prueba",
        "nit": f"900{uuid4().int % 100000000:08d}",
        "nombre_representante": "Representante Prueba",
        "indicativo_pais_telefono": "+57",
        "telefono": "3001234567",
        "acepto_terminos": True,
        "acepto_politica_datos": True,
        "acepto_promociones": False,
    })
    assert respuesta.status_code == 201, respuesta.text
    usuario = db_session.query(Usuario).filter(Usuario.email == correo).one()
    empresa = db_session.query(Importador).filter(Importador.id == usuario.importador_id).one()
    assert empresa.estado == "inactivo"
    assert empresa.verificado is False
    assert empresa.estado_expediente == "por_completar"
    assert usuario.email_verificado is False


def test_expediente_privado_envio_y_revision_administrativa(client, db_session, monkeypatch):
    importador, dueño = crear_empresa_importadora(db_session, email_dueño=f"dueño_{uuid4().hex[:8]}@example.com")
    archivo = _adjuntar_documentos_requeridos(client, db_session, importador, dueño)

    # Sin NIT ni Cuenta Registrada no se envía ni se aprueba (16 dic 2026).
    expediente = client.get("/importadores/expediente", headers=auth_headers_for(dueño))
    assert expediente.json()["faltantes"] == ["NIT de la empresa", "Cuenta Registrada"]
    envio = client.post("/importadores/expediente/enviar", headers=auth_headers_for(dueño))
    assert envio.status_code == 422 and "NIT" in envio.json()["detail"]
    _registrar_nit_y_cuenta(client, importador, dueño)

    expediente = client.get("/importadores/expediente", headers=auth_headers_for(dueño))
    assert expediente.status_code == 200, expediente.text
    assert expediente.json()["faltantes"] == []
    assert all(doc["archivo_id"] == archivo.id for doc in expediente.json()["documentos"] if doc["obligatorio"])

    envio = client.post("/importadores/expediente/enviar", headers=auth_headers_for(dueño))
    assert envio.status_code == 200, envio.text
    assert envio.json()["estado"] == "en_revision"
    db_session.refresh(importador)
    assert importador.estado == "inactivo"

    admin = _crear_admin(db_session)
    monkeypatch.setattr("services.notificacion_service.notificar", lambda *_args, **_kwargs: None)
    cola = client.get("/admin/altas?estado=en_revision", headers=auth_headers_for(admin))
    assert cola.status_code == 200, cola.text
    assert any(item["importador_id"] == importador.id for item in cola.json())

    decision = client.put(
        f"/admin/altas/{importador.id}",
        json={"decision": "devolver", "motivo": "Adjunta una copia legible."},
        headers=auth_headers_for(admin),
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["estado"] == "devuelto"
    db_session.refresh(importador)
    assert importador.estado == "inactivo"
    assert importador.verificado is False
    assert importador.perfil_publico["motivo_devolucion"] == "Adjunta una copia legible."


def test_nit_unico_y_privado(client, db_session):
    una, dueño = crear_empresa_importadora(db_session)
    otra, otro_dueño = crear_empresa_importadora(db_session, nombre_empresa="Otra")
    h = auth_headers_for(dueño)
    ruta = f"/importadores/{una.id}"
    assert client.put(ruta, json={"nit": "no tengo"}, headers=h).status_code == 422
    r = client.put(ruta, json={"nit": " 900.123.456-1 "}, headers=h)
    assert r.status_code == 200 and r.json()["nit"] == "900.123.456-1"
    repetido = client.put(f"/importadores/{otra.id}", json={"nit": "900123456-1"}, headers=auth_headers_for(otro_dueño))
    assert repetido.status_code == 409

    # Lo ven la empresa y el admin; la competencia no.
    assert client.get(ruta, headers=h).json()["nit"] == "900.123.456-1"
    assert client.get(ruta, headers=auth_headers_for(_crear_admin(db_session))).json()["nit"] == "900.123.456-1"
    assert client.get(ruta, headers=auth_headers_for(otro_dueño)).json().get("nit") is None

    # El que Zarpi ya verificó no lo cambia la empresa.
    una.verificado = True
    db_session.commit()
    assert client.put(ruta, json={"nit": "800123456"}, headers=h).status_code == 409


def test_invitacion_equipo_es_de_un_solo_uso_y_la_persona_elige_clave(client, db_session, monkeypatch):
    importador, dueño = crear_empresa_importadora(db_session, email_dueño=f"owner_{uuid4().hex[:8]}@example.com")
    correo = f"asesor_{uuid4().hex[:8]}@example.com"
    capturado = {}

    def enviar(destinatario, _asunto, texto, _html, **_kwargs):
        capturado["email"] = destinatario
        capturado["texto"] = texto
        return True

    monkeypatch.setattr("utils.email.enviar_correo", enviar)
    invitacion = client.post(
        "/importadores/invitaciones",
        json={"email": correo, "nombre": "Asesor Invitado", "roles": ["cotizador"]},
        headers=auth_headers_for(dueño),
    )
    assert invitacion.status_code == 201, invitacion.text
    assert invitacion.json()["correo_enviado"] is True
    token = capturado["texto"].rsplit("token=", 1)[-1]
    aceptar = client.post("/auth/aceptar-invitacion", json={
        "token": token,
        "nombre": "Asesor Invitado",
        "password": "ClaveSegura2",
        "acepta_terminos": True,
    })
    assert aceptar.status_code == 200, aceptar.text
    asesor = db_session.query(Usuario).filter(Usuario.email == correo).one()
    assert asesor.rol == "asesor"
    assert asesor.importador_id == importador.id
    assert asesor.email_verificado is True
    assert verify_password("ClaveSegura2", asesor.password_hash)
    repetida = client.post("/auth/aceptar-invitacion", json={
        "token": token,
        "nombre": "Asesor Invitado",
        "password": "ClaveSegura2",
        "acepta_terminos": True,
    })
    assert repetida.status_code == 400


def test_documento_privado_no_se_acepta_si_pertenece_a_otra_cuenta(client, db_session):
    importador, dueño = crear_empresa_importadora(db_session, email_dueño=f"owner_{uuid4().hex[:8]}@example.com")
    otra_cuenta = Usuario(
        id=str(uuid4()),
        email=f"otro_{uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ClaveSegura1"),
        rol="solicitante",
        activo=True,
        email_verificado=True,
        perfil_completo=True,
    )
    db_session.add(otra_cuenta)
    archivo = Archivo(
        id=str(uuid4()),
        owner_user_id=otra_cuenta.id,
        nombre="privado.pdf",
        extension="pdf",
        mime_type="application/pdf",
        tipo_recurso="documento",
        origen="manual",
    )
    db_session.add(archivo)
    db_session.commit()

    respuesta = client.post(
        "/importadores/expediente/documentos",
        json={"tipo": "rut", "archivo_id": archivo.id},
        headers=auth_headers_for(dueño),
    )
    assert respuesta.status_code == 404
    db_session.refresh(importador)
    assert db_session.query(Importador).filter(Importador.id == importador.id).one()
