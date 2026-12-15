"""Semana 4 - Fase 5: doble aceptación mutua de propuestas.

Cubre: `POST /propuestas/{id}/pre-aceptar` no finaliza con un solo lado, ambos
lados finalizan y crean la Orden automáticamente (sin pago), el hilo de chat
pasa a colgar de la orden con un mensaje de sistema y sigue atendido por el
asesor que negoció, las demás propuestas quedan rechazadas, y la reversión de
la pre-aceptación mientras el otro lado no haya confirmado.

El lado "empresa" solo lo confirma la cuenta dueña: el asesor negocia y su chat
es la evidencia que el dueño revisa antes de cerrar.
"""
import pytest
from uuid import uuid4
from datetime import datetime, timedelta

from models.usuario import Usuario
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import Propuesta, EstadoPropuesta, PreguntaPropuesta
from models.orden import Orden
from models.chat import ConversacionChat, MensajeChat, TipoMensajeChat
from utils.security import hash_password
from conftest import crear_empresa_importadora, auth_headers_for


@pytest.fixture()
def solicitante(db_session):
    user = Usuario(
        id=str(uuid4()), email="solicitante_doble@example.com", password_hash=hash_password("123456789"),
        rol="solicitante", perfil_completo=True, creditos_balance=1000.0, fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def empresa(db_session):
    return crear_empresa_importadora(db_session, nombre_empresa="Empresa Doble Aceptación", email_dueño="dueño_doble@example.com")


@pytest.fixture()
def asesor(db_session, empresa):
    importador, _dueño = empresa
    user = Usuario(
        id=str(uuid4()), email="asesor_doble@example.com", password_hash=hash_password("123456789"),
        rol="asesor", importador_id=importador.id, activo=True, fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _crear_cotizacion_con_propuesta(db_session, solicitante, importador_id, asesor_asignado_id=None, precio=3.2):
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_id=importador_id,
        modalidad="dirigida", pais_importacion="China", nombre_producto="Producto Doble Aceptación",
        descripcion_cliente="Descripción de prueba para el flujo de doble aceptación mutua",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=100,
        precio_objetivo_usd=3.0, incoterm="FOB", estado=EstadoCotizacion.propuestas_recibidas,
        asesor_asignado_id=asesor_asignado_id
    )
    db_session.add(cotizacion)

    propuesta = Propuesta(
        id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=importador_id,
        precio_ofrecido_usd=precio, tiempo_estimado_entrega="30 días", incoterm="FOB",
        estado=EstadoPropuesta.pendiente
    )
    db_session.add(propuesta)
    db_session.commit()
    db_session.refresh(cotizacion)
    db_session.refresh(propuesta)
    return cotizacion, propuesta


class TestUnSoloLadoNoFinaliza:
    def test_plazo_eleccion_no_se_extiende_y_vencida_no_se_confirma(self, client, db_session, solicitante, empresa, monkeypatch):
        import config
        from models.evento import Evento
        from utils.dias_habiles import fin_dias_habiles

        monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
        url = f"/propuestas/{propuesta.id}/pre-aceptar"
        comprador = auth_headers_for(solicitante)
        elegida = client.post(url, json={"aceptar": True}, headers=comprador)
        assert elegida.status_code == 200
        datos = elegida.json()
        inicio = datetime.fromisoformat(datos["elegida_en"])
        limite = datetime.fromisoformat(datos["confirmar_hasta"])
        assert limite == fin_dias_habiles(inicio, 2)
        assert datos["version_elegida"] == 1
        evento = db_session.query(Evento).filter_by(propuesta_id=propuesta.id, tipo="propuesta_preaceptada").first()
        assert evento.datos["condiciones_elegidas"]["precio_ofrecido_usd"] == propuesta.precio_ofrecido_usd
        assert client.post(url, json={"aceptar": True}, headers=comprador).json()["confirmar_hasta"] == datos["confirmar_hasta"]

        db_session.refresh(propuesta)
        propuesta.confirmar_hasta = datetime.utcnow() - timedelta(seconds=1)
        db_session.commit()
        respuesta = client.post(url, json={"aceptar": True}, headers=auth_headers_for(dueño))
        assert respuesta.status_code == 409
        db_session.refresh(propuesta)
        assert not propuesta.preaceptada_por_solicitante
        assert db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).first() is None
        assert db_session.query(Evento).filter_by(propuesta_id=propuesta.id, tipo="eleccion_vencida").count() == 1

    def test_tarea_vence_eleccion_una_sola_vez(self, client, db_session, solicitante, empresa, monkeypatch):
        import config
        from services.plazo_eleccion import vencer_elecciones

        monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
        importador, _dueño = empresa
        _, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
        assert client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante)).status_code == 200
        db_session.refresh(propuesta)
        ahora = propuesta.confirmar_hasta + timedelta(seconds=1)
        assert vencer_elecciones(db_session, ahora) == 1
        assert vencer_elecciones(db_session, ahora) == 0

    def test_empresa_rechaza_eleccion_con_motivo(self, client, db_session, solicitante, empresa, monkeypatch):
        import config
        from models.evento import Evento
        from models.notificacion import Notificacion

        monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
        url = f"/propuestas/{propuesta.id}/no-confirmar"
        assert client.post(url, json={"motivo": ""}, headers=auth_headers_for(dueño)).status_code == 422
        assert client.post(url, json={"motivo": "Sin disponibilidad"}, headers=auth_headers_for(solicitante)).status_code == 403
        assert client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante)).status_code == 200
        assert client.post(url, json={"motivo": "Llamar al 310 123 4567"}, headers=auth_headers_for(dueño)).status_code == 422
        resultado = client.post(url, json={"motivo": "El proveedor cambió el precio"}, headers=auth_headers_for(dueño))
        assert resultado.status_code == 200
        assert resultado.json()["estado"] == "rechazada"
        assert resultado.json()["preaceptada_por_solicitante"] is False
        assert db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).first() is None
        evento = db_session.query(Evento).filter_by(propuesta_id=propuesta.id, tipo="propuesta_no_confirmada").one()
        assert evento.motivo_detalle == "El proveedor cambió el precio"
        assert db_session.query(Notificacion).filter_by(usuario_id=solicitante.id, titulo="La importadora no puede confirmar la propuesta").count() == 1
        assert client.post(url, json={"motivo": "Otro motivo"}, headers=auth_headers_for(dueño)).status_code == 409

    def test_no_se_envia_borrador_fuera_del_plazo(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
        cotizacion.estado = EstadoCotizacion.dirigida.value
        cotizacion.fecha_limite_propuestas = datetime.utcnow() - timedelta(seconds=1)
        propuesta.estado = EstadoPropuesta.borrador.value
        db_session.commit()
        respuesta = client.post(f"/propuestas/{propuesta.id}/enviar", headers=auth_headers_for(dueño))
        assert respuesta.status_code == 409
        db_session.refresh(propuesta)
        assert propuesta.estado == "borrador"

    def test_solicitante_preacepta_no_finaliza(self, client, db_session, solicitante, empresa):
        importador, _dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        response = client.post(
            f"/propuestas/{propuesta.id}/pre-aceptar",
            json={"aceptar": True},
            headers=auth_headers_for(solicitante)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["estado"] == "pendiente"
        assert data["preaceptada_por_solicitante"] is True
        assert data["preaceptada_por_empresa"] is False

        assert db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first() is None

    def test_dueño_no_confirma_antes_del_comprador(self, client, db_session, solicitante, empresa, monkeypatch):
        import config
        monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
        importador, dueño = empresa
        _cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        response = client.post(
            f"/propuestas/{propuesta.id}/pre-aceptar",
            json={"aceptar": True},
            headers=auth_headers_for(dueño)
        )
        assert response.status_code == 409
        db_session.refresh(propuesta)
        assert propuesta.preaceptada_por_empresa is False


class TestAmbosLadosFinalizan:
    def test_dueño_finaliza_crea_orden_y_el_chat_cuelga_de_ella(self, client, db_session, solicitante, empresa, monkeypatch):
        """Sin asesor asignado el interlocutor sigue siendo el dueño."""
        import config
        monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))

        conversacion_previa = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion.id
        ).first()
        assert conversacion_previa is None

        response = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        assert response.status_code == 200
        assert response.json()["estado"] == "aceptada"

        db_session.refresh(cotizacion)
        assert cotizacion.estado == EstadoCotizacion.orden_activa.value
        assert cotizacion.importador_id == importador.id

        orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
        assert orden is not None
        assert orden.precio_acordado_usd == propuesta.precio_ofrecido_usd
        assert orden.solicitante_id == solicitante.id
        assert orden.importador_id == importador.id

        conversacion = db_session.query(ConversacionChat).filter(ConversacionChat.cotizacion_id == cotizacion.id).first()
        assert conversacion is not None
        assert conversacion.importador_usuario_id == str(dueño.id)
        assert conversacion.orden_id == orden.id

        mensaje_sistema = next(mensaje for mensaje in db_session.query(MensajeChat).filter(
            MensajeChat.conversacion_id == conversacion.id,
            MensajeChat.tipo == TipoMensajeChat.sistema.value
        ).all() if (mensaje.metadata_json or {}).get("tipo_evento") == "solicitud_pago_orden")
        assert mensaje_sistema is not None
        assert "La empresa confirmó la propuesta" in mensaje_sistema.contenido
        assert "Solicitud de pago" in mensaje_sistema.contenido
        assert "US$3.20" in mensaje_sistema.contenido
        assert mensaje_sistema.metadata_json["tipo_evento"] == "solicitud_pago_orden"
        assert mensaje_sistema.metadata_json["orden_id"] == str(orden.id)
        assert "sube el comprobante en la sección «Pago» de la operación" in mensaje_sistema.contenido

    def test_asesor_asignado_no_puede_finalizar_por_la_empresa(self, client, db_session, solicitante, empresa, asesor):
        """El asesor negocia; comprometer a la empresa es de la cuenta dueña.

        El chat que dejó el asesor es justo la evidencia que el dueño revisa
        antes de confirmar, así que dejarle cerrar a él se saltaba el control.
        """
        importador, _dueño = empresa
        _cotizacion, propuesta = _crear_cotizacion_con_propuesta(
            db_session, solicitante, importador.id, asesor_asignado_id=asesor.id
        )

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        response = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(asesor))

        assert response.status_code == 403
        assert "administrador" in response.json()["detail"]

        db_session.refresh(propuesta)
        assert propuesta.estado == EstadoPropuesta.pendiente.value
        assert propuesta.preaceptada_por_empresa is False

    def test_el_chat_sigue_con_el_asesor_tras_cerrar_la_orden(self, client, db_session, solicitante, empresa, asesor):
        """Al crearse la orden el hilo cambia de asunto, no de interlocutor."""
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(
            db_session, solicitante, importador.id, asesor_asignado_id=asesor.id
        )

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        response = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        assert response.status_code == 200
        assert response.json()["estado"] == "aceptada"

        conversacion = db_session.query(ConversacionChat).filter(ConversacionChat.cotizacion_id == cotizacion.id).first()
        assert conversacion is not None
        assert conversacion.importador_usuario_id == str(asesor.id)
        # El mismo hilo pasa a colgar de la orden: es el de seguimiento.
        assert conversacion.orden_id is not None

    def test_otras_propuestas_quedan_rechazadas(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        otra_empresa, _otro_dueño = crear_empresa_importadora(db_session, nombre_empresa="Otra Empresa Competidora", email_dueño="otro_dueño_doble@example.com")
        otra_propuesta = Propuesta(
            id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=otra_empresa.id,
            precio_ofrecido_usd=2.9, tiempo_estimado_entrega="25 días", incoterm="FOB",
            estado=EstadoPropuesta.pendiente
        )
        db_session.add(otra_propuesta)
        db_session.commit()
        db_session.refresh(otra_propuesta)

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        db_session.refresh(otra_propuesta)
        assert otra_propuesta.estado == EstadoPropuesta.rechazada.value

    def test_no_se_puede_modificar_tras_finalizar(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        _cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        response = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": False}, headers=auth_headers_for(dueño))
        assert response.status_code == 400


class TestReversionPreaceptacion:
    def test_solicitante_puede_revertir_antes_de_finalizar(self, client, db_session, solicitante, empresa):
        _importador, _dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, _importador.id)

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        response = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": False}, headers=auth_headers_for(solicitante))

        assert response.status_code == 200
        assert response.json()["preaceptada_por_solicitante"] is False
        assert response.json()["estado"] == "pendiente"


class TestAutorizacion:
    def test_empresa_ajena_no_autorizada(self, client, db_session, solicitante, empresa):
        importador, _dueño = empresa
        _cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        otra_empresa, otro_dueño = crear_empresa_importadora(db_session, nombre_empresa="Empresa Ajena", email_dueño="ajena_doble@example.com")

        response = client.post(
            f"/propuestas/{propuesta.id}/pre-aceptar",
            json={"aceptar": True},
            headers=auth_headers_for(otro_dueño)
        )
        assert response.status_code == 403

    def test_solicitante_ajeno_no_autorizado(self, client, db_session, solicitante, empresa):
        importador, _dueño = empresa
        _cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        otro_solicitante = Usuario(
            id=str(uuid4()), email="otro_solicitante_doble@example.com", password_hash=hash_password("123456789"),
            rol="solicitante", perfil_completo=True, fecha_creacion=datetime.utcnow()
        )
        db_session.add(otro_solicitante)
        db_session.commit()

        response = client.post(
            f"/propuestas/{propuesta.id}/pre-aceptar",
            json={"aceptar": True},
            headers=auth_headers_for(otro_solicitante)
        )
        assert response.status_code == 403

    def test_asesor_no_asignado_no_autorizado(self, client, db_session, solicitante, empresa):
        importador, _dueño = empresa
        _cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)

        otro_asesor = Usuario(
            id=str(uuid4()), email="otro_asesor_doble@example.com", password_hash=hash_password("123456789"),
            rol="asesor", importador_id=importador.id, activo=True, fecha_creacion=datetime.utcnow()
        )
        db_session.add(otro_asesor)
        db_session.commit()

        response = client.post(
            f"/propuestas/{propuesta.id}/pre-aceptar",
            json={"aceptar": True},
            headers=auth_headers_for(otro_asesor)
        )
        assert response.status_code == 403

    def test_propuesta_en_borrador_no_se_puede_preaceptar(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
        propuesta.estado = EstadoPropuesta.borrador
        db_session.commit()

        response = client.post(
            f"/propuestas/{propuesta.id}/pre-aceptar",
            json={"aceptar": True},
            headers=auth_headers_for(dueño)
        )
        assert response.status_code == 400


def test_chat_solo_tras_confirmacion(client, db_session, solicitante, empresa, monkeypatch):
    import config
    monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", False)
    importador, dueño = empresa
    cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
    comprador_headers = auth_headers_for(solicitante)
    empresa_headers = auth_headers_for(dueño)
    perfil_url = f"/cotizantes/{solicitante.id}/perfil-publico"
    assert client.get(perfil_url, headers=empresa_headers).status_code == 403

    anterior = ConversacionChat(
        id=str(uuid4()), cotizacion_id=cotizacion.id,
        solicitante_id=solicitante.id, importador_usuario_id=dueño.id,
    )
    db_session.add(anterior)
    db_session.commit()
    anterior_id = anterior.id
    assert propuesta.contacto_asesor is None
    assert cotizacion.conversacion_id is None
    assert client.post("/chat/iniciar", json={"propuesta_id": propuesta.id}, headers=empresa_headers).status_code == 409
    assert client.put(
        f"/cotizaciones/{cotizacion.id}/propuestas/aceptar",
        json={"importador_id": importador.id},
        headers=comprador_headers,
    ).status_code == 409
    assert client.get(f"/chat/conversaciones/{anterior_id}/mensajes", headers=comprador_headers).status_code == 403
    assert client.post(
        f"/chat/conversaciones/{anterior_id}/mensajes",
        json={"contenido": "Mensaje antes de Conexión", "tipo": "texto"},
        headers=comprador_headers,
    ).status_code == 403
    assert client.post(
        "/chat/ws-ticket",
        json={"conversacion_id": anterior_id},
        headers=comprador_headers,
    ).status_code == 403
    from starlette.websockets import WebSocketDisconnect
    token = comprador_headers["Authorization"].split(" ", 1)[1]
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/chat/{anterior_id}?token={token}"):
            pass
    listado = client.get("/chat/conversaciones", headers=comprador_headers)
    assert listado.status_code == 200
    assert all(c["id"] != anterior_id for c in listado.json())
    assert client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=empresa_headers).status_code == 409

    assert client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=comprador_headers).status_code == 200
    assert db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).first() is None
    assert client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=empresa_headers).status_code == 200

    db_session.expire_all()
    orden = db_session.query(Orden).filter_by(cotizacion_id=cotizacion.id).one()
    actual = db_session.query(ConversacionChat).filter_by(cotizacion_id=cotizacion.id).one()
    assert actual.id != anterior_id
    assert actual.orden_id == orden.id
    assert actual.importador_usuario_id == dueño.id
    assert client.get(perfil_url, headers=empresa_headers).status_code == 200
    assert client.get(f"/chat/conversaciones/{actual.id}/mensajes", headers=comprador_headers).status_code == 200
    assert client.get(f"/chat/conversaciones/{anterior_id}/mensajes", headers=comprador_headers).status_code == 403
    assert propuesta.contacto_asesor is not None


