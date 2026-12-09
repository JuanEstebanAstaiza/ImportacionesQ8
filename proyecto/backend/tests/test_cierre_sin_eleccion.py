"""Decisión E: una solicitud con propuestas que el comprador no elige se cierra.

- «Cerrar sin elegir» del comprador, con motivo; no mientras una elección espera
  confirmación. Las propuestas pendientes quedan descartadas y sus importadoras
  reciben aviso, sin el motivo. Deja de contar para el límite de abiertas.
- Cierre automático `dias_cierre_sin_eleccion` días hábiles después del plazo de
  propuestas, con un aviso al comprador un día hábil antes (una sola vez).
- `estado_publico`: el único juego de estados del comprador (C0/C2).
"""
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from conftest import auth_headers_for, crear_empresa_importadora, crear_usuario_con_token
from models.configuracion import ConfiguracionPlataforma
from models.cotizacion import Cotizacion
from models.notificacion import Notificacion
from models.propuesta import Propuesta
from services import cierre_sin_eleccion, configuracion
from utils.dias_habiles import fin_dias_habiles

pytestmark = pytest.mark.usefixtures("sin_revision")


@pytest.fixture()
def reparto(db_session):
    configuracion.guardar(db_session, configuracion.CLAVE_MODO_ASIGNACION, "manual")
    configuracion.guardar(db_session, configuracion.CLAVE_CUPO_POR_SOLICITUD, "3")
    db_session.commit()
    yield
    db_session.query(ConfiguracionPlataforma).filter(
        (ConfiguracionPlataforma.clave.in_([configuracion.CLAVE_MODO_ASIGNACION, configuracion.CLAVE_CUPO_POR_SOLICITUD]))
        | ConfiguracionPlataforma.clave.like("importacion.%")
    ).delete(synchronize_session=False)
    db_session.commit()


def _abierta(client, db_session, comprador, pais=None):
    pais = pais or f"P-{uuid4().hex[:6]}"
    r = client.post("/cotizaciones", json={
        "modalidad": "abierta", "pais_importacion": pais, "nombre_producto": "Camisetas",
        "descripcion_cliente": "Camisetas de algodón con logo bordado en el pecho",
        "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 500,
    }, headers=comprador)
    assert r.status_code == 201, r.text
    return r.json()["id"], pais


def _con_dos_propuestas(client, db_session):
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    cotizacion_id, pais = _abierta(client, db_session, comprador)
    empresas = [crear_empresa_importadora(
        db_session, nombre_empresa=f"Empresa {uuid4().hex[:6]}", email_dueño=f"dueno_{uuid4().hex[:8]}@example.com",
        especialidad_producto=["Textiles"], paises_origen=[pais],
    ) for _ in range(3)]
    r = client.post(f"/admin/solicitudes-abiertas/{cotizacion_id}/asignar",
                    json={"importador_ids": [str(e.id) for e, _ in empresas]}, headers=admin)
    assert r.status_code == 200, r.text
    propuestas = []
    for _, dueño in empresas[:2]:
        r = client.post("/propuestas", json={"cotizacion_id": cotizacion_id, "precio_ofrecido_usd": 2000.0,
                                              "tiempo_estimado_entrega": "45 días", "incoterm": "DDP"},
                        headers=auth_headers_for(dueño))
        assert r.status_code == 201, r.text
        propuestas.append(r.json()["id"])
    return cotizacion_id, empresas, propuestas, comprador


def _avisos(db_session, usuario_id, titulo):
    return db_session.query(Notificacion).filter(
        Notificacion.usuario_id == str(usuario_id), Notificacion.titulo == titulo,
    ).count()


