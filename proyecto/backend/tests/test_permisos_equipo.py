"""Permisos del equipo de la importadora (services/permisos_empresa.py).

La matriz sale del informe «Cuatro arreglos para la primera operación real» y se
comprueba llamando a las rutas: quien no puede recibe 403; a quien sí puede la
ruta le contesta cualquier otra cosa.
"""
from datetime import datetime
from uuid import uuid4

import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import auth_headers_for, crear_asesor_equipo, crear_empresa_importadora, crear_usuario_con_token
from models.chat import ConversacionChat, MensajeChat, TipoConversacion
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.importador import CuentaRegistrada
from models.documental import Archivo
from models.orden import ComprobantePagoOrden, EstadoOrden, Orden
from models.propuesta import EstadoPropuesta, Propuesta
from services import permisos_empresa as permisos
from utils.cifrado import cifrar
from utils.security import create_access_token

PERSONAS = ("admin", "cotizador", "operaciones", "lectura")


def _persona(db, empresa, roles):
    u = crear_asesor_equipo(db, empresa.id, f"{roles.replace(',', '_')}_{uuid4().hex[:6]}@example.com", nombre=roles.title())
    u.roles_empresa = roles
    db.commit()
    return u


def _cotizacion(db, comprador, empresa, estado=EstadoCotizacion.dirigida.value):
    c = Cotizacion(
        id=str(uuid4()), solicitante_id=comprador.id, importador_id=empresa.id, modalidad="dirigida",
        pais_importacion="China", nombre_producto="Termos de acero", descripcion_cliente="Termos de acero de 500 ml",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=500, precio_objetivo_usd=3.5,
        incoterm="FOB", estado=estado, fecha_publicacion=datetime.utcnow(),
    )
    db.add(c)
    db.commit()
    return c


@pytest.fixture()
def e(db_session):
    """Empresa con una persona de cada rol y una operación en curso con su chat."""
    empresa, admin = crear_empresa_importadora(db_session, nombre_empresa="Importadora Demo", nombre_dueño="Juan")
    comprador, _ = crear_usuario_con_token(db_session, rol="solicitante")
    d = {"empresa": empresa, "admin": admin, "comprador": comprador}
    for roles in ("cotizador", "operaciones", "lectura"):
        d[roles] = _persona(db_session, empresa, roles)
    d["cotizacion"] = _cotizacion(db_session, comprador, empresa)
    con_orden = _cotizacion(db_session, comprador, empresa, EstadoCotizacion.orden_activa.value)
    d["orden"] = Orden(
        id=str(uuid4()), cotizacion_id=con_orden.id, importador_id=empresa.id, solicitante_id=comprador.id,
        estado=EstadoOrden.cotizacion_aceptada.value, precio_acordado_usd=1750.0,
    )
    db_session.add(d["orden"])
    db_session.flush()
    d["chat"] = ConversacionChat(
        id=str(uuid4()), tipo=TipoConversacion.negociacion.value, cotizacion_id=con_orden.id, orden_id=d["orden"].id,
        solicitante_id=comprador.id, importador_usuario_id=admin.id,
    )
    db_session.add(d["chat"])
    db_session.add(CuentaRegistrada(
        importador_id=empresa.id, banco="Bancolombia", tipo_cuenta="ahorros", titular="Importadora Demo",
        numero_cifrado=cifrar("12345678901"), ultimos_digitos="8901", estado="verificada",
    ))
    db_session.commit()
    return d


