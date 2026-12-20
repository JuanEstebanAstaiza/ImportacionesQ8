import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from fastapi import status

from utils.security import create_access_token
from conftest import registro_payload, registrar_verificado, crear_usuario_con_token

class TestListarCotizaciones:
    """Tests para el endpoint GET /cotizaciones"""
    
    def test_listar_cotizaciones_sin_autenticacion(self, client):
        """Intentar listar cotizaciones sin autenticación"""
        response = client.get("/cotizaciones")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_listar_cotizaciones_vacio(self, client, auth_headers_test_user):
        """Listar cotizaciones cuando no hay ninguna"""
        response = client.get("/cotizaciones", headers=auth_headers_test_user)
        
        assert response.status_code == status.HTTP_200_OK
        assert isinstance(response.json(), list)
        assert len(response.json()) == 0

class TestCrearCotizacion:
    """Tests para el endpoint POST /cotizaciones"""
    
    def test_crear_cotizacion_sin_autenticacion(self, client):
        """Intentar crear cotización sin autenticación"""
        response = client.post("/cotizaciones", json={
            "modalidad": "abierta",
            "pais_importacion": "China",
            "nombre_producto": "Camisetas personalizadas",
            "descripcion_cliente": "Necesito 500 camisetas con mi logo impreso en algodón premium",
            "linea_producto": "Textiles",
            "tipo_calidad": "estandar",
            "cantidad_minima": 500,
            "incoterm": "FOB"
        })
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_crear_cotizacion_sin_role_solicitante(self, client, db_session):
        """Intentar crear cotización sin rol de solicitante"""
        _, headers = crear_usuario_con_token(db_session, rol="importador")
        
        response = client.post("/cotizaciones", json={
            "modalidad": "abierta",
            "pais_importacion": "China",
            "nombre_producto": "Camisetas personalizadas",
            "descripcion_cliente": "Necesito 500 camisetas con mi logo impreso en algodón premium",
            "linea_producto": "Textiles",
            "tipo_calidad": "estandar",
            "cantidad_minima": 500,
            "incoterm": "FOB"
        }, headers=headers)
        
        assert response.status_code == status.HTTP_403_FORBIDDEN
    
    def test_crear_cotizacion_dirigida_sin_importador_id(self, client, monkeypatch):
        """Intentar crear cotización dirigida sin importador_id"""
        data = registrar_verificado(client, monkeypatch, "solicitante@example.com")
        token = data["access_token"]
        
        # Intentar crear cotización dirigida sin importador_id - debería fallar
        response = client.post("/cotizaciones", json={
            "modalidad": "dirigida",
            "pais_importacion": "China",
            "nombre_producto": "Camisetas personalizadas",
            "descripcion_cliente": "Necesito 500 camisetas con mi logo impreso en algodón premium",
            "linea_producto": "Textiles",
            "tipo_calidad": "estandar",
            "cantidad_minima": 500,
            "incoterm": "FOB"
        }, headers={"Authorization": f"Bearer {token}"})
        
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "importador_id" in response.json()["detail"]
    
    def test_crear_cotizacion_dirigida_con_importador_no_existente(self, client, monkeypatch):
        """Intentar crear cotización dirigida con importador que no existe"""
        from uuid import uuid4

        data = registrar_verificado(client, monkeypatch, "solicitante2@example.com")
        token = data["access_token"]
        
        # Intentar crear cotización dirigida con importador inexistente - debería fallar
        response = client.post("/cotizaciones", json={
            "modalidad": "dirigida",
            "importador_id": str(uuid4()),
            "pais_importacion": "China",
            "nombre_producto": "Camisetas personalizadas",
            "descripcion_cliente": "Necesito 500 camisetas con mi logo impreso en algodón premium",
            "linea_producto": "Textiles",
            "tipo_calidad": "estandar",
            "cantidad_minima": 500,
            "incoterm": "FOB"
        }, headers={"Authorization": f"Bearer {token}"})
        
        assert response.status_code == status.HTTP_404_NOT_FOUND
    
    def test_crear_cotizacion_dirigida_exitosa(self, client, monkeypatch, db_session):
        """Crear cotización dirigida exitosamente"""
        _, _admin_h = crear_usuario_con_token(db_session, rol="admin"); token_admin = _admin_h["Authorization"].split(" ", 1)[1]

        importador_response = client.post("/admin/importadores", json={
            "nombre_empresa": "Importadora Test",
            "especialidad_producto": ["Textiles"],
            "paises_origen": ["China"],
            "tiempo_respuesta_promedio": "24h",
            "email_dueño": "dueño_cotiz_dirigida@example.com",
            "password_dueño": "ClaveSegura1"
        }, headers={"Authorization": f"Bearer {token_admin}"})

        assert importador_response.status_code == status.HTTP_201_CREATED
        importador_id = importador_response.json()["importador"]["id"]
        
        # Registrar usuario solicitante y obtener token
        token_solicitante = registrar_verificado(client, monkeypatch, "solicitante3@example.com")["access_token"]
        
        # Crear cotización dirigida - debería funcionar
        response = client.post("/cotizaciones", json={
            "modalidad": "dirigida",
            "importador_id": importador_id,
            "pais_importacion": "China",
            "nombre_producto": "Camisetas personalizadas",
            "descripcion_cliente": "Necesito 500 camisetas con mi logo impreso en algodón premium",
            "linea_producto": "Textiles",
            "tipo_calidad": "estandar",
            "cantidad_minima": 500,
            "incoterm": "FOB"
        }, headers={"Authorization": f"Bearer {token_solicitante}"})
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["modalidad"] == "dirigida"
        assert data["estado"] == "en_revision"
    
    def test_crear_cotizacion_abierta_exitosa(self, client, monkeypatch, db_session):
        """Crear cotización abierta exitosamente"""
        # Una cotización abierta no se dirige a ninguna empresa, así que no
        # necesita un importador creado de antemano.
        token_solicitante = registrar_verificado(client, monkeypatch, "solicitante4@example.com")["access_token"]
        
        # Crear cotización abierta - debería funcionar
        response = client.post("/cotizaciones", json={
            "modalidad": "abierta",
            "pais_importacion": "China",
            "nombre_producto": "Camisetas personalizadas",
            "descripcion_cliente": "Necesito 500 camisetas con mi logo impreso en algodón premium",
            "linea_producto": "Textiles",
            "tipo_calidad": "estandar",
            "cantidad_minima": 500,
            "incoterm": "FOB"
        }, headers={"Authorization": f"Bearer {token_solicitante}"})
        
        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["modalidad"] == "abierta"
        assert data["estado"] == "en_revision"

    def test_maximo_dos_solicitudes_abiertas_en_curso(self, client, db_session, monkeypatch):
        from models.cotizacion import Cotizacion
        from services import modulos

        monkeypatch.setattr(modulos, "activo", lambda db, modulo: modulo == "cotizaciones_abiertas")
        usuario, headers = crear_usuario_con_token(db_session, rol="solicitante")
        payload = {
            "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Producto",
            "descripcion_cliente": "Descripción del producto de prueba", "linea_producto": "Textiles",
            "tipo_calidad": "estandar", "cantidad_minima": 10, "incoterm": "FOB",
        }
        primera = client.post("/cotizaciones", json=payload, headers=headers)
        segunda = client.post("/cotizaciones", json=payload, headers=headers)
        assert primera.status_code == 201
        assert segunda.status_code == 201
        tercera = client.post("/cotizaciones", json=payload, headers=headers)
        assert tercera.status_code == 409
        assert "2 solicitudes abiertas" in tercera.json()["detail"]
        cotizacion = db_session.query(Cotizacion).filter_by(id=primera.json()["id"]).one()
        cotizacion.estado = "cancelada"
        db_session.commit()
        assert client.post("/cotizaciones", json=payload, headers=headers).status_code == 201

    def test_plazo_y_vencimiento_liberan_cupo_sin_afectar_historicas(self, client, db_session, monkeypatch):
        from datetime import datetime, timedelta
        from models.cotizacion import Cotizacion
        from services import modulos
        from services.plazo_solicitud import vencer_solicitudes
        from utils.dias_habiles import fin_dias_habiles

        monkeypatch.setattr(modulos, "activo", lambda db, modulo: modulo == "cotizaciones_abiertas")
        _, headers = crear_usuario_con_token(db_session, rol="solicitante")
        _, admin = crear_usuario_con_token(db_session, rol="admin")
        payload = {
            "modalidad": "abierta", "pais_importacion": "China", "nombre_producto": "Producto",
            "descripcion_cliente": "Descripción del producto de prueba", "linea_producto": "Textiles",
            "tipo_calidad": "estandar", "cantidad_minima": 10, "incoterm": "FOB",
            "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina", "tiene_proveedor": False,
        }
        primera = client.post("/cotizaciones", json=payload, headers=headers).json()
        primera = client.post(f"/cotizaciones/{primera['id']}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=admin).json()
        inicio = datetime.fromisoformat(primera["fecha_publicacion"])
        assert datetime.fromisoformat(primera["fecha_limite_propuestas"]) == fin_dias_habiles(inicio, 3)
        segunda = client.post("/cotizaciones", json=payload, headers=headers).json()
        segunda = client.post(f"/cotizaciones/{segunda['id']}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=admin).json()
        cotizacion = db_session.query(Cotizacion).filter_by(id=primera["id"]).one()
        cotizacion.fecha_limite_propuestas = datetime.utcnow() - timedelta(seconds=1)
        historica = db_session.query(Cotizacion).filter_by(id=segunda["id"]).one()
        historica.fecha_publicacion = None
        historica.fecha_limite_propuestas = None
        db_session.commit()
        assert client.post("/cotizaciones", json=payload, headers=headers).status_code == 201
        db_session.refresh(cotizacion)
        assert cotizacion.estado == "vencida"
        assert vencer_solicitudes(db_session, datetime.utcnow()) == 0
        db_session.refresh(historica)
        assert historica.estado == "abierta"

    def test_listar_cotizaciones_actualiza_vencidas_sin_tocar_historial_sin_fecha(
        self, client, db_session,
    ):
        from datetime import datetime, timedelta
        from models.cotizacion import Cotizacion, EstadoCotizacion
        from models.evento import Evento
        from models.notificacion import Notificacion

        usuario, headers = crear_usuario_con_token(db_session, rol="solicitante")
        otro_usuario, _ = crear_usuario_con_token(db_session, rol="solicitante")
        _, admin_headers = crear_usuario_con_token(db_session, rol="admin")
        vencida = Cotizacion(
            id=str(uuid4()), solicitante_id=usuario.id, modalidad="abierta",
            pais_importacion="China", nombre_producto="Solicitud vencida",
            descripcion_cliente="Descripción suficiente", linea_producto="Textiles",
            tipo_calidad="estandar", cantidad_minima=10, incoterm="FOB",
            estado=EstadoCotizacion.abierta.value,
            fecha_limite_propuestas=datetime.utcnow() - timedelta(seconds=1),
        )
        historica = Cotizacion(
            id=str(uuid4()), solicitante_id=usuario.id, modalidad="abierta",
            pais_importacion="China", nombre_producto="Solicitud histórica",
            descripcion_cliente="Descripción suficiente", linea_producto="Textiles",
            tipo_calidad="estandar", cantidad_minima=10, incoterm="FOB",
            estado=EstadoCotizacion.abierta.value,
        )
        de_otro = Cotizacion(
            id=str(uuid4()), solicitante_id=otro_usuario.id, modalidad="abierta",
            pais_importacion="China", nombre_producto="Solicitud de otra persona",
            descripcion_cliente="Descripción suficiente", linea_producto="Textiles",
            tipo_calidad="estandar", cantidad_minima=10, incoterm="FOB",
            estado=EstadoCotizacion.abierta.value,
            fecha_limite_propuestas=datetime.utcnow() - timedelta(seconds=1),
        )
        db_session.add_all([vencida, historica, de_otro])
        db_session.commit()

        response = client.get("/cotizaciones", headers=headers)

        assert response.status_code == 200
        estados = {fila["id"]: fila["estado"] for fila in response.json()}
        assert estados[vencida.id] == EstadoCotizacion.vencida.value
        assert estados[historica.id] == EstadoCotizacion.abierta.value
        assert de_otro.estado == EstadoCotizacion.abierta.value
        assert db_session.query(Evento).filter_by(
            cotizacion_id=vencida.id, tipo="solicitud_vencida",
        ).count() == 1
        assert db_session.query(Notificacion).filter_by(
            usuario_id=usuario.id, tipo="cotizacion",
        ).count() == 1

        pendientes = client.get("/cotizaciones/revision/por-vencer", headers=admin_headers)
        assert pendientes.status_code == 200
        db_session.refresh(de_otro)
        assert de_otro.estado == EstadoCotizacion.vencida.value
        assert all(item["cotizacion_id"] != de_otro.id for item in pendientes.json())

    def test_revision_devuelta_reenvio_y_publicacion_dirigida(self, client, db_session, monkeypatch):
        import config
        from datetime import datetime
        from conftest import crear_empresa_importadora, auth_headers_for
        from models.evento import Evento
        from models.recepcion_cotizacion import RecepcionCotizacion
        from services import modulos
        from utils.dias_habiles import fin_dias_habiles

        monkeypatch.setattr(modulos, "activo", lambda db, modulo: False)
        monkeypatch.setattr(config, "CHAT_SOLO_TRAS_CONEXION", True)
        empresa, dueño = crear_empresa_importadora(db_session)
        comprador, comprador_h = crear_usuario_con_token(db_session, rol="solicitante")
        admin, admin_h = crear_usuario_con_token(db_session, rol="admin")
        _, ajeno_h = crear_usuario_con_token(db_session, rol="solicitante")
        empresa_h = auth_headers_for(dueño)
        payload = {
            "modalidad": "dirigida", "importador_id": empresa.id, "pais_importacion": "China",
            "nombre_producto": "Producto", "descripcion_cliente": "Una descripción del producto",
            "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 10,
        }
        creada = client.post("/cotizaciones", json=payload, headers=comprador_h)
        assert creada.status_code == 201
        cotizacion_id = creada.json()["id"]
        ruta = f"/cotizaciones/{cotizacion_id}"
        assert creada.json()["estado"] == "en_revision"
        assert creada.json()["fecha_publicacion"] is None
        assert client.get(ruta, headers=empresa_h).status_code == 404
        assert client.post(f"{ruta}/reclamar", headers=empresa_h).status_code == 404
        assert not db_session.query(RecepcionCotizacion).filter_by(cotizacion_id=cotizacion_id).count()
        assert client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=comprador_h).status_code == 403
        assert client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=admin_h).status_code == 409
        assert client.post(f"{ruta}/revision", json={"accion": "devolver"}, headers=admin_h).status_code == 422
        devuelta = client.post(f"{ruta}/revision", json={"accion": "devolver", "mensaje": "Agrega foto y ciudad."}, headers=admin_h)
        assert devuelta.status_code == 200 and devuelta.json()["estado"] == "devuelta"
        cambios = {"nombre_producto": "Producto corregido", "descripcion_cliente": "Una descripción corregida, teléfono 3001234567",
                   "cantidad_minima": 10, "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina", "fotos_producto": ["/foto.png"], "tiene_proveedor": False}
        cambios_sin_respuesta_proveedor = {k: v for k, v in cambios.items() if k != "tiene_proveedor"}
        assert client.put(f"{ruta}/reenviar", json=cambios_sin_respuesta_proveedor, headers=comprador_h).status_code == 422
        assert client.put(f"{ruta}/reenviar", json=cambios, headers=ajeno_h).status_code == 404
        reenviada = client.put(f"{ruta}/reenviar", json=cambios, headers=comprador_h)
        assert reenviada.status_code == 200 and reenviada.json()["estado"] == "en_revision"
        publicada = client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=admin_h)
        assert publicada.status_code == 200
        assert publicada.json()["estado"] == "dirigida"
        inicio = datetime.fromisoformat(publicada.json()["fecha_publicacion"])
        assert datetime.fromisoformat(publicada.json()["fecha_limite_propuestas"]) == fin_dias_habiles(inicio, 3)
        assert db_session.query(RecepcionCotizacion).filter_by(cotizacion_id=cotizacion_id, entregada=True).count() == 1
        detalle_empresa = client.get(ruta, headers=empresa_h)
        assert detalle_empresa.status_code == 200
        assert detalle_empresa.json()["solicitante_id"] is None
        assert "3001234567" not in detalle_empresa.json()["descripcion_cliente"]
        # Se tapa el teléfono, no la descripción entera.
        assert detalle_empresa.json()["descripcion_cliente"] == "Una descripción corregida, teléfono [dato de contacto oculto]"
        bandeja = client.get(f"/importadores/{empresa.id}/solicitudes-dirigidas", headers=empresa_h).json()
        assert bandeja[0]["solicitante_id"] is None
        assert "3001234567" not in bandeja[0]["descripcion_cliente"]
        assert client.post(f"{ruta}/revision", json={"accion": "publicar", "categoria": "Textiles"}, headers=admin_h).status_code == 409
        eventos = db_session.query(Evento).filter(Evento.cotizacion_id == cotizacion_id).all()
        assert any(e.tipo == "solicitud_devolver" and e.usuario_id == admin.id for e in eventos)
        assert any(e.tipo == "solicitud_publicar" and e.usuario_id == admin.id for e in eventos)
        assert any(e.tipo == "solicitud_reenviada" and e.usuario_id == comprador.id for e in eventos)

    def test_adjunto_proveedor_requiere_revision_y_destinatario(self, client, db_session, monkeypatch):
        from conftest import crear_empresa_importadora, auth_headers_for
        from models.documental import Archivo
        from services import modulos
        from services.catalogos import es_cotizacion_proveedor_visible

        monkeypatch.setattr(modulos, "activo", lambda db, modulo: False)
        empresa, dueño = crear_empresa_importadora(db_session)
        _, otro_dueño = crear_empresa_importadora(db_session)
        comprador, comprador_h = crear_usuario_con_token(db_session, rol="solicitante")
        _, admin_h = crear_usuario_con_token(db_session, rol="admin")
        archivo = Archivo(id=str(uuid4()), owner_user_id=comprador.id, nombre="cotizacion.pdf",
                          extension="pdf", mime_type="application/pdf", tipo_recurso="documento", origen="cotizacion")
        db_session.add(archivo)
        db_session.commit()
        payload = {
            "modalidad": "dirigida", "importador_id": empresa.id, "pais_importacion": "China",
            "nombre_producto": "Producto", "descripcion_cliente": "Una descripción del producto",
            "linea_producto": "Textiles", "tipo_calidad": "estandar", "cantidad_minima": 10,
            "foto_producto": "/imagen.png", "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina", "tiene_proveedor": True,
            "cotizacion_proveedor_archivo_id": archivo.id,
        }
        creada = client.post("/cotizaciones", json=payload, headers=comprador_h)
        assert creada.status_code == 201
        ruta = f"/cotizaciones/{creada.json()['id']}/revision"
        assert not es_cotizacion_proveedor_visible(db_session, archivo.id, dueño)
        assert client.get(f"/documentos/archivos/{archivo.id}/descargar", headers=auth_headers_for(dueño)).status_code == 403
        assert client.post(ruta, json={"accion": "publicar", "categoria": "Textiles"}, headers=admin_h).status_code == 409
        publicada = client.post(ruta, json={"accion": "publicar", "categoria": "Textiles", "proveedor_revisado": True}, headers=admin_h)
        assert publicada.status_code == 200
        assert es_cotizacion_proveedor_visible(db_session, archivo.id, dueño)
        assert not es_cotizacion_proveedor_visible(db_session, archivo.id, otro_dueño)
        assert client.get(f"/documentos/archivos/{archivo.id}/descargar", headers=auth_headers_for(otro_dueño)).status_code == 403
        payload["cotizacion_proveedor_archivo_id"] = str(uuid4())
        assert client.post("/cotizaciones", json=payload, headers=comprador_h).status_code == 422

