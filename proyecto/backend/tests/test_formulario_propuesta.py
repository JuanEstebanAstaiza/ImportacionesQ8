"""Propuesta rápida (services/formulario_propuesta.py), que reemplaza la
calculadora del chat: dos precios, entrega, tiempo y permisos, con las
condiciones de la empresa llenadas una vez.

Sin migración: el formulario y sus totales van como JSON en
`condiciones_adicionales`, las condiciones en `configuracion_plataforma` y la
ciudad de entrega en el JSON de campos de la cotización.
"""
import json
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_empresa_importadora
from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat
from models.configuracion import ConfiguracionPlataforma
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.notificacion import Notificacion
from models.orden import Orden
from models.propuesta import Propuesta
from models.usuario import Usuario
from services.formulario_propuesta import (
    FORMAS_PAGO,
    CondicionesPropuesta,
    FormularioPropuesta,
    calcular,
    calcular_empaque,
    proyectar_datos_propuesta,
    texto_entrega,
)
from utils.security import hash_password

# El ejemplo del diseño: 600 perfumes a USD 4,80, logística USD 1.700, TRM 3.920.
FORMULARIO = {
    "precio_unitario_usd": 4.8, "cantidad": 600, "logistica_valor": 1700, "logistica_moneda": "USD",
    "trm": 3920, "iva_pct": 19,
    "pide_minimo": True, "cantidad_minima": 300, "unidades_por_caja": 50,
    "caja_largo_cm": 60, "caja_ancho_cm": 40, "caja_alto_cm": 45, "caja_peso_kg": 18,
    "bodega_ciudad": "Cali", "bodega_direccion": "Calle 10 # 5-20", "ciudad_destino": "Medellín",
    "descargue": "Descargue coordinado en la dirección de entrega.",
    "entrega_modo": "cliente", "flete_aprox_cop": 220000,
    "via": "maritimo", "dias_min": 40, "dias_max": 50,
    "requiere_permisos": True, "permiso_cual": "Notificación sanitaria INVIMA", "permiso_gestiona": "importadora",
}


def _usuario(db, **campos):
    u = Usuario(id=str(uuid4()), password_hash=hash_password("123456789"), activo=True, perfil_completo=True,
                fecha_creacion=datetime.utcnow(), **campos)
    db.add(u)
    db.commit()
    return u


@pytest.fixture()
def escenario(db_session):
    importador, dueño = crear_empresa_importadora(db_session, nombre_empresa="Primos SAS",
                                                  email_dueño="dueno_primos@example.com")
    asesor = _usuario(db_session, email="asesor_primos@example.com", rol="asesor", importador_id=importador.id)
    cliente = _usuario(db_session, email="cliente_primos@example.com", rol="solicitante", nombre="Juan Esteban",
                       creditos_balance=1000.0)
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=cliente.id, importador_id=importador.id, modalidad="dirigida",
        pais_importacion="China", nombre_producto="Perfume veneno FA",
        descripcion_cliente="Perfume en caja individual, presentación de 100 ml",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=600, incoterm="DDP",
        estado=EstadoCotizacion.dirigida, campos_personalizados_valores={"_ciudad_entrega": "Medellín"},
    )
    db_session.add(cotizacion)
    db_session.commit()
    yield importador, dueño, asesor, cliente, cotizacion
    db_session.query(ConfiguracionPlataforma).filter(
        ConfiguracionPlataforma.clave.like("empresa.%.condiciones_propuesta")).delete(synchronize_session=False)
    db_session.commit()


def _tarjetas(db, cotizacion):
    return (
        db.query(MensajeChat)
        .join(ConversacionChat, ConversacionChat.id == MensajeChat.conversacion_id)
        .filter(ConversacionChat.cotizacion_id == cotizacion.id, MensajeChat.tipo == TipoMensajeChat.propuesta.value)
        .order_by(MensajeChat.fecha_envio)
        .all()
    )


def _configurar_pago(client, dueño, forma_pago="Pago contra entrega según el pedido"):
    respuesta = client.get("/condiciones-propuesta", headers=auth_headers_for(dueño))
    datos = respuesta.json()
    datos.pop("configuradas")
    datos["forma_pago"] = forma_pago
    return client.put("/condiciones-propuesta", headers=auth_headers_for(dueño), json=datos)


