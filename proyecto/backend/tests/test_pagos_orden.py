"""Pago del cliente a la empresa por cada orden (services/pagos_orden.py).

La orden nace como «orden generada · pago pendiente»; el cliente sube el
comprobante a la carpeta de pagos de la operación y, hasta que la empresa lo
confirma, la orden no pasa a producción.
"""
from datetime import datetime
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_empresa_importadora
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.documental import Archivo, Carpeta
from models.importador import CuentaRegistrada
from models.notificacion import Notificacion
from models.orden import ComprobantePagoOrden, EstadoOrden, Orden
from models.usuario import Usuario
from utils.cifrado import cifrar
from utils.security import hash_password


@pytest.fixture()
def escenario(db_session):
    cliente = Usuario(
        id=str(uuid4()), email="cliente_pago@example.com", password_hash=hash_password("123456789"),
        rol="solicitante", perfil_completo=True, fecha_creacion=datetime.utcnow(),
    )
    db_session.add(cliente)
    empresa, dueño = crear_empresa_importadora(db_session, nombre_empresa="Pagos SAS", email_dueño="dueno_pago@example.com")
    asesor = Usuario(
        id=str(uuid4()), email="asesor_pago@example.com", password_hash=hash_password("123456789"),
        rol="asesor", importador_id=empresa.id, perfil_completo=True, fecha_creacion=datetime.utcnow(),
    )
    db_session.add(asesor)
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=cliente.id, importador_id=empresa.id, modalidad="dirigida",
        pais_importacion="China", nombre_producto="Termos de acero", descripcion_cliente="Termos de acero de 500 ml",
        linea_producto="Hogar", tipo_calidad="estandar", cantidad_minima=500, precio_objetivo_usd=3.5,
        incoterm="FOB", estado=EstadoCotizacion.orden_activa,
    )
    db_session.add(cotizacion)
    db_session.flush()
    orden = Orden(
        id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=empresa.id, solicitante_id=cliente.id,
        estado=EstadoOrden.cotizacion_aceptada.value, precio_acordado_usd=1750.0,
    )
    db_session.add(orden)
    # Sin Cuenta Registrada el comprador no puede pagar: la empresa ya la tiene.
    db_session.add(CuentaRegistrada(
        importador_id=empresa.id, banco="Bancolombia", tipo_cuenta="ahorros", titular="Pagos SAS",
        numero_cifrado=cifrar("12345678901"), ultimos_digitos="8901", estado="verificada",
    ))
    db_session.commit()
    return {"cliente": cliente, "dueño": dueño, "asesor": asesor, "orden": orden}


def _archivo(db_session, dueño_id, nombre="transferencia.pdf"):
    archivo = Archivo(
        owner_user_id=dueño_id, nombre=nombre, extension="pdf", mime_type="application/pdf",
        tipo_recurso="documento", origen="comprobante-pago",
    )
    db_session.add(archivo)
    db_session.commit()
    return archivo


def test_sin_pago_confirmado_la_orden_no_pasa_a_produccion(client, db_session, escenario):
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    h_cliente, h_dueño = auth_headers_for(cliente), auth_headers_for(dueño)

    # El cliente tiene su carpeta de pagos de la operación.
    r = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente)
    assert r.status_code == 200, r.text
    pagos = r.json()
    assert pagos["pago_confirmado"] is False and pagos["puede_subir"] is True and pagos["puede_revisar"] is False
    carpeta = db_session.query(Carpeta).filter(Carpeta.id == pagos["carpeta_id"]).one()
    assert carpeta.owner_user_id == cliente.id
    assert carpeta.nombre == f"ORD-{orden.id[:8].upper()} · Termos de acero"
    assert carpeta.parent.nombre == "Operaciones" and carpeta.parent.parent.nombre == "Pagos"

    r = client.put(f"/ordenes/{orden.id}/estado", json={"estado": "en_produccion"}, headers=h_dueño)
    assert r.status_code == 409 and "confirma los pagos acordados" in r.text

    # Envía el comprobante: queda en la carpeta y la empresa recibe el aviso.
    archivo = _archivo(db_session, cliente.id)
    r = client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": archivo.id, "monto_cop": 7000000}, headers=h_cliente)
    assert r.status_code == 201, r.text
    comprobante = r.json()
    assert comprobante["estado"] == "pendiente"
    db_session.refresh(archivo)
    assert archivo.carpeta_id == carpeta.id
    aviso = db_session.query(Notificacion).filter(Notificacion.usuario_id == dueño.id).all()
    assert any("Comprobante de pago por confirmar" in n.titulo for n in aviso)

    # Mientras la empresa revisa no se manda otro.
    otro = _archivo(db_session, cliente.id, "otra.pdf")
    assert client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": otro.id}, headers=h_cliente).status_code == 409

    # La empresa lo ve y lo puede revisar; la descarga del archivo le está permitida.
    r = client.get(f"/ordenes/{orden.id}/pagos", headers=h_dueño)
    assert r.json()["puede_revisar"] is True and r.json()["carpeta_id"] is None
    from services import pagos_orden
    from services.permisos_empresa import sesion_de

    assert pagos_orden.puede_ver_archivo(db_session, archivo.id, sesion_de(dueño))
    assert not pagos_orden.puede_ver_archivo(db_session, archivo.id, {**sesion_de(dueño), "importador_id": str(uuid4())})

    r = client.post(f"/ordenes/{orden.id}/pagos/{comprobante['id']}/confirmar", headers=h_dueño)
    assert r.status_code == 200 and r.json()["estado"] == "confirmado"
    assert client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()["pago_confirmado"] is True

    # Confirmado el pago, ya no se suben más comprobantes y la orden pasa a producción.
    assert client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": otro.id}, headers=h_cliente).status_code == 409
    r = client.put(f"/ordenes/{orden.id}/estado", json={"estado": "en_produccion"}, headers=h_dueño)
    assert r.status_code == 200, r.text
    db_session.refresh(orden)
    assert orden.estado == EstadoOrden.en_produccion.value