class TestObtenerCotizacion:
    """Tests para el endpoint GET /cotizaciones/{id}"""
    
    def test_obtener_cotizacion_sin_autenticacion(self, client):
        """Intentar obtener cotización sin autenticación"""
        response = client.get("/cotizaciones/cualquier-id")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
    
    def test_obtener_cotizacion_no_existente(self, client, auth_headers_test_user):
        """Intentar obtener una cotización que no existe"""
        from uuid import uuid4
        
        response = client.get(f"/cotizaciones/{uuid4()}", headers=auth_headers_test_user)
        
        assert response.status_code == status.HTTP_404_NOT_FOUND

class TestCotizacionModel:
    """Tests para el modelo ORM Cotización"""
    
    def test_modelo_cotizacion_campos(self, db_session):
        """Verificar que el modelo Cotización tiene todos los campos necesarios"""
        from models.cotizacion import Cotizacion
        
        cotizacion = Cotizacion(
            id="550e8400-e29b-41d4-a716-446655440000",
            solicitante_id="660f9500-f39c-52e5-b827-557766551111",
            importador_id=None,
            modalidad="abierta",
            pais_importacion="China",
            nombre_producto="Camisetas personalizadas",
            descripcion_cliente="Necesito 500 camisetas con mi logo impreso en algodón premium",
            linea_producto="Textiles",
            tipo_calidad="estandar",
            cantidad_minima=500,
            incoterm="FOB",
            estado="abierta"
        )
        
        db_session.add(cotizacion)
        db_session.commit()
        
        # Verificar que se guardó correctamente
        saved = db_session.query(Cotizacion).filter_by(id=cotizacion.id).first()
        assert saved is not None
        assert saved.modalidad == "abierta"
        assert saved.estado == "abierta"