def test_el_calculo_da_lo_mismo_que_el_diseño():
    t = calcular(FormularioPropuesta(**FORMULARIO))
    assert t["producto_cop"] == 11_289_600 and t["logistica_cop"] == 6_664_000
    assert t["subtotal_cop"] == 17_953_600 and t["iva_cop"] == 3_411_184
    assert t["total_cop"] == 21_364_784 and t["unitario_cop"] == 35_608 and t["unitario_usd"] == 9.08
    assert t["unitario_sin_iva_cop"] == 29_923
    # Entrega con valor fijo: se suma al subtotal. Logística en pesos: no se convierte.
    fijo = calcular(FormularioPropuesta(**{**FORMULARIO, "entrega_modo": "fijo", "entrega_valor_cop": 100_000,
                                           "logistica_moneda": "COP", "logistica_valor": 1_000_000, "iva_pct": 0}))
    assert fijo["total_cop"] == 11_289_600 + 1_000_000 + 100_000
    empate = calcular(FormularioPropuesta(**{
        **FORMULARIO, "precio_unitario_usd": 1, "cantidad": 1, "trm": 1,
        "logistica_moneda": "COP", "logistica_valor": 0.5, "iva_pct": 0,
    }))
    assert empate["subtotal_cop"] == 2


def test_empaque_cajas_volumen_y_peso():
    def empaque(**cambios):
        return calcular_empaque(FormularioPropuesta(**{**FORMULARIO, **cambios}))

    # El ejemplo del informe: 500 unidades, cajas de 50 de 60 × 40 × 45 cm y 18 kg.
    assert empaque(cantidad=500) == {"cajas": 10, "m3_por_caja": 0.108, "m3_total": 1.08, "peso_total_kg": 180}
    # Una caja a medio llenar también viaja.
    assert empaque(cantidad=501)["cajas"] == 11
    # El total sale del volumen exacto, no del redondeado a tres decimales.
    assert empaque(cantidad=1000, unidades_por_caja=1, caja_largo_cm=33, caja_ancho_cm=33, caja_alto_cm=33,
                   caja_peso_kg=None) == {"cajas": 1000, "m3_por_caja": 0.036, "m3_total": 35.94, "peso_total_kg": None}
    # Sin todas las medidas no hay cuenta; con «No», la cantidad mínima no se guarda.
    assert empaque(caja_alto_cm=None) is None
    assert FormularioPropuesta(**{**FORMULARIO, "pide_minimo": False}).cantidad_minima is None