def test_la_empresa_rechaza_el_comprobante_y_el_cliente_envia_otro(client, db_session, escenario):
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    h_cliente, h_dueño = auth_headers_for(cliente), auth_headers_for(dueño)

    primero = _archivo(db_session, cliente.id)
    c = client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": primero.id}, headers=h_cliente).json()

    assert client.post(f"/ordenes/{orden.id}/pagos/{c['id']}/rechazar", json={"motivo": "no"}, headers=h_dueño).status_code == 422
    r = client.post(f"/ordenes/{orden.id}/pagos/{c['id']}/rechazar",
                    json={"motivo": "El valor no coincide con el total acordado."}, headers=h_dueño)
    assert r.status_code == 200 and r.json()["estado"] == "rechazado"
    avisos = db_session.query(Notificacion).filter(Notificacion.usuario_id == cliente.id).all()
    assert any("El valor no coincide" in (n.mensaje or "") for n in avisos)

    # Un comprobante revisado no se vuelve a revisar, y el rechazado no cuenta como pago.
    assert client.post(f"/ordenes/{orden.id}/pagos/{c['id']}/confirmar", headers=h_dueño).status_code == 409
    assert client.put(f"/ordenes/{orden.id}/estado", json={"estado": "en_produccion"}, headers=h_dueño).status_code == 409

    segundo = _archivo(db_session, cliente.id, "transferencia-2.pdf")
    r = client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": segundo.id}, headers=h_cliente)
    assert r.status_code == 201
    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert [x["estado"] for x in pagos["comprobantes"]] == ["pendiente", "rechazado"]


def test_resumen_devuelve_total_cop_de_la_propuesta_aceptada(client, db_session, escenario):
    import json

    orden, cliente = escenario["orden"], escenario["cliente"]
    orden.condiciones_adicionales = json.dumps({
        "schema": "propuesta-v2", "totales": {
            "subtotal_cop": 24405000, "iva_cop": 4636950, "total_cop": 29041950,
            "unitario_sin_iva_cop": 48810, "unitario_cop": 58084,
        },
    })
    db_session.commit()
    respuesta = client.get(f"/ordenes/{orden.id}/pagos", headers=auth_headers_for(cliente))
    assert respuesta.status_code == 200
    assert respuesta.json()["total_acordado_cop"] == 29041950
    # O1: subtotal, IVA y total; por unidad «+ IVA» y «con IVA».
    assert respuesta.json()["valor"] == {
        "subtotal_cop": 24405000, "iva_cop": 4636950, "total_cop": 29041950,
        "unitario_sin_iva_cop": 48810, "unitario_con_iva_cop": 58084,
    }


def test_solo_el_cliente_envia_y_solo_la_empresa_confirma(client, db_session, escenario):
    orden, cliente, dueño, asesor = escenario["orden"], escenario["cliente"], escenario["dueño"], escenario["asesor"]

    # El archivo tiene que ser del cliente.
    ajeno = _archivo(db_session, dueño.id)
    assert client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": ajeno.id},
                       headers=auth_headers_for(cliente)).status_code == 404

    archivo = _archivo(db_session, cliente.id)
    c = client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": archivo.id},
                    headers=auth_headers_for(cliente)).json()

    # La empresa no sube comprobantes; el cliente no se confirma su propio pago.
    assert client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": archivo.id},
                       headers=auth_headers_for(dueño)).status_code == 403
    assert client.post(f"/ordenes/{orden.id}/pagos/{c['id']}/confirmar",
                       headers=auth_headers_for(cliente)).status_code == 403

    # Un cotizador no confirma pagos, aunque lleve la orden; operaciones sí.
    asesor.roles_empresa = "cotizador"
    orden.asesor_asignado_id = asesor.id
    db_session.commit()
    assert client.post(f"/ordenes/{orden.id}/pagos/{c['id']}/confirmar",
                       headers=auth_headers_for(asesor)).status_code == 403
    asesor.roles_empresa = "operaciones"
    db_session.commit()
    assert client.post(f"/ordenes/{orden.id}/pagos/{c['id']}/confirmar",
                       headers=auth_headers_for(asesor)).status_code == 200

    # Otro cliente no ve los pagos de la operación.
    intruso = Usuario(
        id=str(uuid4()), email="intruso_pago@example.com", password_hash=hash_password("123456789"),
        rol="solicitante", perfil_completo=True, fecha_creacion=datetime.utcnow(),
    )
    db_session.add(intruso)
    db_session.commit()
    assert client.get(f"/ordenes/{orden.id}/pagos", headers=auth_headers_for(intruso)).status_code == 403