def test_preguntas_por_propuesta_filtran_contactos_y_autorizan_a_las_partes(client, db_session, solicitante, empresa):
    importador, dueño = empresa
    cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
    otra_empresa, otro_dueño = crear_empresa_importadora(db_session, nombre_empresa="Otra pregunta", email_dueño="otra_pregunta@example.com")
    comprador = auth_headers_for(solicitante)
    empresa_headers = auth_headers_for(dueño)
    ajeno = auth_headers_for(otro_dueño)
    ruta = f"/propuestas/{propuesta.id}/preguntas"

    for texto in ("Llama al +57 300 123 4567", "correo persona@example.com", "visita ejemplo.com", "ejemplo punto com", "por WhatsApp", "tres cero cero uno dos tres cuatro cinco seis siete"):
        assert client.post(ruta, json={"texto": texto}, headers=comprador).status_code == 422
    assert client.post(ruta, json={"texto": "¿Incluye caja para 1000 unidades?"}, headers=ajeno).status_code == 404
    creada = client.post(ruta, json={"texto": "¿Incluye caja para 1000 unidades?"}, headers=comprador)
    assert creada.status_code == 201
    assert creada.json()["estado"] == "pendiente"
    from utils.dias_habiles import fin_dias_habiles
    assert datetime.fromisoformat(creada.json()["responder_hasta"]) == fin_dias_habiles(
        datetime.fromisoformat(creada.json()["fecha_pregunta"]), 1
    )
    pregunta_id = creada.json()["id"]
    responder = f"{ruta}/{pregunta_id}/responder"
    assert client.get(ruta, headers=ajeno).status_code == 404
    assert client.post(responder, json={"texto": "Sí"}, headers=comprador).status_code == 403
    assert client.post(responder, json={"texto": "Llama al 3001234567"}, headers=empresa_headers).status_code == 422
    respuesta = client.post(responder, json={"texto": "Sí, incluye caja individual."}, headers=empresa_headers)
    assert respuesta.status_code == 200
    assert respuesta.json()["respuesta"] == "Sí, incluye caja individual."
    assert respuesta.json()["estado"] == "respondida"
    assert client.post(responder, json={"texto": "Otra respuesta"}, headers=empresa_headers).status_code == 409
    pregunta_vencida = PreguntaPropuesta(
        propuesta_id=propuesta.id,
        pregunta="¿Cuál es la vigencia?",
        fecha_pregunta=datetime.utcnow() - timedelta(days=7),
    )
    db_session.add(pregunta_vencida)
    db_session.commit()
    preguntas_visibles = client.get(ruta, headers=comprador).json()
    assert next(item for item in preguntas_visibles if item["id"] == pregunta_id)["respuesta"] == "Sí, incluye caja individual."
    assert next(item for item in preguntas_visibles if item["id"] == pregunta_vencida.id)["estado"] == "vencida"
    assert db_session.query(ConversacionChat).filter_by(cotizacion_id=cotizacion.id).first() is None