def test_el_empaque_es_obligatorio_al_enviar_y_no_en_el_borrador(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    headers = auth_headers_for(dueño)

    def cuerpo(**cambios):
        return {"cotizacion_id": cotizacion.id, "formulario": {**FORMULARIO, **cambios}}

    for cambios, mensaje in [
        ({"pide_minimo": None}, "Indica si el proveedor pide cantidad mínima."),
        ({"cantidad_minima": None}, "Escribe la cantidad mínima del proveedor."),
        ({"unidades_por_caja": None}, "Escribe cuántas unidades van en cada caja."),
        ({"caja_ancho_cm": None}, "Escribe las tres medidas de la caja en centímetros."),
    ]:
        r = client.post("/propuestas", headers=headers, json=cuerpo(**cambios))
        assert r.status_code == 422 and r.json()["detail"] == mensaje, r.text
    for cambios in ({"caja_largo_cm": 300.1}, {"caja_largo_cm": 0}, {"caja_peso_kg": 0}, {"unidades_por_caja": 2.5}):
        assert client.post("/propuestas", headers=headers, json=cuerpo(**cambios)).status_code == 422

    # El borrador sí se guarda a medias, pero no se envía hasta completarlo.
    vacio = {k: None for k in FORMULARIO if k.startswith("caja_")}
    r = client.post("/propuestas/borrador", headers=headers,
                    json=cuerpo(**vacio, pide_minimo=None, cantidad_minima=None, unidades_por_caja=None))
    assert r.status_code == 201, r.text
    ruta = f"/propuestas/{r.json()['id']}"
    assert json.loads(r.json()["condiciones_adicionales"])["empaque"] is None
    r = client.post(f"{ruta}/enviar", headers=headers)
    assert r.status_code == 422 and r.json()["detail"] == "Indica si el proveedor pide cantidad mínima."
    assert client.put(ruta, headers=headers, json=cuerpo()).status_code == 200
    assert client.post(f"{ruta}/enviar", headers=headers).status_code == 200

    # Al comprador le llega la cuenta del servidor.
    datos = json.loads(client.get(f"/cotizaciones/{cotizacion.id}/propuestas",
                                  headers=auth_headers_for(cliente)).json()[0]["condiciones_adicionales"])
    assert datos["empaque"] == {"cajas": 12, "m3_por_caja": 0.108, "m3_total": 1.3, "peso_total_kg": 216}
    assert datos["formulario"]["cantidad_minima"] == 300

    # Una versión nueva tampoco puede quitarlo.
    assert client.put(ruta, headers=headers, json=cuerpo(unidades_por_caja=None)).status_code == 422


def test_las_formas_de_pago_historicas_se_leen_como_texto():
    assert CondicionesPropuesta(forma_pago="50-50").forma_pago == FORMAS_PAGO["50-50"]


def test_hitos_de_pago_son_por_propuesta_y_suman_cien():
    formulario = FormularioPropuesta(**{
        **FORMULARIO,
        "hitos_pago": [
            {
                "nombre": "Inicio",
                "porcentaje": 35,
                "estado_condicion": "cotizacion_aceptada",
                "condicion": "Al confirmar la orden",
            },
            {
                "nombre": "Embarque",
                "porcentaje": 65,
                "estado_condicion": "transito_internacional",
                "condicion": "Al compartir el soporte de embarque",
            },
        ],
    })
    assert [float(hito.porcentaje) for hito in formulario.hitos_pago] == [35, 65]

    with pytest.raises(ValueError, match="sumar 100"):
        FormularioPropuesta(**{
            **FORMULARIO,
            "hitos_pago": [
                {"nombre": "Inicio", "porcentaje": 30, "estado_condicion": "cotizacion_aceptada",
                 "condicion": "Al confirmar la orden"},
                {"nombre": "Cierre", "porcentaje": 60, "estado_condicion": "entregado",
                 "condicion": "Al entregar"},
            ],
        })


def test_el_desglose_se_proyecta_por_rol_y_el_flag_historico_no_lo_comparte():
    datos = {
        "schema": "propuesta-v2",
        "formulario": {
            "precio_unitario_usd": 4.8,
            "logistica_valor": 1700,
            "logistica_moneda": "USD",
            "trm": 3920,
            "entrega_valor_cop": 100000,
            "compartir_desglose_zarpi": True,
            "mostrar_desglose": True,
        },
        "totales": {
            "producto_usd": 2880,
            "producto_cop": 11289600,
            "logistica_cop": 6664000,
            "entrega_cop": 100000,
            "subtotal_cop": 18053600,
            "iva_cop": 3420184,
            "total_cop": 21473784,
        },
        "condiciones": {"forma_pago": "50-50"},
    }

    comprador = proyectar_datos_propuesta(datos, "solicitante")
    assert "precio_unitario_usd" not in comprador["formulario"]
    assert "logistica_valor" not in comprador["formulario"]
    assert "trm" not in comprador["formulario"]
    assert "producto_cop" not in comprador["totales"]
    assert comprador["totales"]["total_cop"] == datos["totales"]["total_cop"]
    assert comprador["totales"]["iva_cop"] == datos["totales"]["iva_cop"]
    assert comprador["condiciones"] == datos["condiciones"]
    assert proyectar_datos_propuesta(datos, "admin") is datos
    assert proyectar_datos_propuesta(datos, "importador") is datos

    no_compartido = {**datos, "formulario": {**datos["formulario"], "compartir_desglose_zarpi": False}}
    assert "trm" not in proyectar_datos_propuesta(no_compartido, "admin")["formulario"]
    historico = {**datos, "formulario": {"trm": 3920, "mostrar_desglose": True}}
    assert "trm" not in proyectar_datos_propuesta(historico, "admin")["formulario"]
    assert "trm" not in proyectar_datos_propuesta(datos, "designer")["formulario"]


@pytest.mark.parametrize("cambio", [
    {"entrega_modo": "fijo"},                       # sin el valor de la entrega
    {"dias_min": 50, "dias_max": 40},              # rango al revés
    {"requiere_permisos": True, "permiso_cual": ""},  # permiso sin decir cuál
    {"iva_pct": 16},                               # solo 19, 5 o 0
])
def test_lo_incompleto_no_se_envia(client, escenario, cambio):
    _, dueño, _, _, cotizacion = escenario
    r = client.post("/propuestas", headers=auth_headers_for(dueño),
                    json={"cotizacion_id": cotizacion.id, "formulario": {**FORMULARIO, **cambio}})
    assert r.status_code == 422, r.text


def test_condiciones_de_la_empresa(client, db_session, escenario):
    importador, dueño, asesor, cliente, _ = escenario
    r = client.get("/condiciones-propuesta", headers=auth_headers_for(asesor))
    assert r.status_code == 200 and r.json()["configuradas"] is False and r.json()["vigencia_dias"] == 15

    nuevas = {**r.json(), "bodega_ciudad": "Cali", "ciudades_entrega_incluida": ["Cali", "Yumbo", "cali"],
              "vigencia_dias": 20, "forma_pago": "Pago por hitos acordados para cada pedido"}
    nuevas.pop("configuradas")
    assert client.put("/condiciones-propuesta", json=nuevas, headers=auth_headers_for(asesor)).status_code == 403
    assert client.put("/condiciones-propuesta", json=nuevas, headers=auth_headers_for(cliente)).status_code == 403
    r = client.put("/condiciones-propuesta", json=nuevas, headers=auth_headers_for(dueño))
    assert r.status_code == 200, r.text
    assert r.json()["configuradas"] is True and r.json()["ciudades_entrega_incluida"] == ["Cali", "Yumbo"]
    assert r.json()["forma_pago"] == "Pago por hitos acordados para cada pedido"

    # Otra empresa no las ve: cada una tiene las suyas.
    _, otro = crear_empresa_importadora(db_session, nombre_empresa="Otra", email_dueño="dueno_otra@example.com")
    assert client.get("/condiciones-propuesta", headers=auth_headers_for(otro)).json()["configuradas"] is False


def test_la_propuesta_no_abre_chat_antes_de_la_conexion(client, db_session, escenario, monkeypatch):
    import config

    monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", False)
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    r = client.post("/propuestas", headers=auth_headers_for(dueño),
                    json={"cotizacion_id": cotizacion.id, "formulario": FORMULARIO,
                          # Lo que mande el navegador como precio no cuenta.
                          "precio_ofrecido_usd": 1, "incoterm": "EXW", "tiempo_estimado_entrega": "x"})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["incoterm"] == "DDP" and p["precio_ofrecido_usd"] == round(21_364_784 / 3920, 2)
    assert p["tiempo_estimado_entrega"] == "De 40 a 50 días desde el anticipo, marítimo"
    datos = json.loads(p["condiciones_adicionales"])
    assert datos["schema"] == "propuesta-v2" and datos["totales"]["total_cop"] == 21_364_784
    assert datos["condiciones"]["forma_pago"] == "Pago contra entrega según el pedido" and datos["vigencia_hasta"]

    assert _tarjetas(db_session, cotizacion) == []
    assert db_session.query(ConversacionChat).filter_by(cotizacion_id=cotizacion.id).first() is None
    assert client.post("/chat/iniciar", json={"propuesta_id": p["id"]}, headers=auth_headers_for(dueño)).status_code == 409

    # Un registro histórico con la antigua casilla activa tampoco expone el
    # desglose interno al comprador.
    propuesta_db = db_session.query(Propuesta).filter(Propuesta.id == p["id"]).first()
    datos_historicos = json.loads(propuesta_db.condiciones_adicionales)
    datos_historicos["formulario"].pop("compartir_desglose_zarpi", None)
    datos_historicos["formulario"]["mostrar_desglose"] = True
    propuesta_db.condiciones_adicionales = json.dumps(datos_historicos, ensure_ascii=False)
    db_session.commit()

    # El comprador y la empresa ven la misma propuesta comercial; solo la
    # empresa conserva los componentes internos.
    listado_cliente = client.get(f"/cotizaciones/{cotizacion.id}/propuestas", headers=auth_headers_for(cliente))
    assert listado_cliente.status_code == 200, listado_cliente.text
    datos_cliente = json.loads(listado_cliente.json()[0]["condiciones_adicionales"])
    assert "precio_unitario_usd" not in datos_cliente["formulario"]
    assert "mostrar_desglose" not in datos_cliente["formulario"]
    assert "logistica_cop" not in datos_cliente["totales"]
    assert datos_cliente["totales"]["total_cop"] == 21_364_784
    assert datos_cliente["totales"]["iva_cop"] == 3_411_184
    assert datos_cliente["totales"]["unitario_sin_iva_cop"] == 29_923

    listado_empresa = client.get(f"/cotizaciones/{cotizacion.id}/propuestas", headers=auth_headers_for(dueño))
    assert "precio_unitario_usd" in json.loads(listado_empresa.json()[0]["condiciones_adicionales"])["formulario"]
    otro_cliente = _usuario(db_session, email="otro_cliente_primos@example.com", rol="solicitante")
    assert client.get(
        f"/cotizaciones/{cotizacion.id}/propuestas", headers=auth_headers_for(otro_cliente)
    ).status_code == 404

    conversaciones = client.get("/chat/conversaciones", headers=auth_headers_for(cliente))
    assert conversaciones.status_code == 200
    assert all(c.get("cotizacion_id") != cotizacion.id for c in conversaciones.json())

    # Editarla actualiza la propuesta, pero no crea mensajes de chat.
    r = client.put(f"/propuestas/{p['id']}", headers=auth_headers_for(dueño),
                   json={"cotizacion_id": cotizacion.id, "formulario": {**FORMULARIO, "precio_unitario_usd": 4.5}})
    assert r.status_code == 200, r.text
    assert _tarjetas(db_session, cotizacion) == []


def test_el_asesor_deja_borrador_y_la_dueña_lo_envia(client, db_session, escenario, monkeypatch):
    import config

    monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", False)
    _, dueño, asesor, _, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    cotizacion.asesor_asignado_id = asesor.id
    db_session.commit()
    r = client.post("/propuestas/borrador", headers=auth_headers_for(asesor),
                    json={"cotizacion_id": cotizacion.id, "formulario": FORMULARIO})
    assert r.status_code == 201, r.text
    assert _tarjetas(db_session, cotizacion) == []  # el borrador no le llega al cliente
    assert client.post(f"/propuestas/{r.json()['id']}/enviar", headers=auth_headers_for(dueño)).status_code == 200
    assert _tarjetas(db_session, cotizacion) == []


def test_editar_conserva_versiones_en_bitacora_sin_chat(client, db_session, escenario, monkeypatch):
    import config
    from models.evento import Evento

    monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
    _, dueño, _, _, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    headers = auth_headers_for(dueño)
    payload = {"cotizacion_id": cotizacion.id, "formulario": FORMULARIO}
    creada = client.post("/propuestas", headers=headers, json=payload)
    assert creada.status_code == 201, creada.text
    propuesta = creada.json()
    ruta = f"/propuestas/{propuesta['id']}"
    for precio in (4.5, 4.2):
        respuesta = client.put(ruta, headers=headers, json={
            **payload, "formulario": {**FORMULARIO, "precio_unitario_usd": precio},
        })
        assert respuesta.status_code == 200, respuesta.text

    eventos = db_session.query(Evento).filter_by(propuesta_id=propuesta["id"], tipo="propuesta_editada").order_by(Evento.fecha).all()
    versiones = [evento.datos["version_anterior"] for evento in eventos]
    assert [version["version"] for version in versiones] == [1, 2]
    assert [json.loads(version["condiciones_adicionales"])["formulario"]["precio_unitario_usd"] for version in versiones] == [4.8, 4.5]
    assert versiones[0]["precio_ofrecido_usd"] == propuesta["precio_ofrecido_usd"]
    assert _tarjetas(db_session, cotizacion) == []


@pytest.mark.parametrize("solo_tras_conexion", [True, False])
def test_editar_la_elegida_retira_la_eleccion(client, escenario, monkeypatch, solo_tras_conexion):
    """Desde el 20 dic 2026 la empresa puede actualizar el precio de una propuesta
    elegida (por ejemplo, para la cantidad que pidió el comprador): la elección se
    retira y el comprador vuelve a elegir la versión nueva."""
    import config

    monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", solo_tras_conexion)
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    headers = auth_headers_for(dueño)
    creada = client.post("/propuestas", headers=headers,
                         json={"cotizacion_id": cotizacion.id, "formulario": FORMULARIO})
    assert creada.status_code == 201, creada.text
    propuesta = creada.json()

    eleccion = client.post(f"/propuestas/{propuesta['id']}/pre-aceptar",
                           json={"aceptar": True}, headers=auth_headers_for(cliente))
    assert eleccion.status_code == 200, eleccion.text
    assert eleccion.json()["version_elegida"] == 1

    edicion = client.put(
        f"/propuestas/{propuesta['id']}",
        headers=headers,
        json={"cotizacion_id": cotizacion.id,
              "formulario": {**FORMULARIO, "precio_unitario_usd": 4.5}},
    )
    assert edicion.status_code == 200, edicion.text
    assert edicion.json()["preaceptada_por_solicitante"] is False
    assert edicion.json()["version_elegida"] is None and edicion.json()["revisiones"] == 1


def test_al_cerrar_la_orden_se_cobra_en_pesos(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    p = client.post("/propuestas", headers=auth_headers_for(dueño),
                    json={"cotizacion_id": cotizacion.id,
                          "formulario": {**FORMULARIO, "compartir_desglose_zarpi": True}}).json()
    eleccion_comprador = client.post(
        f"/propuestas/{p['id']}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(cliente)
    )
    assert eleccion_comprador.status_code == 200, eleccion_comprador.text
    assert "trm" not in json.loads(eleccion_comprador.json()["condiciones_adicionales"])["formulario"]
    r = client.post(
        f"/propuestas/{p['id']}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño)
    )
    assert r.status_code == 200 and r.json()["estado"] == "aceptada", r.text
    assert "trm" in json.loads(r.json()["condiciones_adicionales"])["formulario"]

    orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
    assert json.loads(orden.condiciones_adicionales)["totales"]["total_cop"] == 21_364_784

    respuesta_comprador = client.get(f"/ordenes/cotizacion/{cotizacion.id}", headers=auth_headers_for(cliente))
    datos_comprador = json.loads(respuesta_comprador.json()["condiciones_adicionales"])
    assert "trm" not in datos_comprador["formulario"]
    assert datos_comprador["totales"]["total_cop"] == 21_364_784
    respuesta_empresa = client.get(f"/ordenes/cotizacion/{cotizacion.id}", headers=auth_headers_for(dueño))
    assert "trm" in json.loads(respuesta_empresa.json()["condiciones_adicionales"])["formulario"]

    admin = _usuario(db_session, email="admin_privacidad@example.com", rol="admin")
    ordenes_admin = client.get("/ordenes", headers=auth_headers_for(admin))
    assert ordenes_admin.status_code == 200, ordenes_admin.text
    orden_admin = next(item for item in ordenes_admin.json() if item["id"] == orden.id)
    assert "trm" in json.loads(orden_admin["condiciones_adicionales"])["formulario"]

    disenador = _usuario(db_session, email="disenador_privacidad@example.com", rol="designer")
    assert client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(disenador)).status_code == 403

    pago = next(m for m in db_session.query(MensajeChat).all()
                if (m.metadata_json or {}).get("tipo_evento") == "solicitud_pago_orden"
                and (m.metadata_json or {}).get("orden_id") == orden.id)
    assert "$21.364.784 (COP, IVA incluido)" in pago.contenido


def test_la_solicitud_de_pago_pide_el_anticipo_y_no_el_total(client, db_session, escenario):
    """Punto 42 de la revisión del 9 dic: con pagos 50/50 se pide el anticipo, no el total."""
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    hitos = [
        {"nombre": "Anticipo", "porcentaje": 50, "estado_condicion": "cotizacion_aceptada",
         "condicion": "Al confirmar la orden"},
        {"nombre": "Saldo", "porcentaje": 50, "estado_condicion": "bodega_local", "condicion": "Antes de entregar"},
    ]
    p = client.post("/propuestas", headers=auth_headers_for(dueño),
                    json={"cotizacion_id": cotizacion.id, "formulario": {**FORMULARIO, "hitos_pago": hitos}})
    assert p.status_code in (200, 201), p.text
    for quien in (cliente, dueño):
        r = client.post(f"/propuestas/{p.json()['id']}/pre-aceptar", json={"aceptar": True},
                        headers=auth_headers_for(quien))
        assert r.status_code == 200, r.text

    orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).one()
    pago = next(m for m in db_session.query(MensajeChat).all()
                if (m.metadata_json or {}).get("tipo_evento") == "solicitud_pago_orden"
                and (m.metadata_json or {}).get("orden_id") == orden.id)
    assert "realiza el pago del anticipo (50 %) de $10.682.392 COP" in pago.contenido
    assert "21.364.784" not in pago.contenido and "Cuenta Registrada" in pago.contenido
    aviso = db_session.query(Notificacion).filter(
        Notificacion.usuario_id == cliente.id, Notificacion.titulo == "Orden generada: anticipo pendiente",
    ).one()
    assert "Realiza el pago del anticipo (50 %) de $10.682.392 COP" in aviso.mensaje


