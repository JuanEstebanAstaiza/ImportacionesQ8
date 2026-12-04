"""Flujo de Importación de punta a punta: cada «Listo cuando» del documento
«Flujos en pantallas», sección 1, como prueba."""
from datetime import datetime, timedelta

import pytest

from conftest import crear_empresa_importadora, crear_usuario_con_token, auth_headers_for
from models.chat import ConversacionChat, MensajeChat
from models.configuracion import ConfiguracionPlataforma
from models.cotizacion import Cotizacion
from models.importacion import Comision, FraccionComision, HitoPagoOperacion
from models.orden import Orden
from models.propuesta import Propuesta
from services import modulos


@pytest.fixture()
def escenario(db_session):
    admin, h_admin = crear_usuario_con_token(db_session, rol="admin")
    comprador, h_comprador = crear_usuario_con_token(db_session, rol="solicitante", nombre="Paula")
    empresas = []
    for nombre in ("Textiles Andinos", "Puerto Sur", "Tercera SAS"):
        empresa, dueño = crear_empresa_importadora(db_session, nombre_empresa=nombre, verificado=True,
                                                   especialidad_producto=["Textiles"], paises_origen=["China"])
        empresas.append((empresa, dueño, auth_headers_for(dueño)))
    modulos.fijar(db_session, "revision_solicitudes", True, admin.id)
    db_session.commit()
    yield {"admin": admin, "h_admin": h_admin, "comprador": comprador, "h_comprador": h_comprador,
           "empresas": empresas}
    db_session.query(ConfiguracionPlataforma).filter(
        ConfiguracionPlataforma.clave.like("modulos.%") | ConfiguracionPlataforma.clave.like("importacion.%")
        | ConfiguracionPlataforma.clave.like("comision.%")).delete(synchronize_session=False)
    db_session.commit()


def _solicitud(**extra):
    datos = {
        "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Camisetas de algodón",
        "descripcion_cliente": "Camisetas blancas 100% algodón, talla M y L, para estampar.",
        "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 1000,
        "fotos_producto": ["/documentos/archivos/foto-1/descargar"], "ciudad_entrega": "Medellín",
        "proveedor_exterior": False, "lugar_recepcion": "Bodega propia",
    }
    datos.update(extra)
    return datos


def _formulario(**extra):
    datos = {
        "precio_unitario_cop": 24405, "cantidad": 1000, "cantidad_minima": 500, "iva_pct": 19,
        "lugar_entrega": "Bodega del comprador en Medellín", "dias_entrega": 45,
        "hitos_pago": [
            {"nombre": "Anticipo", "porcentaje": 30, "momento": "conexion"},
            {"nombre": "Al embarcar", "porcentaje": 40, "momento": "embarque"},
            {"nombre": "Contra entrega", "porcentaje": 30, "momento": "entrega"},
        ],
        "incluye": ["compra_origen", "flete_internacional", "seguro", "nacionalizacion", "transporte_ciudad"],
        "permisos": "Ninguno", "supuestos": "Tasa de cambio ±3 %", "tolerancia_pct": 3,
        "seguro_transporte": "Incluido hasta la bodega", "dias_reporte_faltantes": 3,
        "cancelacion": {"antes_compra": 0, "en_produccion": 30, "embarcado": 70},
        "documentos": "Factura electrónica y declaración al entregar", "descargue": "Lo hace el comprador",
        "vigencia_dias": 15,
    }
    datos.update(extra)
    return datos


def _crear_y_publicar(client, esc, **extra):
    r = client.post("/cotizaciones", json=_solicitud(**extra), headers=esc["h_comprador"])
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = client.post(f"/importacion/admin/solicitudes/{cid}/publicar", json={"categoria": "Textiles"},
                    headers=esc["h_admin"])
    assert r.status_code == 200, r.text
    return cid


def _enviar(client, cid, headers, **extra):
    return client.post(f"/importacion/solicitudes/{cid}/propuesta",
                       json={"formulario": _formulario(**extra), "enviar": True}, headers=headers)


# --- Paso 1 y 2: solicitud y revisión -----------------------------------------

