"""Ciclo de vida del chat: doble confirmación → Conexión → seguimiento.

El recorrido que cubre este archivo:

1. Reclamar una cotización no abre el canal con el cliente.
2. Elegir la propuesta tampoco abre el canal; la empresa debe confirmar.
3. La doble confirmación crea la orden y el chat de Conexión.
5. La empresa coordina al asesor por un canal interno que el cliente no ve, y
   el asesor mueve el estado de la orden.
"""
import pytest
from uuid import uuid4
from datetime import datetime

from models.chat import ConversacionChat, MensajeChat, TipoConversacion, TipoMensajeChat
from models.cotizacion import Cotizacion, EstadoCotizacion
from models.orden import EstadoOrden, Orden
from models.propuesta import EstadoPropuesta, Propuesta
from models.usuario import Usuario
from utils.security import hash_password
from conftest import auth_headers_for, confirmar_pago_orden, crear_empresa_importadora, subir_soporte_etapa


@pytest.fixture()
def solicitante(db_session):
    user = Usuario(
        id=str(uuid4()), email="solicitante_flujochat@example.com",
        password_hash=hash_password("123456789"), rol="solicitante",
        nombre="Cliente Flujo", perfil_completo=True, fecha_creacion=datetime.utcnow(),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def empresa(db_session):
    return crear_empresa_importadora(
        db_session,
        nombre_empresa="Empresa Flujo Chat",
        email_dueño="dueño_flujochat@example.com",
    )


@pytest.fixture()
def asesor(db_session, empresa):
    importador, _dueño = empresa
    user = Usuario(
        id=str(uuid4()), email="asesor_flujochat@example.com",
        password_hash=hash_password("123456789"), rol="asesor",
        nombre="Asesor Flujo", importador_id=importador.id, activo=True,
        fecha_creacion=datetime.utcnow(),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def otro_asesor(db_session, empresa):
    importador, _dueño = empresa
    user = Usuario(
        id=str(uuid4()), email="asesor2_flujochat@example.com",
        password_hash=hash_password("123456789"), rol="asesor",
        nombre="Asesor Ajeno", importador_id=importador.id, activo=True,
        fecha_creacion=datetime.utcnow(),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _crear_cotizacion(db_session, solicitante, importador_id, *, asesor_asignado_id=None):
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=solicitante.id, importador_id=importador_id,
        modalidad="dirigida", pais_importacion="China", nombre_producto="Producto Flujo Chat",
        descripcion_cliente="Descripción suficientemente larga para el flujo de chat",
        linea_producto="Textil", tipo_calidad="estandar", cantidad_minima=100,
        precio_objetivo_usd=3.0, incoterm="FOB", estado=EstadoCotizacion.dirigida,
        asesor_asignado_id=asesor_asignado_id,
    )
    db_session.add(cotizacion)
    db_session.commit()
    db_session.refresh(cotizacion)
    return cotizacion


def _con_propuesta(db_session, cotizacion, importador_id):
    cotizacion.estado = EstadoCotizacion.propuestas_recibidas
    propuesta = Propuesta(
        id=str(uuid4()), cotizacion_id=cotizacion.id, importador_id=importador_id,
        precio_ofrecido_usd=3.1, tiempo_estimado_entrega="30 días", incoterm="FOB",
        estado=EstadoPropuesta.pendiente,
    )
    db_session.add(propuesta)
    db_session.commit()
    db_session.refresh(propuesta)
    return propuesta


class TestChatAlReclamar:
    def test_reclamar_no_abre_el_canal_con_el_cliente(self, client, db_session, solicitante, empresa, asesor):
        importador, _dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)

        response = client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        assert response.status_code == 200

        conversacion = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion.id
        ).first()
        assert conversacion is None

    def test_el_cliente_no_ve_un_chat_antes_de_la_conexion(self, client, db_session, solicitante, empresa, asesor):
        importador, _dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))

        response = client.get("/chat/conversaciones", headers=auth_headers_for(solicitante))
        assert response.status_code == 200
        assert response.json() == []

    def test_reclamar_no_deja_mensajes_de_chat(self, client, db_session, solicitante, empresa, asesor):
        importador, _dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))

        assert db_session.query(MensajeChat).count() == 0

    def test_reclamar_no_duplica_un_hilo_existente(self, client, db_session, solicitante, empresa, asesor):
        """Un hilo heredado no se duplica y permanece inaccesible sin orden."""
        importador, dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        db_session.add(ConversacionChat(
            id=str(uuid4()), tipo=TipoConversacion.negociacion.value,
            cotizacion_id=cotizacion.id, solicitante_id=solicitante.id,
            importador_usuario_id=str(dueño.id),
        ))
        db_session.commit()

        response = client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        assert response.status_code == 200
        assert client.get(
            f"/chat/conversaciones/{db_session.query(ConversacionChat).filter_by(cotizacion_id=cotizacion.id).one().id}/mensajes",
            headers=auth_headers_for(solicitante),
        ).status_code == 403

        hilos = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion.id
        ).all()
        assert len(hilos) == 1


