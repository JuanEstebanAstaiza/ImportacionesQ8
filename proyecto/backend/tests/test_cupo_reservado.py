"""La dirigida ocupa el cupo diario de la empresa del día en que se crea.

Mientras espera la revisión ya cuenta (sin entregársela a la empresa), y
«Publicar» en Z1 no se traba días después porque la empresa llenó el cupo de
ese otro día. Rechazada en revisión, libera su lugar.
"""
from datetime import timedelta
from uuid import uuid4

from conftest import crear_empresa_importadora, crear_usuario_con_token
from models.cotizacion import Cotizacion
from models.recepcion_cotizacion import RecepcionCotizacion
from services.cupo_cotizaciones import inicio_dia_utc, recibidas_hoy


def _payload(importador_id):
    return {
        "modalidad": "dirigida", "importador_id": importador_id, "pais_importacion": "China",
        "nombre_producto": "Camisetas", "descripcion_cliente": "Camisetas de algodón con logo bordado",
        "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 100, "incoterm": "FOB",
        "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina",
        "tiene_proveedor": False,
    }


def _empresa(db_session, limite):
    importador, _ = crear_empresa_importadora(
        db_session, nombre_empresa=f"Empresa {uuid4().hex[:6]}",
        email_dueño=f"dueno_{uuid4().hex[:8]}@example.com",
    )
    importador.limite_cotizaciones_diarias = limite
    importador.especialidad_producto = ["Textiles"]
    importador.paises_origen = ["China"]
    db_session.commit()
    return importador


def test_la_dirigida_reserva_cupo_al_crearse_y_publicar_no_se_traba(client, db_session):
    importador = _empresa(db_session, limite=1)
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, admin = crear_usuario_con_token(db_session, rol="admin")

    creada = client.post("/cotizaciones", json=_payload(importador.id), headers=comprador)
    assert creada.status_code == 201, creada.text
    solicitud_id = creada.json()["id"]
    assert creada.json()["estado"] == "en_revision"
    assert recibidas_hoy(db_session, [importador.id])[str(importador.id)] == 1
    # Todavía no se le entrega a la empresa.
    assert db_session.query(RecepcionCotizacion).filter_by(cotizacion_id=solicitud_id).count() == 0

    # Hoy ya no cabe otra.
    otra = client.post("/cotizaciones", json=_payload(importador.id), headers=comprador)
    assert otra.status_code == 409

    # Se creó ayer, y hoy la empresa ya llenó su cupo con otra solicitud...
    solicitud = db_session.get(Cotizacion, solicitud_id)
    solicitud.fecha_creacion = inicio_dia_utc() - timedelta(hours=2)
    db_session.add(RecepcionCotizacion(importador_id=str(importador.id), cotizacion_id=str(uuid4()),
                                       modalidad="dirigida", entregada=True, origen="dirigida"))
    db_session.commit()
    assert recibidas_hoy(db_session, [importador.id])[str(importador.id)] == 1

    # ...y aun así el equipo publica la que tenía su lugar desde ayer, sin contarla hoy.
    publicada = client.post(f"/cotizaciones/{solicitud_id}/revision",
                            json={"accion": "publicar", "categoria": "Textiles"}, headers=admin)
    assert publicada.status_code == 200, publicada.text
    assert publicada.json()["estado"] == "dirigida"
    db_session.expire_all()
    assert db_session.query(RecepcionCotizacion).filter_by(cotizacion_id=solicitud_id).count() == 1
    assert recibidas_hoy(db_session, [importador.id])[str(importador.id)] == 1


def test_la_rechazada_en_revision_libera_su_lugar(client, db_session):
    importador = _empresa(db_session, limite=1)
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, admin = crear_usuario_con_token(db_session, rol="admin")

    creada = client.post("/cotizaciones", json=_payload(importador.id), headers=comprador)
    assert creada.status_code == 201, creada.text
    assert client.post("/cotizaciones", json=_payload(importador.id), headers=comprador).status_code == 409

    rechazo = client.post(f"/cotizaciones/{creada.json()['id']}/revision",
                          json={"accion": "rechazar", "mensaje": "No es un producto importable"}, headers=admin)
    assert rechazo.status_code == 200, rechazo.text
    assert recibidas_hoy(db_session, [importador.id])[str(importador.id)] == 0
    assert client.post("/cotizaciones", json=_payload(importador.id), headers=comprador).status_code == 201
