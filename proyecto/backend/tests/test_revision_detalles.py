"""Detalles de las revisiones del 9 y 11 dic (punto 11 del bloque 1)."""
from datetime import datetime
from uuid import uuid4

from conftest import auth_headers_for
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.disputa import Disputa, EvidenciaDisputa
from models.documental import Archivo
from models.orden import EstadoOrden
from tests.test_admin import auth_headers_admin, solicitante  # noqa: F401 (fixtures)
from tests.test_pagos_orden import escenario  # noqa: F401 (fixture)


def _archivo(db_session, dueño_id, tipo, extension):
    archivo = Archivo(id=str(uuid4()), owner_user_id=dueño_id, nombre=f"prueba.{extension}", extension=extension,
                      mime_type="video/mp4" if tipo == "video" else "image/png", tipo_recurso=tipo, origen="operacion")
    db_session.add(archivo)
    db_session.commit()
    return archivo


def test_la_novedad_admite_fotos_y_un_video_del_comprador(client, db_session, escenario):
    orden, cliente = escenario["orden"], escenario["cliente"]
    orden.estado = EstadoOrden.entregado.value
    orden.entregado_en = datetime.utcnow()
    db_session.commit()
    foto = _archivo(db_session, cliente.id, "imagen", "png")
    video = _archivo(db_session, cliente.id, "video", "mp4")
    ajeno = _archivo(db_session, escenario["dueño"].id, "video", "mp4")
    h = auth_headers_for(cliente)

    r = client.post(f"/ordenes/{orden.id}/novedad", headers=h,
                    json={"motivo": "Llegaron 20 cajas mojadas", "video": ajeno.id})
    assert r.status_code == 422 and "video" in r.json()["detail"]

    r = client.post(f"/ordenes/{orden.id}/novedad", headers=h,
                    json={"motivo": "Llegaron 20 cajas mojadas", "fotos": [foto.id], "video": video.id})
    assert r.status_code == 201, r.text
    disputa = db_session.get(Disputa, r.json()["disputa_id"])
    urls = {e.url for e in db_session.query(EvidenciaDisputa).filter_by(disputa_id=disputa.id)}
    assert urls == {f"/documentos/archivos/{foto.id}/descargar", f"/documentos/archivos/{video.id}/descargar"}


def test_la_solicitud_de_una_operacion_cerrada_dice_cerrada(db_session, escenario):
    orden = escenario["orden"]
    orden.estado = EstadoOrden.cerrada.value
    db_session.commit()
    cotizacion = db_session.get(Cotizacion, orden.cotizacion_id)
    db_session.refresh(cotizacion)
    assert cotizacion.estado_publico == "operacion_cerrada"


def test_el_resumen_cuenta_lo_mismo_que_lista(client, db_session, solicitante, auth_headers_admin):
    def nueva(estado):
        c = Cotizacion(id=str(uuid4()), solicitante_id=solicitante.id, importador_id=None, modalidad="abierta",
                       pais_importacion="China", nombre_producto=f"Producto {estado}", linea_producto="Hogar",
                       descripcion_cliente="Descripción de prueba suficiente", tipo_calidad="estandar",
                       cantidad_minima=100, precio_objetivo_usd=1.0, incoterm="FOB", estado=estado)
        db_session.add(c)
        return c

    nueva(EstadoCotizacion.abierta)
    nueva(EstadoCotizacion.propuestas_recibidas)
    nueva(EstadoCotizacion.en_revision)
    db_session.commit()

    metricas = client.get("/admin/metricas", headers=auth_headers_admin).json()
    lista = client.get("/admin/cotizaciones-abiertas", headers=auth_headers_admin).json()
    assert metricas["abiertas_recibiendo_propuestas"] == len(lista) == 2
    assert metricas["cotizaciones_en_revision"] == 1