def test_aclaracion_dirigida_pausa_y_reanuda_el_tiempo_restante(client, db_session, solicitante, empresa, monkeypatch):
    import config
    from models.aclaracion_cotizacion import AclaracionCotizacion
    from models.notificacion import Notificacion

    monkeypatch.setattr(config, "ACLARACIONES_PREVIAS_HABILITADAS", True)
    importador, dueño = empresa
    ahora = datetime.utcnow()
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_id=importador.id,
        modalidad="dirigida", pais_importacion="China", nombre_producto="Producto con aclaración",
        descripcion_cliente="Descripción suficiente para probar una aclaración previa a la propuesta",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=100, incoterm="FOB",
        estado=EstadoCotizacion.dirigida.value, fecha_publicacion=ahora,
        fecha_limite_propuestas=ahora + timedelta(days=4),
    )
    db_session.add(cotizacion)
    db_session.commit()
    fecha_limite_original = cotizacion.fecha_limite_propuestas
    url = f"/cotizaciones/{cotizacion.id}/aclaraciones"
    comprador = auth_headers_for(solicitante)
    empresa_headers = auth_headers_for(dueño)

    contacto = client.post(url, json={"texto": "Escríbeme al 3001234567"}, headers=empresa_headers)
    assert contacto.status_code == 422
    creada = client.post(url, json={"texto": "¿El producto requiere empaque individual?"}, headers=empresa_headers)
    assert creada.status_code == 201
    assert creada.json()["estado"] == "pendiente"
    assert "importador_id" not in creada.json()
    segunda = client.post(url, json={"texto": "¿Qué tipo de caja debe utilizarse?"}, headers=empresa_headers)
    assert segunda.status_code == 201
    db_session.refresh(cotizacion)
    assert cotizacion.plazo_suspendido_en is not None
    restante = cotizacion.plazo_restante_segundos
    assert restante is not None and restante > 0
    assert len(client.get(url, headers=comprador).json()) == 2
    assert db_session.query(Notificacion).filter_by(usuario_id=solicitante.id, cotizacion_id=cotizacion.id).count() == 2
    cotizacion.fecha_limite_propuestas = datetime.utcnow() - timedelta(seconds=1)
    db_session.commit()
    from services.plazo_solicitud import vencer_solicitudes
    assert vencer_solicitudes(db_session, datetime.utcnow()) == 0
    assert cotizacion.estado == EstadoCotizacion.dirigida.value

    respuesta_contacto = client.post(f"{url}/{creada.json()['id']}/responder", json={"texto": "Escribe al correo x@example.com"}, headers=comprador)
    assert respuesta_contacto.status_code == 422
    respondida = client.post(
        f"{url}/{creada.json()['id']}/responder",
        json={"texto": "Sí, debe llevar empaque individual."},
        headers=comprador,
    )
    assert respondida.status_code == 200
    assert respondida.json()["estado"] == "respondida"
    db_session.refresh(cotizacion)
    assert cotizacion.plazo_suspendido_en is not None
    assert cotizacion.plazo_restante_segundos == restante
    assert db_session.query(Notificacion).filter_by(usuario_id=dueño.id, cotizacion_id=cotizacion.id).count() == 1
    respuesta_segunda = client.post(
        f"{url}/{segunda.json()['id']}/responder",
        json={"texto": "Debe ser caja de cartón corrugado."},
        headers=comprador,
    )
    assert respuesta_segunda.status_code == 200
    db_session.refresh(cotizacion)
    assert cotizacion.plazo_suspendido_en is None
    assert cotizacion.plazo_restante_segundos is None
    assert abs((cotizacion.fecha_limite_propuestas - datetime.utcnow()).total_seconds() - restante) < 1
    assert cotizacion.fecha_limite_propuestas != fecha_limite_original
    assert db_session.query(Notificacion).filter_by(usuario_id=dueño.id, cotizacion_id=cotizacion.id).count() == 2
    assert client.post(
        f"{url}/{creada.json()['id']}/responder", json={"texto": "Otra respuesta"}, headers=comprador
    ).status_code == 409
    assert db_session.query(ConversacionChat).filter_by(cotizacion_id=cotizacion.id).first() is None


