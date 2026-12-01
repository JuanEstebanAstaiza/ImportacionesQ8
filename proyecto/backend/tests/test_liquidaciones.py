"""Zarpi Liquidaciones: lotes, revisión, reserva, operación y archivos en MongoDB.

Corre contra el Mongo real del compose (`MONGO_DB=zarpi_liquidaciones_test`):
el módulo depende de GridFS, del índice único parcial y de
`find_one_and_update`, que un simulador no garantiza igual.
"""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from conftest import crear_empresa_importadora, crear_usuario_con_token, auth_headers_for
from liquidaciones import db as mongo

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (3 * 1024 * 1024)


@pytest.fixture(autouse=True)
def mongo_liq():
    base = mongo.obtener_db()
    if base.name != "zarpi_liquidaciones_test" and not base.name.startswith("zarpi_liquidaciones_test_"):
        pytest.fail(
            f"Las pruebas de Liquidaciones eliminan colecciones; MONGO_DB debe ser "
            f"'zarpi_liquidaciones_test' o empezar por 'zarpi_liquidaciones_test_', no '{base.name}'.",
            pytrace=False,
        )
    for nombre in base.list_collection_names():
        base.drop_collection(nombre)
    mongo.asegurar_indices(base)
    yield base


@pytest.fixture()
def empresa(db_session):
    importador, dueño = crear_empresa_importadora(
        db_session, nombre_empresa=f"Importadora {uuid4().hex[:6]}",
        email_dueño=f"dueno_{uuid4().hex[:8]}@example.com")
    return importador, dueño, auth_headers_for(dueño)


@pytest.fixture()
def comprador(db_session):
    usuario, headers = crear_usuario_con_token(db_session, rol="solicitante", nombre="Laura")
    return usuario, headers


@pytest.fixture()
def equipo(db_session):
    usuario, headers = crear_usuario_con_token(db_session, rol="admin")
    return usuario, headers