class TestSeguimientoTrasLaOrden:
    def test_la_conexion_crea_el_chat_solo_tras_ambas_confirmaciones(self, client, db_session, solicitante, empresa, asesor):
        importador, dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        propuesta = _con_propuesta(db_session, cotizacion, importador.id)

        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        assert db_session.query(ConversacionChat).filter_by(cotizacion_id=cotizacion.id).first() is None
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
        confirmar_pago_orden(db_session, orden)
        assert orden is not None

        conversacion = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion.id
        ).first()
        # La conversación nace ligada a la orden, después de la confirmación mutua.
        assert conversacion.orden_id == orden.id
        assert conversacion.importador_usuario_id == str(asesor.id)

    def test_el_asesor_asignado_mueve_el_estado_de_la_orden(self, client, db_session, solicitante, empresa, asesor):
        importador, dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        propuesta = _con_propuesta(db_session, cotizacion, importador.id)
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
        confirmar_pago_orden(db_session, orden)
        subir_soporte_etapa(client, db_session, orden.id, dueño, EstadoOrden.en_produccion.value)

        response = client.put(
            f"/ordenes/{orden.id}/estado",
            json={"estado": EstadoOrden.en_produccion.value},
            headers=auth_headers_for(asesor),
        )
        assert response.status_code == 200

        db_session.refresh(orden)
        assert orden.estado == EstadoOrden.en_produccion.value

    def test_el_cambio_de_estado_queda_anotado_en_el_chat(self, client, db_session, solicitante, empresa, asesor):
        importador, dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        propuesta = _con_propuesta(db_session, cotizacion, importador.id)
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
        confirmar_pago_orden(db_session, orden)
        subir_soporte_etapa(client, db_session, orden.id, dueño, EstadoOrden.en_produccion.value)
        client.put(
            f"/ordenes/{orden.id}/estado",
            json={"estado": EstadoOrden.en_produccion.value},
            headers=auth_headers_for(asesor),
        )

        conversacion = db_session.query(ConversacionChat).filter(
            ConversacionChat.cotizacion_id == cotizacion.id
        ).first()
        mensajes = db_session.query(MensajeChat).filter(
            MensajeChat.conversacion_id == conversacion.id,
            MensajeChat.tipo == TipoMensajeChat.sistema.value,
        ).all()
        # El cliente lee "en producción", no "en_produccion".
        assert any("en producción" in m.contenido for m in mensajes)

    def test_la_mueve_operaciones_aunque_no_la_lleve_y_el_cotizador_no(self, client, db_session, solicitante, empresa, asesor, otro_asesor):
        importador, dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        propuesta = _con_propuesta(db_session, cotizacion, importador.id)
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(solicitante))
        client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))

        orden = db_session.query(Orden).filter(Orden.cotizacion_id == cotizacion.id).first()
        confirmar_pago_orden(db_session, orden)

        response = client.put(
            f"/ordenes/{orden.id}/estado",
            json={"estado": EstadoOrden.en_produccion.value},
            headers=auth_headers_for(otro_asesor),
        )
        # La asignación solo informa: la mueve cualquiera con el rol de operaciones.
        # Falta el soporte de la etapa, no el permiso.
        assert response.status_code == 409

        otro_asesor.roles_empresa = "cotizador"
        db_session.commit()
        response = client.put(
            f"/ordenes/{orden.id}/estado",
            json={"estado": EstadoOrden.en_produccion.value},
            headers=auth_headers_for(otro_asesor),
        )
        assert response.status_code == 403