def test_aclaraciones_de_solicitud_abierta_no_se_comparten_entre_importadoras(client, db_session, solicitante, empresa, monkeypatch):
    import config
    from models.aclaracion_cotizacion import AclaracionCotizacion
    from models.recepcion_cotizacion import RecepcionCotizacion

    monkeypatch.setattr(config, "ACLARACIONES_PREVIAS_HABILITADAS", True)
    importador, dueño = empresa
    otra_empresa, otro_dueño = crear_empresa_importadora(
        db_session, nombre_empresa="Otra importadora en abierta", email_dueño="otra_abierta_aclaraciones@example.com"
    )
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_id=None,
        modalidad="abierta", pais_importacion="China", nombre_producto="Solicitud abierta con aclaración",
        descripcion_cliente="Descripción suficiente para probar el aislamiento de aclaraciones abiertas",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=100, incoterm="FOB",
        estado=EstadoCotizacion.abierta.value, fecha_publicacion=datetime.utcnow(),
        fecha_limite_propuestas=datetime.utcnow() + timedelta(days=4),
    )
    db_session.add(cotizacion)
    db_session.add_all([
        RecepcionCotizacion(importador_id=importador.id, cotizacion_id=cotizacion.id, modalidad="abierta", entregada=True),
        RecepcionCotizacion(importador_id=otra_empresa.id, cotizacion_id=cotizacion.id, modalidad="abierta", entregada=True),
    ])
    db_session.commit()
    url = f"/cotizaciones/{cotizacion.id}/aclaraciones"
    primera = client.post(url, json={"texto": "¿Cuál es el material solicitado?"}, headers=auth_headers_for(dueño))
    assert primera.status_code == 201
    assert client.get(url, headers=auth_headers_for(otro_dueño)).json() == []
    assert client.get(url, headers=auth_headers_for(solicitante)).json()[0]["id"] == primera.json()["id"]

    segunda = client.post(url, json={"texto": "¿Qué acabado necesita?"}, headers=auth_headers_for(otro_dueño))
    assert segunda.status_code == 201
    visibles_comprador = client.get(url, headers=auth_headers_for(solicitante)).json()
    assert {fila["id"] for fila in visibles_comprador} == {primera.json()["id"], segunda.json()["id"]}
    assert all("importador_id" not in fila for fila in visibles_comprador)
    assert db_session.query(AclaracionCotizacion).filter_by(cotizacion_id=cotizacion.id).count() == 2
    assert cotizacion.plazo_suspendido_en is None


