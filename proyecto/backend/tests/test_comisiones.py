from datetime import datetime, timedelta
import json
from uuid import uuid4

from models.comision import ComisionOrden, EventoComision, FraccionComision
from models.documental import Archivo
from models.orden import ComprobantePagoOrden, EstadoComprobanteOrden, Orden
from conftest import crear_usuario_con_token
from services.comisiones import (
    calcular_comision,
    causar_fracciones_pago_confirmado,
    distribuir_fracciones_proporcionales,
    hay_deuda_vencida,
    registrar_objecion,
    registrar_comision_orden,
    resolver_objecion,
)
from services.formulario_propuesta import ESQUEMA
from utils.dias_habiles import fin_dias_habiles


def _orden(db, *, subtotal_cop=24_405_000, total_cop=100_000_000):
    orden = Orden(
        id=str(uuid4()),
        cotizacion_id=str(uuid4()),
        importador_id=str(uuid4()),
        solicitante_id=str(uuid4()),
        precio_acordado_usd=100.0,
        condiciones_adicionales=json.dumps({
            "schema": ESQUEMA,
            "totales": {"subtotal_cop": subtotal_cop, "total_cop": total_cop},
        }),
    )
    db.add(orden)
    db.flush()
    return orden


def test_comision_marginal_respeta_ejemplo_y_limites():
    assert calcular_comision(24_405_000)[0] == 1_132_150
    assert calcular_comision(20_000_000)[0] == 1_000_000
    assert calcular_comision(20_000_100)[0] == 1_000_003
    assert calcular_comision(100_000_000)[0] == 3_400_000
    assert calcular_comision(100_000_050)[0] == 3_400_001


def test_fracciones_30_40_30_suman_base_e_iva_completos():
    asignaciones = distribuir_fracciones_proporcionales(
        1_132_150,
        215_109,
        1_000,
        [300, 400, 300],
    )

    assert [base for base, _ in asignaciones] == [339_645, 452_860, 339_645]
    assert sum(base for base, _ in asignaciones) == 1_132_150
    assert sum(iva for _, iva in asignaciones) == 215_109


def test_comision_y_fracciones_son_idempotentes_y_solo_bloquean_por_vencidas(db_session):
    orden = _orden(db_session)
    actor_id = str(uuid4())

    comision = registrar_comision_orden(db_session, orden, actor_id)
    repetida = registrar_comision_orden(db_session, orden, actor_id)
    assert repetida.id == comision.id
    assert db_session.query(ComisionOrden).filter_by(orden_id=orden.id).count() == 1

    inicio = datetime(2026, 1, 5, 12, 0)
    comprobantes = []
    for indice, monto in enumerate((30_000_000, 40_000_000, 30_000_000)):
        comprobante = ComprobantePagoOrden(
            id=str(uuid4()),
            orden_id=orden.id,
            archivo_id=str(uuid4()),
            subido_por=str(uuid4()),
            monto_cop=monto,
            estado=EstadoComprobanteOrden.confirmado.value,
            revisado_por=actor_id,
            revisado_en=inicio + timedelta(days=indice),
        )
        db_session.add(comprobante)
        db_session.flush()
        comprobantes.append(comprobante)
        causar_fracciones_pago_confirmado(db_session, orden, comprobante, actor_id)

    causar_fracciones_pago_confirmado(db_session, orden, comprobantes[-1], actor_id)
    fracciones = db_session.query(FraccionComision).filter_by(comision_id=comision.id).all()
    fraccion_inicial = db_session.query(FraccionComision).filter_by(
        comprobante_id=comprobantes[0].id,
    ).one()
    assert len(fracciones) == 3
    assert sum(fraccion.base_comision_cop for fraccion in fracciones) == 1_132_150
    assert sum(fraccion.iva_cop for fraccion in fracciones) == 215_109
    assert fraccion_inicial.vence_en == fin_dias_habiles(inicio, 2)
    # La sesión no hace autoflush: el evento de la última fracción sigue pendiente
    # hasta el commit del endpoint, así que se escribe antes de contar.
    db_session.flush()
    assert db_session.query(EventoComision).filter_by(tipo="fraccion_causada").count() == 3

    ahora = inicio + timedelta(days=2)
    fraccion_inicial.vence_en = ahora - timedelta(seconds=1)
    db_session.flush()
    assert hay_deuda_vencida(db_session, orden.importador_id, ahora)
    soporte = Archivo(
        id=str(uuid4()),
        owner_user_id=actor_id,
        nombre="soporte.pdf",
        extension="pdf",
        mime_type="application/pdf",
        tipo_recurso="comprobante",
    )
    db_session.add(soporte)
    db_session.flush()
    objecion = registrar_objecion(
        db_session,
        fraccion_inicial,
        actor_user_id=actor_id,
        motivo="Revisar el valor registrado.",
        soporte=soporte,
    )
    assert objecion.estado == "pendiente"
    assert hay_deuda_vencida(db_session, orden.importador_id, ahora)

    resolver_objecion(
        db_session,
        objecion,
        actor_user_id=actor_id,
        resolucion="El soporte fue revisado.",
    )
    assert objecion.estado == "resuelta"
    assert hay_deuda_vencida(db_session, orden.importador_id, ahora)

    fraccion_inicial.estado = "pagada"
    db_session.flush()
    assert not hay_deuda_vencida(db_session, orden.importador_id, ahora)


