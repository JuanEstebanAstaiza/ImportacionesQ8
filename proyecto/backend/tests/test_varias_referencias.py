"""Varias referencias en una sola operación (bloque 1, punto 7).

La solicitud trae hasta 10 referencias; la propuesta cotiza cada una o la marca
«No la trabajo»; el total, el volumen y el anticipo son la suma de las cotizadas.
"""
import pytest

from conftest import auth_headers_for, crear_usuario_con_token
from models.cotizacion import Cotizacion
from models.orden import HitoPagoOrden, Orden
from models.propuesta import Propuesta
from schemas.cotizacion import CotizacionCreate, MENSAJE_REFERENCIAS, MENSAJE_REFERENCIAS_PRESUPUESTO
from services import formulario_propuesta as fp
from tests.test_formulario_propuesta import escenario  # noqa: F401 (fixture)
from tests.test_propuesta_en_bodega import BOTELLA, _enviar, _fotos, formato_unico, limpiar  # noqa: F401

# El ejemplo del artefacto: botella de 1 L (la de siempre, 650 u a $14.899), botella de
# 500 ml (400 u a $10.900 con IVA) y la tapa, que esta importadora no trabaja.
BOTELLA_500 = {"ref_id": "b500", "cantidad": 400, "precio_unidad": 9_160, "unidades_por_caja": 100,
               "caja_largo_cm": 50, "caja_ancho_cm": 40, "caja_alto_cm": 30, "caja_peso_kg": 12}
TAPA = {"ref_id": "tapa", "no_la_trabajo": True, "motivo": "No tenemos proveedor de bambú"}
EXTRAS = [
    {"id": "b500", "nombre": "Botella 500 ml", "cantidad": 400, "fotos": ["https://x.co/b.jpg"]},
    {"id": "tapa", "nombre": "Tapa de bambú", "cantidad": 300, "enlace": "https://x.co/tapa"},
]


def _solicitud(**cambios):
    base = dict(
        pais_importacion="China", nombre_producto="Botella de vidrio 1 L", descripcion_cliente="Botella de vidrio con tapa",
        linea_producto="Hogar", tipo_calidad="estandar", fotos_producto=["https://x.co/a.jpg"], modalidad="abierta",
        cantidad_minima=650,
    )
    return CotizacionCreate(**{**base, **cambios})


def _con_referencias(**cambios):
    return {**BOTELLA, "caja_peso_kg": 18, "referencias": [BOTELLA_500, TAPA], **cambios}


# ---------- la solicitud ----------

def test_la_solicitud_trae_hasta_diez_referencias():
    limpias = _solicitud(referencias_extra=EXTRAS).referencias_limpias()
    assert [(r["id"], r["nombre"], r["cantidad"]) for r in limpias] == [
        ("b500", "Botella 500 ml", 400), ("tapa", "Tapa de bambú", 300)]
    # Sin id, el servidor le pone uno.
    sin_id = _solicitud(referencias_extra=[{**EXTRAS[0], "id": None}]).referencias_limpias()
    assert len(sin_id[0]["id"]) == 8
    nueve = [{**EXTRAS[0], "id": f"r{i}"} for i in range(9)]
    assert len(_solicitud(referencias_extra=nueve).referencias_limpias()) == 9
    for cambios, mensaje in [
        ({"referencias_extra": [*nueve, EXTRAS[1]]}, MENSAJE_REFERENCIAS),
        ({"referencias_extra": [{**EXTRAS[0], "nombre": "  "}]}, "Escribe qué producto es"),
        ({"referencias_extra": [{**EXTRAS[0], "fotos": []}]}, "Muestra cada referencia"),
        ({"referencias_extra": [{**EXTRAS[0], "cantidad": 2.5}]}, "Indica una cantidad mayor a cero"),
        ({"referencias_extra": [{**EXTRAS[0], "cantidad": None}]}, "Indica una cantidad mayor a cero"),
        ({"referencias_extra": EXTRAS, "modo_cantidad": "presupuesto", "cantidad_minima": None,
          "presupuesto_min_cop": 1_000_000, "presupuesto_max_cop": 2_000_000}, MENSAJE_REFERENCIAS_PRESUPUESTO),
    ]:
        with pytest.raises(ValueError, match=mensaje):
            _solicitud(**cambios).referencias_limpias()


def test_una_solicitud_con_varias_referencias_se_guarda(client, db_session):
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    r = client.post("/cotizaciones", headers=comprador, json={
        "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Botella de vidrio 1 L",
        "descripcion_cliente": "Botella de vidrio con tapa de bambú", "linea_producto": "Hogar",
        "tipo_calidad": "estandar", "cantidad_minima": 650, "fotos_producto": ["https://x.co/a.jpg"],
        "referencias_extra": EXTRAS,
    })
    assert r.status_code == 201, r.text
    c = db_session.query(Cotizacion).filter_by(id=r.json()["id"]).one()
    assert [x["nombre"] for x in c.referencias_extra] == ["Botella 500 ml", "Tapa de bambú"]
    assert [x["id"] for x in r.json()["referencias_extra"]] == ["b500", "tapa"]
    once = [{**EXTRAS[0], "id": f"r{i}"} for i in range(10)]
    r = client.post("/cotizaciones", headers=comprador, json={
        "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Botella",
        "descripcion_cliente": "Botella de vidrio con tapa", "linea_producto": "Hogar", "tipo_calidad": "estandar",
        "cantidad_minima": 650, "fotos_producto": ["https://x.co/a.jpg"], "referencias_extra": once,
    })
    assert r.status_code == 422 and r.json()["detail"] == MENSAJE_REFERENCIAS


# ---------- la propuesta ----------