# (qué, método, ruta, cuerpo, quién puede)
MATRIZ = [
    ("ver solicitudes", "get", "/cotizaciones/{cotizacion}", None, PERSONAS),
    ("bandeja de solicitudes", "get", "/cotizaciones/pool-empresa", None, PERSONAS),
    ("ver operaciones", "get", "/ordenes/{orden}", None, PERSONAS),
    ("reclamar", "post", "/cotizaciones/{cotizacion}/reclamar", None, ("admin", "cotizador")),
    ("rechazar solicitud", "post", "/cotizaciones/{nada}/rechazar", {"motivo": "No trabajamos este producto."}, ("admin", "cotizador")),
    ("redactar propuesta", "post", "/propuestas/borrador", {}, ("admin", "cotizador")),
    ("enviar propuesta", "post", "/propuestas", {}, ("admin", "cotizador")),
    ("editar propuesta", "put", "/propuestas/{nada}", {}, ("admin", "cotizador")),
    ("enviar borrador", "post", "/propuestas/{nada}/enviar", None, ("admin", "cotizador")),
    ("no confirmar la elección", "post", "/propuestas/{nada}/no-confirmar", {}, ("admin",)),
    ("mover etapa", "put", "/ordenes/{nada}/estado", {"estado": "en_produccion"}, ("admin", "operaciones")),
    ("adjuntar la factura", "post", "/ordenes/{orden}/factura", {"archivo_id": "x"}, ("admin",)),
    ("quitar la factura", "delete", "/ordenes/{orden}/factura", None, ("admin",)),
    ("cerrar la operación", "post", "/ordenes/{orden}/cerrar",
     {"numero": "FE-1", "valor_cop": 1000, "fecha_emision": "2026-12-15"}, ("admin",)),
    ("subir soporte", "post", "/ordenes/{nada}/soportes", {}, ("admin", "operaciones")),
    ("subir documento", "post", "/ordenes/{nada}/documentos", {}, ("admin", "operaciones")),
    ("confirmar pago", "post", "/ordenes/{orden}/pagos/{nada}/confirmar", None, ("admin", "operaciones")),
    ("rechazar pago", "post", "/ordenes/{orden}/pagos/{nada}/rechazar", {"motivo": "No llegó"}, ("admin", "operaciones")),
    ("ver pagos", "get", "/ordenes/{orden}/pagos", None, ("admin", "operaciones", "lectura")),
    ("leer el chat", "get", "/chat/conversaciones/{chat}/mensajes", None, ("admin", "cotizador", "operaciones")),
    ("escribir en el chat", "post", "/chat/conversaciones/{chat}/mensajes", {"contenido": "Hola"}, ("admin", "cotizador", "operaciones")),
    ("abrir el chat", "post", "/chat/iniciar", {}, ("admin", "cotizador", "operaciones")),
    ("anular y recrear", "post", "/cotizaciones/{cotizacion}/solicitar-recreacion",
     {"motivo": "La cantidad quedó mal", "parte_atribuida_sugerida": "importador"}, ("admin",)),
    ("cuenta registrada", "get", "/importadores/cuenta-registrada", None, ("admin",)),
    ("expediente", "get", "/importadores/expediente", None, ("admin",)),
    ("equipo", "get", "/importadores/asesores", None, ("admin",)),
    ("pantalla equipo", "get", "/importadores/equipo", None, ("admin",)),
    ("ver invitaciones", "get", "/importadores/invitaciones", None, ("admin",)),
    ("invitar", "post", "/importadores/invitaciones", {}, ("admin",)),
    ("reenviar invitación", "post", "/importadores/invitaciones/{nada}/reenviar", None, ("admin",)),
    ("cancelar invitación", "delete", "/importadores/invitaciones/{nada}", None, ("admin",)),
    ("cambiar roles", "put", "/importadores/asesores/{nada}/roles", {"roles": ["lectura"]}, ("admin",)),
    ("desactivar", "put", "/importadores/asesores/{nada}/estado", {"activo": False}, ("admin",)),
    ("comisiones", "get", "/comisiones/mi-cuenta", None, ("admin",)),
    ("condiciones de propuesta", "put", "/condiciones-propuesta", {}, ("admin",)),
    ("responder reseñas", "post", "/resenas/{nada}/responder", {}, ("admin",)),
]


@pytest.mark.parametrize("que,metodo,ruta,cuerpo,pueden", MATRIZ, ids=[m[0] for m in MATRIZ])
def test_matriz_de_permisos(client, e, que, metodo, ruta, cuerpo, pueden):
    url = ruta.format(cotizacion=e["cotizacion"].id, orden=e["orden"].id, chat=e["chat"].id, nada=uuid4())
    # Primero quien no puede: los permitidos cambian cosas.
    for persona in sorted(PERSONAS, key=lambda p: p in pueden):
        kwargs = {"json": cuerpo} if cuerpo is not None else {}
        r = getattr(client, metodo)(url, headers=auth_headers_for(e[persona]), **kwargs)
        assert r.status_code not in (401, 405), (que, persona, r.text)
        if persona in pueden:
            assert r.status_code != 403, (que, persona, r.text)
        else:
            assert r.status_code == 403, (que, persona, r.status_code, r.text)