def test_sin_datos_obligatorios_no_deja_continuar_y_dice_que_falta(client, escenario):
    r = client.post("/cotizaciones", json=_solicitud(fotos_producto=[], ciudad_entrega="", proveedor_exterior=None),
                    headers=escenario["h_comprador"])
    assert r.status_code == 400
    assert "foto" in r.json()["detail"] and "ciudad" in r.json()["detail"] and "proveedor" in r.json()["detail"]
    r = client.post("/cotizaciones", json=_solicitud(proveedor_exterior=True), headers=escenario["h_comprador"])
    assert r.status_code == 400 and "cotización de tu proveedor" in r.json()["detail"]


def test_al_enviar_queda_en_revision_y_ninguna_importadora_la_ve(client, escenario):
    r = client.post("/cotizaciones", json=_solicitud(), headers=escenario["h_comprador"])
    assert r.status_code == 201
    assert r.json()["estado_publico"] == "en_revision"
    cid = r.json()["id"]
    _, _, h_emp = escenario["empresas"][0]
    assert client.get(f"/importacion/solicitudes/{cid}", headers=h_emp).status_code == 404
    cola = client.get("/importacion/admin/revision", headers=escenario["h_admin"]).json()
    assert cola["contadores"]["por_revisar"] == 1 and cola["solicitudes"][0]["id"] == cid


def test_con_dos_en_curso_no_deja_crear_una_tercera(client, escenario):
    for _ in range(2):
        assert client.post("/cotizaciones", json=_solicitud(), headers=escenario["h_comprador"]).status_code == 201
    r = client.post("/cotizaciones", json=_solicitud(), headers=escenario["h_comprador"])
    assert r.status_code == 409 and "máximo" in r.json()["detail"]


def test_publicar_oculta_el_telefono_y_guarda_quien_y_cuando(client, escenario, db_session):
    cid = _crear_y_publicar(client, escenario,
                            descripcion_cliente="Camisetas blancas, llámame al 310 555 1234 para detalles.")
    cot = db_session.query(Cotizacion).filter(Cotizacion.id == cid).first()
    assert "310 555 1234" not in cot.descripcion_cliente
    assert cot.contacto_detectado and cot.contacto_detectado[0]["tipo"] == "telefono"
    assert cot.estado_publico == "publicada" and cot.limite_propuestas_en and cot.propuestas_max == 2
    _, _, h_emp = escenario["empresas"][0]
    vista = client.get(f"/importacion/solicitudes/{cid}", headers=h_emp).json()
    assert "310" not in vista["descripcion"]
    assert vista["comprador"] == {"tipo_negocio": "Persona natural", "ciudad": "Medellín", "ha_importado": False}
    historial = client.get(f"/importacion/admin/solicitudes/{cid}/historial", headers=escenario["h_admin"]).json()
    publicado = next(h for h in historial if h["tipo"] == "solicitud_publicada")
    assert publicado["rol"] == "admin" and publicado["fecha"]


def test_devolver_y_reenviar_y_rechazar(client, escenario):
    h = escenario["h_comprador"]
    cid = client.post("/cotizaciones", json=_solicitud(), headers=h).json()["id"]
    r = client.post(f"/importacion/admin/solicitudes/{cid}/devolver", json={"mensaje": "Falta la talla de las camisetas"},
                    headers=escenario["h_admin"])
    assert r.json()["estado_publico"] == "devuelta"
    vista = client.get(f"/importacion/solicitudes/{cid}", headers=h).json()
    assert vista["mensaje_revision"] == "Falta la talla de las camisetas"
    r = client.put(f"/importacion/solicitudes/{cid}", json={"medidas": "Tallas M y L"}, headers=h)
    assert r.status_code == 200 and r.json()["estado_publico"] == "en_revision"
    r = client.post(f"/importacion/admin/solicitudes/{cid}/rechazar", json={"mensaje": "Producto no permitido"},
                    headers=escenario["h_admin"])
    assert r.json()["estado_publico"] == "rechazada"
    _, _, h_emp = escenario["empresas"][0]
    assert client.post(f"/importacion/admin/solicitudes/{cid}/publicar", json={}, headers=h_emp).status_code == 403


# --- Pasos 3 a 5: cotizar ----------------------------------------------------