def test_pagos_por_hitos_validan_montos_y_soporte_antes_de_avanzar(client, db_session, escenario):
    import json

    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    orden.flujo_operativo_v2 = True
    orden.condiciones_adicionales = json.dumps({
        "schema": "propuesta-v2",
        "totales": {"total_cop": 1_000_000},
        "formulario": {"hitos_pago": [
            {
                "nombre": "Inicio",
                "porcentaje": 40,
                "estado_condicion": "cotizacion_aceptada",
                "condicion": "Al confirmar la operación",
            },
            {
                "nombre": "Embarque",
                "porcentaje": 60,
                "estado_condicion": "transito_internacional",
                "condicion": "Al compartir el soporte de embarque",
            },
        ]},
    })
    from services.pagos_orden import crear_hitos_pago_orden

    crear_hitos_pago_orden(db_session, orden)
    db_session.commit()
    h_cliente, h_dueño = auth_headers_for(cliente), auth_headers_for(dueño)

    resumen = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert [h["monto_cop"] for h in resumen["hitos_pago"]] == [400_000, 600_000]
    assert resumen["puede_subir"] is True
    archivo_pago = _archivo(db_session, cliente.id, "anticipo.pdf")
    hito_inicial = resumen["hitos_pago"][0]["id"]
    assert client.post(
        f"/ordenes/{orden.id}/pagos",
        json={"archivo_id": archivo_pago.id, "hito_pago_id": hito_inicial, "monto_cop": 399_999},
        headers=h_cliente,
    ).status_code == 422
    comprobante = client.post(
        f"/ordenes/{orden.id}/pagos",
        json={"archivo_id": archivo_pago.id, "hito_pago_id": hito_inicial, "monto_cop": 400_000},
        headers=h_cliente,
    )
    assert comprobante.status_code == 201, comprobante.text
    assert client.post(
        f"/ordenes/{orden.id}/pagos/{comprobante.json()['id']}/confirmar",
        headers=h_dueño,
    ).status_code == 200
    resumen = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert resumen["total_pagado_cop"] == 400_000
    assert resumen["saldo_pendiente_cop"] == 600_000
    assert resumen["pago_confirmado"] is False
    assert client.put(
        f"/ordenes/{orden.id}/estado",
        json={"estado": "en_produccion"},
        headers=h_dueño,
    ).status_code == 409

    soporte_produccion = _archivo(db_session, dueño.id, "produccion.pdf")
    respuesta = client.post(
        f"/ordenes/{orden.id}/soportes",
        json={"archivo_id": soporte_produccion.id, "estado": "en_produccion"},
        headers=h_dueño,
    )
    assert respuesta.status_code == 201, respuesta.text
    from services.pagos_orden import puede_ver_archivo
    from services.permisos_empresa import sesion_de

    assert puede_ver_archivo(
        db_session, soporte_produccion.id, sesion_de(cliente),
    )
    assert client.put(
        f"/ordenes/{orden.id}/estado",
        json={"estado": "en_produccion"},
        headers=h_dueño,
    ).status_code == 200

    soporte_transito = _archivo(db_session, dueño.id, "embarque.pdf")
    assert client.post(
        f"/ordenes/{orden.id}/soportes",
        json={"archivo_id": soporte_transito.id, "estado": "transito_internacional"},
        headers=h_dueño,
    ).status_code == 201
    assert client.put(
        f"/ordenes/{orden.id}/estado",
        json={"estado": "transito_internacional"},
        headers=h_dueño,
    ).status_code == 200

    resumen = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    hito_embarque = resumen["hitos_pago"][1]
    assert resumen["puede_subir"] is True and hito_embarque["disponible"] is True
    archivo_final = _archivo(db_session, cliente.id, "saldo.pdf")
    comprobante_final = client.post(
        f"/ordenes/{orden.id}/pagos",
        json={
            "archivo_id": archivo_final.id,
            "hito_pago_id": hito_embarque["id"],
            "monto_cop": 600_000,
        },
        headers=h_cliente,
    )
    assert comprobante_final.status_code == 201, comprobante_final.text
    assert client.post(
        f"/ordenes/{orden.id}/pagos/{comprobante_final.json()['id']}/confirmar",
        headers=h_dueño,
    ).status_code == 200
    resumen = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert resumen["total_pagado_cop"] == 1_000_000
    assert resumen["saldo_pendiente_cop"] == 0
    assert resumen["pago_confirmado"] is True