class TestCotizacionSchemas:
    """Tests para los esquemas Pydantic de Cotización"""
    
    def test_cotizacion_create_valid(self):
        """Validar esquema CotizacionCreate con datos válidos"""
        from schemas.cotizacion import CotizacionCreate
        
        cotizacion = CotizacionCreate(
            modalidad="abierta",
            pais_importacion="China",
            nombre_producto="Camisetas personalizadas",
            descripcion_cliente="Necesito 500 camisetas con mi logo impreso en algodón premium",
            linea_producto="Textiles",
            tipo_calidad="estandar",
            cantidad_minima=500,
            incoterm="FOB",
            link_referencia="alibaba.com/product-detail/camiseta.html",
        )
        
        assert cotizacion.modalidad == "abierta"
        assert cotizacion.cantidad_minima >= 1
    
    def test_cotizacion_create_invalid_modalidad(self):
        """Validar esquema CotizacionCreate con modalidad inválida"""
        from schemas.cotizacion import CotizacionCreate
        
        # Modalidad no válida - debería fallar la validación
        with pytest.raises(Exception):
            cotizacion = CotizacionCreate(
                modalidad="invalida",  # No es "dirigida" ni "abierta"
                pais_importacion="China",
                nombre_producto="Camisetas personalizadas",
                descripcion_cliente="Necesito 500 camisetas con mi logo impreso en algodón premium",
                linea_producto="Textiles",
                tipo_calidad="estandar",
                cantidad_minima=500,
                incoterm="FOB"
            )
    
    def test_cotizacion_create_invalid_cantidad(self):
        """Validar esquema CotizacionCreate con cantidad inválida"""
        from schemas.cotizacion import CotizacionCreate
        
        # Cantidad mínima menor a 1 - debería fallar la validación
        with pytest.raises(Exception):
            cotizacion = CotizacionCreate(
                modalidad="abierta",
                pais_importacion="China",
                nombre_producto="Camisetas personalizadas",
                descripcion_cliente="Necesito 500 camisetas con mi logo impreso en algodón premium",
                linea_producto="Textiles",
                tipo_calidad="estandar",
                cantidad_minima=0,  # Cantidad inválida
                incoterm="FOB"
            )