def test_cupo_se_ocupa_al_enviar_y_nadie_ve_propuestas_ajenas(client, escenario, db_session):
    cid = _crear_y_publicar(client, escenario)
    (e1, _, h1), (e2, _, h2), (e3, _, h3) = escenario["empresas"]
    # Abrir el formulario no ocupa cupo.
    assert client.get(f"/importacion/solicitudes/{cid}/formulario-propuesta", headers=h3).json()["puede_enviar"]
    assert _enviar(client, cid, h1, nota="Escríbenos a ventas@puerto.com").status_code == 200
    assert _enviar(client, cid, h2).status_code == 200
    r = _enviar(client, cid, h3)
    assert r.status_code == 409 and "cupos" in r.json()["detail"]
    propias = client.get(f"/importacion/solicitudes/{cid}/propuestas", headers=h1).json()
    assert [p["empresa"]["id"] for p in propias] == [e1.id]
    # El comprador las ve en orden de llegada, sin desglose ni datos de contacto.
    vistas = client.get(f"/importacion/solicitudes/{cid}/propuestas", headers=escenario["h_comprador"]).json()
    assert [p["empresa"]["id"] for p in vistas] == [e1.id, e2.id]
    assert vistas[0]["total_cop"] == 29041950 and vistas[0]["iva_cop"] == 4636950
    assert "ventas@puerto.com" not in str(vistas[0])
    assert "desglose_privado" not in vistas[0]
    assert vistas[0]["empresa"]["operaciones_entregadas"] == 0 and vistas[0]["empresa"]["calificacion"] is None
    vista = client.get(f"/importacion/solicitudes/{cid}", headers=escenario["h_comprador"]).json()
    assert vista["estado_publico"] == "con_propuestas" and vista["cupos"]["recibidas"] == 2
    # No hay chat antes de la Conexión.
    assert db_session.query(ConversacionChat).filter(ConversacionChat.cotizacion_id == cid).count() == 0
    r = client.post("/chat/iniciar", json={"cotizacion_id": cid}, headers=h1)
    assert r.status_code == 409


def test_propuesta_incompleta_no_se_envia_y_el_desglose_es_privado(client, escenario):
    cid = _crear_y_publicar(client, escenario)
    _, _, h1 = escenario["empresas"][0]
    r = client.post(f"/importacion/solicitudes/{cid}/propuesta",
                    json={"formulario": _formulario(documentos=""), "enviar": True}, headers=h1)
    assert r.status_code == 422
    r = client.post(f"/importacion/solicitudes/{cid}/propuesta",
                    json={"formulario": _formulario(hitos_pago=[{"nombre": "Todo", "porcentaje": 90, "momento": "conexion"}]),
                          "enviar": True}, headers=h1)
    assert r.status_code == 422
    r = client.post(f"/importacion/solicitudes/{cid}/propuesta",
                    json={"formulario": _formulario(), "enviar": True,
                          "desglose": {"producto_cop": 15000000, "flete_cop": 3000000}}, headers=h1)
    assert r.status_code == 200 and r.json()["desglose_privado"]["producto_cop"] == 15000000
    vistas = client.get(f"/importacion/solicitudes/{cid}/propuestas", headers=escenario["h_comprador"]).json()
    assert "15000000" not in str(vistas)


def test_vence_a_los_dias_habiles_sin_propuestas(client, escenario, db_session):
    cid = _crear_y_publicar(client, escenario)
    cot = db_session.query(Cotizacion).filter(Cotizacion.id == cid).first()
    cot.limite_propuestas_en = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    vista = client.get(f"/importacion/solicitudes/{cid}", headers=escenario["h_comprador"]).json()
    assert vista["estado_publico"] == "vencida_sin_propuestas"
    _, _, h1 = escenario["empresas"][0]
    assert _enviar(client, cid, h1).status_code == 409


def test_aclaracion_en_dirigida_suspende_el_plazo_y_filtra_el_telefono(client, escenario, db_session):
    e1, _, h1 = escenario["empresas"][0]
    cid = _crear_y_publicar(client, escenario, modalidad="dirigida", importador_id=e1.id)
    r = client.post(f"/importacion/solicitudes/{cid}/aclaraciones", json={"texto": "¿Qué gramaje? Mi cel 3001234567"},
                    headers=h1)
    assert r.status_code == 201 and r.json()["plazo_pausado"]
    vista = client.get(f"/importacion/solicitudes/{cid}", headers=escenario["h_comprador"]).json()
    aclaracion = vista["preguntas"][0]
    assert "3001234567" not in aclaracion["pregunta"]
    limite_antes = db_session.query(Cotizacion.limite_propuestas_en).filter(Cotizacion.id == cid).scalar()
    client.post(f"/importacion/preguntas/{aclaracion['id']}/responder", json={"texto": "180 gramos"},
                headers=escenario["h_comprador"])
    cot = db_session.query(Cotizacion).filter(Cotizacion.id == cid).first()
    db_session.refresh(cot)
    assert cot.plazo_pausado_desde is None and cot.limite_propuestas_en >= limite_antes