class TestCanalInterno:
    def test_el_dueño_abre_el_canal_con_su_asesor(self, client, db_session, empresa, asesor):
        _importador, dueño = empresa

        response = client.post(
            "/chat/interno",
            json={"asesor_id": str(asesor.id), "mensaje_inicial": "Marca la orden como despachada mañana."},
            headers=auth_headers_for(dueño),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["tipo"] == "interna"
        assert data["cotizacion_id"] is None
        assert data["contraparte_nombre"] == "Asesor Flujo"

    def test_reabrirlo_reutiliza_el_mismo_hilo(self, client, db_session, empresa, asesor):
        _importador, dueño = empresa

        primero = client.post("/chat/interno", json={"asesor_id": str(asesor.id)}, headers=auth_headers_for(dueño))
        segundo = client.post("/chat/interno", json={"asesor_id": str(asesor.id)}, headers=auth_headers_for(dueño))

        assert primero.json()["id"] == segundo.json()["id"]
        assert db_session.query(ConversacionChat).filter(
            ConversacionChat.tipo == TipoConversacion.interna.value
        ).count() == 1

    def test_el_asesor_abre_el_suyo_sin_indicar_nada(self, client, db_session, empresa, asesor):
        _importador, _dueño = empresa

        response = client.post("/chat/interno", json={}, headers=auth_headers_for(asesor))
        assert response.status_code == 201
        assert response.json()["importador_usuario_id"] == str(asesor.id)
        assert response.json()["contraparte_nombre"] == "Empresa Flujo Chat"

    def test_el_asesor_no_puede_abrir_el_de_un_compañero(self, client, db_session, empresa, asesor, otro_asesor):
        """Indicar otro asesor no debe colarlo en la coordinación ajena."""
        _importador, _dueño = empresa

        response = client.post(
            "/chat/interno",
            json={"asesor_id": str(otro_asesor.id)},
            headers=auth_headers_for(asesor),
        )
        assert response.status_code == 201
        # Se ignora el asesor pedido: el hilo devuelto es el suyo.
        assert response.json()["importador_usuario_id"] == str(asesor.id)

    def test_el_cliente_no_ve_ni_lee_el_canal_interno(self, client, db_session, solicitante, empresa, asesor):
        _importador, dueño = empresa
        interno = client.post(
            "/chat/interno",
            json={"asesor_id": str(asesor.id), "mensaje_inicial": "Coordinación interna"},
            headers=auth_headers_for(dueño),
        ).json()

        listado = client.get("/chat/conversaciones", headers=auth_headers_for(solicitante))
        assert listado.status_code == 200
        assert all(hilo["id"] != interno["id"] for hilo in listado.json())

        directo = client.get(
            f"/chat/conversaciones/{interno['id']}/mensajes",
            headers=auth_headers_for(solicitante),
        )
        assert directo.status_code == 403

    def test_un_asesor_de_otra_empresa_no_lo_lee(self, client, db_session, empresa, asesor):
        _importador, dueño = empresa
        interno = client.post(
            "/chat/interno", json={"asesor_id": str(asesor.id)}, headers=auth_headers_for(dueño)
        ).json()

        otra_empresa, _otro_dueño = crear_empresa_importadora(
            db_session, nombre_empresa="Empresa Rival Flujo", email_dueño="dueño_rival_flujo@example.com"
        )
        intruso = Usuario(
            id=str(uuid4()), email="asesor_rival_flujo@example.com",
            password_hash=hash_password("123456789"), rol="asesor",
            importador_id=otra_empresa.id, activo=True, fecha_creacion=datetime.utcnow(),
        )
        db_session.add(intruso)
        db_session.commit()

        response = client.get(
            f"/chat/conversaciones/{interno['id']}/mensajes",
            headers=auth_headers_for(intruso),
        )
        assert response.status_code == 403

    def test_el_dueño_no_puede_abrirlo_con_un_asesor_de_otra_empresa(self, client, db_session, empresa):
        _importador, dueño = empresa
        otra_empresa, _otro_dueño = crear_empresa_importadora(
            db_session, nombre_empresa="Empresa Tercera Flujo", email_dueño="dueño_tercero_flujo@example.com"
        )
        ajeno = Usuario(
            id=str(uuid4()), email="asesor_tercero_flujo@example.com",
            password_hash=hash_password("123456789"), rol="asesor",
            importador_id=otra_empresa.id, activo=True, fecha_creacion=datetime.utcnow(),
        )
        db_session.add(ajeno)
        db_session.commit()

        response = client.post(
            "/chat/interno", json={"asesor_id": str(ajeno.id)}, headers=auth_headers_for(dueño)
        )
        assert response.status_code == 404


def _conectar(client, db_session, cotizacion, importador_id, cliente, dueño):
    """El comprador elige una propuesta y la importadora la confirma: abre la Conexión y su chat."""
    propuesta = _con_propuesta(db_session, cotizacion, importador_id)
    client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(cliente))
    client.post(f"/propuestas/{propuesta.id}/pre-aceptar", json={"aceptar": True}, headers=auth_headers_for(dueño))