def test_la_tabla_de_permisos_es_la_del_informe(db_session, e):
    esperado = {
        "ver_solicitudes": PERSONAS,
        "propuestas": ("admin", "cotizador"),
        "confirmar_eleccion": ("admin",),
        "operar": ("admin", "operaciones"),
        "chat": ("admin", "cotizador", "operaciones"),
        "ver_pagos": ("admin", "operaciones", "lectura"),
        "aceptar_cambios": ("admin",),
        "cerrar": ("admin",),
        "empresa": ("admin",),
    }
    assert set(esperado) == set(permisos.ACCIONES)
    for accion, pueden in esperado.items():
        assert tuple(p for p in PERSONAS if permisos.puede(e[p], accion)) == pueden, accion
        assert not permisos.puede(e["comprador"], accion)
    # Varios roles suman; un rol desconocido o ninguno no da nada.
    e["lectura"].roles_empresa = "cotizador,lectura"
    assert permisos.puede(e["lectura"], "propuestas") and permisos.puede(e["lectura"], "ver_pagos")
    for vacio in ("", "jefe"):
        e["lectura"].roles_empresa = vacio
        assert permisos.permisos_de(e["lectura"]) == []
    # Una sesión armada sin roles no recibe permisos por descuido.
    assert permisos.permisos_de({"rol": "asesor", "importador_id": "x"}) == []


def test_solo_el_administrador_confirma_la_eleccion(client, db_session, e):
    p = Propuesta(
        id=str(uuid4()), cotizacion_id=e["cotizacion"].id, importador_id=e["empresa"].id, precio_ofrecido_usd=10,
        tiempo_estimado_entrega="30 días", incoterm="DDP", estado=EstadoPropuesta.pendiente.value,
    )
    e["cotizacion"].estado = EstadoCotizacion.propuestas_recibidas.value
    db_session.add(p)
    db_session.commit()
    url = f"/propuestas/{p.id}/pre-aceptar"
    assert client.post(url, json={"aceptar": True}, headers=auth_headers_for(e["comprador"])).status_code == 200
    for persona in ("cotizador", "operaciones", "lectura"):
        assert client.post(url, json={"aceptar": True}, headers=auth_headers_for(e[persona])).status_code == 403
    r = client.post(url, json={"aceptar": True}, headers=auth_headers_for(e["admin"]))
    assert r.status_code == 200 and r.json()["estado"] == "aceptada", r.text


def test_la_cuenta_registrada_solo_la_ve_el_administrador(client, e):
    def pagos(quien):
        return client.get(f"/ordenes/{e['orden'].id}/pagos", headers=auth_headers_for(e[quien])).json()

    assert pagos("admin")["cuenta_registrada"]["numero_cuenta"] == "12345678901"
    assert pagos("comprador")["cuenta_registrada"]["numero_cuenta"] == "12345678901"
    for persona in ("operaciones", "lectura"):
        datos = pagos(persona)
        assert datos["cuenta_registrada"] is None and datos["tiene_cuenta_registrada"] is True
        assert "12345678901" not in str(datos)


def test_el_comprobante_de_pago_no_lo_descarga_un_cotizador(db_session, e):
    from services.pagos_orden import puede_ver_archivo

    archivo = Archivo(
        owner_user_id=e["comprador"].id, nombre="pago.pdf", extension="pdf", mime_type="application/pdf",
        tipo_recurso="documento", origen="comprobante-pago",
    )
    db_session.add(archivo)
    db_session.flush()
    db_session.add(ComprobantePagoOrden(orden_id=e["orden"].id, archivo_id=archivo.id, subido_por=e["comprador"].id))
    db_session.commit()
    ven = [p for p in PERSONAS if puede_ver_archivo(db_session, archivo.id, permisos.sesion_de(e[p]))]
    assert ven == ["admin", "operaciones", "lectura"]