def test_cerrar_sin_elegir_con_motivo(client, db_session, reparto):
    cotizacion_id, [(_, dueño_a), (_, dueño_b), (_, dueño_c)], [prop_a, prop_b], comprador = _con_dos_propuestas(client, db_session)
    ruta = f"/cotizaciones/{cotizacion_id}"

    vista = client.get(ruta, headers=comprador).json()
    assert vista["estado_publico"] == "con_propuestas"
    assert vista["cierre_sin_eleccion_en"] is not None
    # La importadora no ve el estado del comprador ni su plazo de cierre.
    de_empresa = client.get(ruta, headers=auth_headers_for(dueño_a)).json()
    assert de_empresa["estado_publico"] is None and de_empresa["cierre_sin_eleccion_en"] is None

    # «Otro» exige contar el motivo.
    r = client.post(f"{ruta}/cerrar-sin-elegir", json={"motivo": "otro", "detalle": "  "}, headers=comprador)
    assert r.status_code == 422

    # Con una elección esperando confirmación no se cierra; tampoco corre el plazo.
    assert client.post(f"/propuestas/{prop_a}/pre-aceptar", json={"aceptar": True}, headers=comprador).status_code == 200
    vista = client.get(ruta, headers=comprador).json()
    assert vista["estado_publico"] == "elegida_por_confirmar" and vista["cierre_sin_eleccion_en"] is None
    r = client.post(f"{ruta}/cerrar-sin-elegir", json={"motivo": "precio"}, headers=comprador)
    assert r.status_code == 409 and "Retira esa elección" in r.json()["detail"]
    assert client.post(f"/propuestas/{prop_a}/pre-aceptar", json={"aceptar": False}, headers=comprador).status_code == 200

    # Otro comprador no puede cerrarla.
    _, intruso = crear_usuario_con_token(db_session, rol="solicitante")
    assert client.post(f"{ruta}/cerrar-sin-elegir", json={"motivo": "precio"}, headers=intruso).status_code == 404

    r = client.post(f"{ruta}/cerrar-sin-elegir", json={"motivo": "precio"}, headers=comprador)
    assert r.status_code == 200, r.text
    cerrada = r.json()
    assert cerrada["estado"] == "cerrada_sin_eleccion" and cerrada["estado_publico"] == "cerrada_sin_eleccion"
    assert cerrada["motivo_cierre"] == "precio" and cerrada["cerrada_en"]

    db_session.expire_all()
    for propuesta_id in (prop_a, prop_b):
        propuesta = db_session.get(Propuesta, propuesta_id)
        assert propuesta.estado == "rechazada" and propuesta.motivo_descarte == "sin_eleccion"
    # Avisa a quienes enviaron propuesta, no a la que no envió; el motivo no viaja.
    titulo = "La solicitud se cerró sin elección"
    assert _avisos(db_session, dueño_a.id, titulo) == 1 and _avisos(db_session, dueño_b.id, titulo) == 1
    assert _avisos(db_session, dueño_c.id, titulo) == 0
    de_empresa = client.get(ruta, headers=auth_headers_for(dueño_a)).json()
    assert de_empresa["motivo_cierre"] is None

    # Ya no se puede elegir ni volver a cerrar.
    assert client.post(f"/propuestas/{prop_b}/pre-aceptar", json={"aceptar": True}, headers=comprador).status_code == 400
    assert client.post(f"{ruta}/cerrar-sin-elegir", json={"motivo": "precio"}, headers=comprador).status_code == 409

    # Deja de contar para el límite de abiertas en curso (2 por defecto).
    _abierta(client, db_session, comprador)
    _abierta(client, db_session, comprador)


