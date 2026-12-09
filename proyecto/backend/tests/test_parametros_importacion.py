"""Parámetros de Importación editables desde el admin (plazos, cupos y opciones)."""
from datetime import datetime, timedelta
from uuid import uuid4

from conftest import crear_usuario_con_token
from models.configuracion import CambioConfiguracionPlataforma
from models.notificacion import Notificacion
from services import parametros_importacion as parametros

PAYLOAD_ABIERTA = {
    "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Producto",
    "descripcion_cliente": "Descripción del producto de prueba", "linea_producto": "Textiles",
    "tipo_calidad": "estandar", "cantidad_minima": 10, "incoterm": "FOB",
    "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina", "tiene_proveedor": False,
}


def test_valores_por_defecto_sin_sembrar_nada(db_session):
    valores = parametros.todos(db_session)
    assert valores["dias_propuestas"] == 3 and valores["dias_responder_pregunta"] == 1
    assert valores["dias_confirmar_eleccion"] == 2 and valores["dias_pagar_fraccion"] == 2
    assert valores["dias_revision_expediente"] == 5 and valores["dias_cierre_sin_eleccion"] == 5
    assert valores["abiertas_por_comprador"] == 2 and valores["propuestas_por_abierta"] == 2
    assert (valores["rotacion_fallos"], valores["rotacion_meses"], valores["rotacion_dias_fuera"]) == (3, 12, 30)
    assert len(valores["lugares_recepcion"]) >= 2


def test_solo_el_admin_edita_y_queda_en_la_bitacora(client, db_session):
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    admin, h_admin = crear_usuario_con_token(db_session, rol="admin")
    assert client.get("/admin/parametros-importacion", headers=comprador).status_code == 403
    assert client.put("/admin/parametros-importacion", json={"dias_propuestas": 5}, headers=comprador).status_code == 403

    r = client.put("/admin/parametros-importacion",
                   json={"dias_propuestas": 5, "lugares_recepcion": [" Bodega ", "Oficina", "bodega", ""]},
                   headers=h_admin)
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["valores"]["dias_propuestas"] == 5
    assert datos["valores"]["lugares_recepcion"] == ["Bodega", "Oficina"]
    assert {c["clave"] for c in datos["cambios"]} == {"dias_propuestas", "lugares_recepcion"}
    cambio = db_session.query(CambioConfiguracionPlataforma).filter_by(clave="importacion.dias_propuestas").one()
    assert (cambio.valor_anterior, cambio.valor_nuevo, cambio.usuario_id) == ("3", "5", admin.id)
    assert any(n["clave"] == "dias_propuestas" and n["min"] == 1 for n in datos["numeros"])

    # Guardar el mismo valor no deja otra línea en la bitácora.
    client.put("/admin/parametros-importacion", json={"dias_propuestas": 5}, headers=h_admin)
    assert db_session.query(CambioConfiguracionPlataforma).filter_by(clave="importacion.dias_propuestas").count() == 1

    # La configuración pública trae lo que muestran las pantallas.
    publica = client.get("/configuracion-publica").json()["parametros_importacion"]
    assert publica["dias_propuestas"] == 5 and publica["lugares_recepcion"] == ["Bodega", "Oficina"]
    assert "rotacion_fallos" not in publica


def test_un_valor_fuera_de_rango_no_guarda_nada(client, db_session):
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    for cuerpo in ({"dias_propuestas": 0}, {"dias_propuestas": "3"}, {"no_existe": 1},
                   {"lugares_recepcion": []}, {"dias_propuestas": 4, "abiertas_por_comprador": 99}):
        r = client.put("/admin/parametros-importacion", json=cuerpo, headers=h_admin)
        assert r.status_code == 422, cuerpo
    assert parametros.numero(db_session, "dias_propuestas") == 3
    assert db_session.query(CambioConfiguracionPlataforma).count() == 0


def test_el_plazo_de_propuestas_y_el_limite_de_abiertas_siguen_el_parametro(client, db_session, monkeypatch):
    from services import modulos
    from utils.dias_habiles import fin_dias_habiles

    monkeypatch.setattr(modulos, "activo", lambda db, modulo: modulo == "cotizaciones_abiertas")
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    assert client.put("/admin/parametros-importacion", json={"dias_propuestas": 6, "abiertas_por_comprador": 1},
                      headers=h_admin).status_code == 200

    creada = client.post("/cotizaciones", json=PAYLOAD_ABIERTA, headers=comprador)
    assert creada.status_code == 201, creada.text
    publicada = client.post(f"/cotizaciones/{creada.json()['id']}/revision",
                            json={"accion": "publicar", "categoria": "Textiles"}, headers=h_admin).json()
    inicio = datetime.fromisoformat(publicada["fecha_publicacion"])
    assert datetime.fromisoformat(publicada["fecha_limite_propuestas"]) == fin_dias_habiles(inicio, 6)

    segunda = client.post("/cotizaciones", json=PAYLOAD_ABIERTA, headers=comprador)
    assert segunda.status_code == 409 and "1 solicitud abierta en curso" in segunda.json()["detail"]