class TestCotizacionEndpointsIntegration:
    """Tests de integración para el flujo completo de cotizaciones"""
    
    def test_flujo_completo_cotizacion_dirigida(self, client, monkeypatch, db_session):
        """Probar el flujo completo de una cotización dirigida"""
        # 1. Generar token admin (el auto-registro de admin está cerrado) y crear importador
        _, _admin_h = crear_usuario_con_token(db_session, rol="admin"); token_admin = _admin_h["Authorization"].split(" ", 1)[1]
        
        importador_response = client.post("/admin/importadores", json={
            "nombre_empresa": "Importadora Dirigida",
            "especialidad_producto": ["Textiles"],
            "paises_origen": ["China"],
            "tiempo_respuesta_promedio": "24h",
            "email_dueño": "dueño_flujo_dirigida@example.com",
            "password_dueño": "ClaveSegura1"
        }, headers={"Authorization": f"Bearer {token_admin}"})

        assert importador_response.status_code == status.HTTP_201_CREATED
        importador_id = importador_response.json()["importador"]["id"]
        
        # 2. Registrar solicitante y obtener token
        token_solicitante = registrar_verificado(client, monkeypatch, "solicitante5@example.com")["access_token"]
        
        # 3. Crear cotización dirigida
        response_cotizacion = client.post("/cotizaciones", json={
            "modalidad": "dirigida",
            "importador_id": importador_id,
            "pais_importacion": "China",
            "nombre_producto": "Pantalones con logo",
            "descripcion_cliente": "Necesito 1000 pantalones con mi marca bordada",
            "linea_producto": "Textiles",
            "tipo_calidad": "premium",
            "cantidad_minima": 1000,
            "incoterm": "CIF",
            "ciudad_entrega": "Medellín", "lugar_recepcion": "Oficina",
            "foto_producto": "/foto.png",
            "fotos_producto": ["/foto.png"],
            "tiene_proveedor": False,
        }, headers={"Authorization": f"Bearer {token_solicitante}"})
        
        assert response_cotizacion.status_code == status.HTTP_201_CREATED
        cotizacion_id = response_cotizacion.json()["id"]
        # Entra a revisión y el equipo de Zarpi la publica.
        assert response_cotizacion.json()["estado"] == "en_revision"
        publicada = client.post(f"/cotizaciones/{cotizacion_id}/revision", json={"accion": "publicar", "categoria": "Textiles"},
                                headers={"Authorization": f"Bearer {token_admin}"})
        assert publicada.status_code == status.HTTP_200_OK, publicada.text
        
        # 4. Listar cotizaciones del solicitante (debería ver la nueva)
        response_listar = client.get("/cotizaciones", headers={"Authorization": f"Bearer {token_solicitante}"})
        
        assert response_listar.status_code == status.HTTP_200_OK
        cotizaciones = response_listar.json()
        assert len(cotizaciones) >= 1
        
        # 5. Obtener detalles de la cotización creada
        response_detalle = client.get(f"/cotizaciones/{cotizacion_id}", headers={"Authorization": f"Bearer {token_solicitante}"})
        
        assert response_detalle.status_code == status.HTTP_200_OK
        data = response_detalle.json()
        assert data["modalidad"] == "dirigida"
        assert data["estado"] == "dirigida"