def test_confirmar_el_anticipo_causa_su_fraccion_de_comision(client, db_session, escenario):
    """La fracción se causa con el pago que se acaba de confirmar, no con el siguiente:
    la sesión no hace autoflush y el comprobante recién confirmado debe contar."""
    import json

    from models.comision import FraccionComision
    from services.comisiones import registrar_comision_orden
    from services.pagos_orden import crear_hitos_pago_orden

    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    orden.flujo_operativo_v2 = True
    orden.condiciones_adicionales = json.dumps({
        "schema": "propuesta-v2",
        "totales": {"subtotal_cop": 24_405_000, "total_cop": 29_041_950},
        "formulario": {"hitos_pago": [
            {"nombre": "Anticipo", "porcentaje": 30, "estado_condicion": "cotizacion_aceptada",
             "condicion": "Al confirmar la Conexión"},
            {"nombre": "Al embarcar", "porcentaje": 40, "estado_condicion": "transito_internacional",
             "condicion": "Con la guía de embarque"},
            {"nombre": "Contra entrega", "porcentaje": 30, "estado_condicion": "entregado",
             "condicion": "Al recibir la mercancía"},
        ]},
    })
    crear_hitos_pago_orden(db_session, orden)
    assert registrar_comision_orden(db_session, orden, dueño.id) is not None
    db_session.commit()

    h_cliente = auth_headers_for(cliente)
    anticipo = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()["hitos_pago"][0]
    archivo = _archivo(db_session, cliente.id, "anticipo.pdf")
    comprobante = client.post(
        f"/ordenes/{orden.id}/pagos",
        json={"archivo_id": archivo.id, "hito_pago_id": anticipo["id"], "monto_cop": anticipo["monto_cop"]},
        headers=h_cliente,
    )
    assert comprobante.status_code == 201, comprobante.text
    r = client.post(f"/ordenes/{orden.id}/pagos/{comprobante.json()['id']}/confirmar",
                    headers=auth_headers_for(dueño))
    assert r.status_code == 200, r.text

    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).all()
    assert [f.comprobante_id for f in fracciones] == [comprobante.json()["id"]]
    # 30 % de la comisión del ejemplo del documento ($1.132.150 + IVA).
    assert fracciones[0].base_comision_cop == 339_645



# ── Módulo «Pagos en Importaciones» apagado: pago opcional ──────────────────

HITOS_DOCUMENTO = [
    {"nombre": "Anticipo", "porcentaje": 30, "estado_condicion": "cotizacion_aceptada",
     "condicion": "Al confirmar la Conexión"},
    {"nombre": "Al embarcar", "porcentaje": 40, "estado_condicion": "transito_internacional",
     "condicion": "Con la guía de embarque"},
    {"nombre": "Contra entrega", "porcentaje": 30, "estado_condicion": "entregado",
     "condicion": "Al recibir la mercancía"},
]


@pytest.fixture()
def pagos_apagados(db_session, escenario):
    from models.configuracion import CambioConfiguracionPlataforma, ConfiguracionPlataforma
    from services import modulos

    modulos.fijar(db_session, "pagos_importaciones", False, escenario["dueño"].id)
    db_session.commit()
    yield
    db_session.query(ConfiguracionPlataforma).filter(
        ConfiguracionPlataforma.clave == "modulos.pagos_importaciones",
    ).delete(synchronize_session=False)
    db_session.query(CambioConfiguracionPlataforma).delete()
    db_session.commit()


def _orden_v2(db_session, escenario, hitos):
    import json

    from services.comisiones import registrar_comision_orden
    from services.pagos_orden import crear_hitos_pago_orden

    orden = escenario["orden"]
    orden.flujo_operativo_v2 = True
    orden.condiciones_adicionales = json.dumps({
        "schema": "propuesta-v2",
        "totales": {"subtotal_cop": 24_405_000, "total_cop": 29_041_950},
        "formulario": {"hitos_pago": hitos},
    })
    crear_hitos_pago_orden(db_session, orden)
    comision = registrar_comision_orden(db_session, orden, escenario["dueño"].id)
    assert comision is not None
    db_session.commit()
    return orden, comision


def _avanzar(client, db_session, orden, dueño, estado):
    h_dueño = auth_headers_for(dueño)
    soporte = _archivo(db_session, dueño.id, f"{estado}.pdf")
    assert client.post(f"/ordenes/{orden.id}/soportes", json={"archivo_id": soporte.id, "estado": estado},
                       headers=h_dueño).status_code == 201
    return client.put(f"/ordenes/{orden.id}/estado", json={"estado": estado}, headers=h_dueño)


