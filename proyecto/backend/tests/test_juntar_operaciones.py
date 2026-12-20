"""Juntar operaciones (bloque 1, punto 7, fase 6).

La importadora propone juntar operaciones aceptadas del mismo comprador antes
del anticipo; el comprador confirma. Queda una operación con la suma de las
líneas, un anticipo y una comisión; las demás quedan enlazadas a ella.
"""
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_usuario_con_token
from models.comision import ComisionOrden
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.orden import EstadoOrden, HitoPagoOrden, Orden, UnionOperacion
from models.propuesta import Propuesta
from services import formulario_propuesta as fp
from services import juntar_operaciones as juntar
from services.pagos_orden import codigo
from tests.test_formulario_propuesta import escenario  # noqa: F401 (fixture)
from tests.test_propuesta_en_bodega import BOTELLA, _enviar, _fotos, formato_unico, limpiar  # noqa: F401
from tests.test_varias_referencias import BOTELLA_500, EXTRAS, TAPA

TOTAL_BOTELLA = 14_899 * 650  # BOTELLA: 650 u a $14.899 con IVA
TOTAL_B500 = 10_900 * 400


def _otra_solicitud(db, cotizacion, nombre, **cambios):
    otra = Cotizacion(
        id=str(uuid4()), solicitante_id=cambios.pop("solicitante_id", cotizacion.solicitante_id),
        importador_id=cotizacion.importador_id, modalidad="dirigida", pais_importacion="China",
        nombre_producto=nombre, descripcion_cliente=f"{nombre} para el kit de regalo", linea_producto="Textiles",
        tipo_calidad="estandar", cantidad_minima=650, incoterm="DDP", estado=EstadoCotizacion.dirigida,
        campos_personalizados_valores={"_ciudad_entrega": "Medellín"}, **cambios,
    )
    db.add(otra)
    db.commit()
    return otra


def _operacion(client, db, dueño, cliente, cotizacion, **formulario) -> Orden:
    r = _enviar(client, dueño, cotizacion, {**BOTELLA, "caja_peso_kg": 18, "fotos": _fotos(db, dueño), **formulario})
    assert r.status_code == 201, r.text
    ruta = f"/propuestas/{r.json()['id']}/pre-aceptar"
    assert client.post(ruta, headers=auth_headers_for(cliente), json={"aceptar": True}).status_code == 200
    assert client.post(ruta, headers=auth_headers_for(dueño), json={"aceptar": True}).status_code == 200
    return db.query(Orden).filter_by(cotizacion_id=cotizacion.id).one()


@pytest.fixture
def dos_operaciones(client, db_session, escenario):
    importador, dueño, asesor, cliente, cotizacion = escenario
    cotizacion.referencias_extra = EXTRAS
    db_session.commit()
    # La primera trae la botella de 1 L y la de 500 ml (la tapa no la trabaja); la segunda, otra botella.
    a = _operacion(client, db_session, dueño, cliente, cotizacion, referencias=[BOTELLA_500, TAPA])
    b = _operacion(client, db_session, dueño, cliente, _otra_solicitud(db_session, cotizacion, "Botella ámbar"))
    return dueño, asesor, cliente, a, b


def test_el_comprador_confirma_y_queda_una_operacion(client, db_session, dos_operaciones):
    dueño, _, cliente, a, b = dos_operaciones
    r = client.post("/ordenes/juntar", headers=auth_headers_for(dueño), json={"orden_ids": [str(b.id), str(a.id)]})
    assert r.status_code == 201, r.text
    union = r.json()
    # La base es la más antigua, aunque llegue segunda.
    assert union["orden_base_id"] == str(a.id) and union["estado"] == "pendiente"
    previa = union["vista_previa"]
    assert previa["total_cop"] == TOTAL_BOTELLA + TOTAL_B500 + TOTAL_BOTELLA
    assert [l["nombre"] for l in previa["lineas"]] == ["Perfume veneno FA", "Botella 500 ml", "Botella ámbar"]

    # El comprador la ve y la confirma.
    pendientes = client.get("/ordenes/juntar/pendientes", headers=auth_headers_for(cliente)).json()
    assert [p["id"] for p in pendientes] == [union["id"]]
    r = client.post(f"/ordenes/juntar/{union['id']}/confirmar", headers=auth_headers_for(cliente))
    assert r.status_code == 200, r.text
    assert r.json()["orden_id"] == str(a.id) and r.json()["estado"] == "confirmada"

    db_session.expire_all()
    a, b = db_session.get(Orden, a.id), db_session.get(Orden, b.id)
    datos = fp.leer(a.condiciones_adicionales)
    # Cada línea conserva su precio exacto: el total es la suma de las operaciones.
    assert datos["totales"]["total_cop"] == TOTAL_BOTELLA * 2 + TOTAL_B500
    assert [r["nombre"] for r in datos["formulario"]["referencias"]] == ["Botella 500 ml", "Botella ámbar"]
    assert datos["empaque"]["cajas"] == 7 + 4 + 7  # 650 u en cajas de 100, 400 u de la de 500 ml, 650 u
    hitos = db_session.query(HitoPagoOrden).filter_by(orden_id=a.id).all()
    assert sum(h.monto_cop for h in hitos) == datos["totales"]["total_cop"]
    # La otra queda cancelada y enlazada; su solicitud se ve desde la que quedó.
    assert (b.estado, b.unida_a_orden_id) == (EstadoOrden.cancelada.value, str(a.id))
    unidas = client.get(f"/ordenes/juntar/de/{a.id}", headers=auth_headers_for(cliente)).json()
    assert [u["cotizacion_codigo"] for u in unidas] == [juntar.codigo_solicitud(b.cotizacion_id)]
    assert client.get(f"/ordenes/{b.id}", headers=auth_headers_for(cliente)).json()["unida_a_orden_id"] == str(a.id)
    # Una sola comisión, sobre la suma.
    comision = db_session.query(ComisionOrden).filter_by(orden_id=a.id).first()
    if comision is not None:
        assert comision.subtotal_cop == datos["totales"]["subtotal_cop"]
    # Ya no está pendiente.
    assert client.post(f"/ordenes/juntar/{union['id']}/confirmar", headers=auth_headers_for(cliente)).status_code == 409


