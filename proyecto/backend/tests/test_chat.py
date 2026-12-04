"""Tests del chat de negociación (Fase 4): creación de conversación al aceptar
una propuesta, mensajes REST, autorización de conversación (IDOR) y WebSocket."""
import pytest
from uuid import uuid4
from datetime import datetime
from fastapi import status

from models.usuario import Usuario
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.propuesta import Propuesta, EstadoPropuesta
from models.chat import ConversacionChat, MensajeChat
from utils.security import hash_password, create_access_token
from conftest import crear_empresa_importadora, auth_headers_for


@pytest.fixture()
def solicitante(db_session):
    user = Usuario(
        id=str(uuid4()),
        email="solicitante_chat@example.com",
        password_hash=hash_password("123456789"),
        rol="solicitante",
        perfil_completo=True,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def otro_solicitante(db_session):
    user = Usuario(
        id=str(uuid4()),
        email="otro_solicitante_chat@example.com",
        password_hash=hash_password("123456789"),
        rol="solicitante",
        perfil_completo=True,
        fecha_creacion=datetime.utcnow()
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def empresa(db_session):
    return crear_empresa_importadora(db_session, nombre_empresa="Empresa Chat", email_dueño="dueño_chat@example.com")


@pytest.fixture()
def cotizacion_aceptada_con_asesor(db_session, solicitante, empresa):
    """Cotización dirigida, reclamada por un asesor y con propuesta aceptada:
    dispara la creación automática de la conversación de chat con ESE asesor."""
    importador, dueño = empresa
    asesor = Usuario(
        id=str(uuid4()), email="trab_chat@example.com", password_hash=hash_password("123456789"),
        rol="asesor", importador_id=importador.id, activo=True, fecha_creacion=datetime.utcnow()
    )
    db_session.add(asesor)

    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_id=importador.id,
        modalidad="dirigida", pais_importacion="China", nombre_producto="Producto Chat",
        descripcion_cliente="Descripción de prueba para el flujo de chat de negociación",
        linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=100,
        precio_objetivo_usd=1.0, incoterm="FOB", estado=EstadoCotizacion.propuestas_recibidas,
        asesor_asignado_id=asesor.id
    )
    db_session.add(cotizacion)

    propuesta = Propuesta(
        id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=importador.id,
        precio_ofrecido_usd=0.9, tiempo_estimado_entrega="30 días", incoterm="FOB",
        estado=EstadoPropuesta.pendiente
    )
    db_session.add(propuesta)
    db_session.commit()

    return cotizacion, asesor


def _propuesta_de(db_session, cotizacion):
    return db_session.query(Propuesta).filter(Propuesta.cotizacion_id == str(cotizacion.id)).first()


def _conectar(client, db_session, solicitante, dueño, cotizacion):
    """El comprador elige y la cuenta dueña confirma: eso abre la Conexión."""
    propuesta = _propuesta_de(db_session, cotizacion)
    r = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True},
                    headers=auth_headers_for(solicitante))
    assert r.status_code == status.HTTP_200_OK, r.text
    r = client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True},
                    headers=auth_headers_for(dueño))
    assert r.status_code == status.HTTP_200_OK, r.text


class TestCreacionConversacionAlAceptar:
    def test_negociar_no_abre_chat_antes_de_la_conexion(
        self, client, db_session, solicitante, empresa, cotizacion_aceptada_con_asesor
    ):
        importador, _ = empresa
        cotizacion, _ = cotizacion_aceptada_con_asesor
        token = create_access_token(str(solicitante.id), "solicitante")

        response = client.put(
            f"/cotizaciones/{cotizacion.id}/propuestas/aceptar",
            json={"importador_id": str(importador.id)},
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == status.HTTP_200_OK
        assert db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == str(cotizacion.id)
        ).first() is None

    def test_la_conexion_crea_conversacion_con_asesor_asignado(
        self, client, db_session, solicitante, empresa, cotizacion_aceptada_con_asesor
    ):
        _, dueño = empresa
        cotizacion, asesor = cotizacion_aceptada_con_asesor
        _conectar(client, db_session, solicitante, dueño, cotizacion)

        conversacion = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == str(cotizacion.id)
        ).first()
        assert conversacion is not None
        assert conversacion.orden_id
        assert conversacion.importador_usuario_id == str(asesor.id)
        assert conversacion.solicitante_id == str(solicitante.id)
        primero = db_session.query(MensajeChat).filter(MensajeChat.conversacion_id == conversacion.id).first()
        assert primero is not None and "Cuenta Registrada" in primero.contenido

    def test_la_conexion_sin_asesor_asigna_al_dueño(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        cotizacion = Cotizacion(
            id=str(uuid4()), solicitante_id=solicitante.id, importador_id=importador.id,
            modalidad="dirigida", pais_importacion="China", nombre_producto="Producto Sin Asesor",
            descripcion_cliente="Descripción de prueba sin asesor asignado a la cotización",
            linea_producto="Textiles", tipo_calidad="estandar", cantidad_minima=100,
            precio_objetivo_usd=1.0, incoterm="FOB", estado=EstadoCotizacion.propuestas_recibidas
        )
        db_session.add(cotizacion)
        propuesta = Propuesta(
            id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=importador.id,
            precio_ofrecido_usd=0.9, tiempo_estimado_entrega="30 días", incoterm="FOB",
            estado=EstadoPropuesta.pendiente
        )
        db_session.add(propuesta)
        db_session.commit()

        _conectar(client, db_session, solicitante, dueño, cotizacion)

        conversacion = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == str(cotizacion.id)
        ).first()
        assert conversacion is not None
        assert conversacion.importador_usuario_id == str(dueño.id)