def test_lectura_no_lista_chats_y_el_resto_ve_los_de_toda_la_empresa(client, e):
    for persona, total in (("admin", 1), ("cotizador", 1), ("operaciones", 1), ("lectura", 0)):
        r = client.get("/chat/conversaciones", headers=auth_headers_for(e[persona]))
        assert r.status_code == 200 and len(r.json()) == total, persona


def test_otra_importadora_no_entra_con_ningun_rol(client, db_session, e):
    ajena, dueno_ajeno = crear_empresa_importadora(db_session, nombre_empresa="Ajena")
    for intruso in (dueno_ajeno, _persona(db_session, ajena, "cotizador,operaciones,lectura")):
        h = auth_headers_for(intruso)
        assert client.get(f"/ordenes/{e['orden'].id}", headers=h).status_code == 403
        assert client.get(f"/ordenes/{e['orden'].id}/pagos", headers=h).status_code == 403
        assert client.get(f"/chat/conversaciones/{e['chat'].id}/mensajes", headers=h).status_code == 403
        assert client.get(f"/cotizaciones/{e['cotizacion'].id}", headers=h).status_code == 403
    # Un administrador ajeno no toca a este equipo.
    h = auth_headers_for(dueno_ajeno)
    for ruta, cuerpo in (("roles", {"roles": ["lectura"]}), ("estado", {"activo": False})):
        assert client.put(f"/importadores/asesores/{e['cotizador'].id}/{ruta}", json=cuerpo, headers=h).status_code == 404


def test_siempre_queda_un_administrador(client, db_session, e):
    h = auth_headers_for(e["admin"])
    yo = f"/importadores/asesores/{e['admin'].id}"
    for ruta, cuerpo in (("estado", {"activo": False}), ("roles", {"roles": ["cotizador"]})):
        r = client.put(f"{yo}/{ruta}", json=cuerpo, headers=h)
        assert r.status_code == 409 and r.json()["detail"] == "Debe quedar al menos un administrador en la empresa."
    assert client.put(f"{yo}/roles", json={"roles": []}, headers=h).json()["detail"] == "Elige al menos un rol."
    assert client.put(f"{yo}/roles", json={"roles": ["jefe"]}, headers=h).status_code == 422

    r = client.put(f"/importadores/asesores/{e['cotizador'].id}/roles", json={"roles": ["administrador"]}, headers=h)
    assert r.status_code == 200 and r.json()["roles_equipo"] == ["administrador"]
    # Con dos administradores ya puede bajar de rol; el nuevo manda desde ese momento.
    assert client.put(f"{yo}/roles", json={"roles": ["lectura", "cotizador"]}, headers=h).json()["roles_equipo"] == ["cotizador", "lectura"]
    assert client.get("/importadores/asesores", headers=h).status_code == 403
    assert client.get("/importadores/expediente", headers=auth_headers_for(e["cotizador"])).status_code == 200


def test_desactivar_cierra_sesiones_y_conserva_el_trabajo(client, db_session, e):
    persona = e["cotizador"]
    e["cotizacion"].asesor_asignado_id = persona.id
    e["chat"].importador_usuario_id = persona.id
    db_session.add(MensajeChat(id=str(uuid4()), conversacion_id=e["chat"].id, remitente_id=persona.id, contenido="Hola", tipo="texto"))
    db_session.commit()
    h_persona, h_admin = auth_headers_for(persona), auth_headers_for(e["admin"])
    assert client.get("/usuarios/me", headers=h_persona).json()["permisos"] == ["ver_solicitudes", "propuestas", "chat"]

    r = client.put(f"/importadores/asesores/{persona.id}/estado", json={"activo": False}, headers=h_admin)
    assert r.status_code == 200 and r.json()["cotizaciones_reasignadas"] == 1 and r.json()["conversaciones_reasignadas"] == 1
    assert client.get("/usuarios/me", headers=h_persona).status_code == 401
    db_session.refresh(persona)
    assert persona.desactivado_por == e["admin"].id and persona.desactivado_en is not None
    assert db_session.query(MensajeChat).filter(MensajeChat.remitente_id == persona.id).count() == 1

    # Al reactivarla no vuelven a servir las sesiones de antes.
    assert client.put(f"/importadores/asesores/{persona.id}/estado", json={"activo": True}, headers=h_admin).status_code == 200
    assert client.get("/usuarios/me", headers=h_persona).status_code == 401


