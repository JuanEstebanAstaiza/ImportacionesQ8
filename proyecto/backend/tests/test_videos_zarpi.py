"""Contenido › Videos: un espacio por lugar, que el admin cambia sin código."""
import pytest

from services.videos_zarpi import reproductor

YT = "https://youtu.be/dQw4w9WgXcQ"
BASE = {"titulo": "Importar de China es más fácil", "pie": "30 s", "boton_texto": "Cotiza gratis"}


def _guardar(client, auth_headers_admin, lugar="inicio", **datos):
    return client.put(f"/videos/admin/{lugar}", json={**BASE, **datos}, headers=auth_headers_admin)


@pytest.mark.parametrize("url, esperado", [
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ?feature=share", "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?"),
    ("youtu.be/dQw4w9WgXcQ", "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?"),
    ("https://vimeo.com/123456789/abcdef1234", "https://player.vimeo.com/video/123456789?h=abcdef1234&"),
    ("https://player.vimeo.com/video/123456789?h=abcdef1234", "https://player.vimeo.com/video/123456789?h=abcdef1234&"),
    ("https://vimeo.com/123456789", "https://player.vimeo.com/video/123456789?autoplay"),
    ("https://iframe.mediadelivery.net/play/759/eb1c4f77-0cda-46be-b47d-1118ad7c2ffe",
     "https://iframe.mediadelivery.net/embed/759/eb1c4f77-0cda-46be-b47d-1118ad7c2ffe?"),
])
def test_enlaces_admitidos(url, esperado):
    assert reproductor(url)["embed_url"].startswith(esperado)


@pytest.mark.parametrize("url", [
    "https://drive.google.com/file/d/abc/view", "javascript:alert(1)", "https://evil.com/embed/dQw4w9WgXcQ",
    "https://www.youtube.com/@zarpi", "https://vimeo.com.evil.com/123456789",
])
def test_enlaces_rechazados(url):
    with pytest.raises(ValueError):
        reproductor(url)


def test_apagado_no_sale_y_encendido_si(client, auth_headers_admin):
    assert client.get("/videos").json() == {}
    assert _guardar(client, auth_headers_admin, url_vertical=YT, activo=False).status_code == 200
    assert client.get("/videos").json() == {}

    r = _guardar(client, auth_headers_admin, url_vertical=YT, activo=True)
    assert r.status_code == 200
    fila = next(v for v in r.json() if v["lugar"] == "inicio")
    assert fila["actualizado_por"] and fila["fecha_actualizacion"]
    video = client.get("/videos").json()["inicio"]
    assert video["boton_texto"] == "Cotiza gratis"
    assert video["vertical"]["portada"].startswith("https://i.ytimg.com/")
    assert video["horizontal"] is None


def test_cambiar_el_enlace_reemplaza_el_anterior(client, auth_headers_admin):
    _guardar(client, auth_headers_admin, url_vertical=YT, activo=True)
    _guardar(client, auth_headers_admin, url_vertical="https://vimeo.com/123456789", activo=True)
    assert client.get("/videos").json()["inicio"]["vertical"]["proveedor"] == "vimeo"


def test_reglas_al_guardar(client, auth_headers_admin, auth_headers_test_user):
    assert "Pega el enlace" in _guardar(client, auth_headers_admin, activo=True).json()["detail"]
    r = _guardar(client, auth_headers_admin, url_horizontal="https://drive.google.com/file/d/abc/view")
    assert r.status_code == 400 and "computador" in r.json()["detail"]
    assert _guardar(client, auth_headers_admin, portada_vertical="https://otro.com/x.jpg").status_code == 422
    assert _guardar(client, auth_headers_admin, lugar="otro").status_code == 404
    assert client.get("/videos/admin", headers=auth_headers_test_user).status_code == 403
    assert _guardar(client, auth_headers_test_user, url_vertical=YT).status_code == 403


def test_hay_un_espacio_por_lugar(client, auth_headers_admin):
    lugares = [v["lugar"] for v in client.get("/videos/admin", headers=auth_headers_admin).json()]
    assert lugares == ["inicio", "importadoras", "panel_comprador", "dashboard_importadora", "operar_importadora"]


def test_la_portada_es_publica_solo_con_el_video_encendido(client, auth_headers_admin, db_session):
    from services.videos_zarpi import es_portada

    archivo = "11111111-2222-3333-4444-555555555555"
    portada = f"/documentos/archivos/{archivo}/descargar"
    _guardar(client, auth_headers_admin, url_vertical=YT, portada_vertical=portada, activo=False)
    assert not es_portada(db_session, archivo)
    _guardar(client, auth_headers_admin, url_vertical=YT, portada_vertical=portada, activo=True)
    db_session.expire_all()
    assert es_portada(db_session, archivo)
    assert client.get("/videos").json()["inicio"]["vertical"]["portada"] == portada
