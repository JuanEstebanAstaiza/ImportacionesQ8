"""Formato único de propuesta (bloque 1, punto 6): cinco líneas por unidad, precio puesto
en la bodega del comprador, fotos reales y la comparación de lo prometido con lo que llegó.
"""
import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.cotizacion import EstadoCotizacion
from models.disputa import Disputa, EvidenciaDisputa, MensajeDisputa
from models.documental import Archivo
from models.notificacion import Notificacion
from models.orden import EstadoOrden, HitoPagoOrden, Orden, SoporteEtapaOrden
from models.propuesta import Propuesta
from services.formulario_propuesta import FormularioPropuesta, calcular, texto_entrega, texto_tiempo
from services import fotos_operacion
from tests.test_formulario_propuesta import _usuario, _vencer, escenario  # noqa: F401 (fixture)
from utils.enlace_referencia import normalizar, se_puede_mostrar

# La botella del documento: 650 unidades, $14.900 c/u puestos en Medellín.
BOTELLA = {
    "cantidad": 650, "iva_pct": 19,
    "lineas": {"producto": 7200, "flete_internacional": 1900, "aranceles": 1650, "transporte_bodega": 700, "servicio": 1070},
    "anticipo_pct": 50, "es_alternativa": False,
    "especificaciones": [{"nombre": "Material", "valor": "Vidrio borosilicato"}],
    "pide_minimo": False, "unidades_por_caja": 100, "caja_largo_cm": 60, "caja_ancho_cm": 40, "caja_alto_cm": 45,
    "bodega_ciudad": "Bogotá", "ciudad_destino": "Medellín", "via": "maritimo", "dias_max": 45,
    "requiere_permisos": False,
}


@pytest.fixture(autouse=True)
def formato_unico(client, monkeypatch):
    """Aquí la regla va encendida, como en producción (el fixture `client` la apaga)."""
    monkeypatch.setattr("services.formulario_propuesta.SOLO_FORMATO_UNICO", True)


@pytest.fixture(autouse=True)
def limpiar(db_session):
    yield
    db_session.rollback()
    for modelo in (EvidenciaDisputa, MensajeDisputa, Disputa, SoporteEtapaOrden):
        db_session.query(modelo).delete()
    db_session.commit()


def _archivo(db, dueño_id, tipo="imagen", ext="jpg"):
    archivo = Archivo(owner_user_id=str(dueño_id), nombre=f"foto.{ext}", extension=ext, mime_type=f"{tipo}/{ext}",
                      tipo_recurso=tipo, origen="propuesta")
    db.add(archivo)
    db.commit()
    return archivo.id


def _ruta(archivo_id):
    return f"/documentos/archivos/{archivo_id}/descargar"


def _fotos(db, dueño, cuantas=3):
    return [_ruta(_archivo(db, dueño.id)) for _ in range(cuantas)]


def _enviar(client, dueño, cotizacion, formulario):
    return client.post("/propuestas", headers=auth_headers_for(dueño),
                       json={"cotizacion_id": cotizacion.id, "formulario": formulario})


def test_la_suma_de_las_lineas_es_el_precio_en_bodega():
    t = calcular(FormularioPropuesta(**BOTELLA))
    assert (t["unitario_sin_iva_cop"], t["iva_unitario_cop"], t["unitario_cop"]) == (12_520, 2_379, 14_899)
    # El total es el precio por unidad por la cantidad: el comprador puede rehacer la cuenta.
    assert t["total_cop"] == 14_899 * 650 == t["subtotal_cop"] + t["iva_cop"]
    assert texto_tiempo(FormularioPropuesta(**BOTELLA)) == "45 días desde el anticipo, marítimo"
    assert texto_entrega(FormularioPropuesta(**BOTELLA).model_dump()) == "Puesto en tu bodega en Medellín."


