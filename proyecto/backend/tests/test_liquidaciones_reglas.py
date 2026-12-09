from datetime import datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from liquidaciones.esquemas import NovedadEntrada, ReservaEntrada
from liquidaciones import servicio
from liquidaciones.servicio import transicion_entrega_valida


@pytest.mark.parametrize(
    ("metodo", "actual", "siguiente", "lado"),
    [
        ("comprador_recoge", "pendiente", "listo_para_recoger", "vendedor"),
        ("comprador_recoge", "listo_para_recoger", "recogido", "comprador"),
        ("vendedor_despacha", "pendiente", "despachado", "vendedor"),
        ("vendedor_despacha", "despachado", "recibido", "comprador"),
    ],
)
def test_transiciones_de_entrega_solo_permiten_el_siguiente_estado(metodo, actual, siguiente, lado):
    assert transicion_entrega_valida(metodo, actual, siguiente, lado)


@pytest.mark.parametrize(
    ("metodo", "actual", "siguiente", "lado"),
    [
        ("ambas", "pendiente", "despachado", "vendedor"),
        ("comprador_recoge", "pendiente", "recogido", "comprador"),
        ("vendedor_despacha", "pendiente", "recibido", "comprador"),
        ("vendedor_despacha", "recibido", "despachado", "vendedor"),
    ],
)
def test_transiciones_de_entrega_rechazan_metodo_lado_o_estado_incorrectos(metodo, actual, siguiente, lado):
    assert not transicion_entrega_valida(metodo, actual, siguiente, lado)


def test_reserva_solo_acepta_modalidad_de_entrega_concreta():
    assert ReservaEntrada().metodo_entrega is None
    assert ReservaEntrada(metodo_entrega="comprador_recoge").metodo_entrega == "comprador_recoge"
    with pytest.raises(ValidationError):
        ReservaEntrada(metodo_entrega="ambas")


def test_novedad_rechaza_descripcion_vacia():
    with pytest.raises(ValidationError):
        NovedadEntrada(contenido="   ")


def test_aviso_de_disponibilidad_no_reserva_el_lote(monkeypatch):
    notificaciones = []
    suscripcion = {"_id": "aviso-1", "cuenta": "usuario:1"}
    avisos = SimpleNamespace(
        find=lambda *_: [suscripcion],
        update_one=lambda *_: SimpleNamespace(modified_count=1),
    )
    db = SimpleNamespace(avisos_disponibilidad=avisos)
    monkeypatch.setattr(servicio.avisos, "avisar", lambda *args, **kwargs: notificaciones.append(kwargs))

    servicio._notificar_disponibilidad(
        db, None, {"_id": "lote-1", "estado": "publicado", "nombre": "Lote disponible"},
    )

    assert len(notificaciones) == 1
    assert notificaciones[0]["tipo"] == "liquidacion_disponible"
    assert "No se reservó automáticamente" in notificaciones[0]["mensaje"]


@pytest.mark.parametrize("accion", ["estado", "soporte", "novedad"])
def test_acciones_de_operacion_devuelven_su_detalle(monkeypatch, accion):
    operacion_id = "operacion-1"
    operacion = {
        "_id": operacion_id,
        "estado": "vendida" if accion == "estado" else "activa",
        "estado_entrega": "pendiente",
        "lote": {"entrega": "comprador_recoge", "nombre": "Lote"},
        "cuenta_vendedor": "empresa:vendedor",
        "cuenta_comprador": "usuario:comprador",
        # Con los pagos encendidos, el lote solo se entrega con un comprobante confirmado.
        "comprobantes_pago": [{"id": "comprobante-1", "estado": "confirmado"}],
    }
    db = SimpleNamespace(operaciones=SimpleNamespace(
        update_one=lambda *args, **kwargs: SimpleNamespace(modified_count=1),
    ))
    usuario = {"user_id": "usuario-1"}
    resultado = {"id": operacion_id}
    detalle_recibido = []

    monkeypatch.setattr(servicio, "_operacion_visible", lambda *_: operacion)
    monkeypatch.setattr(servicio, "_lado", lambda *_: "vendedor")
    monkeypatch.setattr(servicio, "_ahora", lambda: datetime(2026, 1, 1))
    monkeypatch.setattr(servicio, "obtener_activacion", lambda *_: {"contacto": "Vendedor"})
    monkeypatch.setattr(servicio, "detalle_operacion", lambda *args, **kwargs: detalle_recibido.append(args[3]) or resultado)
    monkeypatch.setattr(servicio.chat_reserva, "avisar_en_chat", lambda *args, **kwargs: None)
    monkeypatch.setattr(servicio.chat_reserva, "registrar_mensaje", lambda *args, **kwargs: None)
    monkeypatch.setattr(servicio.avisos, "avisar", lambda *args, **kwargs: None)
    monkeypatch.setattr(servicio.archivos, "reclamar", lambda *args, **kwargs: [{"id": "archivo-1"}])
    monkeypatch.setattr(servicio.archivos, "ref_documento", lambda *_: {"nombre": "soporte.pdf"})

    if accion == "estado":
        salida = servicio.actualizar_estado_entrega(db, None, usuario, operacion_id, "listo_para_recoger")
    elif accion == "soporte":
        salida = servicio.adjuntar_soporte_entrega(db, None, usuario, operacion_id, "archivo-1")
    else:
        salida = servicio.reportar_novedad(db, None, usuario, operacion_id, "Caja averiada")

    assert salida == resultado
    assert detalle_recibido == [operacion_id]


def test_sin_pago_confirmado_el_vendedor_no_entrega(monkeypatch):
    from fastapi import HTTPException

    operacion = {
        "_id": "operacion-2",
        "estado": "vendida",
        "estado_entrega": "pendiente",
        "lote": {"entrega": "vendedor_despacha", "nombre": "Lote"},
        "comprobantes_pago": [{"id": "comprobante-1", "estado": "enviado"}],
    }
    monkeypatch.setattr(servicio, "_operacion_visible", lambda *_: operacion)
    monkeypatch.setattr(servicio, "_lado", lambda *_: "vendedor")
    with pytest.raises(HTTPException) as error:
        servicio.actualizar_estado_entrega(SimpleNamespace(), None, {"user_id": "u"}, "operacion-2", "despachado")
    assert error.value.status_code == 409
    assert "confirma el comprobante" in error.value.detail