def test_frases_de_entrega():
    base = {"bodega_ciudad": "Cali", "ciudad_destino": "Bogotá"}
    assert texto_entrega({**base, "entrega_modo": "incluida"}) == "Entrega en tu dirección en Bogotá, todo incluido."
    assert texto_entrega({**base, "entrega_modo": "fijo", "entrega_valor_cop": 350000}) == (
        "Entrega en tu dirección en Bogotá por $350.000, que va en la factura.")
    cliente = "Puesto en la bodega de la importadora en Cali. Hasta Bogotá va por transportadora; "
    assert texto_entrega({**base, "entrega_modo": "cliente", "flete_aprox_cop": 220000}) == (
        cliente + "el flete, aprox. $220.000, lo pagas al recibir.")
    assert texto_entrega({**base, "entrega_modo": "cliente"}) == cliente + "el flete lo pagas al recibir."
    # Bodega y comprador en la misma ciudad: no hay flete que nombrar.
    misma = {**base, "entrega_modo": "cliente", "bodega_ciudad": "Bogotá", "ciudad_destino": "bogota "}
    assert texto_entrega(misma) == "Entrega en la bodega de la importadora en Bogotá."


def test_el_comprador_ve_el_valor_de_la_entrega_y_no_la_sigla(client, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    r = client.post("/propuestas", headers=auth_headers_for(dueño), json={
        "cotizacion_id": cotizacion.id,
        "formulario": {**FORMULARIO, "entrega_modo": "fijo", "entrega_valor_cop": 350000},
    })
    assert r.status_code == 201, r.text
    vista = client.get(f"/cotizaciones/{cotizacion.id}/propuestas", headers=auth_headers_for(cliente))
    assert "DDP" not in vista.text and vista.json()[0]["incoterm"] is None
    assert json.loads(vista.json()[0]["condiciones_adicionales"])["formulario"]["entrega_valor_cop"] == 350000
    elegida = client.post(f"/propuestas/{r.json()['id']}/pre-aceptar", json={"aceptar": True},
                          headers=auth_headers_for(cliente))
    assert elegida.status_code == 200 and "DDP" not in elegida.text


def _vencer(db, propuesta_id, dias=1):
    from services.tendencias_calculo import hoy_bogota

    propuesta = db.query(Propuesta).filter(Propuesta.id == propuesta_id).one()
    datos = json.loads(propuesta.condiciones_adicionales)
    datos["vigencia_hasta"] = (hoy_bogota() - timedelta(days=dias)).isoformat()
    propuesta.condiciones_adicionales = json.dumps(datos, ensure_ascii=False)
    db.commit()


def test_una_propuesta_vencida_no_se_elige(client, db_session, escenario):
    _, dueño, _, cliente, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    cuerpo = {"cotizacion_id": cotizacion.id, "formulario": FORMULARIO}
    propuesta_id = client.post("/propuestas", headers=auth_headers_for(dueño), json=cuerpo).json()["id"]

    def elegir(quien=cliente, aceptar=True):
        return client.post(f"/propuestas/{propuesta_id}/pre-aceptar", json={"aceptar": aceptar},
                           headers=auth_headers_for(quien))

    _vencer(db_session, propuesta_id)
    r = elegir()
    assert r.status_code == 409 and "venció el" in r.json()["detail"], r.text
    # El último día todavía sirve.
    _vencer(db_session, propuesta_id, dias=0)
    assert elegir().status_code == 200
    assert elegir(aceptar=False).status_code == 200
    # Una versión nueva vuelve a correr el plazo.
    _vencer(db_session, propuesta_id)
    assert client.put(f"/propuestas/{propuesta_id}", headers=auth_headers_for(dueño), json=cuerpo).status_code == 200
    assert elegir().status_code == 200
    # Elegida a tiempo, la empresa la puede confirmar aunque venza después.
    _vencer(db_session, propuesta_id)
    assert elegir(quien=dueño).status_code == 200


def test_la_vigencia_cuenta_desde_el_envio_y_no_desde_el_borrador(client, db_session, escenario):
    from services.tendencias_calculo import hoy_bogota

    _, dueño, _, _, cotizacion = escenario
    assert _configurar_pago(client, dueño).status_code == 200
    headers = auth_headers_for(dueño)
    borrador = client.post("/propuestas/borrador", headers=headers,
                           json={"cotizacion_id": cotizacion.id, "formulario": FORMULARIO}).json()
    _vencer(db_session, borrador["id"], dias=10)
    r = client.post(f"/propuestas/{borrador['id']}/enviar", headers=headers)
    assert r.status_code == 200, r.text
    assert json.loads(r.json()["condiciones_adicionales"])["vigencia_hasta"] == (
        hoy_bogota() + timedelta(days=15)).isoformat()


def test_la_ciudad_de_entrega_viaja_con_la_cotizacion(client, db_session, escenario):
    _, _, _, cliente, cotizacion = escenario
    r = client.get(f"/cotizaciones/{cotizacion.id}", headers=auth_headers_for(cliente))
    assert r.status_code == 200, r.text
    assert r.json()["ciudad_entrega"] == "Medellín"
    # La clave reservada no se cuela entre las respuestas del formulario de la empresa.
    assert "_ciudad_entrega" not in (r.json()["campos_personalizados_valores"] or {})


def test_ya_no_existe_la_calculadora(client, escenario):
    _, dueño, _, _, _ = escenario
    assert client.post("/chat/calculadora/calcular", json={"cantidad": 1, "precio_unitario": 1},
                       headers=auth_headers_for(dueño)).status_code in (404, 405)


def test_sin_pago_y_sin_descargue_la_propuesta_no_ocupa_cupo(client, db_session, escenario):
    _, dueño, _, _, cotizacion = escenario
    sin_descargue = {**FORMULARIO}
    sin_descargue.pop("descargue")
    r = client.post("/propuestas", headers=auth_headers_for(dueño),
                    json={"cotizacion_id": cotizacion.id, "formulario": sin_descargue})
    assert r.status_code == 422
    assert db_session.query(Propuesta).filter_by(cotizacion_id=cotizacion.id).count() == 0

    r = client.post("/propuestas", headers=auth_headers_for(dueño),
                    json={"cotizacion_id": cotizacion.id, "formulario": FORMULARIO})
    assert r.status_code == 422
    assert "forma de pago" in r.json()["detail"]
    assert db_session.query(Propuesta).filter_by(cotizacion_id=cotizacion.id).count() == 0