def test_aclaraciones_previas_deshabilitadas_por_defecto(client, db_session, solicitante, empresa, monkeypatch):
    import config

    monkeypatch.setattr(config, "ACLARACIONES_PREVIAS_HABILITADAS", False)
    importador, dueño = empresa
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_id=importador.id,
        modalidad="dirigida", pais_importacion="China", nombre_producto="Solicitud con aclaraciones apagadas",
        descripcion_cliente="Descripción suficiente para probar que el flujo queda apagado",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=100, incoterm="FOB",
        estado=EstadoCotizacion.dirigida.value, fecha_publicacion=datetime.utcnow(),
        fecha_limite_propuestas=datetime.utcnow() + timedelta(days=4),
    )
    db_session.add(cotizacion)
    db_session.commit()
    response = client.post(
        f"/cotizaciones/{cotizacion.id}/aclaraciones",
        json={"texto": "¿El producto requiere empaque individual?"},
        headers=auth_headers_for(dueño),
    )
    assert response.status_code == 409
    assert db_session.query(Cotizacion).filter_by(id=cotizacion.id).one().plazo_suspendido_en is None


def test_bandeja_por_vencer_incluye_plazos_pendientes(client, db_session, solicitante, empresa):
    from conftest import crear_usuario_con_token
    from models.propuesta import PreguntaPropuesta

    importador, _ = empresa
    cotizacion, propuesta = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
    # Por vencer = todavía no vence: un plazo en el instante actual ya pasó
    # cuando llega la petición.
    cotizacion.fecha_limite_propuestas = datetime.utcnow() + timedelta(hours=1)
    propuesta.preaceptada_por_solicitante = True
    propuesta.confirmar_hasta = datetime.utcnow()
    pendiente = PreguntaPropuesta(propuesta_id=propuesta.id, pregunta="¿Incluye caja?", fecha_pregunta=datetime.utcnow() - timedelta(days=7))
    respondida = PreguntaPropuesta(propuesta_id=propuesta.id, pregunta="¿Tiene garantía?", respuesta="Sí", fecha_pregunta=datetime.utcnow() - timedelta(days=7))
    db_session.add_all([pendiente, respondida])
    db_session.commit()
    _, admin = crear_usuario_con_token(db_session, rol="admin")
    ruta = "/cotizaciones/revision/por-vencer"
    assert client.get(ruta, headers=auth_headers_for(solicitante)).status_code == 403
    response = client.get(ruta, headers=admin)
    assert response.status_code == 200
    resultados = response.json()
    assert {(item["tipo"], item["id"]) for item in resultados} == {
        ("recepcion", cotizacion.id), ("eleccion", propuesta.id), ("pregunta", pendiente.id),
    }


def test_solo_una_propuesta_elegida_a_la_vez(client, db_session, solicitante, empresa, monkeypatch):
    import config
    monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
    importador, _ = empresa
    cotizacion, primera = _crear_cotizacion_con_propuesta(db_session, solicitante, importador.id)
    otra_empresa, _ = crear_empresa_importadora(db_session, nombre_empresa="Otra elegible", email_dueño="otra_elegible@example.com")
    segunda = Propuesta(id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=otra_empresa.id,
                        precio_ofrecido_usd=5, tiempo_estimado_entrega="30 días", incoterm="FOB",
                        estado=EstadoPropuesta.pendiente)
    db_session.add(segunda)
    db_session.commit()
    headers = auth_headers_for(solicitante)
    primera_url = f"/propuestas/{primera.id}/pre-aceptar"
    segunda_url = f"/propuestas/{segunda.id}/pre-aceptar"
    assert client.post(primera_url, json={"aceptar": True}, headers=headers).status_code == 200
    assert client.post(segunda_url, json={"aceptar": True}, headers=headers).status_code == 409
    assert client.post(primera_url, json={"aceptar": False}, headers=headers).status_code == 200
    assert client.post(segunda_url, json={"aceptar": True}, headers=headers).status_code == 200