def test_lo_que_no_incluye_no_se_cobra_y_el_precio_queda_puesto_en_su_ciudad():
    f = FormularioPropuesta(**{**BOTELLA, "incluye": ["flete", "nacionalizacion"]})
    assert f.incluye == ["producto", "flete", "nacionalizacion"] and f.entrega_modo == "cliente"
    t = calcular(f)
    assert f.lineas.transporte_bodega == 0 and t["unitario_cop"] == 12_520 - 700 and t["iva_cop"] == 0
    assert texto_entrega(f.model_dump()).startswith("Puesto en la bodega de la importadora en Bogotá.")


def test_el_anticipo_arma_el_calendario_de_pagos():
    hitos = FormularioPropuesta(**BOTELLA).hitos_pago
    assert [(h.nombre, float(h.porcentaje), h.estado_condicion) for h in hitos] == [
        ("Anticipo", 50, "cotizacion_aceptada"), ("Saldo", 50, "bodega_local")]
    assert [h.nombre for h in FormularioPropuesta(**{**BOTELLA, "anticipo_pct": 0}).hitos_pago] == ["Saldo"]
    with pytest.raises(ValueError, match="0 a 50"):
        FormularioPropuesta(**{**BOTELLA, "anticipo_pct": 60})
    with pytest.raises(ValueError, match="empezar con el anticipo"):
        FormularioPropuesta(**{**BOTELLA, "anticipo_pct": 30, "hitos_pago": [h.model_dump() for h in hitos]})


def test_no_se_envia_incompleta_ni_con_precio_libre(client, db_session, escenario):
    _, dueño, _, _, cotizacion = escenario
    completo = {**BOTELLA, "fotos": _fotos(db_session, dueño)}
    sin_servicio = {**BOTELLA["lineas"], "servicio": None}
    for cambios, mensaje in [
        ({"lineas": sin_servicio}, "Completa todas las líneas del precio."),
        ({"fotos": []}, "Sube una foto del producto."),
        ({"fotos": completo["fotos"][:2]}, "Sube al menos 3 fotos reales del producto."),
        ({"es_alternativa": None}, "Indica si es el mismo producto de la referencia o una alternativa similar."),
        ({"es_alternativa": True, "que_cambia": " "}, "Explica qué cambia frente a la referencia y por qué."),
        ({"especificaciones": []}, "Escribe al menos una especificación del producto."),
        ({"dias_max": None}, "Indica en cuántos días llega a la bodega."),
        ({"anticipo_pct": None}, "El anticipo va de 0 a 50 %."),
        ({"unidades_por_caja": None}, "Escribe cuántas unidades van en cada caja."),
        ({"nota": "Escríbeme al 300 123 4567"}, "Quita los datos de contacto o enlaces"),
    ]:
        r = _enviar(client, dueño, cotizacion, {**completo, **cambios})
        assert r.status_code == 422 and mensaje in r.json()["detail"], (cambios, r.text)
    # Un precio suelto, sin las líneas, tampoco entra por la API.
    r = client.post("/propuestas", headers=auth_headers_for(dueño), json={
        "cotizacion_id": cotizacion.id, "precio_ofrecido_usd": 2000, "tiempo_estimado_entrega": "45 días", "incoterm": "DDP"})
    assert r.status_code == 422 and "líneas del precio" in r.json()["detail"]
    assert db_session.query(Propuesta).filter_by(cotizacion_id=cotizacion.id).count() == 0

    # Fotos de otra persona, o un video donde va una foto: no.
    _, otro = crear_empresa_importadora(db_session, nombre_empresa="Otra", email_dueño="dueno_fotos@example.com")
    ajenas = completo["fotos"][:2] + _fotos(db_session, otro, 1)
    video = _ruta(_archivo(db_session, dueño.id, "video", "mp4"))
    for fotos in (ajenas, completo["fotos"][:2] + [video], completo["fotos"][:2] + ["https://otro.com/foto.jpg"]):
        assert _enviar(client, dueño, cotizacion, {**completo, "fotos": fotos}).status_code == 422
    assert _enviar(client, dueño, cotizacion, {**completo, "video": video}).status_code == 201