# --- Pasos 6 a 9: elegir, confirmar, Conexión --------------------------------

def _con_dos_propuestas(client, esc):
    cid = _crear_y_publicar(client, esc)
    (_, _, h1), (_, _, h2), _ = esc["empresas"]
    p1 = _enviar(client, cid, h1).json()["id"]
    p2 = _enviar(client, cid, h2).json()["id"]
    return cid, p1, p2


def test_elegir_pide_confirmacion_y_solo_la_elegida_confirma(client, escenario, db_session):
    cid, p1, p2 = _con_dos_propuestas(client, escenario)
    (_, _, h1), (_, _, h2), _ = escenario["empresas"]
    r = client.post(f"/importacion/propuestas/{p1}/elegir", json={"motivo": "precio"}, headers=escenario["h_comprador"])
    assert r.status_code == 200
    vista = r.json()
    assert vista["estado_publico"] == "elegida_por_confirmar"
    assert vista["elegida"]["version"] == 1 and vista["elegida"]["limite_confirmacion_en"]
    assert client.get(f"/importacion/conexion/{cid}", headers=escenario["h_comprador"]).status_code == 403
    assert client.post(f"/importacion/propuestas/{p2}/confirmar", headers=h2).status_code == 409
    assert client.post(f"/importacion/propuestas/{p1}/declinar", json={"motivo": ""}, headers=h1).status_code == 422
    r = client.post(f"/importacion/propuestas/{p1}/confirmar", headers=h1)
    assert r.status_code == 200, r.text
    orden_id = r.json()["operacion_id"]
    conexion = client.get(f"/importacion/conexion/{cid}", headers=escenario["h_comprador"]).json()
    assert conexion["importadora"]["nombre"] == "Textiles Andinos" and conexion["importadora"]["correo"]
    chat = db_session.query(ConversacionChat).filter(ConversacionChat.cotizacion_id == cid).first()
    assert chat is not None and chat.orden_id == orden_id
    primero = db_session.query(MensajeChat).filter(MensajeChat.conversacion_id == chat.id).first()
    assert "Cuenta Registrada" in primero.contenido
    # Con pagos por etapas no hay «Solicitud de pago» única en el chat.
    tipos = [(m.metadata_json or {}).get("tipo_evento")
             for m in db_session.query(MensajeChat).filter(MensajeChat.conversacion_id == chat.id).all()]
    assert "solicitud_pago_orden" not in tipos
    assert db_session.query(Propuesta.estado).filter(Propuesta.id == p2).scalar() == "rechazada"


def test_si_no_confirma_a_tiempo_la_eleccion_se_cancela_y_puede_elegir_otra(client, escenario, db_session):
    cid, p1, p2 = _con_dos_propuestas(client, escenario)
    client.post(f"/importacion/propuestas/{p1}/elegir", json={}, headers=escenario["h_comprador"])
    cot = db_session.query(Cotizacion).filter(Cotizacion.id == cid).first()
    cot.limite_confirmacion_en = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    vista = client.get(f"/importacion/solicitudes/{cid}", headers=escenario["h_comprador"]).json()
    assert vista["estado_publico"] == "con_propuestas" and vista["elegida"] is None
    assert client.post(f"/importacion/propuestas/{p2}/elegir", json={}, headers=escenario["h_comprador"]).status_code == 200


def test_tres_sin_confirmar_sacan_de_la_rotacion(client, escenario, db_session):
    e1, _, h1 = escenario["empresas"][0]
    for _ in range(3):
        cid = _crear_y_publicar(client, escenario, modalidad="dirigida", importador_id=e1.id)
        p = _enviar(client, cid, h1).json()["id"]
        client.post(f"/importacion/propuestas/{p}/elegir", json={}, headers=escenario["h_comprador"])
        assert client.post(f"/importacion/propuestas/{p}/declinar", json={"motivo": "Sin disponibilidad"},
                           headers=h1).status_code == 200
    db_session.refresh(e1)
    assert e1.fuera_rotacion_hasta and e1.fuera_rotacion_hasta > datetime.utcnow() + timedelta(days=29)


# --- Pasos 10 y 11: Operación y comisión --------------------------------------