def _subir(client, headers, tipo, contenido=PNG, nombre=None):
    bucket = "medios" if tipo in ("foto", "video") else "documentos"
    extension = {"foto": "png", "video": "mp4"}.get(tipo, "pdf")
    r = client.post(
        f"/liquidaciones/archivos/{bucket}",
        data={"tipo": tipo},
        files={"archivo": (nombre or f"{tipo}.{extension}", contenido)},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


def _activar(client, headers, razon="Tecnohogar S.A.S."):
    rut = _subir(client, headers, "rut", PDF, "rut.pdf")
    r = client.post("/liquidaciones/activacion", json={
        "razon_social": razon, "nit": "900123456-7", "tipo_persona": "juridica", "contacto": "Laura Rincón",
        "ciudad": "Pasto", "direccion": "Cl 18 # 25-40", "telefono": "+57 315 555 0199",
        "rut_archivo_id": rut["id"], "acepta_declaracion": True,
    }, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _lote(client, headers, **extra):
    fotos = [_subir(client, headers, "foto")["id"] for _ in range(3)]
    payload = {
        "nombre": "Termos de acero inoxidable 1 L", "descripcion": "Ideal para temporada de fin de año",
        "categoria": "Hogar", "unidades": 600, "unidad_venta": "unidades", "condicion": "nuevo",
        "fotos": fotos, "videos": [], "precio_cop": 9_000_000, "ciudad": "Bogotá",
        "entrega": "vendedor_despacha", "requiere_registro_sanitario": False, "dias_cierre": 10,
        "destacado": False, **extra,
    }
    r = client.post("/liquidaciones/mis-lotes", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _lote_publicado(client, empresa_headers, equipo_headers, **extra):
    lote = _lote(client, empresa_headers, **extra)
    r = client.post(f"/liquidaciones/admin/lotes/{lote['id']}/aprobar", headers=equipo_headers)
    assert r.status_code == 200, r.text
    return r.json()


# ==================== Activación ====================

def test_sin_activar_no_publica_ni_reserva(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_comprador = comprador
    fotos = [_subir(client, h_empresa, "foto")["id"] for _ in range(3)]
    r = client.post("/liquidaciones/mis-lotes", json={
        "nombre": "Lote", "categoria": "Hogar", "unidades": 10, "condicion": "nuevo", "fotos": fotos,
        "precio_cop": 100_000, "ciudad": "Cali", "entrega": "comprador_recoge", "dias_cierre": 5,
    }, headers=h_empresa)
    assert r.status_code == 403
    assert "Activa" in r.json()["detail"]

    estado = client.get("/liquidaciones/activacion", headers=h_comprador).json()
    assert estado["activa"] is False
    assert estado["prellenado"]["contacto"] == "Laura"


def test_activacion_exige_declaracion(client, comprador):
    _, headers = comprador
    rut = _subir(client, headers, "rut", PDF)
    r = client.post("/liquidaciones/activacion", json={
        "razon_social": "Tecnohogar", "nit": "900123456", "contacto": "Laura", "ciudad": "Pasto",
        "direccion": "Cl 18 # 25-40", "telefono": "3155550199", "rut_archivo_id": rut["id"],
        "acepta_declaracion": False,
    }, headers=headers)
    assert r.status_code == 422


def test_asesor_hereda_activacion_de_su_empresa(client, db_session, empresa):
    importador, _, h_empresa = empresa
    _activar(client, h_empresa, "Importadora Andina")
    _, h_asesor = crear_usuario_con_token(db_session, rol="asesor", importador_id=importador.id)
    assert client.get("/liquidaciones/activacion", headers=h_asesor).json()["activa"] is True
    lote = _lote(client, h_asesor)
    mis = client.get("/liquidaciones/mis-lotes", headers=h_empresa).json()
    assert [l["id"] for l in mis["lotes"]] == [lote["id"]]


# ==================== Publicación y revisión ====================

def test_publicar_revisar_y_aprobar(client, db_session, empresa, comprador, equipo):
    importador, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    importador.logo_url = "/documentos/archivos/logo-empresa/descargar"
    db_session.commit()
    _activar(client, h_empresa, "Importadora Andina")
    lote = _lote(client, h_empresa)
    assert lote["estado"] == "en_revision"
    assert lote["precio_unidad_cop"] == 15_000

    # En revisión no aparece en el catálogo ni en la landing.
    assert client.get("/liquidaciones/publico/lotes").json() == []
    cola = client.get("/liquidaciones/admin/revision", headers=h_equipo).json()
    assert [l["id"] for l in cola["lotes"]] == [lote["id"]]
    assert cola["parametros"]["checklist_revision"]

    aprobado = client.post(f"/liquidaciones/admin/lotes/{lote['id']}/aprobar", headers=h_equipo).json()
    assert aprobado["estado"] == "publicado"
    assert aprobado["cierra_en"].endswith("Z")

    publicos = client.get("/liquidaciones/publico/lotes").json()
    assert [l["id"] for l in publicos] == [lote["id"]]
    catalogo = client.get("/liquidaciones/lotes", headers=h_comprador).json()
    assert catalogo["disponibles"] == 1
    assert catalogo["lotes"][0]["vendedor"]["razon_social"] == "Importadora Andina"
    detalle = client.get(f"/liquidaciones/lotes/{lote['id']}", headers=h_comprador).json()
    assert detalle["vendedor"]["logo_url"] == importador.logo_url


def test_rechazo_con_motivos_y_reenvio(client, empresa, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _activar(client, h_empresa)
    lote = _lote(client, h_empresa)
    r = client.post(f"/liquidaciones/admin/lotes/{lote['id']}/rechazar", json={
        "motivos": ["Precio incoherente con el lote"], "nota": "Revisa el precio por unidad"}, headers=h_equipo)
    assert r.status_code == 200
    mis = client.get("/liquidaciones/mis-lotes", headers=h_empresa).json()
    assert mis["lotes"][0]["estado"] == "rechazado"
    assert mis["lotes"][0]["rechazo"]["motivos"] == ["Precio incoherente con el lote"]

    datos = {k: lote[k] for k in ("nombre", "descripcion", "categoria", "unidades", "unidad_venta", "condicion",
                                  "ciudad", "entrega", "requiere_registro_sanitario", "dias_cierre", "destacado")}
    datos.update(fotos=[f["id"] for f in lote["fotos"]], videos=[], precio_cop=7_000_000)
    r = client.put(f"/liquidaciones/mis-lotes/{lote['id']}", json=datos, headers=h_empresa)
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "en_revision"
    assert r.json()["rechazo"] is None


def test_validaciones_de_publicacion(client, empresa, comprador):
    _, _, h_empresa = empresa
    _, h_comprador = comprador
    _activar(client, h_empresa)
    foto = _subir(client, h_empresa, "foto")["id"]
    base = {"nombre": "Lote", "categoria": "Hogar", "unidades": 10, "condicion": "nuevo", "fotos": [foto],
            "precio_cop": 100_000, "ciudad": "Cali", "entrega": "comprador_recoge", "dias_cierre": 5}
    r = client.post("/liquidaciones/mis-lotes", json=base, headers=h_empresa)
    assert r.status_code == 400 and "fotos" in r.json()["detail"]

    r = client.post("/liquidaciones/mis-lotes", json={**base, "condicion": "devolucion"}, headers=h_empresa)
    assert r.status_code == 422  # «Explica el estado»

    fotos = [_subir(client, h_empresa, "foto")["id"] for _ in range(3)]
    r = client.post("/liquidaciones/mis-lotes", json={**base, "fotos": fotos, "dias_cierre": 30}, headers=h_empresa)
    assert r.status_code == 400 and "15 días" in r.json()["detail"]

    # Un cotizante no publica, y nadie adjunta fotos de otra cuenta.
    _activar(client, h_comprador)
    assert client.post("/liquidaciones/mis-lotes", json={**base, "fotos": fotos}, headers=h_comprador).status_code == 403
    assert _subir_rechazado(client, h_comprador, "foto") == 403


def _subir_rechazado(client, headers, tipo):
    r = client.post("/liquidaciones/archivos/medios", data={"tipo": tipo},
                    files={"archivo": ("a.png", PNG)}, headers=headers)
    return r.status_code


def test_archivo_con_firma_falsa_se_rechaza(client, empresa):
    _, _, h_empresa = empresa
    r = client.post("/liquidaciones/archivos/medios", data={"tipo": "foto"},
                    files={"archivo": ("foto.png", b"esto no es una imagen")}, headers=h_empresa)
    assert r.status_code == 400


# ==================== Reserva y operación ====================

def test_reserva_primero_en_dar_clic(client, db_session, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa, "Importadora Andina")
    _activar(client, h_comprador, "Tecnohogar")
    lote = _lote_publicado(client, h_empresa, h_equipo)

    r = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador)
    assert r.status_code == 201, r.text
    operacion = r.json()
    assert operacion["estado"] == "activa"
    assert operacion["contactos"]["vendedor"]["telefono"]
    assert operacion["mensajes"][0]["tipo"] == "sistema"

    _, h_otro = crear_usuario_con_token(db_session, rol="solicitante")
    _activar(client, h_otro, "Otro comercio")
    r = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_otro)
    assert r.status_code == 409

    # La empresa no compra lo suyo.
    assert client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_empresa).status_code in (400, 409)
    # El equipo no compra.
    assert client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_equipo).status_code == 403


def test_chat_documentos_y_vendido(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    op = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()

    r = client.post(f"/liquidaciones/operaciones/{op['id']}/mensajes", json={"contenido": "¿Despachan a Pasto?"},
                    headers=h_comprador)
    assert r.status_code == 201 and r.json()["autor"] == "yo"

    comprobante = _subir(client, h_comprador, "comprobante_pago", PDF)
    r = client.post(f"/liquidaciones/operaciones/{op['id']}/comprobante", json={"archivo_id": comprobante["id"]},
                    headers=h_comprador)
    assert r.status_code == 200, r.text
    assert r.json()["comprobantes_pago"][0]["id"] == comprobante["id"]
    # El vendedor no sube comprobantes ni el comprador facturas.
    factura = _subir(client, h_empresa, "factura", PDF)
    assert client.post(f"/liquidaciones/operaciones/{op['id']}/comprobante", json={"archivo_id": factura["id"]},
                       headers=h_empresa).status_code == 403
    assert client.post(f"/liquidaciones/operaciones/{op['id']}/factura", json={"archivo_id": factura["id"]},
                       headers=h_empresa).status_code == 200

    # El comprobante lo ven las dos partes y nadie más.
    url = f"/liquidaciones/archivos/documentos/{comprobante['id']}"
    assert client.get(url, headers=h_empresa).status_code == 200
    assert client.get(url).status_code == 404

    vista = client.get(f"/liquidaciones/operaciones/{op['id']}", headers=h_empresa).json()
    assert vista["lado"] == "vendedor"
    assert [m["autor"] for m in vista["mensajes"]][:2] == ["sistema", "contraparte"]

    assert client.post(f"/liquidaciones/operaciones/{op['id']}/vendido", headers=h_comprador).status_code == 403
    r = client.post(f"/liquidaciones/operaciones/{op['id']}/vendido", headers=h_empresa)
    assert r.status_code == 200 and r.json()["estado"] == "vendida"
    assert client.get(f"/liquidaciones/lotes/{lote['id']}", headers=h_comprador).json()["estado"] == "vendido"


def test_chat_embebido_no_crea_conversacion(client, db_session, empresa, comprador, equipo, mongo_liq):
    from models.chat import ConversacionChat

    _, _, h_empresa = empresa
    _, h_comprador = comprador
    _, h_equipo = equipo
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    respuesta = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador)
    assert respuesta.status_code == 201, respuesta.text
    ident = respuesta.json()["id"]
    assert db_session.get(ConversacionChat, ident) is None
    assert all(c["id"] != ident for c in client.get("/chat/conversaciones", headers=h_comprador).json())

    r = client.post(f"/liquidaciones/operaciones/{ident}/mensajes",
                    json={"contenido": "Coordinemos la entrega"}, headers=h_comprador)
    assert r.status_code == 201, r.text
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_empresa).json()
    assert detalle["mensajes"][-1]["contenido"] == "Coordinemos la entrega"
    assert detalle["mensajes"][-1]["autor"] == "contraparte"
    assert mongo_liq.mensajes.count_documents({"operacion_id": ident}) == 2
    assert db_session.get(ConversacionChat, ident) is None