def test_el_borrador_se_guarda_a_medias_y_se_envia_completo(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    h = auth_headers_for(dueño)
    r = client.post("/propuestas/borrador", headers=h, json={"cotizacion_id": cotizacion.id, "formulario": {
        "cantidad": 650, "lineas": {"producto": 7200}, "bodega_ciudad": "Bogotá", "ciudad_destino": "Medellín",
        "via": "maritimo", "requiere_permisos": False}})
    assert r.status_code == 201, r.text
    ruta = f"/propuestas/{r.json()['id']}"
    enviada = client.post(f"{ruta}/enviar", headers=h)
    assert enviada.status_code == 422 and enviada.json()["detail"] == "Completa todas las líneas del precio."
    fotos = _fotos(db_session, dueño)
    r = client.put(ruta, headers=h, json={"cotizacion_id": cotizacion.id, "formulario": {**BOTELLA, "fotos": fotos}})
    assert r.status_code == 200, r.text
    # La foto de un borrador no la ve el comprador; desde el envío, sí.
    foto_id = fotos[0].split("/")[3]
    h_cliente = auth_headers_for(cliente)
    assert client.get(fotos[0], headers=h_cliente).status_code == 403
    assert client.post(f"{ruta}/enviar", headers=h).status_code == 200
    assert client.get(fotos[0], headers=h_cliente).status_code == 404  # sin contenido en la prueba, pero autorizado
    otro = _usuario(db_session, email="curioso@example.com", rol="solicitante")
    assert client.get(fotos[0], headers=auth_headers_for(otro)).status_code == 403
    # Y ya no se puede borrar: es lo que se va a comparar.
    assert client.delete(f"/documentos/archivos/{foto_id}", headers=h).status_code == 409


def test_el_comprador_ve_el_desglose_y_el_precio_en_el_aviso(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    assert _enviar(client, dueño, cotizacion, {**BOTELLA, "fotos": _fotos(db_session, dueño)}).status_code == 201
    p, = client.get(f"/cotizaciones/{cotizacion.id}/propuestas", headers=auth_headers_for(cliente)).json()
    datos = json.loads(p["condiciones_adicionales"])
    assert datos["formulario"]["lineas"] == BOTELLA["lineas"] and len(datos["formulario"]["fotos"]) == 3
    assert datos["totales"]["unitario_cop"] == 14_899 and "trm" not in datos["formulario"]
    assert datos["condiciones"]["forma_pago"] == "50 % anticipo, 50 % saldo"
    aviso = db_session.query(Notificacion).filter_by(usuario_id=cliente.id, titulo="Nueva propuesta recibida").one()
    assert "$14.899 c/u puesto en Medellín" in aviso.mensaje


def test_pedir_que_actualicen_una_propuesta_vencida(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    cuerpo = {**BOTELLA, "fotos": _fotos(db_session, dueño)}
    propuesta_id = _enviar(client, dueño, cotizacion, cuerpo).json()["id"]
    ruta, h = f"/propuestas/{propuesta_id}/pedir-actualizacion", auth_headers_for(cliente)
    assert client.post(ruta, headers=h).status_code == 409  # sigue vigente
    _vencer(db_session, propuesta_id)
    assert client.post(ruta, headers=auth_headers_for(dueño)).status_code == 403
    assert client.post(ruta, headers=h).status_code == 200
    assert client.post(ruta, headers=h).status_code == 200
    titulo = "Te piden actualizar una propuesta"
    assert db_session.query(Notificacion).filter_by(usuario_id=dueño.id, titulo=titulo).count() == 1
    vista, = client.get(f"/cotizaciones/{cotizacion.id}/propuestas", headers=h).json()
    assert vista["actualizacion_pedida_en"]
    r = client.put(f"/propuestas/{propuesta_id}", headers=auth_headers_for(dueño),
                   json={"cotizacion_id": cotizacion.id, "formulario": cuerpo})
    assert r.status_code == 200 and r.json()["actualizacion_pedida_en"] is None
    assert db_session.query(Notificacion).filter_by(
        usuario_id=cliente.id, titulo="Actualizaron la propuesta que pediste").count() == 1


# ---------- la solicitud ----------

def test_una_solicitud_necesita_una_referencia(client, db_session, escenario):
    importador = escenario[0]
    _, h = crear_usuario_con_token(db_session, rol="solicitante")
    base = {"modalidad": "dirigida", "importador_id": importador.id, "pais_importacion": "China",
            "nombre_producto": "Botella de vidrio", "descripcion_cliente": "Botella de vidrio de un litro",
            "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 650, "fotos_producto": []}
    r = client.post("/cotizaciones", json=base, headers=h)
    assert r.status_code == 422 and "Muéstranos el producto" in r.text
    r = client.post("/cotizaciones", json={**base, "link_referencia": "mi amigo"}, headers=h)
    assert r.status_code == 422 and "enlace completo" in r.text
    r = client.post("/cotizaciones", headers=h, json={
        **base, "link_referencia": "www.tiktok.com/@tienda/video/7301234567890123456", "no_puede_cambiar": " Tapa de bambú "})
    assert r.status_code == 201, r.text
    assert r.json()["link_referencia"].startswith("https://www.tiktok.com/")
    assert r.json()["no_puede_cambiar"] == "Tapa de bambú"


def test_con_solo_el_enlace_se_puede_publicar(client, db_session, escenario):
    _, _, _, _, cotizacion = escenario
    _, h = crear_usuario_con_token(db_session, rol="admin")
    cotizacion.estado, cotizacion.tiene_proveedor, cotizacion.lugar_recepcion = EstadoCotizacion.en_revision.value, False, "Bodega"
    cotizacion.foto_producto = cotizacion.fotos_producto = cotizacion.link_referencia = None
    db_session.commit()
    publicar = {"accion": "publicar", "categoria": "Textiles"}
    r = client.post(f"/cotizaciones/{cotizacion.id}/revision", json=publicar, headers=h)
    assert r.status_code == 409 and "referencia" in r.json()["detail"]
    cotizacion.link_referencia = "https://www.instagram.com/reel/C1abcDEF/"
    db_session.commit()
    r = client.post(f"/cotizaciones/{cotizacion.id}/revision", json=publicar, headers=h)
    assert r.status_code == 200, r.text


def test_la_importadora_ve_el_reel_y_no_un_enlace_de_contacto(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    ruta = f"/cotizaciones/{cotizacion.id}"
    reel = "https://www.instagram.com/reel/C1abcDEF/"
    for enlace, visto in ((reel, reel), ("https://wa.me/573001234567", None), ("https://www.instagram.com/mitienda", None)):
        cotizacion.link_referencia, cotizacion.no_puede_cambiar = enlace, "Tapa de bambú, escríbeme a ana@correo.com"
        db_session.commit()
        vista = client.get(ruta, headers=auth_headers_for(dueño)).json()
        assert vista["link_referencia"] == visto
        assert "Tapa de bambú" in vista["no_puede_cambiar"] and "ana@correo.com" not in vista["no_puede_cambiar"]
        # Cuántas compiten es para el comprador.
        assert vista["importadoras_cotizando"] is None
    assert client.get(ruta, headers=auth_headers_for(cliente)).json()["importadoras_cotizando"] == 1


def test_enlaces_de_referencia():
    for bueno in ("https://www.alibaba.com/product-detail/x_1600123456789.html", "https://vm.tiktok.com/ZMabc123/",
                  "https://youtu.be/dQw4w9WgXcQ", "https://mitienda.co/botella?id=3001234567", "https://fb.watch/abc/"):
        assert se_puede_mostrar(bueno), bueno
    for malo in ("https://api.whatsapp.com/send?phone=573001234567", "https://t.me/juan", "https://www.tiktok.com/@juan",
                 "https://linktr.ee/juan", "https://facebook.com/juan", "https://tienda.co/?c=ana@correo.com", "", None):
        assert not se_puede_mostrar(malo), malo
    for roto in ("javascript:alert(1)", "hola", "http://a b.com", "mailto:ana@correo.com"):
        with pytest.raises(ValueError):
            normalizar(roto)


# ---------- la operación ----------

@pytest.fixture()
def operacion(client, db_session, escenario):
    """La propuesta aceptada por las dos partes y en producción, con el soporte del embarque."""
    _, dueño, _, cliente, cotizacion = escenario
    r = _enviar(client, dueño, cotizacion, {**BOTELLA, "fotos": _fotos(db_session, dueño)})
    for quien in (cliente, dueño):
        assert client.post(f"/propuestas/{r.json()['id']}/pre-aceptar", json={"aceptar": True},
                           headers=auth_headers_for(quien)).status_code == 200
    orden = db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).one()
    orden.estado = EstadoOrden.en_produccion.value
    soporte = _archivo(db_session, dueño.id)
    db_session.add(SoporteEtapaOrden(orden_id=orden.id, estado="transito_internacional", archivo_id=soporte, subido_por=dueño.id))
    db_session.commit()
    return orden, auth_headers_for(dueño), auth_headers_for(cliente), dueño, cliente


def _despachar(client, orden, h):
    return client.put(f"/ordenes/{orden.id}/estado", json={"estado": "transito_internacional"}, headers=h)


def test_el_anticipo_de_la_propuesta_es_el_primer_pago(db_session, operacion):
    orden = operacion[0]
    hitos = db_session.query(HitoPagoOrden).filter_by(orden_id=orden.id).order_by(HitoPagoOrden.numero).all()
    assert sum(h.monto_cop for h in hitos) == 14_899 * 650 and [h.nombre for h in hitos] == ["Anticipo", "Saldo"]


def test_sin_fotos_del_lote_no_se_despacha(client, db_session, operacion, monkeypatch):
    orden, h_emp, h_cli, dueño, cliente = operacion
    monkeypatch.setattr("services.pagos_orden.pagos_obligatorios", lambda db: False)
    r = _despachar(client, orden, h_emp)
    assert r.status_code == 409 and r.json()["detail"] == fotos_operacion.MENSAJE_FALTAN
    assert client.get(f"/ordenes/{orden.id}/pagos", headers=h_emp).json()["puede_avanzar_estado"] is False

    ruta = f"/ordenes/{orden.id}/fotos-lote"
    foto = _archivo(db_session, dueño.id)
    assert client.post(ruta, json={"fotos": [foto]}, headers=h_cli).status_code == 403
    assert client.post(ruta, json={"fotos": [_archivo(db_session, cliente.id)]}, headers=h_emp).status_code == 422
    r = client.post(ruta, json={"fotos": [foto], "tomada_el": "2026-01-02"}, headers=h_emp)
    assert r.status_code == 201, r.text
    assert r.json()["fotos"]["del_lote"][0]["tomada_el"] == "2026-01-02"
    vista = client.get(f"/ordenes/{orden.id}", headers=h_cli).json()["fotos"]
    assert vista["puede_objetar"] and vista["puede_aceptar"] and not vista["puede_subir"]
    assert len(vista["de_la_propuesta"]) == 3
    assert client.get(_ruta(foto), headers=h_cli).status_code == 404  # autorizado; la prueba no guarda el archivo
    # Mientras corre el plazo del comprador no sale.
    assert "puede revisar las fotos" in _despachar(client, orden, h_emp).json()["detail"]
    # Vencido sin dudas, sale: no hace falta que apruebe.
    db_session.refresh(orden)
    orden.objetar_hasta = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert client.post(f"{ruta}/duda", json={"texto": "La tapa es distinta"}, headers=h_cli).status_code == 409
    assert _despachar(client, orden, h_emp).status_code == 200


def test_una_duda_frena_el_despacho_hasta_que_la_responden(client, db_session, operacion, monkeypatch):
    orden, h_emp, h_cli, dueño, cliente = operacion
    monkeypatch.setattr("services.pagos_orden.pagos_obligatorios", lambda db: False)
    ruta = f"/ordenes/{orden.id}/fotos-lote"
    assert client.post(ruta, json={"fotos": [_archivo(db_session, dueño.id)]}, headers=h_emp).status_code == 201
    r = client.post(f"{ruta}/duda", json={"texto": "La tapa no es de bambú"}, headers=h_cli)
    assert r.status_code == 200 and r.json()["fotos"]["duda"] == "La tapa no es de bambú"
    assert db_session.query(Notificacion).filter(
        Notificacion.usuario_id == dueño.id, Notificacion.titulo.like("Duda sobre las fotos%")).count() == 1
    # Aunque pase el plazo, la duda sigue frenando.
    db_session.refresh(orden)
    orden.objetar_hasta = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert _despachar(client, orden, h_emp).json()["detail"] == fotos_operacion.MENSAJE_DUDA
    r = client.post(f"{ruta}/respuesta", json={"texto": "Es bambú, la luz la cambia"}, headers=h_emp)
    assert r.status_code == 200 and r.json()["fotos"]["bloqueo"].startswith("El comprador puede revisar")
    # Fotos nuevas reemplazan a las anteriores y el visto bueno libera el despacho antes.
    nuevas = [_archivo(db_session, dueño.id) for _ in range(2)]
    r = client.post(ruta, json={"fotos": nuevas}, headers=h_emp)
    assert len(r.json()["fotos"]["del_lote"]) == 2
    assert client.post(f"{ruta}/aceptar", headers=h_cli).status_code == 200
    assert _despachar(client, orden, h_emp).status_code == 200


def test_no_coincide_con_la_foto_abre_novedad_con_pruebas_y_cuenta(client, db_session, operacion):
    orden, h_emp, h_cli, dueño, cliente = operacion
    orden.estado, orden.entregado_en = EstadoOrden.entregado.value, datetime.utcnow()
    db_session.commit()
    cuerpo = {"motivo": "La tapa es de plástico y no de bambú", "no_coincide": True}
    r = client.post(f"/ordenes/{orden.id}/novedad", json=cuerpo, headers=h_cli)
    assert r.status_code == 422 and r.json()["detail"] == "Sube una foto de lo que llegó."
    foto = _archivo(db_session, cliente.id)
    r = client.post(f"/ordenes/{orden.id}/novedad", json={**cuerpo, "fotos": [foto]}, headers=h_cli)
    assert r.status_code == 201, r.text
    evidencia = db_session.query(EvidenciaDisputa).filter_by(disputa_id=r.json()["disputa_id"]).one()
    assert evidencia.url == _ruta(foto)
    vista = client.get(f"/ordenes/{orden.id}", headers=h_emp).json()["fotos"]
    assert [f["url"] for f in vista["recibidas"]] == [_ruta(foto)]
    resumen = client.get(f"/resenas/importador/{orden.importador_id}/resumen").json()
    assert resumen["no_coincidieron"] == 1 and resumen["calidad_producto"] == 1
    # La nota general sigue saliendo solo de lo que el comprador califique.
    assert resumen["total"] == 0


def test_confirmar_con_la_foto_de_lo_que_llego(client, db_session, operacion):
    orden, _, h_cli, _, cliente = operacion
    orden.estado, orden.entregado_en = EstadoOrden.entregado.value, datetime.utcnow()
    db_session.commit()
    foto = _archivo(db_session, cliente.id)
    assert client.post(f"/ordenes/{orden.id}/recibido", json={"fotos": [foto]}, headers=h_cli).status_code == 200
    detalle = client.get(f"/ordenes/{orden.id}", headers=h_cli).json()
    assert detalle["recepcion"]["recibido_confirmado_en"] and len(detalle["fotos"]["recibidas"]) == 1


def test_las_operaciones_anteriores_no_piden_fotos(db_session, operacion):
    orden = operacion[0]
    orden.condiciones_adicionales = json.dumps({"schema": "propuesta-v2", "formulario": {}, "totales": {"total_cop": 1}})
    assert fotos_operacion.bloqueo(orden) is None
    assert fotos_operacion.a_dict(db_session, orden, {"rol": "admin"}) is None
    db_session.rollback()
