"""Punto 10 de «Zarpi: lo que sigue»: perfil de la importadora.

Lo que verificó Zarpi, métricas reales (el promedio desde 3 calificaciones) y el
video de presentación (máximo 90 s, sale solo cuando el admin lo aprueba).
"""
from datetime import datetime, timedelta
from uuid import uuid4

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.evento import Evento
from models.registro import DocumentoExpedienteImportador
from models.resena import ResenaImportador
from services.eventos import TiposEvento


def _empresa_verificada(db_session, nombre="Importadora Confiable"):
    importador, dueño = crear_empresa_importadora(db_session, nombre_empresa=nombre, verificado=True)
    importador.fecha_verificacion = datetime(2026, 12, 16, 9, 0)
    importador.perfil_publico = {
        "ciudad": "Medellín",
        "descripcion": "Importamos vidrio desde 2015.",
        "telefono": "3001234567",
        "tarifa_m3_ref": 850000,
    }
    for tipo, estado in (
        ("camara_comercio", "aprobado"),
        ("rut", "aprobado"),
        ("certificacion_bancaria", "aprobado"),
        ("clientes_propios", "aprobado"),  # interno: no se muestra
        ("seguro_transporte", "devuelto"),  # no aprobado: no se muestra
    ):
        db_session.add(DocumentoExpedienteImportador(
            importador_id=importador.id, tipo=tipo, archivo_id=str(uuid4()),
            estado=estado, subido_por_usuario_id=dueño.id,
        ))
    db_session.commit()
    return importador, dueño


def _resenas(db_session, importador_id, notas):
    for nota in notas:
        autor, _ = crear_usuario_con_token(db_session, rol="solicitante")
        db_session.add(ResenaImportador(
            importador_id=importador_id, autor_usuario_id=autor.id, orden_id=str(uuid4()),
            calificacion=nota, visible=True,
        ))
    db_session.commit()


def _confianza(client, headers, importador_id):
    respuesta = client.get(f"/importadores/{importador_id}", headers=headers)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def test_el_comprador_ve_que_verifico_zarpi_y_la_presentacion_sin_contactos(client, db_session):
    importador, _ = _empresa_verificada(db_session)
    _, headers = crear_usuario_con_token(db_session, rol="solicitante")

    fila = _confianza(client, headers, importador.id)
    confianza = fila["confianza"]
    assert confianza["verificada"] is True
    assert [v["tipo"] for v in confianza["verificaciones"]] == ["camara_comercio", "rut", "certificacion_bancaria"]
    assert confianza["verificaciones"][0]["nombre"].startswith("Existe legalmente")
    assert confianza["tarifa_m3_ref"] == 850000
    # La presentación sí, los contactos no (llegan con la Conexión).
    assert fila["perfil_publico"]["descripcion"] == "Importamos vidrio desde 2015."
    assert "telefono" not in fila["perfil_publico"]


def test_sin_sello_no_se_muestra_lo_verificado(client, db_session):
    importador, _ = _empresa_verificada(db_session)
    importador.verificado = False
    db_session.commit()
    _, headers = crear_usuario_con_token(db_session, rol="solicitante")
    confianza = _confianza(client, headers, importador.id)["confianza"]
    assert confianza["verificada"] is False
    assert confianza["verificaciones"] == []


def test_el_promedio_se_muestra_desde_tres_calificaciones(client, db_session):
    importador, _ = _empresa_verificada(db_session)
    _, headers = crear_usuario_con_token(db_session, rol="solicitante")
    _resenas(db_session, importador.id, [5, 4])
    confianza = _confianza(client, headers, importador.id)["confianza"]
    assert confianza["n_calificaciones"] == 2
    assert confianza["calificacion_promedio"] is None

    _resenas(db_session, importador.id, [4])
    confianza = _confianza(client, headers, importador.id)["confianza"]
    assert confianza["n_calificaciones"] == 3
    assert confianza["calificacion_promedio"] == 4.3