class TestQuienEstaAlOtroLado:
    """Identidad de la contraparte en cada conversación.

    La cabecera del chat mostraba siempre el mismo rótulo genérico y las
    iniciales de la empresa importadora, así que ni el asesor distinguía a un
    cliente de otro ni el cliente sabía qué persona le escribía. La interfaz
    pinta lo que devuelven estos campos, de modo que tienen que identificar a
    la persona concreta y su papel, y cambiar según quién pregunta.
    """

    def test_el_cliente_ve_a_la_persona_de_la_empresa_y_su_rol(
        self, client, db_session, solicitante, empresa, asesor
    ):
        importador, _dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        _conectar(client, db_session, cotizacion, importador.id, solicitante, _dueño)

        hilo = client.get("/chat/conversaciones", headers=auth_headers_for(solicitante)).json()[0]

        assert hilo["contraparte_nombre"] == "Asesor Flujo"
        assert hilo["contraparte_rol"] == "asesor"
        assert hilo["contraparte_id"] == str(asesor.id)
        # La empresa acompaña al nombre, no lo sustituye.
        assert hilo["contraparte_empresa"] == "Empresa Flujo Chat"

    def test_la_empresa_ve_al_cliente_en_el_mismo_hilo(
        self, client, db_session, solicitante, empresa, asesor
    ):
        importador, _dueño = empresa
        cotizacion = _crear_cotizacion(db_session, solicitante, importador.id)
        client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
        _conectar(client, db_session, cotizacion, importador.id, solicitante, _dueño)

        hilo = client.get("/chat/conversaciones", headers=auth_headers_for(asesor)).json()[0]

        assert hilo["contraparte_nombre"] == "Cliente Flujo"
        assert hilo["contraparte_rol"] == "solicitante"
        assert hilo["contraparte_id"] == str(solicitante.id)
        # Un cliente no pertenece a ninguna importadora.
        assert hilo["contraparte_empresa"] is None

    def test_dos_clientes_distintos_no_se_confunden(
        self, client, db_session, solicitante, empresa, asesor
    ):
        importador, _dueño = empresa
        otro = Usuario(
            id=str(uuid4()), email="otro_cliente_flujochat@example.com",
            password_hash=hash_password("123456789"), rol="solicitante",
            nombre="Cliente Dos", perfil_completo=True, fecha_creacion=datetime.utcnow(),
        )
        db_session.add(otro)
        db_session.commit()

        for cliente in (solicitante, otro):
            cotizacion = _crear_cotizacion(db_session, cliente, importador.id)
            client.post(f"/cotizaciones/{cotizacion.id}/reclamar", headers=auth_headers_for(asesor))
            _conectar(client, db_session, cotizacion, importador.id, cliente, _dueño)

        hilos = client.get("/chat/conversaciones", headers=auth_headers_for(asesor)).json()

        nombres = {h["contraparte_nombre"] for h in hilos}
        ids = {h["contraparte_id"] for h in hilos}
        assert nombres == {"Cliente Flujo", "Cliente Dos"}
        assert len(ids) == 2

    def test_el_canal_interno_identifica_al_asesor_y_a_la_empresa(
        self, client, db_session, empresa, asesor
    ):
        """El mismo hilo, leído desde los dos lados, nombra al otro."""
        _importador, dueño = empresa

        visto_por_la_empresa = client.post(
            "/chat/interno",
            json={"asesor_id": str(asesor.id)},
            headers=auth_headers_for(dueño),
        ).json()
        assert visto_por_la_empresa["contraparte_nombre"] == "Asesor Flujo"
        assert visto_por_la_empresa["contraparte_rol"] == "asesor"
        assert visto_por_la_empresa["contraparte_id"] == str(asesor.id)

        # `POST /chat/interno` reutiliza el hilo existente, así que es el mismo.
        visto_por_el_asesor = client.post(
            "/chat/interno", json={}, headers=auth_headers_for(asesor)
        ).json()
        assert visto_por_el_asesor["id"] == visto_por_la_empresa["id"]
        assert visto_por_el_asesor["contraparte_nombre"] == "Empresa Flujo Chat"
        assert visto_por_el_asesor["contraparte_rol"] == "importador"
