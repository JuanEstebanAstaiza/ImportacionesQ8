"""Revisión 9 dic: plazos que se cumplen solos (7) y aviso de la revisión (46)."""
from datetime import datetime, timedelta
from uuid import uuid4

from conftest import crear_usuario_con_token
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.notificacion import Notificacion

PAYLOAD = {
    "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Termos",
    "descripcion_cliente": "Descripción del producto de prueba", "linea_producto": "Textiles",
    "tipo_calidad": "estandar", "cantidad_minima": 10, "incoterm": "FOB",
    "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina",
    "tiene_proveedor": False,
}


def _cotizacion(db, solicitante_id, estado, **extra):
    c = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante_id, modalidad="abierta",
        pais_importacion="China", nombre_producto="Sin plazo",
        descripcion_cliente="Descripción suficiente", linea_producto="Textiles",
        tipo_calidad="estandar", cantidad_minima=10, incoterm="FOB", estado=estado, **extra,
    )
    db.add(c)
    db.commit()
    return c


def _titulos(db, usuario_id):
    return [n.titulo for n in db.query(Notificacion).filter_by(usuario_id=str(usuario_id)).all()]


def test_las_publicadas_sin_plazo_reciben_uno_y_vencen_solas(db_session):
    from services.plazo_solicitud import rellenar_plazos, vencer_solicitudes
    from utils.dias_habiles import fin_dias_habiles

    usuario, _ = crear_usuario_con_token(db_session, rol="solicitante")
    hace_un_mes = datetime.utcnow() - timedelta(days=30)
    vieja = _cotizacion(db_session, usuario.id, EstadoCotizacion.abierta.value, fecha_publicacion=hace_un_mes)
    reciente = _cotizacion(db_session, usuario.id, EstadoCotizacion.abierta.value,
                           fecha_publicacion=datetime.utcnow())
    en_revision = _cotizacion(db_session, usuario.id, EstadoCotizacion.en_revision.value)

    assert rellenar_plazos(db_session) == 2
    db_session.commit()
    assert vieja.fecha_limite_propuestas == fin_dias_habiles(hace_un_mes, 3)
    assert reciente.fecha_limite_propuestas > datetime.utcnow()
    assert en_revision.fecha_limite_propuestas is None

    assert vencer_solicitudes(db_session, datetime.utcnow()) == 1
    db_session.refresh(vieja)
    db_session.refresh(reciente)
    assert vieja.estado == EstadoCotizacion.vencida.value
    assert reciente.estado == EstadoCotizacion.abierta.value
    assert rellenar_plazos(db_session) == 0


def test_al_enviarla_el_comprador_sabe_cuanto_tarda_la_revision(client, db_session, monkeypatch):
    from services import modulos

    monkeypatch.setattr(modulos, "activo", lambda db, modulo: modulo == "cotizaciones_abiertas")
    usuario, headers = crear_usuario_con_token(db_session, rol="solicitante")
    respuesta = client.post("/cotizaciones", json=PAYLOAD, headers=headers)
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["estado"] == "en_revision"
    aviso = db_session.query(Notificacion).filter_by(usuario_id=str(usuario.id), titulo="Recibimos tu solicitud").one()
    assert "máximo 1 día hábil" in aviso.mensaje


def test_la_revision_atrasada_avisa_una_vez_al_equipo_y_al_comprador(db_session):
    from services.revision_solicitud import avisar_revisiones_atrasadas

    usuario, _ = crear_usuario_con_token(db_session, rol="solicitante")
    admin, _ = crear_usuario_con_token(db_session, rol="admin")
    hace_una_semana = datetime.utcnow() - timedelta(days=7)
    atrasada = _cotizacion(db_session, usuario.id, EstadoCotizacion.en_revision.value,
                           fecha_creacion=hace_una_semana, fecha_actualizacion=hace_una_semana)
    _cotizacion(db_session, usuario.id, EstadoCotizacion.en_revision.value)

    assert avisar_revisiones_atrasadas(db_session, datetime.utcnow()) == 1
    assert avisar_revisiones_atrasadas(db_session, datetime.utcnow()) == 0
    assert _titulos(db_session, admin.id).count("Solicitud con la revisión atrasada") == 1
    assert _titulos(db_session, usuario.id).count("Tu solicitud sigue en revisión") == 1
    assert atrasada.estado == EstadoCotizacion.en_revision.value


# ---- Fase 4: correos con marca y uno por etapa (revisión 9 dic, punto 45) ----

def test_el_correo_lleva_logo_png_saludo_y_boton_a_la_operacion(monkeypatch):
    import utils.email as correo

    capturado = {}
    monkeypatch.setattr(correo, "enviar_correo", lambda para, asunto, texto, html=None, **kw: capturado.update(
        para=para, asunto=asunto, texto=texto, html=html) or True)
    correo.enviar_correo_notificacion("c@example.com", "Nuevo estado", "Pasó a producción.",
                                      "/ordenes/abc", nombre="Laura Gómez")
    assert "zarpi-wordmark.png" in capturado["html"] and ".svg" not in capturado["html"]
    assert "Hola Laura," in capturado["html"] and capturado["texto"].startswith("Hola Laura,")
    assert "/ordenes/abc" in capturado["html"] and "Abrir en Zarpi" in capturado["html"]


def test_el_enlace_del_correo_va_al_registro_concreto():
    from services.notificacion_service import enlace_concreto

    assert enlace_concreto("/ordenes", {"orden_id": "o1"}, "importador") == "/ordenes/o1"
    assert enlace_concreto("/cotizaciones", {"cotizacion_id": "c1"}, "solicitante") == "/cotizaciones/c1"
    assert enlace_concreto("/cotizaciones", {"cotizacion_id": "c1"}, "importador") == "/cotizaciones"
    assert enlace_concreto("/reto", {"orden_id": "o1"}, "solicitante") == "/reto"