def test_pagos_apagados_la_operacion_avanza_sin_comprobante_y_causa_cada_fraccion(
    client, db_session, escenario, pagos_apagados,
):
    from models.comision import FraccionComision
    from models.orden import HitoPagoOrden

    orden, comision = _orden_v2(db_session, escenario, HITOS_DOCUMENTO)
    cliente, dueño = escenario["cliente"], escenario["dueño"]
    resumen = client.get(f"/ordenes/{orden.id}/pagos", headers=auth_headers_for(cliente)).json()
    assert resumen["pagos_obligatorios"] is False

    # Sin soporte de etapa sigue sin avanzar: lo opcional es el pago, no el soporte.
    assert client.put(f"/ordenes/{orden.id}/estado", json={"estado": "en_produccion"},
                      headers=auth_headers_for(dueño)).status_code == 409
    r = _avanzar(client, db_session, orden, dueño, "en_produccion")
    assert r.status_code == 200, r.text

    hitos = db_session.query(HitoPagoOrden).filter_by(orden_id=orden.id).order_by(HitoPagoOrden.numero).all()
    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).all()
    assert len(fracciones) == 1
    anticipo = fracciones[0]
    assert (anticipo.hito_pago_id, anticipo.comprobante_id, anticipo.etapa) == (hitos[0].id, None, "cotizacion_aceptada")
    assert anticipo.monto_recaudado_cop == hitos[0].monto_cop
    assert anticipo.base_comision_cop == 339_645

    # El hito del embarque se causa al dejar el tránsito internacional, no antes.
    assert _avanzar(client, db_session, orden, dueño, "transito_internacional").status_code == 200
    db_session.expire_all()
    assert db_session.query(FraccionComision).filter_by(comision_id=comision.id).count() == 1
    assert _avanzar(client, db_session, orden, dueño, "aduana_nacionalizacion").status_code == 200
    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).order_by(
        FraccionComision.fecha_creacion).all()
    assert [f.hito_pago_id for f in fracciones] == [hitos[0].id, hitos[1].id]
    # Lo causado sigue al recaudo acumulado (70 %): redondeo una sola vez sobre el total.
    assert sum(f.base_comision_cop for f in fracciones) == round(comision.base_comision_cop * 0.7)


def test_pagos_apagados_confirmar_despues_no_cobra_dos_veces(client, db_session, escenario, pagos_apagados):
    from models.comision import FraccionComision

    orden, comision = _orden_v2(db_session, escenario, HITOS_DOCUMENTO)
    cliente, dueño = escenario["cliente"], escenario["dueño"]
    assert _avanzar(client, db_session, orden, dueño, "en_produccion").status_code == 200

    # El pago sigue disponible aunque sea opcional: el cliente sube el anticipo y la empresa lo confirma.
    h_cliente = auth_headers_for(cliente)
    anticipo = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()["hitos_pago"][0]
    archivo = _archivo(db_session, cliente.id, "anticipo.pdf")
    comprobante = client.post(
        f"/ordenes/{orden.id}/pagos",
        json={"archivo_id": archivo.id, "hito_pago_id": anticipo["id"], "monto_cop": anticipo["monto_cop"]},
        headers=h_cliente,
    )
    assert comprobante.status_code == 201, comprobante.text
    assert client.post(f"/ordenes/{orden.id}/pagos/{comprobante.json()['id']}/confirmar",
                       headers=auth_headers_for(dueño)).status_code == 200
    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).all()
    assert len(fracciones) == 1 and fracciones[0].comprobante_id is None


def test_pagos_encendidos_el_comprobante_confirmado_evita_la_fraccion_por_etapa(client, db_session, escenario):
    """Con pagos encendidos no se causa nada por etapa: la fracción viene del comprobante."""
    from models.comision import FraccionComision

    orden, comision = _orden_v2(db_session, escenario, HITOS_DOCUMENTO)
    cliente, dueño = escenario["cliente"], escenario["dueño"]
    h_cliente = auth_headers_for(cliente)
    resumen = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert resumen["pagos_obligatorios"] is True
    assert _avanzar(client, db_session, orden, dueño, "en_produccion").status_code == 409

    anticipo = resumen["hitos_pago"][0]
    archivo = _archivo(db_session, cliente.id, "anticipo.pdf")
    comprobante = client.post(
        f"/ordenes/{orden.id}/pagos",
        json={"archivo_id": archivo.id, "hito_pago_id": anticipo["id"], "monto_cop": anticipo["monto_cop"]},
        headers=h_cliente,
    ).json()
    client.post(f"/ordenes/{orden.id}/pagos/{comprobante['id']}/confirmar", headers=auth_headers_for(dueño))
    assert client.put(f"/ordenes/{orden.id}/estado", json={"estado": "en_produccion"},
                      headers=auth_headers_for(dueño)).status_code == 200
    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).all()
    assert [(f.comprobante_id, f.hito_pago_id, f.etapa) for f in fracciones] == [
        (comprobante["id"], anticipo["id"], None)]


