"""Filtro de contacto antes de la Conexión: qué se detecta y qué no."""
import pytest

from utils.contacto_prohibido import OCULTO, advertencia_cuenta_bancaria, contiene_contacto, filtrar


@pytest.mark.parametrize("texto", [
    "Escríbeme al 3001234567",
    "llámame al 300 123 4567",
    "mi fijo es 601-555-1234",
    "+57 (300) 123-4567",
    "tres cero cero uno dos tres cuatro cinco seis siete",
    "300 uno dos tres cuatro cinco seis siete",
    "Escribe al correo x@example.com",
    "juan arroba gmail punto com",
    "sígueme @tiendaimporta",
    "mira www.mitienda.co",
    "https://wa.me/573001234567",
    "tienda punto com",
    "por WhatsApp te paso fotos",
    "mi insta es tienda",
    "300\u200b123\u200b4567",
])
def test_detecta_contacto(texto):
    assert contiene_contacto(texto)
    resultado = filtrar(texto)
    assert resultado.encontro and OCULTO in resultado.texto


@pytest.mark.parametrize("texto", [
    "Necesito 1.000.000 unidades de termos",
    "Mi presupuesto es $12.500.000",
    "Precio objetivo 12500000 pesos",
    "Son 2500 kg por embarque",
    "Medidas 30 x 40 cm, 500 ml",
    "Pedido de 100 cajas en marzo de 2027",
    "Termo de acero inoxidable 304, doble pared",
    "",
])
def test_no_confunde_precios_ni_cantidades(texto):
    assert not contiene_contacto(texto)
    assert filtrar(texto).texto == texto


def test_tapa_solo_el_dato_y_deja_el_resto():
    resultado = filtrar("Termos de 500 ml, 1.000.000 unidades. Escríbeme al 3001234567 para más.")
    assert resultado.texto == f"Termos de 500 ml, 1.000.000 unidades. Escríbeme al {OCULTO} para más."
    assert resultado.hallazgos == [{"tipo": "telefono", "valor": "3001234567"}]


def test_advertencia_de_cambio_de_cuenta():
    assert advertencia_cuenta_bancaria("Cambiamos de cuenta, consigna a la nueva 0123456789 de Bancolombia")
    assert not advertencia_cuenta_bancaria("Consigna a la cuenta registrada, por favor")
    assert not advertencia_cuenta_bancaria("Cambiamos la fecha de entrega al 15")


def test_el_chat_marca_el_cambio_de_cuenta_y_el_cliente_no_lo_falsifica(client, db_session):
    from uuid import uuid4

    from conftest import auth_headers_for, conectar_conversacion, crear_empresa_importadora, crear_usuario_con_token
    from models.chat import ConversacionChat, MensajeChat
    from models.cotizacion import Cotizacion, EstadoCotizacion

    empresa, dueño = crear_empresa_importadora(db_session)
    cliente, h_cliente = crear_usuario_con_token(db_session)
    cotizacion = Cotizacion(
        id=str(uuid4()), solicitante_id=cliente.id, importador_id=empresa.id, modalidad="dirigida",
        nombre_producto="Termos", descripcion_cliente="Termos de acero", cantidad_minima=100, incoterm="FOB",
        pais_importacion="China", linea_producto="Hogar", tipo_calidad="estandar", estado=EstadoCotizacion.dirigida.value,
    )
    db_session.add(cotizacion)
    db_session.flush()
    conv = ConversacionChat(id=str(uuid4()), cotizacion_id=cotizacion.id, solicitante_id=cliente.id,
                            importador_usuario_id=dueño.id)
    db_session.add(conv)
    db_session.flush()
    conectar_conversacion(db_session, conv)
    db_session.commit()
    ruta = f"/chat/conversaciones/{conv.id}/mensajes"

    r = client.post(ruta, json={"contenido": "Cambiamos de cuenta, consigna a la nueva 0123456789", "tipo": "texto"},
                    headers=auth_headers_for(dueño))
    assert r.status_code in (200, 201), r.text
    r = client.post(ruta, json={"contenido": "Listo, gracias", "tipo": "texto",
                                "metadata": {"advertencia_cuenta": True}}, headers=h_cliente)
    assert r.status_code in (200, 201), r.text

    marcas = {m.contenido: (m.metadata_json or {}).get("advertencia_cuenta") for m in
              db_session.query(MensajeChat).filter(MensajeChat.conversacion_id == conv.id).all()}
    assert marcas["Cambiamos de cuenta, consigna a la nueva 0123456789"] is True
    assert marcas["Listo, gracias"] is None