def _conectada(client, esc):
    cid, p1, _ = _con_dos_propuestas(client, esc)
    client.post(f"/importacion/propuestas/{p1}/elegir", json={}, headers=esc["h_comprador"])
    _, _, h1 = esc["empresas"][0]
    orden_id = client.post(f"/importacion/propuestas/{p1}/confirmar", headers=h1).json()["operacion_id"]
    return cid, orden_id


def _soporte(client, orden_id, h, tipo):
    r = client.post(f"/importacion/operaciones/{orden_id}/soportes",
                    json={"tipo": tipo, "nombre": f"{tipo}.pdf", "url": f"/documentos/archivos/{tipo}/descargar"},
                    headers=h)
    assert r.status_code == 201, r.text


def _etapa(client, orden_id, h, estado):
    return client.put(f"/ordenes/{orden_id}/estado", json={"estado": estado}, headers=h)


def _pagar(client, esc, orden_id, numero):
    _, _, h1 = esc["empresas"][0]
    vista = client.get(f"/importacion/operaciones/{orden_id}", headers=h1).json()
    hito = vista["hitos"][numero - 1]
    r = client.post(f"/importacion/operaciones/{orden_id}/hitos/{hito['id']}/registrar",
                    json={"comprobante_url": "/documentos/archivos/pago/descargar"}, headers=h1)
    assert r.status_code == 200, r.text
    r = client.post(f"/importacion/operaciones/{orden_id}/hitos/{hito['id']}/confirmar", json={"confirmar": True},
                    headers=esc["h_comprador"])
    assert r.status_code == 200, r.text
    return r.json()


def test_operacion_en_pesos_con_etapas_soportadas_y_factura_para_cerrar(client, escenario, db_session):
    cid, orden_id = _conectada(client, escenario)
    _, _, h1 = escenario["empresas"][0]
    vista = client.get(f"/importacion/operaciones/{orden_id}", headers=escenario["h_comprador"]).json()
    assert vista["moneda"] == "COP" and vista["subtotal_cop"] == 24405000 and vista["total_cop"] == 29041950
    assert [h["monto_cop"] for h in vista["hitos"]] == [8712585, 11616780, 8712585]
    assert [h["estado"] for h in vista["hitos"]] == ["pendiente", "bloqueado", "bloqueado"]
    # Ninguna etapa se marca sin soporte.
    r = _etapa(client, orden_id, h1, "anticipo_pagado")
    assert r.status_code == 409 and "Orden al proveedor" in r.json()["detail"]
    vista = _pagar(client, escenario, orden_id, 1)
    assert vista["hitos"][0]["etiqueta"] == "Anticipo confirmado"
    _soporte(client, orden_id, h1, "orden_proveedor")
    assert _etapa(client, orden_id, h1, "anticipo_pagado").status_code == 200
    _soporte(client, orden_id, h1, "foto_produccion")
    assert _etapa(client, orden_id, h1, "en_produccion").status_code == 200
    _soporte(client, orden_id, h1, "guia_embarque")
    assert _etapa(client, orden_id, h1, "transito_internacional").status_code == 409  # falta la lista de empaque
    _soporte(client, orden_id, h1, "lista_empaque")
    assert _etapa(client, orden_id, h1, "transito_internacional").status_code == 200
    vista = client.get(f"/importacion/operaciones/{orden_id}", headers=escenario["h_comprador"]).json()
    assert vista["hitos"][1]["estado"] == "pendiente"  # la guía habilitó el segundo pago
    _pagar(client, escenario, orden_id, 2)
    for tipo, estado in (("declaracion_importacion", "aduana_nacionalizacion"), ("aviso_arribo", "bodega_local")):
        _soporte(client, orden_id, h1, tipo)
        assert _etapa(client, orden_id, h1, estado).status_code == 200
    _pagar(client, escenario, orden_id, 3)
    _soporte(client, orden_id, h1, "acta_entrega")
    _soporte(client, orden_id, h1, "foto_entrega")
    assert _etapa(client, orden_id, h1, "entregado").status_code == 200
    r = _etapa(client, orden_id, h1, "cerrada")
    assert r.status_code == 409 and "Factura" in r.json()["detail"]
    _soporte(client, orden_id, h1, "factura_electronica")
    assert _etapa(client, orden_id, h1, "cerrada").status_code == 200
    vista = client.get(f"/importacion/operaciones/{orden_id}", headers=escenario["h_comprador"]).json()
    assert vista["estado"] == "cerrada" and vista["avance_pago_pct"] == 100 and vista["pide_calificacion"]