def test_toggle_gratuidad_comisiones_omite_solo_cargos_nuevos(client, db_session):
    admin_user, admin = crear_usuario_con_token(db_session, rol="admin")
    orden = _orden(db_session)

    r = client.put("/admin/modulos", json={"gratuidad_comisiones": True}, headers=admin)
    assert r.status_code == 200 and r.json()["gratuidad_comisiones"]["activo"] is True
    assert registrar_comision_orden(db_session, orden, admin_user.id) is None
    assert db_session.query(ComisionOrden).filter_by(orden_id=orden.id).count() == 0

    r = client.put("/admin/modulos", json={"gratuidad_comisiones": False}, headers=admin)
    assert r.status_code == 200 and r.json()["gratuidad_comisiones"]["activo"] is False
    comision = registrar_comision_orden(db_session, orden, admin_user.id)
    assert comision is not None

    assert client.put("/admin/modulos", json={"gratuidad_comisiones": True}, headers=admin).status_code == 200
    assert registrar_comision_orden(db_session, orden, admin_user.id).id == comision.id
    assert db_session.query(ComisionOrden).filter_by(orden_id=orden.id).count() == 1


# ── Configuración editable desde Admin › Comisiones ─────────────────────────

def test_sin_configuracion_rigen_los_tramos_del_anexo(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    r = client.get("/comisiones/admin/configuracion", headers=admin)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["tramos"] == [
        {"hasta_cop": 20_000_000, "tasa_pct": 5},
        {"hasta_cop": 100_000_000, "tasa_pct": 3},
        {"hasta_cop": None, "tasa_pct": 2},
    ]
    assert cuerpo["iva_pct"] == 19
    assert {a["clave"] for a in cuerpo["accesos_rapidos"]} >= {"anexo_1_3", "plano_3", "plano_5"}
    assert cuerpo["historial"] == []
    # Las etiquetas del detalle no cambian con los tramos por defecto.
    _, detalle = calcular_comision(24_405_000)
    assert [t["tramo"] for t in detalle] == ["hasta_20_millones", "entre_20_y_100_millones", "excedente_100_millones"]


def test_el_ejemplo_del_documento_en_el_simulador(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    r = client.post("/comisiones/admin/simular", json={"subtotal_cop": 24_405_000}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["base_comision_cop"] == 1_132_150
    assert r.json()["iva_total_cop"] == 215_109
    assert r.json()["total_cop"] == 1_347_259
    # Simular con otros tramos no guarda nada.
    r = client.post("/comisiones/admin/simular", json={
        "subtotal_cop": 10_000_000, "tramos": [{"hasta_cop": None, "tasa_pct": 2.5}]}, headers=admin)
    assert r.json()["base_comision_cop"] == 250_000
    assert client.get("/comisiones/admin/configuracion", headers=admin).json()["historial"] == []


def test_el_admin_cambia_los_tramos_y_lo_causado_no_cambia(client, db_session):
    admin_user, admin = crear_usuario_con_token(db_session, rol="admin")
    antes = registrar_comision_orden(db_session, _orden(db_session), admin_user.id)
    assert antes.base_comision_cop == 1_132_150

    r = client.put("/comisiones/admin/configuracion", json={
        "tramos": [{"hasta_cop": None, "tasa_pct": 3}], "iva_pct": 19, "nota": "Acuerdo de lanzamiento",
    }, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["tramos"] == [{"hasta_cop": None, "tasa_pct": 3}]
    cambio, = r.json()["historial"]
    assert cambio["usuario_id"] == str(admin_user.id) and cambio["nota"] == "Acuerdo de lanzamiento"
    assert cambio["tramos_anteriores"][0] == {"hasta_cop": 20_000_000, "tasa_pct": 5}

    despues = registrar_comision_orden(db_session, _orden(db_session), admin_user.id)
    assert despues.base_comision_cop == 732_150  # 3 % de 24.405.000
    assert json.loads(despues.calculo_detalle) == [{
        "tramo": "todo_el_valor", "desde_cop": 0, "hasta_cop": None,
        "base_cop": 24_405_000, "tasa_pct": 3, "comision_cop": 732_150,
    }]
    db_session.refresh(antes)
    assert antes.base_comision_cop == 1_132_150
    assert json.loads(antes.calculo_detalle)[0]["tasa_pct"] == 5


def test_el_iva_configurado_queda_fijo_en_la_comision(client, db_session):
    admin_user, admin = crear_usuario_con_token(db_session, rol="admin")
    r = client.put("/comisiones/admin/configuracion", json={
        "tramos": [{"hasta_cop": None, "tasa_pct": 5}], "iva_pct": 0}, headers=admin)
    assert r.status_code == 200, r.text
    comision = registrar_comision_orden(db_session, _orden(db_session, subtotal_cop=10_000_000), admin_user.id)
    assert comision.base_comision_cop == 500_000
    assert comision.iva_total_cop == 0 and float(comision.iva_porcentaje) == 0


def test_tramos_invalidos_y_permisos(client, db_session):
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    _, importador = crear_usuario_con_token(db_session, rol="importador")
    desordenados = {"tramos": [{"hasta_cop": 50_000_000, "tasa_pct": 5}, {"hasta_cop": 10_000_000, "tasa_pct": 3},
                               {"hasta_cop": None, "tasa_pct": 2}], "iva_pct": 19}
    assert client.put("/comisiones/admin/configuracion", json=desordenados, headers=admin).status_code == 400
    con_tope_final = {"tramos": [{"hasta_cop": 10_000_000, "tasa_pct": 5}], "iva_pct": 19}
    assert client.put("/comisiones/admin/configuracion", json=con_tope_final, headers=admin).status_code == 400
    tasa_alta = {"tramos": [{"hasta_cop": None, "tasa_pct": 80}], "iva_pct": 19}
    assert client.put("/comisiones/admin/configuracion", json=tasa_alta, headers=admin).status_code == 422
    valido = {"tramos": [{"hasta_cop": None, "tasa_pct": 3}], "iva_pct": 19}
    assert client.put("/comisiones/admin/configuracion", json=valido, headers=importador).status_code == 403
    assert client.get("/comisiones/admin/configuracion", headers=importador).status_code == 403
    assert client.get("/comisiones/admin/configuracion", headers=admin).json()["historial"] == []


def test_la_importadora_ve_como_pagar_y_envia_el_comprobante(client, db_session):
    from conftest import auth_headers_for, crear_empresa_importadora
    from models.notificacion import Notificacion

    empresa, dueño = crear_empresa_importadora(db_session, nombre_empresa="Comisiones SAS")
    admin, h_admin = crear_usuario_con_token(db_session, rol="admin")
    h_dueño = auth_headers_for(dueño)

    # Sin cuenta configurada la importadora lo sabe; el comprador no la ve.
    assert client.get("/comisiones/cuenta-pago", headers=h_dueño).json() == {"cuenta": None}
    _, h_comprador = crear_usuario_con_token(db_session, rol="solicitante")
    assert client.get("/comisiones/cuenta-pago", headers=h_comprador).status_code == 403

    cuenta = {"banco": "Bancolombia", "tipo_cuenta": "corriente", "titular": "Zarpi SAS",
              "numero_cuenta": "123-45678-90", "nit": "901.000.000-1"}
    assert client.put("/comisiones/admin/cuenta-pago", json=cuenta, headers=h_dueño).status_code == 403
    r = client.put("/comisiones/admin/cuenta-pago", json=cuenta, headers=h_admin)
    assert r.status_code == 200, r.text
    assert client.get("/comisiones/cuenta-pago", headers=h_dueño).json()["cuenta"]["numero_cuenta"] == "1234567890"

    orden = _orden(db_session)
    orden.importador_id = empresa.id
    comision = registrar_comision_orden(db_session, orden, admin.id)
    comprobante = ComprobantePagoOrden(
        id=str(uuid4()), orden_id=orden.id, archivo_id=str(uuid4()), subido_por=str(uuid4()),
        monto_cop=50_000_000, estado=EstadoComprobanteOrden.confirmado.value, revisado_en=datetime.utcnow(),
    )
    db_session.add(comprobante)
    db_session.flush()
    causar_fracciones_pago_confirmado(db_session, orden, comprobante, admin.id)
    soporte = Archivo(id=str(uuid4()), owner_user_id=dueño.id, nombre="transferencia.pdf", extension="pdf",
                      mime_type="application/pdf", tipo_recurso="comprobante")
    db_session.add(soporte)
    db_session.commit()
    fraccion = db_session.query(FraccionComision).filter_by(comision_id=comision.id).one()

    r = client.post(f"/comisiones/fracciones/{fraccion.id}/comprobante", json={"archivo_id": soporte.id}, headers=h_dueño)
    assert r.status_code == 201, r.text
    assert r.json()["referencia"] == f"COM-{fraccion.id[:8].upper()}"
    assert db_session.query(Notificacion).filter(Notificacion.usuario_id == admin.id,
                                                 Notificacion.titulo.like("Comprobante de comisión%")).count() == 1

    fila = client.get("/comisiones/admin", headers=h_admin).json()[0]["fracciones"][0]
    assert fila["referencia"] == f"COM-{fraccion.id[:8].upper()}"
    assert fila["comprobante_enviado"]["archivo"]["id"] == soporte.id


def _comision_que_vence(db_session, importador_id, dias, total_cop=611_993):
    orden = _orden(db_session)
    orden.importador_id = importador_id
    comision = ComisionOrden(
        id=str(uuid4()), orden_id=orden.id, importador_id=importador_id, subtotal_cop=10_000_000,
        base_comision_cop=514_280, calculo_detalle="[]", iva_porcentaje=19, iva_total_cop=97_713,
        total_cop=total_cop, factura_estado="pendiente_revision_juridica", fecha_causacion=datetime.utcnow())
    db_session.add(comision)
    db_session.flush()
    fraccion = FraccionComision(
        id=str(uuid4()), comision_id=comision.id, monto_recaudado_cop=1, base_comision_cop=514_280, iva_cop=97_713,
        total_cop=total_cop, vence_en=datetime.utcnow() + timedelta(days=dias), estado="pendiente",
        factura_estado="pendiente_revision_juridica", fecha_creacion=datetime.utcnow())
    db_session.add(fraccion)
    db_session.commit()
    return fraccion


def test_el_bloqueo_por_comision_vencida_dice_cuanto_y_desde_cuando(client, db_session):
    from conftest import auth_headers_for, crear_empresa_importadora
    from services.comisiones import bloqueo_por_deuda

    empresa, dueño = crear_empresa_importadora(db_session)
    h = auth_headers_for(dueño)
    assert client.get("/comisiones/aviso", headers=h).json() == {"aviso": None}
    assert bloqueo_por_deuda(db_session, empresa.id) is None

    # Por vencer: avisa en el panel y no bloquea.
    fraccion = _comision_que_vence(db_session, empresa.id, dias=2)
    aviso = client.get("/comisiones/aviso", headers=h).json()["aviso"]
    assert aviso["vencida"] is False and aviso["total_cop"] == 611_993
    assert bloqueo_por_deuda(db_session, empresa.id) is None

    fraccion.vence_en = datetime(2025, 12, 12, 4, 59, 59)  # fin del 11 dic en Colombia
    db_session.commit()
    bloqueo = bloqueo_por_deuda(db_session, empresa.id)
    assert bloqueo["codigo"] == "comision_vencida"
    assert bloqueo["message"] == ("Tienes una comisión vencida de $611.993 (vencía el 11 dic). "
                                  "Cuando registres el pago, podrás confirmar esta propuesta.")
    assert client.get("/comisiones/aviso", headers=h).json()["aviso"]["vencida"] is True


def test_el_admin_publica_la_cuenta_y_el_link_de_epayco(client, db_session):
    from conftest import auth_headers_for, crear_empresa_importadora

    _, admin = crear_usuario_con_token(db_session, rol="admin")
    _, dueño = crear_empresa_importadora(db_session)
    cuenta = {"banco": "Banco", "tipo_cuenta": "ahorros", "titular": "ZARPI SAS", "numero_cuenta": "000000"}
    ruta = "/comisiones/admin/cuenta-pago"
    for malo in ("http://payco.link/123", "https://payco.link.otro.com/123", "javascript:alert(1)"):
        assert client.put(ruta, json={**cuenta, "link_epayco": malo}, headers=admin).status_code == 422, malo
    r = client.put(ruta, json={**cuenta, "link_epayco": "https://payco.link/123"}, headers=admin)
    assert r.status_code == 200, r.text
    visto = client.get("/comisiones/cuenta-pago", headers=auth_headers_for(dueño)).json()["cuenta"]
    assert visto["link_epayco"] == "https://payco.link/123"