def test_tasa_de_respuesta_desde_tres_solicitudes(client, db_session):
    importador, _ = _empresa_verificada(db_session)
    _, headers = crear_usuario_con_token(db_session, rol="solicitante")
    ahora = datetime.utcnow()
    cotizaciones = [str(uuid4()) for _ in range(4)]
    for i, cid in enumerate(cotizaciones[:2]):
        db_session.add(Evento(tipo=TiposEvento.SOLICITUD_ASIGNADA, fecha=ahora - timedelta(days=3), cotizacion_id=cid, importador_id=importador.id))
    db_session.add(Evento(tipo=TiposEvento.PROPUESTA_ENVIADA, fecha=ahora - timedelta(days=2), cotizacion_id=cotizaciones[0], importador_id=importador.id))
    db_session.commit()
    assert _confianza(client, headers, importador.id)["confianza"]["tasa_respuesta_pct"] is None

    # Una tercera recibida y una que el admin le quitó (no cuenta).
    db_session.add(Evento(tipo=TiposEvento.SOLICITUD_ASIGNADA, fecha=ahora - timedelta(days=1), cotizacion_id=cotizaciones[2], importador_id=importador.id))
    db_session.add(Evento(tipo=TiposEvento.PROPUESTA_ENVIADA, fecha=ahora, cotizacion_id=cotizaciones[2], importador_id=importador.id))
    db_session.add(Evento(tipo=TiposEvento.SOLICITUD_ASIGNADA, fecha=ahora - timedelta(days=1), cotizacion_id=cotizaciones[3], importador_id=importador.id))
    db_session.add(Evento(tipo=TiposEvento.SOLICITUD_DESASIGNADA, fecha=ahora, cotizacion_id=cotizaciones[3], importador_id=importador.id))
    db_session.commit()
    confianza = _confianza(client, headers, importador.id)["confianza"]
    assert confianza["solicitudes_recibidas"] == 3
    assert confianza["tasa_respuesta_pct"] == 67


def test_video_de_maximo_90_segundos_y_solo_aprobado(client, db_session):
    importador, dueño = _empresa_verificada(db_session)
    headers_empresa = auth_headers_for(dueño)
    base = {"tipo": "video_presentacion", "titulo": "Nuestra bodega", "url": "/documentos/archivos/abc/descargar"}

    largo = client.post("/importadores/evidencias", json={**base, "duracion_segundos": 120}, headers=headers_empresa)
    assert largo.status_code == 422
    assert "máximo es 90 s" in largo.json()["detail"]
    sin_duracion = client.post("/importadores/evidencias", json=base, headers=headers_empresa)
    assert sin_duracion.status_code == 422

    creado = client.post("/importadores/evidencias", json={**base, "duracion_segundos": 75}, headers=headers_empresa)
    assert creado.status_code == 201, creado.text
    assert creado.json()["duracion_segundos"] == 75

    _, headers_comprador = crear_usuario_con_token(db_session, rol="solicitante")
    assert _confianza(client, headers_comprador, importador.id)["confianza"]["video"] is None

    admin, headers_admin = crear_usuario_con_token(db_session, rol="admin")
    cola = client.get("/admin/evidencias?estado=pendiente", headers=headers_admin).json()
    pieza = next(p for p in cola["items"] if p["id"] == creado.json()["id"])
    assert pieza["duracion_segundos"] == 75
    revisado = client.put(f"/admin/evidencias/{pieza['id']}/revisar", json={"estado": "aprobada"}, headers=headers_admin)
    assert revisado.status_code == 200, revisado.text

    video = _confianza(client, headers_comprador, importador.id)["confianza"]["video"]
    assert video["titulo"] == "Nuestra bodega"
    assert video["duracion_segundos"] == 75


def test_fotos_de_bodega_suman_en_el_perfil(client, db_session):
    importador, dueño = _empresa_verificada(db_session)
    creado = client.post("/importadores/evidencias", json={
        "tipo": "foto_bodega", "titulo": "Bodega Itagüí", "url": "/documentos/archivos/foto/descargar",
    }, headers=auth_headers_for(dueño))
    assert creado.status_code == 201, creado.text
    _, headers_admin = crear_usuario_con_token(db_session, rol="admin")
    client.put(f"/admin/evidencias/{creado.json()['id']}/revisar", json={"estado": "aprobada"}, headers=headers_admin)
    _, headers = crear_usuario_con_token(db_session, rol="solicitante")
    fotos = _confianza(client, headers, importador.id)["confianza"]["fotos_bodega"]
    assert [f["titulo"] for f in fotos] == ["Bodega Itagüí"]


def test_la_tarifa_por_m3_se_valida(client, db_session):
    importador, dueño = _empresa_verificada(db_session)
    headers = auth_headers_for(dueño)
    mala = client.put(f"/importadores/{importador.id}", json={"perfil_publico": {"tarifa_m3_ref": -5}}, headers=headers)
    assert mala.status_code == 422
    buena = client.put(f"/importadores/{importador.id}", json={"perfil_publico": {"tarifa_m3_ref": "900.000"}}, headers=headers)
    assert buena.status_code == 200, buena.text
    assert buena.json()["perfil_publico"]["tarifa_m3_ref"] == 900000