def test_comision_del_ejemplo_y_fraccion_vencida_bloquea_conexiones(client, escenario, db_session):
    cid, orden_id = _conectada(client, escenario)
    e1, _, h1 = escenario["empresas"][0]
    cuenta = client.get("/importacion/mi-cuenta", headers=h1).json()
    com = cuenta["comisiones"][0]
    assert com["valor_base_cop"] == 24405000 and com["comision_cop"] == 1132150
    assert [f["monto_cop"] for f in com["fracciones"]] == [339645, 452860, 339645]
    # Una fracción que aún no se causa no se puede marcar pagada.
    por_causar = db_session.query(FraccionComision).filter(FraccionComision.numero == 2).first()
    r = client.post(f"/importacion/admin/comisiones/fracciones/{por_causar.id}/pagada", headers=escenario["h_admin"])
    assert r.status_code == 409 and "aún no está por pagar" in r.json()["detail"]
    # El admin ve la misma cifra; el comprador no ve la comisión en ninguna pantalla.
    admin = client.get("/importacion/admin/comisiones", headers=escenario["h_admin"]).json()
    assert admin[0]["comision_cop"] == 1132150
    assert client.get("/importacion/mi-cuenta", headers=escenario["h_comprador"]).status_code == 403
    assert "1132150" not in client.get(f"/importacion/operaciones/{orden_id}", headers=escenario["h_comprador"]).text
    # El comprador confirma el anticipo: la fracción queda por pagar con 2 días hábiles.
    _pagar(client, escenario, orden_id, 1)
    fraccion = db_session.query(FraccionComision).filter(FraccionComision.numero == 1).first()
    assert fraccion.estado == "por_pagar" and fraccion.vence_en
    fraccion.vence_en = datetime.utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert client.get("/importacion/mi-cuenta", headers=h1).json()["bloquea_conexiones"]
    # Una nueva elección no se puede confirmar mientras la fracción siga vencida.
    cid2 = _crear_y_publicar(client, escenario, modalidad="dirigida", importador_id=e1.id)
    p = _enviar(client, cid2, h1).json()["id"]
    client.post(f"/importacion/propuestas/{p}/elegir", json={}, headers=escenario["h_comprador"])
    r = client.post(f"/importacion/propuestas/{p}/confirmar", headers=h1)
    assert r.status_code == 409 and "comisión vencida" in r.json()["detail"]
    r = client.post(f"/importacion/admin/comisiones/fracciones/{fraccion.id}/pagada", headers=escenario["h_admin"])
    assert r.status_code == 200, r.text
    assert client.post(f"/importacion/propuestas/{p}/confirmar", headers=h1).status_code == 200
    # Y no se marca pagada dos veces.
    r = client.post(f"/importacion/admin/comisiones/fracciones/{fraccion.id}/pagada", headers=escenario["h_admin"])
    assert r.status_code == 409


def test_el_admin_cambia_el_porcentaje_a_mano_sin_tocar_lo_causado(client, escenario, db_session):
    _, orden_1 = _conectada(client, escenario)
    r = client.put("/importacion/admin/comision/configuracion",
                   json={"tramos": [{"hasta": None, "porcentaje": 4}], "iva_pct": 19, "nota": "Prueba"},
                   headers=escenario["h_admin"])
    assert r.status_code == 200 and r.json()["tramos"] == [{"hasta": None, "porcentaje": 4.0}]
    assert r.json()["historial"][0]["nota"] == "Prueba" and "anexo_1_3" in r.json()["accesos_rapidos"]
    e1, _, h1 = escenario["empresas"][0]
    cid2 = _crear_y_publicar(client, escenario, modalidad="dirigida", importador_id=e1.id)
    p = _enviar(client, cid2, h1).json()["id"]
    client.post(f"/importacion/propuestas/{p}/elegir", json={}, headers=escenario["h_comprador"])
    client.post(f"/importacion/propuestas/{p}/confirmar", headers=h1)
    valores = {c.orden_id: c.comision_cop for c in db_session.query(Comision).all()}
    assert valores[orden_1] == 1132150
    assert sorted(valores.values()) == [976200, 1132150]
    # Solo el admin la cambia.
    _, _, h_emp = escenario["empresas"][1]
    assert client.put("/importacion/admin/comision/configuracion", json={"tramos": [{"hasta": None, "porcentaje": 1}]},
                      headers=h_emp).status_code == 403