def test_el_total_es_la_suma_de_las_referencias_cotizadas():
    f = fp.FormularioPropuesta(**_con_referencias())
    t = fp.calcular(f)
    assert t["principal_total_cop"] == 14_899 * 650
    assert [(r["ref_id"], r["unitario_cop"], r["total_cop"]) for r in t["referencias"]] == [("b500", 10_900, 4_360_000)]
    assert t["total_cop"] == 14_899 * 650 + 4_360_000
    assert t["subtotal_cop"] + t["iva_cop"] == t["total_cop"]
    # La tapa no se cotiza y su motivo se conserva.
    assert f.referencias[1].motivo == "No tenemos proveedor de bambú" and f.referencias[1].precio_unidad is None
    e = fp.calcular_empaque(f)
    assert (e["cajas"], e["m3_total"], e["peso_total_kg"]) == (7 + 4, 0.76 + 0.24, 126 + 48)
    assert e["referencias"] == [{"ref_id": "b500", "cajas": 4, "m3_por_caja": 0.06, "m3_total": 0.24,
                                 "peso_total_kg": 48}]


def test_cada_referencia_se_completa_antes_de_enviar():
    for referencia, mensaje in [
        ({**TAPA, "motivo": ""}, fp.MENSAJE_REF_MOTIVO),
        ({**BOTELLA_500, "precio_unidad": None}, fp.MENSAJE_REF_PRECIO),
        ({**BOTELLA_500, "caja_alto_cm": None}, fp.MENSAJE_REF_EMPAQUE),
    ]:
        f = fp.FormularioPropuesta(**_con_referencias(referencias=[referencia], fotos=[]))
        datos = {**f.model_dump(), "fotos": ["x"] * 3}
        assert fp.falta_para_enviar(datos) == mensaje
    with pytest.raises(ValueError, match="no se ofrecen escalones"):
        fp.FormularioPropuesta(**_con_referencias(escalones=[{"cantidad": 650}, {"cantidad": 800, "precio_unidad": 1}]))


@pytest.fixture()
def con_referencias(db_session, escenario):
    importador, dueño, asesor, cliente, cotizacion = escenario
    cotizacion.cantidad_minima = 650
    cotizacion.referencias_extra = EXTRAS
    db_session.commit()
    return importador, dueño, asesor, cliente, cotizacion


def test_la_propuesta_cotiza_las_referencias_de_la_solicitud(client, db_session, con_referencias):
    _, dueño, _, _, cotizacion = con_referencias
    fotos = _fotos(db_session, dueño)
    # Falta una referencia, o sobra una que la solicitud no tiene.
    for referencias in ([BOTELLA_500], [BOTELLA_500, TAPA, {**TAPA, "ref_id": "otra"}]):
        r = _enviar(client, dueño, cotizacion, _con_referencias(referencias=referencias, fotos=fotos))
        assert r.status_code == 422 and r.json()["detail"] == fp.MENSAJE_REF_FALTA, r.text
    # Llegan en otro orden: se guardan en el de la solicitud y con su nombre.
    r = _enviar(client, dueño, cotizacion, _con_referencias(referencias=[TAPA, BOTELLA_500], fotos=fotos))
    assert r.status_code == 201, r.text
    p = db_session.query(Propuesta).filter_by(id=r.json()["id"]).one()
    datos = fp.leer(p.condiciones_adicionales)
    assert [(x["ref_id"], x["nombre"]) for x in datos["formulario"]["referencias"]] == [
        ("b500", "Botella 500 ml"), ("tapa", "Tapa de bambú")]
    assert datos["formulario"]["referencias"][0]["cantidad_cotizada"] == 400
    assert datos["formulario"]["nombre_principal"] == cotizacion.nombre_producto
    assert datos["totales"]["total_cop"] == 14_899 * 650 + 4_360_000


def test_el_comprador_ajusta_la_cantidad_de_una_referencia(client, db_session, con_referencias):
    _, dueño, _, cliente, cotizacion = con_referencias
    r = _enviar(client, dueño, cotizacion, _con_referencias(fotos=_fotos(db_session, dueño)))
    p = db_session.query(Propuesta).filter_by(id=r.json()["id"]).one()
    ruta = f"/propuestas/{p.id}/pre-aceptar"
    h = auth_headers_for(cliente)
    for cantidades, codigo in [({"b500": 900}, 409), ({"b500": 300}, 409), ({"tapa": 300}, 422), ({"b500": 450.5}, 422)]:
        assert client.post(ruta, headers=h, json={"aceptar": True, "cantidades": cantidades}).status_code == codigo
    r = client.post(ruta, headers=h, json={"aceptar": True, "cantidades": {"b500": 600}})
    assert r.status_code == 200, r.text
    db_session.refresh(p)
    datos = fp.leer(p.condiciones_adicionales)
    assert datos["cantidades_del_comprador"] == {"b500": 600}
    assert datos["totales"]["total_cop"] == 14_899 * 650 + 10_900 * 600
    assert datos["empaque"]["cajas"] == 7 + 6
    assert (p.revisiones, p.version_elegida) == (1, 2)
    # Confirmada: una operación con un solo anticipo por el total de las dos referencias.
    assert client.post(ruta, headers=auth_headers_for(dueño), json={"aceptar": True}).status_code == 200
    orden = db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).one()
    hitos = db_session.query(HitoPagoOrden).filter_by(orden_id=orden.id).order_by(HitoPagoOrden.numero).all()
    assert sum(h.monto_cop for h in hitos) == 14_899 * 650 + 10_900 * 600
    assert len(fp.leer(orden.condiciones_adicionales)["formulario"]["referencias"]) == 2