def test_se_cierra_sola_con_aviso_un_dia_antes(client, db_session, reparto):
    cotizacion_id, _, [prop_a, _], comprador = _con_dos_propuestas(client, db_session)
    cotizacion = db_session.get(Cotizacion, cotizacion_id)
    # Plazo de propuestas: jueves 3 de diciembre de 2026, al final del día en Colombia.
    cotizacion.fecha_limite_propuestas = datetime(2026, 12, 4, 4, 59, 59)
    db_session.commit()

    aviso, cierre = cierre_sin_eleccion.fechas_cierre(db_session, cotizacion)
    # 5 días hábiles (el 8 de diciembre es festivo): viernes 11, final del día.
    assert cierre == fin_dias_habiles(cotizacion.fecha_limite_propuestas, 5) == datetime(2026, 12, 12, 4, 59, 59)
    # El aviso llega al empezar el día hábil anterior (jueves 10).
    assert aviso == datetime(2026, 12, 10, 4, 59, 59)

    solicitante_id = cotizacion.solicitante_id
    assert cierre_sin_eleccion.revisar(db_session, cotizacion, aviso - timedelta(seconds=1)) is None
    assert cierre_sin_eleccion.revisar(db_session, cotizacion, aviso + timedelta(seconds=1)) == "aviso"
    db_session.commit()
    assert cierre_sin_eleccion.revisar(db_session, cotizacion, aviso + timedelta(hours=2)) is None
    titulo_aviso = "Elige una propuesta o tu solicitud se cerrará"
    assert _avisos(db_session, solicitante_id, titulo_aviso) == 1
    aviso_db = db_session.query(Notificacion).filter(Notificacion.titulo == titulo_aviso,
                                                     Notificacion.usuario_id == solicitante_id).one()
    assert "11 de diciembre de 2026" in aviso_db.mensaje

    # La pasada periódica la cierra después del final del día del cierre.
    cierre_sin_eleccion.revisar_pendientes(db_session, cierre - timedelta(seconds=1))
    db_session.expire_all()
    assert db_session.get(Cotizacion, cotizacion_id).estado == "propuestas_recibidas"
    cierre_sin_eleccion.revisar_pendientes(db_session, cierre + timedelta(seconds=1))
    db_session.expire_all()
    cotizacion = db_session.get(Cotizacion, cotizacion_id)
    assert cotizacion.estado == "cerrada_sin_eleccion" and cotizacion.motivo_cierre == "sin_respuesta"
    assert _avisos(db_session, solicitante_id, "Tu solicitud se cerró sin elección") == 1
    assert db_session.get(Propuesta, prop_a).estado == "rechazada"


def test_una_eleccion_vencida_corre_el_plazo_de_cierre(client, db_session, reparto):
    cotizacion_id, _, [prop_a, _], comprador = _con_dos_propuestas(client, db_session)
    assert client.post(f"/propuestas/{prop_a}/pre-aceptar", json={"aceptar": True}, headers=comprador).status_code == 200
    cotizacion = db_session.get(Cotizacion, cotizacion_id)
    db_session.refresh(cotizacion)
    assert cierre_sin_eleccion.fechas_cierre(db_session, cotizacion) is None

    # La importadora no confirmó a tiempo: el comprador tiene el plazo completo desde ahí.
    propuesta = db_session.get(Propuesta, prop_a)
    propuesta.preaceptada_por_solicitante = False
    propuesta.confirmar_hasta = cotizacion.fecha_limite_propuestas + timedelta(days=10)
    db_session.commit()
    _, cierre = cierre_sin_eleccion.fechas_cierre(db_session, cotizacion)
    assert cierre == fin_dias_habiles(propuesta.confirmar_hasta, 5)


@pytest.mark.parametrize("estado, esperado", [
    ("creada", "en_revision"), ("en_revision", "en_revision"), ("devuelta", "devuelta"),
    ("abierta", "publicada"), ("dirigida", "publicada"), ("propuestas_recibidas", "con_propuestas"),
    ("cotizacion_aceptada", "conectada"), ("orden_activa", "conectada"),
    ("cerrada_sin_eleccion", "cerrada_sin_eleccion"), ("vencida", "vencida_sin_propuestas"),
    ("rechazada_revision", "rechazada"), ("rechazada", "rechazada_por_importadora"), ("cancelada", "cancelada"),
])
def test_estado_publico(estado, esperado):
    assert Cotizacion(estado=estado).estado_publico == esperado


def test_estado_publico_con_eleccion_por_confirmar():
    elegida = Propuesta(estado="pendiente", preaceptada_por_solicitante=True, preaceptada_por_empresa=False)
    cotizacion = Cotizacion(estado="propuestas_recibidas", propuestas=[elegida])
    assert cotizacion.estado_publico == "elegida_por_confirmar"