def test_historial_suite_es_solo_lectura(client, db_session, empresa, comprador, equipo, mongo_liq):
    from models.chat import ConversacionChat, MensajeChat
    from models.documental import Archivo, MensajeAdjunto

    importador, _, h_empresa = empresa
    usuario, h_comprador = comprador
    _, h_equipo = equipo
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    ident = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()["id"]
    mongo_liq.operaciones.update_one({"_id": ident}, {"$set": {"chat_en_suite": True}})
    anterior = mongo_liq.mensajes.find_one({"operacion_id": ident})
    mensaje_posterior_id, mensaje_id = sorted((str(uuid4()), str(uuid4())))
    archivo_id = str(uuid4())
    instante = datetime.utcnow().replace(microsecond=0) + timedelta(days=1)
    db_session.add(ConversacionChat(id=ident, tipo="reserva", solicitante_id=usuario.id,
                                   importador_id=importador.id, modulo="liquidaciones"))
    db_session.flush()
    db_session.add_all([
        MensajeChat(id=anterior["_id"], conversacion_id=ident, remitente_id=usuario.id,
                    tipo="sistema", contenido=anterior["contenido"], fecha_envio=anterior["fecha"]),
        MensajeChat(id=mensaje_id, conversacion_id=ident, remitente_id=usuario.id,
                    tipo="texto", contenido="Historial compartido", fecha_envio=instante + timedelta(milliseconds=100)),
        MensajeChat(id=mensaje_posterior_id, conversacion_id=ident, remitente_id=usuario.id,
                    tipo="texto", contenido="Mensaje posterior", fecha_envio=instante + timedelta(milliseconds=900)),
    ])
    db_session.add(Archivo(id=archivo_id, owner_user_id=usuario.id, nombre="ficha.pdf",
                           extension="pdf", mime_type="application/pdf", tipo_recurso="documento",
                           storage_url="https://example.invalid/ficha.pdf"))
    db_session.flush()
    db_session.add(MensajeAdjunto(mensaje_id=mensaje_id, archivo_id=archivo_id))
    db_session.commit()
    _, h_otro = crear_usuario_con_token(db_session, rol="solicitante")
    for headers in (h_comprador, h_empresa, h_equipo):
        detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=headers)
        assert detalle.status_code == 200, detalle.text
        assert sum(m["id"] == anterior["_id"] for m in detalle.json()["mensajes"]) == 1
        assert any(m["contenido"] == "Historial compartido" for m in detalle.json()["mensajes"])
        historico = next(m for m in detalle.json()["mensajes"] if m["id"] == mensaje_id)
        ids = [m["id"] for m in detalle.json()["mensajes"]]
        assert ids.index(mensaje_id) < ids.index(mensaje_posterior_id)
        assert historico["adjuntos"][0]["id"] == archivo_id
        assert client.get(historico["adjuntos"][0]["url"], headers=headers).status_code == 200
        assert all(c["id"] != ident for c in client.get("/chat/conversaciones", headers=headers).json())
        assert client.get(f"/chat/conversaciones/{ident}/mensajes", headers=headers).status_code == 403
    assert client.post(f"/admin/conversaciones/{ident}/mensajes", headers=h_equipo,
                       json={"contenido": "No permitido"}).status_code == 404
    assert client.get(f"/documentos/archivos/{archivo_id}/descargar", headers=h_otro).status_code == 403
    assert client.post(f"/liquidaciones/operaciones/{ident}/mensajes", headers=h_empresa,
                       json={"contenido": "Nuevo mensaje"}).status_code == 201
    assert db_session.query(MensajeChat).filter_by(conversacion_id=ident).count() == 3