def test_archivo_personal_y_no_leidos(client, db_session, solicitante, otro_solicitante, empresa):
    _, dueño = empresa
    conversacion = ConversacionChat(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_usuario_id=dueño.id,
        archivada_por={str(solicitante.id): True},
    )
    db_session.add(conversacion)
    db_session.commit()
    url = f"/chat/conversaciones/{conversacion.id}/archivado"
    h_cliente, h_empresa = auth_headers_for(solicitante), auth_headers_for(dueño)

    def fila(headers):
        response = client.get("/chat/conversaciones", headers=headers)
        assert response.status_code == 200, response.text
        return next(c for c in response.json() if c["id"] == conversacion.id)

    assert fila(h_cliente)["archivada"] is True
    assert fila(h_empresa)["archivada"] is False
    assert client.put(url, json={"archivada": True}, headers=auth_headers_for(otro_solicitante)).status_code == 403
    assert client.put(url, json={"archivada": True}, headers=h_empresa).status_code == 200
    assert client.put(url, json={"archivada": True}, headers=h_empresa).status_code == 200
    assert client.put(url, json={"archivada": False}, headers=h_cliente).status_code == 200
    assert fila(h_cliente)["archivada"] is False
    assert fila(h_empresa)["archivada"] is True

    r = client.post(f"/chat/conversaciones/{conversacion.id}/mensajes",
                    json={"contenido": "Mensaje pendiente"}, headers=h_cliente)
    assert r.status_code == 201, r.text
    assert fila(h_empresa)["no_leidos"] == 1
    assert client.post(f"/chat/conversaciones/{conversacion.id}/leida", headers=h_empresa).status_code == 204
    assert fila(h_empresa)["no_leidos"] == 0
    assert fila(h_empresa)["archivada"] is True
    assert client.put(url, json={"archivada": False}, headers=h_empresa).status_code == 200
    assert fila(h_empresa)["archivada"] is False


class TestMensajesRest:
    def test_solicitante_puede_leer_y_enviar_mensajes(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        token = create_access_token(str(solicitante.id), "solicitante")
        headers = {"Authorization": f"Bearer {token}"}

        response = client.post(
            f"/chat/conversaciones/{conversacion.id}/mensajes",
            json={"contenido": "Hola, ¿cuál es el costo final?"},
            headers=headers
        )
        assert response.status_code == status.HTTP_201_CREATED

        response_get = client.get(f"/chat/conversaciones/{conversacion.id}/mensajes", headers=headers)
        assert response_get.status_code == status.HTTP_200_OK
        assert len(response_get.json()) == 1

    def test_usuario_de_otra_conversacion_no_puede_leer_mensajes(self, client, db_session, solicitante, otro_solicitante, empresa):
        importador, dueño = empresa
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        token_ajeno = create_access_token(str(otro_solicitante.id), "solicitante")
        response = client.get(
            f"/chat/conversaciones/{conversacion.id}/mensajes",
            headers={"Authorization": f"Bearer {token_ajeno}"}
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_usuario_de_otra_empresa_no_puede_escribir(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        otro_importador, otro_dueño = crear_empresa_importadora(
            db_session, nombre_empresa="Empresa Chat Ajena", email_dueño="ajena_chat@example.com"
        )
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        response = client.post(
            f"/chat/conversaciones/{conversacion.id}/mensajes",
            json={"contenido": "Intento de intrusión"},
            headers=auth_headers_for(otro_dueño)
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_conversacion_no_existente_devuelve_404(self, client, solicitante):
        token = create_access_token(str(solicitante.id), "solicitante")
        response = client.get(f"/chat/conversaciones/{uuid4()}/mensajes", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_listar_mis_conversaciones(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        token = create_access_token(str(solicitante.id), "solicitante")
        response = client.get("/chat/conversaciones", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == status.HTTP_200_OK
        assert len(response.json()) == 1


class TestWebSocketChat:
    def test_websocket_sin_token_es_rechazado(self, client, db_session, solicitante, empresa):
        importador, dueño = empresa
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/chat/{conversacion.id}"):
                pass

    def test_websocket_con_token_valido_intercambia_mensajes(self, client, db_session, monkeypatch, solicitante, empresa):
        """Sin Redis disponible, el WebSocket degrada a eco directo al propio emisor
        (confirmación de envío), en vez de esperar el reenvío vía Pub/Sub."""
        importador, dueño = empresa
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        import config
        original_redis = config.redis_client
        config.redis_client = None

        try:
            token = create_access_token(str(solicitante.id), "solicitante")
            with client.websocket_connect(f"/ws/chat/{conversacion.id}?token={token}") as websocket:
                websocket.send_json({"contenido": "Hola por WebSocket", "tipo": "texto"})
                data = websocket.receive_json()
                assert data["contenido"] == "Hola por WebSocket"
                assert data["remitente_id"] == str(solicitante.id)
        finally:
            config.redis_client = original_redis

        mensaje_guardado = db_session.query(MensajeChat).filter(
            MensajeChat.conversacion_id == str(conversacion.id)
        ).first()
        assert mensaje_guardado is not None
        assert mensaje_guardado.contenido == "Hola por WebSocket"

    def test_websocket_usuario_no_autorizado_es_rechazado(self, client, db_session, solicitante, otro_solicitante, empresa):
        importador, dueño = empresa
        conversacion = ConversacionChat(
            id=str(uuid4()), cotizacion_id=str(uuid4()), solicitante_id=solicitante.id,
            importador_usuario_id=dueño.id
        )
        db_session.add(conversacion)
        db_session.commit()

        token_ajeno = create_access_token(str(otro_solicitante.id), "solicitante")
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/chat/{conversacion.id}?token={token_ajeno}"):
                pass