def test_pagos_apagados_sin_calendario_la_comision_se_causa_al_dejar_la_orden(
    client, db_session, escenario, pagos_apagados,
):
    from models.comision import FraccionComision

    orden, comision = _orden_v2(db_session, escenario, [])
    assert _avanzar(client, db_session, orden, escenario["dueño"], "en_produccion").status_code == 200
    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).all()
    assert len(fracciones) == 1
    assert fracciones[0].base_comision_cop == comision.base_comision_cop
    assert fracciones[0].iva_cop == comision.iva_total_cop
    assert fracciones[0].etapa == "cotizacion_aceptada"



# ── ORD → OP y cierre con factura ───────────────────────────────────────────

def test_confirmar_el_anticipo_pasa_de_ord_a_op_con_el_mismo_numero(client, db_session, escenario):
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    numero = orden.id[:8].upper()
    h_cliente = auth_headers_for(cliente)
    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert pagos["codigo"] == f"ORD-{numero}" and pagos["etapa"] == "Anticipo pendiente"
    carpeta_id = pagos["carpeta_id"]

    archivo = _archivo(db_session, cliente.id)
    comprobante = client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": archivo.id, "monto_cop": 6_000_000},
                              headers=h_cliente).json()
    assert client.post(f"/ordenes/{orden.id}/pagos/{comprobante['id']}/confirmar",
                       headers=auth_headers_for(dueño)).status_code == 200

    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=h_cliente).json()
    assert pagos["codigo"] == f"OP-{numero}" and pagos["etapa"] == "Anticipo pagado"
    # La misma carpeta, renombrada: no se crea otra con el código nuevo.
    assert pagos["carpeta_id"] == carpeta_id
    db_session.expire_all()
    assert db_session.get(Carpeta, carpeta_id).nombre == f"OP-{numero} · Termos de acero"
    detalle = client.get(f"/ordenes/{orden.id}", headers=h_cliente).json()
    assert detalle["codigo"] == f"OP-{numero}" and detalle["etapa"] == "Anticipo pagado"


def test_pagos_apagados_marcar_la_primera_etapa_la_vuelve_operacion(client, db_session, escenario, pagos_apagados):
    orden, _ = _orden_v2(db_session, escenario, HITOS_DOCUMENTO)
    assert _avanzar(client, db_session, orden, escenario["dueño"], "en_produccion").status_code == 200
    detalle = client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(escenario["cliente"])).json()
    assert detalle["codigo"] == f"OP-{orden.id[:8].upper()}" and detalle["etapa"] == "En producción"


def _cerrar_con_factura(client, db_session, orden, dueño, valor_cop):
    from utils.dias_habiles import ahora_colombia

    h_dueño = auth_headers_for(dueño)
    archivo = _archivo(db_session, dueño.id, "factura.pdf")
    assert client.post(f"/ordenes/{orden.id}/factura", json={"archivo_id": archivo.id}, headers=h_dueño).status_code == 201
    r = client.post(f"/ordenes/{orden.id}/cerrar", headers=h_dueño, json={
        "numero": "FE-1", "valor_cop": valor_cop, "fecha_emision": ahora_colombia().date().isoformat()})
    assert r.status_code == 200 and r.json()["estado"] == "cerrada", r.text


def test_sin_factura_no_se_cierra_y_al_cerrar_se_causa_el_ultimo_hito(client, db_session, escenario, pagos_apagados):
    from models.comision import FraccionComision

    orden, comision = _orden_v2(db_session, escenario, HITOS_DOCUMENTO)
    cliente, dueño = escenario["cliente"], escenario["dueño"]
    for etapa in ("en_produccion", "transito_internacional", "aduana_nacionalizacion", "bodega_local", "entregado"):
        assert _avanzar(client, db_session, orden, dueño, etapa).status_code == 200, etapa
    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=auth_headers_for(dueño)).json()
    assert pagos["etapa"] == "Entregado · por facturar" and pagos["requiere_factura"] is True
    assert pagos["estado_siguiente"] == "cerrada" and pagos["puede_subir_soporte"] is False

    # Con el recibido, un administrador sube la factura y cierra (tests/test_factura_orden.py).
    assert client.post(f"/ordenes/{orden.id}/recibido", headers=auth_headers_for(cliente)).status_code == 200
    _cerrar_con_factura(client, db_session, orden, dueño, 29_041_950)

    detalle = client.get(f"/ordenes/{orden.id}", headers=auth_headers_for(cliente)).json()
    assert detalle["estado"] == "cerrada" and detalle["etapa"] == "Cerrada"
    # Con los tres hitos causados, la comisión queda completa y exacta.
    db_session.expire_all()
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).all()
    assert len(fracciones) == 3
    assert sum(f.base_comision_cop for f in fracciones) == comision.base_comision_cop
    assert sum(f.iva_cop for f in fracciones) == comision.iva_total_cop