def test_con_la_comision_apagada_no_se_causa(client, escenario, db_session):
    modulos.fijar(db_session, "comision_importacion", False, escenario["admin"].id)
    db_session.commit()
    _conectada(client, escenario)
    assert db_session.query(Comision).count() == 0
    assert db_session.query(HitoPagoOperacion).count() == 3


def test_con_el_cobro_encendido_cobra_al_enviar_y_devuelve_si_se_rechaza(client, escenario, db_session):
    comprador = escenario["comprador"]
    comprador.puntos_cotizacion = 1
    modulos.fijar(db_session, "cobro_cotizaciones", True, escenario["admin"].id)
    db_session.commit()
    cid = client.post("/cotizaciones", json=_solicitud(), headers=escenario["h_comprador"]).json()["id"]
    db_session.refresh(comprador)
    assert comprador.puntos_cotizacion == 0
    client.post(f"/importacion/admin/solicitudes/{cid}/rechazar", json={"mensaje": "Fuera de política"},
                headers=escenario["h_admin"])
    db_session.refresh(comprador)
    assert comprador.puntos_cotizacion == 1


def test_sin_revision_se_publica_al_enviar_como_antes(client, escenario, db_session):
    modulos.fijar(db_session, "revision_solicitudes", False, escenario["admin"].id)
    db_session.commit()
    r = client.post("/cotizaciones", json=_solicitud(fotos_producto=[]), headers=escenario["h_comprador"])
    assert r.status_code == 201 and r.json()["estado_publico"] == "publicada"
    assert r.json()["limite_propuestas_en"]


def test_en_la_conexion_un_cambio_de_cuenta_por_chat_lleva_el_aviso(client, escenario, db_session):
    cid, orden_id = _conectada(client, escenario)
    _, _, h1 = escenario["empresas"][0]
    chat = db_session.query(ConversacionChat).filter(ConversacionChat.cotizacion_id == cid).first()
    r = client.post(f"/chat/conversaciones/{chat.id}/mensajes",
                    json={"contenido": "Cambiamos de cuenta, consigna a la nueva Bancolombia 123-456789-01"}, headers=h1)
    assert r.status_code == 201, r.text
    assert (r.json().get("metadata") or {}).get("advertencia_cuenta") is True
    r = client.post(f"/chat/conversaciones/{chat.id}/mensajes", json={"contenido": "Ya despachamos la mercancía"},
                    headers=escenario["h_comprador"])
    assert r.status_code == 201
    assert not (r.json().get("metadata") or {}).get("advertencia_cuenta")


def test_la_propuesta_completa_no_lleva_desglose_al_comprador(client, escenario):
    cid = _crear_y_publicar(client, escenario)
    _, _, h1 = escenario["empresas"][0]
    r = client.post(f"/importacion/solicitudes/{cid}/propuesta",
                    json={"formulario": _formulario(), "enviar": True, "desglose": {"flete_cop": 3100000}}, headers=h1)
    pid = r.json()["id"]
    vista = client.get(f"/importacion/propuestas/{pid}", headers=escenario["h_comprador"]).json()
    assert vista["total_cop"] == 29041950 and "desglose_privado" not in vista and "3100000" not in str(vista)
    assert client.get(f"/importacion/propuestas/{pid}", headers=h1).json()["desglose_privado"]["flete_cop"] == 3100000
    _, _, h2 = escenario["empresas"][1]
    assert client.get(f"/importacion/propuestas/{pid}", headers=h2).status_code == 404


def test_una_propuesta_enviada_no_vuelve_a_borrador_y_cada_cambio_es_version(client, escenario, db_session):
    cid = _crear_y_publicar(client, escenario)
    _, _, h1 = escenario["empresas"][0]
    pid = _enviar(client, cid, h1).json()["id"]
    r = client.post(f"/importacion/solicitudes/{cid}/propuesta",
                    json={"formulario": _formulario(precio_unitario_cop=23000), "enviar": False}, headers=h1)
    assert r.status_code == 409 and "versión nueva" in r.json()["detail"]
    r = _enviar(client, cid, h1, precio_unitario_cop=23000)
    assert r.status_code == 200 and r.json()["version"] == 2
    versiones = client.get(f"/importacion/propuestas/{pid}/versiones", headers=escenario["h_comprador"]).json()
    assert [v["version"] for v in versiones] == [2, 1] and versiones[1]["total_cop"] == 29041950
