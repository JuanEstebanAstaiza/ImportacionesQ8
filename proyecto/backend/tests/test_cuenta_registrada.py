"""Cuenta Registrada de la importadora (C6 Conexión): la única a la que se le paga.

- La registra la cuenta dueña; el número se guarda cifrado.
- Zarpi la verifica (al aprobar el alta o desde el admin); un cambio la deja
  otra vez por verificar y queda en la bitácora.
- El comprador de la operación la ve completa en los pagos; nadie más.
"""
from datetime import datetime
from uuid import uuid4

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.evento import Evento
from models.importador import CuentaRegistrada
from models.orden import EstadoOrden, Orden

CUENTA = {"banco": "Bancolombia", "tipo_cuenta": "ahorros", "titular": "Pagos SAS", "numero_cuenta": "123-456789-01"}


def _orden(db_session, empresa, comprador):
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=comprador.id, importador_id=empresa.id, modalidad="dirigida",
        pais_importacion="China", nombre_producto="Termos", descripcion_cliente="Termos de acero de 500 ml",
        linea_producto="Hogar", tipo_calidad="estandar", cantidad_minima=500, estado=EstadoCotizacion.orden_activa,
    )
    db_session.add(cotizacion)
    db_session.flush()
    orden = Orden(
        id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=empresa.id, solicitante_id=comprador.id,
        estado=EstadoOrden.cotizacion_aceptada.value, precio_acordado_usd=1750.0,
    )
    db_session.add(orden)
    db_session.commit()
    return orden


def test_la_cuenta_se_guarda_cifrada_y_se_verifica(client, db_session):
    empresa, dueño = crear_empresa_importadora(db_session)
    _, h_asesor = crear_usuario_con_token(db_session, rol="asesor", importador_id=empresa.id)
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    h_dueño = auth_headers_for(dueño)

    assert client.get("/importadores/cuenta-registrada", headers=h_dueño).json() is None
    # Solo la cuenta dueña registra la cuenta.
    assert client.put("/importadores/cuenta-registrada", json=CUENTA, headers=h_asesor).status_code == 403
    assert client.put("/importadores/cuenta-registrada", json={**CUENTA, "numero_cuenta": "12-34"},
                      headers=h_dueño).status_code == 422

    r = client.put("/importadores/cuenta-registrada", json=CUENTA, headers=h_dueño)
    assert r.status_code == 200, r.text
    assert r.json()["numero_cuenta"] == "12345678901" and r.json()["ultimos_digitos"] == "8901"
    assert r.json()["verificada"] is False
    guardada = db_session.query(CuentaRegistrada).filter(CuentaRegistrada.importador_id == empresa.id).one()
    assert "12345678901" not in guardada.numero_cifrado

    r = client.put(f"/admin/importadores/{empresa.id}/cuenta-registrada/verificar", headers=h_admin)
    assert r.status_code == 200 and r.json()["verificada"] is True

    # Guardar los mismos datos no la desverifica; cambiar el número sí, y queda en la bitácora.
    assert client.put("/importadores/cuenta-registrada", json=CUENTA, headers=h_dueño).json()["verificada"] is True
    r = client.put("/importadores/cuenta-registrada", json={**CUENTA, "numero_cuenta": "99887766"}, headers=h_dueño)
    assert r.json()["verificada"] is False and r.json()["ultimos_digitos"] == "7766"
    cambios = db_session.query(Evento).filter(
        Evento.importador_id == empresa.id, Evento.tipo == "cuenta_registrada_cambiada",
    ).all()
    assert len(cambios) == 2
    assert "99887766" not in str([e.datos for e in cambios])