def test_solo_se_juntan_sin_anticipo_y_del_mismo_comprador(client, db_session, dos_operaciones, escenario):
    dueño, asesor, cliente, a, b = dos_operaciones
    h = auth_headers_for(dueño)
    # Una sola, o de otro comprador.
    assert client.post("/ordenes/juntar", headers=h, json={"orden_ids": [str(a.id)]}).status_code == 422
    otro = crear_usuario_con_token(db_session, rol="solicitante")[0]
    c = _operacion(client, db_session, dueño, otro,
                   _otra_solicitud(db_session, a.cotizacion, "Vasos", solicitante_id=otro.id))
    r = client.post("/ordenes/juntar", headers=h, json={"orden_ids": [str(a.id), str(c.id)]})
    assert r.status_code == 409 and r.json()["detail"] == juntar.MENSAJE_OTRO_COMPRADOR
    # Quien no puede aceptar cambios de precio no la propone.
    assert client.post("/ordenes/juntar", headers=auth_headers_for(asesor),
                       json={"orden_ids": [str(a.id), str(b.id)]}).status_code == 403
    # Con el anticipo pagado: dice cuál y por qué.
    b.estado = EstadoOrden.en_produccion.value
    db_session.commit()
    r = client.post("/ordenes/juntar", headers=h, json={"orden_ids": [str(a.id), str(b.id)]})
    assert r.status_code == 409
    assert r.json()["detail"] == f"{codigo(b)} ya tiene el anticipo pagado. Solo se juntan propuestas sin anticipo."
    grupos = client.get("/ordenes/juntar/candidatas", headers=h).json()["grupos"]
    assert {g["solicitante_id"] for g in grupos} == {str(cliente.id), str(otro.id)}


def test_si_el_anticipo_llega_antes_de_confirmar_no_se_juntan(client, db_session, dos_operaciones):
    dueño, _, cliente, a, b = dos_operaciones
    union = client.post("/ordenes/juntar", headers=auth_headers_for(dueño),
                        json={"orden_ids": [str(a.id), str(b.id)]}).json()
    # Mientras está pendiente, no entra en otra propuesta.
    r = client.post("/ordenes/juntar", headers=auth_headers_for(dueño), json={"orden_ids": [str(a.id), str(b.id)]})
    assert r.status_code == 409 and r.json()["detail"] == juntar.MENSAJE_EN_OTRA.format(codigo=codigo(a))
    a.estado = EstadoOrden.en_produccion.value
    db_session.commit()
    r = client.post(f"/ordenes/juntar/{union['id']}/confirmar", headers=auth_headers_for(cliente))
    assert r.status_code == 409 and "anticipo pagado" in r.json()["detail"]
    db_session.expire_all()
    assert db_session.get(Orden, b.id).estado == EstadoOrden.cotizacion_aceptada.value


def test_el_comprador_dice_que_no_o_la_importadora_la_retira(client, db_session, dos_operaciones):
    dueño, _, cliente, a, b = dos_operaciones
    cuerpo = {"orden_ids": [str(a.id), str(b.id)]}
    union = client.post("/ordenes/juntar", headers=auth_headers_for(dueño), json=cuerpo).json()
    # Otro comprador no la ve.
    _, ajeno = crear_usuario_con_token(db_session, rol="solicitante")
    assert client.post(f"/ordenes/juntar/{union['id']}/confirmar", headers=ajeno).status_code == 404
    r = client.post(f"/ordenes/juntar/{union['id']}/rechazar", headers=auth_headers_for(cliente),
                    json={"motivo": "Prefiero pagarlas por separado"})
    assert r.status_code == 200 and r.json()["estado"] == "rechazada"
    # Se puede volver a proponer, y la importadora la puede retirar.
    otra = client.post("/ordenes/juntar", headers=auth_headers_for(dueño), json=cuerpo).json()
    r = client.post(f"/ordenes/juntar/{otra['id']}/retirar", headers=auth_headers_for(dueño))
    assert r.status_code == 200 and r.json()["estado"] == "retirada"
    assert client.get("/ordenes/juntar/pendientes", headers=auth_headers_for(cliente)).json() == []
    assert db_session.query(UnionOperacion).filter_by(orden_base_id=str(a.id)).count() == 2
    db_session.expire_all()
    assert {db_session.get(Orden, a.id).estado, db_session.get(Orden, b.id).estado} == {
        EstadoOrden.cotizacion_aceptada.value}