def test_chat_reserva_separado(client, db_session, empresa, comprador, equipo, mongo_liq, monkeypatch):
    import config
    from models.chat import ConversacionChat, MensajeChat
    from models.documental import Archivo, MensajeAdjunto
    from starlette.websockets import WebSocketDisconnect
    from utils.security import create_access_token

    importador, _, h_empresa = empresa
    _, h_comprador = comprador
    _, h_equipo = equipo
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    op = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()
    ident = op["id"]
    # Una conversación heredada sigue existiendo en SQL, pero no es accesible
    # desde la suite ni recibe nuevos mensajes.
    db_session.add(ConversacionChat(id=ident, tipo="reserva", solicitante_id=comprador[0].id,
                                   importador_id=importador.id, modulo="liquidaciones"))
    db_session.commit()
    mongo_liq.operaciones.update_one({"_id": ident}, {"$set": {"chat_en_suite": True}})

    _, h_asesor = crear_usuario_con_token(db_session, rol="asesor", importador_id=importador.id)
    _, h_otro = crear_usuario_con_token(db_session, rol="solicitante")
    for headers, lado in ((h_comprador, "comprador"), (h_empresa, "vendedor"), (h_asesor, "vendedor")):
        chats = client.get("/chat/conversaciones", headers=headers)
        assert chats.status_code == 200, chats.text
        assert all(c["id"] != ident for c in chats.json())
        assert client.get(f"/liquidaciones/operaciones/{ident}", headers=headers).json()["lado"] == lado
    assert client.get(f"/chat/conversaciones/{ident}/mensajes", headers=h_otro).status_code == 403
    # El aviso de la reserva ya está en el chat, como aviso del sistema.
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_comprador).json()
    assert detalle["mensajes"][0]["tipo"] == "sistema" and detalle["mensajes"][0]["autor"] == "sistema"

    # El equipo lee el chat, pero no escribe como si fuera una de las partes.
    assert client.get(f"/chat/conversaciones/{ident}/mensajes", headers=h_equipo).status_code == 403
    assert client.post(f"/chat/conversaciones/{ident}/mensajes", json={"contenido": "Hola"},
                       headers=h_equipo).status_code == 403
    r = client.post(f"/liquidaciones/admin/operaciones/{ident}/intervenir", json={"contenido": "Revisamos el caso"},
                    headers=h_equipo)
    assert r.status_code == 200, r.text
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_comprador).json()
    assert any(m["autor"] == "equipo" and m["remitente_nombre"] == "Soporte Zarpi" for m in detalle["mensajes"])

    # Nadie se firma como Soporte Zarpi ni cuela un «documento» por la metadata.
    falso = {"contenido": "Mensaje desde Chats",
             "metadata": {"liquidaciones": {"autor": "Soporte Zarpi", "archivo": {"url": "https://evil.example/x"}}}}
    r = client.post(f"/chat/conversaciones/{ident}/mensajes", json=falso, headers=h_empresa)
    assert r.status_code == 403, r.text
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_comprador).json()
    assert not any(m["contenido"] == "Mensaje desde Chats" for m in detalle["mensajes"])

    r = client.post(f"/liquidaciones/operaciones/{ident}/mensajes", json={"contenido": "Mensaje desde la reserva"}, headers=h_comprador)
    assert r.status_code == 201, r.text
    mensajes = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_empresa).json()["mensajes"]
    assert sum(m["contenido"] == "Mensaje desde la reserva" for m in mensajes) == 1
    assert mongo_liq.operaciones.find_one({"_id": ident})["total_mensajes"] == len(mensajes)

    monkeypatch.setattr(config, "redis_client", None)
    token = create_access_token(str(comprador[0].id), "solicitante")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/chat/{ident}?token={token}"):
            pass
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_empresa).json()
    assert not any(m["contenido"] == "Mensaje por WebSocket" for m in detalle["mensajes"])

    archivo_id, mensaje_id = str(uuid4()), str(uuid4())
    db_session.add(Archivo(id=archivo_id, owner_user_id=comprador[0].id, nombre="ficha.pdf",
                           extension="pdf", mime_type="application/pdf", tipo_recurso="documento",
                           storage_url="https://example.invalid/ficha.pdf"))
    db_session.add(MensajeChat(id=mensaje_id, conversacion_id=ident, remitente_id=comprador[0].id,
                               tipo="archivo", contenido="Documento anterior", fecha_envio=datetime.utcnow()))
    db_session.flush()
    db_session.add(MensajeAdjunto(mensaje_id=mensaje_id, archivo_id=archivo_id))
    db_session.commit()
    compartir = {"archivo_ids": [archivo_id], "conversacion_ids": [ident]}
    r = client.post("/documentos/compartir-chat", json=compartir, headers=h_comprador)
    assert r.status_code == 403, r.text
    assert client.get(f"/documentos/chats/{ident}/adjuntos", headers=h_empresa).status_code == 403
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_empresa).json()
    adjunto = next(m for m in detalle["mensajes"] if m["id"] == mensaje_id)["adjuntos"][0]
    assert client.get(adjunto["url"], headers=h_empresa).status_code == 200
    assert client.get(adjunto["url"], headers=h_otro).status_code == 403
    # El historial de Mongo sigue disponible sin copiarlo a SQL.
    viejo_id = str(uuid4())
    mongo_liq.mensajes.insert_one({
        "_id": viejo_id, "operacion_id": ident, "remitente_id": comprador[0].id,
        "remitente_nombre": "Comprador", "tipo": "texto", "contenido": "Mensaje anterior",
        "archivo": None, "fecha": datetime.utcnow(),
    })
    viejo_vendedor_id = str(uuid4())
    mongo_liq.mensajes.insert_one({
        "_id": viejo_vendedor_id, "operacion_id": ident, "remitente_id": empresa[1].id,
        "remitente_nombre": "Vendedor", "tipo": "texto", "contenido": "Respuesta anterior",
        "archivo": None, "fecha": datetime.utcnow(),
    })
    for headers, autor_comprador, autor_vendedor in (
        (h_comprador, "yo", "contraparte"),
        (h_empresa, "contraparte", "yo"),
        (h_asesor, "contraparte", "yo"),
    ):
        detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=headers).json()
        assert sum(m["id"] == viejo_id for m in detalle["mensajes"]) == 1
        assert next(m for m in detalle["mensajes"] if m["id"] == viejo_id)["autor"] == autor_comprador
        assert next(m for m in detalle["mensajes"] if m["id"] == viejo_vendedor_id)["autor"] == autor_vendedor
    assert db_session.get(MensajeChat, viejo_id) is None

    r = client.post(f"/liquidaciones/operaciones/{ident}/cancelar", json={}, headers=h_comprador)
    assert r.status_code == 200, r.text
    assert client.post(f"/liquidaciones/operaciones/{ident}/mensajes", json={"contenido": "No permitido"}, headers=h_empresa).status_code == 409
    assert client.post("/documentos/compartir-chat", json=compartir, headers=h_comprador).status_code == 403

    base = datetime.utcnow()
    db_session.add_all([
        MensajeChat(id=str(uuid4()), conversacion_id=ident, remitente_id=comprador[0].id,
                    tipo="texto", contenido=f"Historial {i}", fecha_envio=base + timedelta(seconds=i))
        for i in range(501)
    ])
    db_session.commit()
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_comprador).json()
    assert len(detalle["mensajes"]) == 500
    assert detalle["mensajes"][0]["contenido"] == "Historial 1"
    assert detalle["mensajes"][-1]["contenido"] == "Historial 500"