def test_en_produccion_se_guarda_aunque_falte_la_clave_de_cifrado(client, db_session, monkeypatch):
    """16 dic 2026: en producción faltaba CLAVE_CIFRADO_DATOS y «Guardar cuenta» respondía 500."""
    from cryptography.fernet import Fernet
    from utils import cifrado

    _, dueño = crear_empresa_importadora(db_session)
    monkeypatch.setattr(cifrado.config, "APP_ENV", "production")
    monkeypatch.delenv("CLAVE_CIFRADO_DATOS", raising=False)
    cifrado._fernet.cache_clear()
    try:
        r = client.put("/importadores/cuenta-registrada", json=CUENTA, headers=auth_headers_for(dueño))
        assert r.status_code == 200, r.text
        # Poner la variable después no deja ilegible lo ya guardado; una mal escrita tampoco rompe.
        for clave in (Fernet.generate_key().decode(), "GENERAR"):
            monkeypatch.setenv("CLAVE_CIFRADO_DATOS", clave)
            cifrado._fernet.cache_clear()
            r = client.get("/importadores/cuenta-registrada", headers=auth_headers_for(dueño))
            assert r.json()["numero_cuenta"] == "12345678901"
            assert cifrado.descifrar(cifrado.cifrar("77")) == "77"
    finally:
        cifrado._fernet.cache_clear()


def test_el_numero_de_cuenta_solo_admite_digitos(client, db_session):
    _, dueño = crear_empresa_importadora(db_session)
    r = client.put("/importadores/cuenta-registrada", json={**CUENTA, "numero_cuenta": "ABC123456"},
                   headers=auth_headers_for(dueño))
    assert r.status_code == 422 and r.json()["detail"] == "El número de cuenta solo admite dígitos."


def test_el_comprador_de_la_operacion_ve_la_cuenta(client, db_session):
    empresa, dueño = crear_empresa_importadora(db_session)
    comprador, h_comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, h_otro = crear_usuario_con_token(db_session, rol="solicitante")
    orden = _orden(db_session, empresa, comprador)

    assert client.get(f"/ordenes/{orden.id}/pagos", headers=h_comprador).json()["cuenta_registrada"] is None
    client.put("/importadores/cuenta-registrada", json=CUENTA, headers=auth_headers_for(dueño))

    cuenta = client.get(f"/ordenes/{orden.id}/pagos", headers=h_comprador).json()["cuenta_registrada"]
    assert cuenta["numero_cuenta"] == "12345678901" and cuenta["titular"] == "Pagos SAS"
    assert cuenta["verificada"] is False
    assert client.get(f"/ordenes/{orden.id}/pagos", headers=h_otro).status_code in (403, 404)


def test_aprobar_el_alta_verifica_la_cuenta(client, db_session, monkeypatch):
    from services import altas_importadores

    empresa, dueño = crear_empresa_importadora(db_session)
    admin, _ = crear_usuario_con_token(db_session, rol="admin")
    client.put("/importadores/cuenta-registrada", json=CUENTA, headers=auth_headers_for(dueño))
    empresa.estado_expediente = "en_revision"
    db_session.commit()
    monkeypatch.setattr(altas_importadores, "construir_expediente",
                        lambda db, importador: {"faltantes": [], "documentos": [], "plazo_revision_hasta": None})

    altas_importadores.decidir_alta(db_session, importador_id=empresa.id, admin_id=admin.id,
                                    decision="aprobar", motivo=None)
    db_session.commit()
    cuenta = db_session.query(CuentaRegistrada).filter(CuentaRegistrada.importador_id == empresa.id).one()
    assert cuenta.verificada_en is not None and cuenta.verificada_por == admin.id
    assert cuenta.verificada_en <= datetime.utcnow()


def test_sin_cuenta_registrada_el_comprador_no_puede_pagar(client, db_session):
    empresa, _ = crear_empresa_importadora(db_session)
    comprador, h_comprador = crear_usuario_con_token(db_session, rol="solicitante")
    orden = _orden(db_session, empresa, comprador)
    pagos = client.get(f"/ordenes/{orden.id}/pagos", headers=h_comprador).json()
    assert pagos["cuenta_registrada"] is None
    assert pagos["puede_subir"] is False
    r = client.post(f"/ordenes/{orden.id}/pagos", json={"archivo_id": "x", "monto_cop": 1000}, headers=h_comprador)
    assert r.status_code == 409
    assert "Cuenta Registrada" in r.json()["detail"]