@pytest.mark.parametrize("corte", ["desactivada", "sin_chat"])
def test_el_chat_abierto_se_corta_al_perder_el_acceso(client, db_session, e, corte):
    persona = e["cotizador"]
    token = create_access_token(str(persona.id), persona.rol, importador_id=persona.importador_id)
    h_admin = auth_headers_for(e["admin"])
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/chat/{e['chat'].id}?token={token}") as ws:
            ws.send_json({"contenido": "Antes"})
            assert ws.receive_json()["contenido"] == "Antes"
            if corte == "desactivada":
                r = client.put(f"/importadores/asesores/{persona.id}/estado", json={"activo": False}, headers=h_admin)
            else:
                r = client.put(f"/importadores/asesores/{persona.id}/roles", json={"roles": ["lectura"]}, headers=h_admin)
            assert r.status_code == 200, r.text
            ws.send_json({"contenido": "Después"})
            ws.receive_json()
    textos = [m.contenido for m in db_session.query(MensajeChat).filter(MensajeChat.tipo == "texto")]
    assert textos == ["Antes"]


def test_el_stream_de_avisos_comprueba_la_sesion(client, db_session, e):
    from routers.notificaciones import _sesion_vigente

    persona = e["operaciones"]
    version = persona.session_version
    assert _sesion_vigente(db_session, persona.id, version)
    client.put(f"/importadores/asesores/{persona.id}/estado", json={"activo": False}, headers=auth_headers_for(e["admin"]))
    assert not _sesion_vigente(db_session, persona.id, version)


def test_el_admin_de_zarpi_tambien_corta_las_sesiones(client, db_session, e):
    _, h_zarpi = crear_usuario_con_token(db_session, rol="admin")
    h = auth_headers_for(e["comprador"])
    url = f"/admin/usuarios/{e['comprador'].id}/estado"
    assert client.put(url, json={"activo": False}, headers=h_zarpi).status_code == 200
    assert client.put(url, json={"activo": True}, headers=h_zarpi).status_code == 200
    assert client.get("/usuarios/me", headers=h).status_code == 401


def test_los_avisos_llegan_a_quien_puede_actuar(client, db_session, e):
    from routers.cotizaciones import _cuentas_de_empresa
    from services.pagos_orden import _empresa

    assert {u.id for u in _cuentas_de_empresa(db_session, e["empresa"].id)} == {e["admin"].id, e["cotizador"].id}
    # La lleva quien cotizó, que no opera: se entera todo operaciones.
    e["orden"].asesor_asignado_id = e["cotizador"].id
    assert set(_empresa(db_session, e["orden"])) == {e["admin"].id, e["operaciones"].id}
    otro = _persona(db_session, e["empresa"], "operaciones")
    e["orden"].asesor_asignado_id = otro.id
    assert set(_empresa(db_session, e["orden"])) == {e["admin"].id, otro.id}


def test_liquidaciones_y_maquilas_son_de_solo_lectura_sin_operaciones():
    """El candado va en el router completo, así que cubre toda ruta que cambie algo."""
    from liquidaciones.router import router as liquidaciones
    from maquilas.router import router as maquilas
    from utils.dependencies import solo_operan

    for router in (liquidaciones, maquilas):
        assert solo_operan in [d.dependency for d in router.dependencies]


def test_candado_de_los_otros_modulos(e):
    import asyncio

    from fastapi import HTTPException, Request

    from utils.dependencies import solo_operan

    def llamar(metodo, quien, ruta="/liquidaciones/mis-lotes"):
        sesion = permisos.sesion_de(e[quien]) if quien else None
        asyncio.run(solo_operan(Request({"type": "http", "method": metodo, "path": ruta, "headers": []}), sesion))

    for quien in ("admin", "operaciones", "comprador", None):
        llamar("POST", quien)
    for quien in ("cotizador", "lectura"):
        llamar("GET", quien)
        llamar("POST", quien, "/liquidaciones/operaciones/x/leida")
        with pytest.raises(HTTPException) as error:
            llamar("POST", quien)
        assert error.value.status_code == 403