def test_chat_reserva_comprador_empresa_y_su_asesor(client, db_session, empresa, equipo):
    _, _, h_vendedor = empresa
    _, h_equipo = equipo
    empresa_compradora, dueño = crear_empresa_importadora(
        db_session, nombre_empresa=f"Compradora {uuid4().hex[:6]}",
        email_dueño=f"compradora_{uuid4().hex[:8]}@example.com")
    h_dueño = auth_headers_for(dueño)
    _, h_asesor = crear_usuario_con_token(db_session, rol="asesor", importador_id=empresa_compradora.id)
    _activar(client, h_vendedor)
    _activar(client, h_dueño)
    lote = _lote_publicado(client, h_vendedor, h_equipo)
    reserva = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_asesor)
    assert reserva.status_code == 201, reserva.text
    ident = reserva.json()["id"]
    for headers in (h_dueño, h_asesor):
        chats = client.get("/chat/conversaciones", headers=headers)
        assert chats.status_code == 200, chats.text
        assert all(c["id"] != ident for c in chats.json())
        detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=headers)
        assert detalle.status_code == 200 and detalle.json()["lado"] == "comprador"
    mensaje = client.post(f"/liquidaciones/operaciones/{ident}/mensajes",
                          json={"contenido": "Somos la misma empresa"}, headers=h_asesor)
    assert mensaje.status_code == 201
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_dueño).json()
    assert detalle["mensajes"][-1]["autor"] == "yo"