class TestImportadoresEndpointsIntegration:
    """Tests de integración para el flujo completo de importadores"""
    
    def test_flujo_completo_importador(self, client, db_session):
        """Probar el flujo completo de un importador"""
        # 1. Generar token admin (el auto-registro de admin está cerrado)
        _, _admin_h = crear_usuario_con_token(db_session, rol="admin"); token_admin = _admin_h["Authorization"].split(" ", 1)[1]
        
        # 2. Crear importador + dueño (única vía oficial)
        response_crear = client.post("/admin/importadores", json={
            "nombre_empresa": "Importadora Completa",
            "especialidad_producto": ["Textiles", "Electrónica"],
            "paises_origen": ["China", "Vietnam"],
            "tiempo_respuesta_promedio": "12h",
            "calificacion_promedio": 4.5,
            "capacidad_volumen": 50000,
            "email_dueño": "dueño_flujo_completo@example.com",
            "password_dueño": "ClaveSegura1"
        }, headers={"Authorization": f"Bearer {token_admin}"})

        assert response_crear.status_code == status.HTTP_201_CREATED
        importador_id = response_crear.json()["importador"]["id"]
        
        # 3. Listar importadores (debería ver el nuevo)
        response_listar = client.get("/importadores")
        
        assert response_listar.status_code == status.HTTP_200_OK
        importadores = response_listar.json()
        assert len(importadores) >= 1
        
        # 4. Obtener detalles del importador creado
        response_detalle = client.get(f"/importadores/{importador_id}", headers={"Authorization": f"Bearer {token_admin}"})
        
        assert response_detalle.status_code == status.HTTP_200_OK
        data = response_detalle.json()
        assert data["nombre_empresa"] == "Importadora Completa"
        assert data["estado"] == "activo"