def test_orden_del_flujo_anterior_tampoco_se_cierra_sin_factura(client, db_session, escenario):
    orden, dueño = escenario["orden"], escenario["dueño"]
    orden.estado = EstadoOrden.entregado.value
    db_session.commit()
    h_dueño = auth_headers_for(dueño)
    r = client.put(f"/ordenes/{orden.id}/estado", json={"estado": "cerrada"}, headers=h_dueño)
    assert r.status_code == 409 and "factura" in r.json()["detail"]
    r = client.post(f"/ordenes/{orden.id}/recibido", headers=auth_headers_for(escenario["cliente"]))
    assert r.status_code == 200
    # Sin total en pesos, se guarda el valor de la factura sin compararlo.
    _cerrar_con_factura(client, db_session, orden, dueño, 7_000_000)


def test_la_empresa_registra_un_pago_recibido(client, db_session, escenario):
    """La operación no depende de que el comprador suba el comprobante."""
    from models.comision import FraccionComision

    orden, _ = _orden_v2(db_session, escenario, HITOS_DOCUMENTO)
    cliente, dueño, h_dueño = escenario["cliente"], escenario["dueño"], auth_headers_for(escenario["dueño"])
    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=h_dueño).json()
    assert pagos["puede_registrar"] is True and pagos["puede_subir"] is False and pagos["empresa"] == "Pagos SAS"
    datos = {"archivo_id": _archivo(db_session, dueño.id, "consignacion.pdf").id,
             "hito_pago_id": pagos["hito_pago_disponible_id"], "monto_cop": pagos["monto_hito_disponible_cop"]}
    ruta = f"/ordenes/{orden.id}/pagos/recibidos"
    # Ni el comprador ni un archivo ajeno.
    assert client.post(ruta, json=datos, headers=auth_headers_for(cliente)).status_code == 403
    ajeno = {**datos, "archivo_id": _archivo(db_session, cliente.id, "ajeno.pdf").id}
    assert client.post(ruta, json=ajeno, headers=h_dueño).status_code == 404

    r = client.post(ruta, json=datos, headers=h_dueño)
    assert r.status_code == 201, r.text
    assert r.json()["estado"] == "confirmado" and r.json()["registrado_por_empresa"] is True
    db_session.expire_all()
    # Igual que al confirmar el del comprador: causa la comisión y le avisa.
    assert db_session.query(FraccionComision).filter_by(comprobante_id=r.json()["id"]).count() == 1
    avisos = db_session.query(Notificacion).filter_by(usuario_id=cliente.id).all()
    assert any(n.titulo == "La empresa registró tu pago" for n in avisos)
    vista = client.get(f"/ordenes/{orden.id}/pagos", headers=auth_headers_for(cliente)).json()
    assert vista["comprobantes"][0]["registrado_por_empresa"] is True
    # No se registra dos veces el mismo pago.
    otra = {**datos, "archivo_id": _archivo(db_session, dueño.id, "otra.pdf").id}
    assert client.post(ruta, json=otra, headers=h_dueño).status_code == 409


def test_con_un_comprobante_por_revisar_la_empresa_no_registra_otro(client, db_session, escenario):
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    assert client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": _archivo(db_session, cliente.id).id},
                       headers=auth_headers_for(cliente)).status_code == 201
    r = client.post(f"/ordenes/{orden.id}/pagos/recibidos",
                    json={"archivo_id": _archivo(db_session, dueño.id).id}, headers=auth_headers_for(dueño))
    assert r.status_code == 409 and "confírmalo o recházalo" in r.json()["detail"]


def test_sin_calendario_se_puede_pagar_el_saldo(client, db_session, escenario):
    """OP-4E97596A: pagó $15 M de $29 M y decía «Pago completo» sin dónde subir el resto."""
    import json as _json

    orden, dueño = escenario["orden"], escenario["dueño"]
    h_dueño = auth_headers_for(dueño)
    orden.condiciones_adicionales = _json.dumps({
        "schema": "propuesta-v2", "formulario": {}, "condiciones": {},
        "totales": {"subtotal_cop": 29_042_100, "total_cop": 29_042_100}})
    orden.flujo_operativo_v2 = False
    db_session.commit()
    ruta = f"/ordenes/{orden.id}/pagos"

    def registrar(monto, nombre):
        return client.post(f"{ruta}/recibidos", headers=h_dueño, json={
            "archivo_id": _archivo(db_session, dueño.id, nombre).id, "monto_cop": monto})

    assert registrar(15_000_000, "uno.pdf").status_code == 201
    pagos = client.get(ruta, headers=h_dueño).json()
    assert pagos["estado_pago"]["texto"] == "Saldo pendiente" and pagos["saldo_pendiente_cop"] == 14_042_100
    assert pagos["puede_registrar"] is True
    assert registrar(20_000_000, "de-mas.pdf").status_code == 422
    assert registrar(14_042_100, "dos.pdf").status_code == 201
    pagos = client.get(ruta, headers=h_dueño).json()
    assert pagos["estado_pago"]["texto"] == "Pago completo" and pagos["puede_registrar"] is False