def test_si_el_chat_falla_la_reserva_sigue_y_el_chat_se_abre_despues(client, empresa, comprador, equipo,
                                                                     mongo_liq, monkeypatch):
    from liquidaciones import chat as chat_reserva

    _, _, h_empresa = empresa
    _, h_comprador = comprador
    _, h_equipo = equipo
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)

    original = chat_reserva.registrar_mensaje

    def falla(*_args, **_kwargs):
        raise ValueError("chat caído")

    monkeypatch.setattr(chat_reserva, "registrar_mensaje", falla)
    r = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador)
    assert r.status_code == 201, r.text
    ident = r.json()["id"]
    assert r.json()["estado"] == "activa" and r.json()["mensajes"] == []

    # Una reserva rota (comprador inexistente) no afecta la bandeja de la suite.
    otra = dict(mongo_liq.operaciones.find_one({"_id": ident}), _id=str(uuid4()), lote_id=str(uuid4()),
                estado="cancelada", comprador_usuario_id=str(uuid4()))
    otra.pop(chat_reserva.CAMPO_EN_SUITE, None)
    mongo_liq.operaciones.insert_one(otra)
    monkeypatch.setattr(chat_reserva, "registrar_mensaje", original)
    chats = client.get("/chat/conversaciones", headers=h_comprador)
    assert chats.status_code == 200, chats.text
    ids = {c["id"] for c in chats.json()}
    assert ident not in ids and otra["_id"] not in ids

    r = client.post(f"/liquidaciones/operaciones/{ident}/mensajes", json={"contenido": "Ya hay chat"},
                    headers=h_comprador)
    assert r.status_code == 201, r.text
    detalle = client.get(f"/liquidaciones/operaciones/{ident}", headers=h_empresa)
    assert detalle.status_code == 200
    assert any(m["contenido"] == "Ya hay chat" for m in detalle.json()["mensajes"])


def test_cancelar_devuelve_el_lote(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    op = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()
    r = client.post(f"/liquidaciones/operaciones/{op['id']}/cancelar", json={"motivo": "Cambio de planes"},
                    headers=h_comprador)
    assert r.status_code == 200 and r.json()["estado"] == "cancelada"
    assert client.get(f"/liquidaciones/lotes/{lote['id']}", headers=h_comprador).json()["estado"] == "publicado"
    # Se puede volver a reservar.
    assert client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).status_code == 201


def test_vencimientos_perezosos(client, empresa, comprador, equipo, mongo_liq):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    op = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()

    # Pasan las 48 h sin marcar vendido: la reserva vence y el lote vuelve.
    mongo_liq.operaciones.update_one({"_id": op["id"]}, {"$set": {"vence_en": datetime.utcnow() - timedelta(minutes=1)}})
    assert client.get(f"/liquidaciones/lotes/{lote['id']}", headers=h_comprador).json()["estado"] == "publicado"
    assert client.get(f"/liquidaciones/operaciones/{op['id']}", headers=h_comprador).json()["estado"] == "vencida"

    # Llega la fecha de cierre: sale del catálogo.
    mongo_liq.lotes.update_one({"_id": lote["id"]}, {"$set": {"cierra_en": datetime.utcnow() - timedelta(minutes=1)}})
    catalogo = client.get("/liquidaciones/lotes", headers=h_comprador).json()
    assert catalogo["lotes"] == [] and catalogo["destacados"] == []
    mis = client.get("/liquidaciones/mis-lotes", headers=h_empresa).json()
    assert mis["lotes"][0]["estado"] == "cerrado_sin_venta"