def test_la_rotacion_usa_los_parametros(db_session):
    from services.eventos import registrar_evento
    from services.suspension_rotacion import registrar_fallo, suspendida_hasta
    from tests.test_asignacion import _empresa

    parametros.guardar(db_session, {"rotacion_fallos": 2, "rotacion_dias_fuera": 10}, str(uuid4()))
    db_session.commit()
    empresa, dueño = _empresa(db_session, f"P-{uuid4().hex[:6]}")
    ahora = datetime.utcnow()
    for dias in (1, 0):
        fecha = ahora - timedelta(days=dias)
        registrar_evento(db_session, "eleccion_vencida", importador_id=empresa.id, fecha=fecha)
        registrar_fallo(db_session, empresa.id, fecha)
        db_session.commit()
        if dias == 1:
            aviso = db_session.query(Notificacion).filter_by(usuario_id=dueño.id).one()
            assert aviso.titulo == "Aviso sobre elecciones sin confirmar" and "10 días" in aviso.mensaje

    assert suspendida_hasta(db_session, empresa.id, ahora) == ahora + timedelta(days=10)
    # Bajar los días después no acorta una suspensión ya aplicada: guarda su fin.
    parametros.guardar(db_session, {"rotacion_dias_fuera": 1}, str(uuid4()))
    db_session.commit()
    assert suspendida_hasta(db_session, empresa.id, ahora + timedelta(days=5)) == ahora + timedelta(days=10)


# ── Campos de la nueva solicitud (C1) ───────────────────────────────────────

def _solicitud(**extra):
    return {**PAYLOAD_ABIERTA, "modalidad": "dirigida", **extra}


def test_campos_nuevos_se_guardan_y_la_empresa_los_ve_sin_contacto(client, db_session, monkeypatch):
    from datetime import date
    from conftest import auth_headers_for, crear_empresa_importadora
    from services import modulos

    monkeypatch.setattr(modulos, "activo", lambda db, modulo: False)
    empresa, dueño = crear_empresa_importadora(db_session)
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    manana = (date.today() + timedelta(days=30)).isoformat()
    creada = client.post("/cotizaciones", json=_solicitud(
        importador_id=empresa.id, lugar_recepcion="oficina", medidas="40 x 30 cm, llámame al 3001234567",
        color="Azul marino", fecha_requerida=manana, precio_objetivo_moneda="COP", precio_objetivo_usd=25000,
    ), headers=comprador)
    assert creada.status_code == 201, creada.text
    datos = creada.json()
    # Se guarda la opción como la escribió el admin, aunque llegue en minúsculas.
    assert (datos["lugar_recepcion"], datos["color"], datos["fecha_requerida"]) == ("Oficina", "Azul marino", manana)

    ruta = f"/cotizaciones/{datos['id']}"
    assert client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"},
                       headers=h_admin).status_code == 200
    vista = client.get(ruta, headers=auth_headers_for(dueño)).json()
    assert vista["medidas"] == "40 x 30 cm, llámame al [dato de contacto oculto]"
    assert vista["color"] == "Azul marino" and vista["lugar_recepcion"] == "Oficina"


def test_validaciones_de_los_campos_nuevos(client, db_session, monkeypatch):
    from datetime import date
    from services import modulos

    monkeypatch.setattr(modulos, "activo", lambda db, modulo: modulo == "cotizaciones_abiertas")
    _, comprador = crear_usuario_con_token(db_session, rol="solicitante")
    _, h_admin = crear_usuario_con_token(db_session, rol="admin")
    abierta = {**PAYLOAD_ABIERTA}

    r = client.post("/cotizaciones", json={**abierta, "pais_importacion": "Colómbia"}, headers=comprador)
    assert r.status_code == 422 and "Colombia" in r.text
    ayer = (date.today() - timedelta(days=1)).isoformat()
    assert client.post("/cotizaciones", json={**abierta, "fecha_requerida": ayer}, headers=comprador).status_code == 422
    r = client.post("/cotizaciones", json={**abierta, "lugar_recepcion": "En la luna"}, headers=comprador)
    assert r.status_code == 422 and "Oficina" in r.json()["detail"]

    # El admin cambia las opciones: la nueva vale y la quitada ya no.
    client.put("/admin/parametros-importacion", json={"lugares_recepcion": ["Bodega en zona franca"]}, headers=h_admin)
    assert client.post("/cotizaciones", json={**abierta, "lugar_recepcion": "Oficina"}, headers=comprador).status_code == 422

    # Sin «¿Dónde lo recibes?» no se publica: el equipo la devuelve y el reenvío lo exige.
    sin_lugar = client.post("/cotizaciones", json={k: v for k, v in abierta.items() if k != "lugar_recepcion"},
                            headers=comprador).json()
    ruta = f"/cotizaciones/{sin_lugar['id']}"
    r = client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=h_admin)
    assert r.status_code == 409 and "dónde lo recibe" in r.json()["detail"]
    client.post(f"{ruta}/revision", json={"accion": "devolver", "mensaje": "Dinos dónde lo recibes."}, headers=h_admin)
    reenvio = {"nombre_producto": "Producto", "descripcion_cliente": "Descripción del producto de prueba",
               "cantidad_minima": 10, "ciudad_entrega": "Medellín", "fotos_producto": ["/imagen.png"],
               "tiene_proveedor": False, "color": "Rojo"}
    assert client.put(f"{ruta}/reenviar", json=reenvio, headers=comprador).status_code == 422
    r = client.put(f"{ruta}/reenviar", json={**reenvio, "lugar_recepcion": "Bodega en zona franca"}, headers=comprador)
    assert r.status_code == 200 and r.json()["color"] == "Rojo"
    assert client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"},
                       headers=h_admin).status_code == 200