def test_el_saldo_no_se_fija_en_el_total(client, db_session, escenario):
    """Con un pago parcial confirmado, la pantalla pedía el total y el servidor lo rechazaba."""
    import json as _json

    orden, dueño, cliente = escenario["orden"], escenario["dueño"], escenario["cliente"]
    orden.condiciones_adicionales = _json.dumps({
        "schema": "propuesta-v2", "formulario": {}, "condiciones": {},
        "totales": {"subtotal_cop": 12_909_988, "total_cop": 12_909_988}})
    orden.flujo_operativo_v2 = True
    db_session.commit()
    ruta = f"/ordenes/{orden.id}/pagos"
    h_dueño = auth_headers_for(dueño)
    assert client.get(ruta, headers=h_dueño).json()["monto_hito_disponible_cop"] == 12_909_988

    db_session.add(ComprobantePagoOrden(
        orden_id=orden.id, archivo_id=_archivo(db_session, cliente.id, "parcial.pdf").id, subido_por=cliente.id,
        monto_cop=5_000_000, estado="confirmado"))
    db_session.commit()
    pagos = client.get(ruta, headers=h_dueño).json()
    assert pagos["monto_hito_disponible_cop"] is None and pagos["saldo_pendiente_cop"] == 7_909_988
    r = client.post(f"{ruta}/recibidos", headers=h_dueño, json={
        "archivo_id": _archivo(db_session, dueño.id, "saldo.pdf").id, "monto_cop": 7_909_988})
    assert r.status_code == 201, r.text


def test_un_solo_estado_de_pagos():
    from models.orden import HitoPagoOrden
    from services.pagos_orden import estado_pago

    anticipo = HitoPagoOrden(id="h1", numero=1, nombre="Anticipo")
    saldo = HitoPagoOrden(id="h2", numero=2, nombre="Saldo")
    hitos = [anticipo, saldo]

    def recibo(hito, estado):
        return ComprobantePagoOrden(hito_pago_id=hito.id, estado=estado)

    assert estado_pago(hitos, [])["texto"] == "Anticipo pendiente"
    assert estado_pago(hitos, [recibo(anticipo, "pendiente")])["texto"] == "Comprobante en revisión"
    assert estado_pago(hitos, [recibo(anticipo, "rechazado")])["texto"] == "Anticipo pendiente"
    assert estado_pago(hitos, [recibo(anticipo, "confirmado")])["texto"] == "Anticipo pagado · Saldo pendiente"
    completo = [recibo(anticipo, "confirmado"), recibo(saldo, "confirmado")]
    assert estado_pago(hitos, completo) == {"clave": "completo", "texto": "Pago completo"}
    # Sale de los números: con saldo por confirmar no dice «Pago completo».
    suelto = [ComprobantePagoOrden(estado="confirmado", monto_cop=15_000_000)]
    assert estado_pago([], suelto, saldo_cop=14_042_100) == {"clave": "saldo", "texto": "Saldo pendiente"}
    assert estado_pago([], suelto, saldo_cop=0)["texto"] == "Pago completo"
    assert estado_pago([], suelto, saldo_cop=None)["texto"] == "Comprobante confirmado"
    assert estado_pago([], [], obligatorios=False)["texto"] == "Pago opcional"
    assert estado_pago([], [])["texto"] == "Pago pendiente"


def test_el_soporte_de_una_etapa_avisa_en_la_app_sin_correo(client, db_session, escenario, monkeypatch):
    """Revisión 9 dic (45): un correo por etapa; el soporte solo avisa en la app."""
    import utils.email as correo
    from models.notificacion import Notificacion

    enviados = []
    monkeypatch.setattr(correo, "enviar_correo_notificacion",
                        lambda d, t, m="", e="", **kw: enviados.append(t) or True)
    orden, cliente, dueño = escenario["orden"], escenario["cliente"], escenario["dueño"]
    soporte = _archivo(db_session, dueño.id, "produccion.pdf")
    respuesta = client.post(f"/ordenes/{orden.id}/soportes", json={"archivo_id": soporte.id, "estado": "en_produccion"},
                            headers=auth_headers_for(dueño))
    assert respuesta.status_code == 201, respuesta.text
    titulos = [n.titulo for n in db_session.query(Notificacion).filter_by(usuario_id=cliente.id).all()]
    assert any(t.startswith("Nuevo soporte de operación") for t in titulos)
    assert not any(t.startswith("Nuevo soporte de operación") for t in enviados)