def test_horas_para_confirmar_las_fija_el_admin(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    r = client.put("/liquidaciones/admin/configuracion", json={"horas_para_confirmar": 24}, headers=h_equipo)
    assert r.status_code == 200 and r.json()["horas_para_confirmar"] == 24
    _activar(client, h_empresa)
    _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    op = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()
    reservada = datetime.fromisoformat(op["reservada_en"].rstrip("Z"))
    vence = datetime.fromisoformat(op["vence_en"].rstrip("Z"))
    assert vence - reservada == timedelta(hours=24)

    assert client.put("/liquidaciones/admin/configuracion", json={"horas_para_confirmar": 0},
                      headers=h_equipo).status_code == 400


# ==================== Archivos ====================

def test_video_por_trozos_y_descarga_con_range(client, empresa, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _activar(client, h_empresa)
    video = _subir(client, h_empresa, "video", MP4)
    assert video["tamano"] == len(MP4)
    lote = _lote_publicado(client, h_empresa, h_equipo, videos=[video["id"]])

    r = client.get(f"/liquidaciones/archivos/medios/{video['id']}", headers={"Range": "bytes=4-11"})
    assert r.status_code == 206
    assert r.content == b"ftypmp42"
    assert r.headers["content-range"] == f"bytes 4-11/{len(MP4)}"
    assert lote["videos"][0]["id"] == video["id"]


def test_fotos_de_lote_en_revision_no_son_publicas(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_comprador = comprador
    _, h_equipo = equipo
    _activar(client, h_empresa)
    lote = _lote(client, h_empresa)
    url = lote["fotos"][0]["url"]
    assert client.get(url).status_code == 404
    assert client.get(url, headers=h_comprador).status_code == 404
    assert client.get(url, headers=h_empresa).status_code == 200
    assert client.get(url, headers=h_equipo).status_code == 200
    client.post(f"/liquidaciones/admin/lotes/{lote['id']}/aprobar", headers=h_equipo)
    assert client.get(url).status_code == 200


# ==================== Panel del equipo ====================

def test_monitoreo_e_intervencion(client, empresa, comprador, equipo, db_session):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa, "Importadora Andina")
    _activar(client, h_comprador, "Tecnohogar")
    lote = _lote_publicado(client, h_empresa, h_equipo)
    op = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador).json()

    listado = client.get("/liquidaciones/admin/operaciones?q=tecnohogar", headers=h_equipo).json()
    assert listado["total"] == 1 and listado["operaciones"][0]["id"] == op["id"]

    r = client.post(f"/liquidaciones/admin/operaciones/{op['id']}/intervenir",
                    json={"contenido": "Recuerden adjuntar la factura"}, headers=h_equipo)
    assert r.status_code == 200
    vista = client.get(f"/liquidaciones/operaciones/{op['id']}", headers=h_comprador).json()
    assert vista["mensajes"][-1]["contenido"].startswith("[Soporte Zarpi]")
    assert vista["mensajes"][-1]["autor"] == "equipo"

    # Soporte monitorea, pero las métricas y la configuración son del admin.
    _, h_soporte = crear_usuario_con_token(db_session, rol="soporte")
    assert client.get("/liquidaciones/admin/operaciones", headers=h_soporte).status_code == 200
    assert client.get("/liquidaciones/admin/metricas", headers=h_soporte).status_code == 403
    metricas = client.get("/liquidaciones/admin/metricas", headers=h_equipo).json()
    assert metricas["reservas_activas"] == 1 and metricas["publicados"] == 0


def test_suspender_cuenta_bloquea_reservar(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa)
    activacion = _activar(client, h_comprador)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    r = client.put(f"/liquidaciones/admin/cuentas/{activacion['cuenta']}/suspension",
                   json={"suspendida": True, "motivo": "Revisión de documentos"}, headers=h_equipo)
    assert r.status_code == 200 and r.json()["suspendida"] is True
    r = client.post(f"/liquidaciones/lotes/{lote['id']}/reservar", headers=h_comprador)
    assert r.status_code == 403 and "suspendida" in r.json()["detail"]


def test_despublicar_y_destacar(client, empresa, comprador, equipo):
    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _, h_comprador = comprador
    _activar(client, h_empresa)
    lote = _lote_publicado(client, h_empresa, h_equipo)
    r = client.post(f"/liquidaciones/admin/lotes/{lote['id']}/destacar", json={"destacado": True}, headers=h_equipo)
    assert r.json()["destacado"] is True
    catalogo = client.get("/liquidaciones/lotes", headers=h_comprador).json()
    assert [l["id"] for l in catalogo["destacados"]] == [lote["id"]]

    r = client.post(f"/liquidaciones/admin/lotes/{lote['id']}/despublicar",
                    json={"motivo": "Marca sin autorización"}, headers=h_equipo)
    assert r.status_code == 200 and r.json()["estado"] == "rechazado"
    assert client.get("/liquidaciones/publico/lotes").json() == []


def test_modulo_apagado_responde_404(client, db_session, comprador):
    from services import modulos

    _, headers = comprador
    modulos.fijar(db_session, "liquidaciones", False, "test")
    db_session.commit()
    try:
        assert client.get("/liquidaciones/lotes", headers=headers).status_code == 404
        assert client.get("/configuracion-publica").json()["modulo_liquidaciones_habilitado"] is False
    finally:
        modulos.fijar(db_session, "liquidaciones", True, "test")
        db_session.commit()


# ==================== Correcciones tras la prueba E2E ====================

def test_publicacion_fallida_no_bloquea_las_fotos(client, empresa, db_session):
    """Si un archivo del lote es inválido, los demás no quedan atados a un lote que no se creó."""
    _, _, h_empresa = empresa
    _activar(client, h_empresa)
    fotos = [_subir(client, h_empresa, "foto")["id"] for _ in range(3)]
    _, otra_dueña = crear_empresa_importadora(db_session, nombre_empresa=f"Otra {uuid4().hex[:6]}",
                                              email_dueño=f"otra_{uuid4().hex[:8]}@example.com")
    ajena = _subir(client, auth_headers_for(otra_dueña), "foto")["id"]
    base = {"nombre": "Lote", "categoria": "Hogar", "unidades": 10, "condicion": "nuevo",
            "precio_cop": 100_000, "ciudad": "Cali", "entrega": "comprador_recoge", "dias_cierre": 5}

    r = client.post("/liquidaciones/mis-lotes", json={**base, "fotos": fotos[:2] + [ajena]}, headers=h_empresa)
    assert r.status_code == 400
    # Tampoco si lo inválido es la ficha técnica, que se revisa después de las fotos.
    r = client.post("/liquidaciones/mis-lotes", json={**base, "fotos": fotos, "ficha_tecnica_id": ajena},
                    headers=h_empresa)
    assert r.status_code == 400

    r = client.post("/liquidaciones/mis-lotes", json={**base, "fotos": fotos}, headers=h_empresa)
    assert r.status_code == 201, r.text


def test_limpieza_de_archivos_huerfanos(client, empresa, equipo, mongo_liq):
    from liquidaciones import archivos

    _, _, h_empresa = empresa
    _, h_equipo = equipo
    _activar(client, h_empresa)
    lote = _lote(client, h_empresa)
    suelto = _subir(client, h_empresa, "foto")["id"]
    fantasma = _subir(client, h_empresa, "foto")["id"]
    medios = mongo_liq[f"{mongo.BUCKET_MEDIOS}.files"]
    medios.update_one({"_id": archivos._oid(fantasma)}, {"$set": {"metadata.lote_id": "lote-que-no-existe"}})

    # Recién subidos no se tocan: el vendedor puede estar llenando el formulario.
    assert archivos.limpiar_huerfanos(mongo_liq, forzar=True) == 0

    despues = datetime.utcnow() + timedelta(hours=archivos.HORAS_ARCHIVO_SUELTO + 1)
    archivos.limpiar_huerfanos(mongo_liq, ahora=despues, forzar=True)
    assert medios.find_one({"_id": archivos._oid(suelto)}) is None
    assert medios.find_one({"_id": archivos._oid(fantasma)}) is None
    # Las fotos del lote y el RUT de la cuenta activada se conservan.
    assert all(medios.find_one({"_id": archivos._oid(f["id"])}) for f in lote["fotos"])
    rut = mongo_liq.activaciones.find_one({})["rut"]["id"]
    assert mongo_liq[f"{mongo.BUCKET_DOCUMENTOS}.files"].find_one({"_id": archivos._oid(rut)})


def test_roles_fuera_del_modulo_no_entran(client, db_session):
    _, headers = crear_usuario_con_token(db_session, rol="designer")
    assert client.get("/liquidaciones/lotes", headers=headers).status_code == 403
    assert client.get("/liquidaciones/parametros", headers=headers).status_code == 403


def test_rechazo_avisa_la_nota_y_cuenta_en_mis_lotes(client, empresa, equipo, db_session):
    from models.notificacion import Notificacion

    _, dueña, h_empresa = empresa
    _, h_equipo = equipo
    _activar(client, h_empresa)
    lote = _lote(client, h_empresa)
    client.post(f"/liquidaciones/admin/lotes/{lote['id']}/rechazar",
                json={"motivos": ["Precio incoherente con el lote"], "nota": "Revisa el precio por unidad"},
                headers=h_equipo)
    aviso = db_session.query(Notificacion).filter(Notificacion.usuario_id == dueña.id,
                                                  Notificacion.tipo == "liquidacion_rechazada").first()
    assert "Revisa el precio por unidad" in aviso.mensaje
    assert client.get("/liquidaciones/mis-lotes", headers=h_empresa).json()["contadores"]["necesitan_cambios"] == 1
