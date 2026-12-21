"""Entrar con el correo, sin elegir rol: puerta única, código, Google, dos perfiles y datos del negocio."""
import pytest

from conftest import auth_headers_for, capturar_otp_envio, crear_empresa_importadora, crear_usuario_con_token
from models.registro import ConsentimientoRegistro
from models.usuario import Usuario
from services import identidad_google, modulos, perfiles
from utils.security import verify_password

DISPOSITIVO = "b" * 64
CLAVE = "ClaveSegura1"


@pytest.fixture()
def correo(monkeypatch):
    return capturar_otp_envio(monkeypatch)


def _datos(email="laura@example.com", **cambios):
    return {"email": email, "nombre": "Laura", "apellido": "Arango", "indicativo_pais_telefono": "+57",
            "telefono": "3100000000", "password": CLAVE, "acepto_terminos": True, "acepto_politica_datos": True, **cambios}


def _crear(client, correo, email="laura@example.com", **cambios):
    r = client.post("/auth/crear-cuenta", json=_datos(email, **cambios))
    assert r.status_code == 201, r.text
    r = client.post("/auth/verificar-email", json={"email": email, "otp": correo["otp"], "device_token": DISPOSITIVO})
    assert r.status_code == 200, r.text
    return r.json()


def _cabecera(sesion):
    return {"Authorization": f"Bearer {sesion['access_token']}"}


def _empresa(email="laura@example.com", **cambios):
    return {"email": email, "password": CLAVE, "nombre_empresa": "Importadora Arango", "nit": "901777888-1",
            "nombre_representante": "Laura Arango", "indicativo_pais_telefono": "+57", "telefono": "3100000000",
            "acepto_terminos": True, "acepto_politica_datos": True, **cambios}


def _google(monkeypatch, email="laura@example.com", sub="g-1"):
    monkeypatch.setattr(identidad_google, "verificar", lambda _c: identidad_google.IdentidadGoogle(sub, email, "Laura", "Arango"))
    return {"credencial": "x" * 40, "device_token": DISPOSITIVO}


# ---- El correo decide ----

def test_continuar_dice_si_el_correo_tiene_cuenta(client, db_session):
    crear_usuario_con_token(db_session, email="laura@example.com", nombre="Laura Arango")
    assert client.post("/auth/entrar", json={"email": "laura@example.com"}).json() == {"existe": True, "nombre": "Laura"}
    assert client.post("/auth/entrar", json={"email": "nadie@example.com"}).json() == {"existe": False, "nombre": None}


def test_continuar_se_frena_por_correo(client):
    estados = [client.post("/auth/entrar", json={"email": "insiste@example.com"}).status_code for _ in range(11)]
    assert estados[:10] == [200] * 10 and estados[10] == 429
    assert client.post("/auth/entrar", json={"email": "otro@example.com"}).status_code == 200


def test_cuenta_nueva_con_cuatro_datos_entra_sin_lista_de_espera(client, db_session, correo):
    sesion = _crear(client, correo)
    assert sesion["rol"] == "solicitante" and sesion["elegir_perfil"] is False
    yo = client.get("/usuarios/me", headers=_cabecera(sesion)).json()
    assert (yo["en_lista_espera"], yo["faltan_datos_negocio"], yo["tipo_persona"]) == (False, True, None)
    assert (yo["nombre"], yo["apellido"]) == ("Laura", "Arango")
    usuario = db_session.query(Usuario).filter_by(email="laura@example.com").one()
    aceptados = {c.tipo for c in db_session.query(ConsentimientoRegistro).filter_by(usuario_id=usuario.id) if c.aceptado}
    assert aceptados == {"terminos_uso", "tratamiento_datos"}


def test_con_lista_de_espera_prendida_queda_esperando(client, db_session, correo, admin_user):
    modulos.fijar(db_session, "registro", False, admin_user.id)
    db_session.commit()
    try:
        assert client.get("/usuarios/me", headers=_cabecera(_crear(client, correo))).json()["en_lista_espera"] is True
    finally:
        modulos.fijar(db_session, "registro", True, admin_user.id)
        db_session.commit()


def test_un_registro_a_medias_se_puede_empezar_de_nuevo(client, db_session, correo):
    assert client.post("/auth/crear-cuenta", json=_datos(password="OtraClave9")).status_code == 201
    assert client.post("/auth/entrar", json={"email": "laura@example.com"}).json()["existe"] is False
    _crear(client, correo)
    usuario = db_session.query(Usuario).filter_by(email="laura@example.com").one()
    assert verify_password(CLAVE, usuario.password_hash) and not verify_password("OtraClave9", usuario.password_hash)


def test_crear_cuenta_exige_terminos_y_no_pisa_una_existente(client, db_session):
    assert client.post("/auth/crear-cuenta", json=_datos(acepto_terminos=False)).status_code == 422
    crear_usuario_con_token(db_session, email="laura@example.com")
    assert client.post("/auth/crear-cuenta", json=_datos()).status_code == 409


# ---- Código en vez de contraseña ----

def test_entrar_con_codigo(client, db_session, correo):
    crear_usuario_con_token(db_session, email="laura@example.com")
    r = client.post("/auth/entrar/codigo", json={"email": "laura@example.com", "device_token": DISPOSITIVO})
    assert r.status_code == 200 and r.json()["reenviar_en_segundos"] == 30
    reto = r.json()["challenge_token"]
    malo = client.post("/auth/login/verificar-otp", json={"challenge_token": reto, "otp": "000000" if correo["otp"] != "000000" else "111111"})
    assert malo.status_code == 400 and malo.json()["detail"] == "Código incorrecto. Te quedan 4 intentos."
    bueno = client.post("/auth/login/verificar-otp", json={"challenge_token": reto, "otp": correo["otp"]})
    assert bueno.status_code == 200 and bueno.json()["rol"] == "solicitante"
    # El equipo ya es conocido: la próxima vez basta la contraseña.
    r = client.post("/auth/login", json={"email": "laura@example.com", "password": CLAVE, "device_token": DISPOSITIVO})
    assert r.json()["access_token"]


def test_el_equipo_de_zarpi_no_entra_solo_con_codigo_ni_con_google(client, db_session, admin_user, monkeypatch):
    assert client.post("/auth/entrar/codigo", json={"email": admin_user.email}).status_code == 403
    assert client.post("/auth/google", json=_google(monkeypatch, admin_user.email)).status_code == 403


def test_pedir_otro_codigo_antes_de_30_segundos_espera(client, db_session, correo):
    crear_usuario_con_token(db_session, email="laura@example.com")
    assert client.post("/auth/entrar/codigo", json={"email": "laura@example.com"}).status_code == 200
    assert client.post("/auth/entrar/codigo", json={"email": "laura@example.com"}).status_code == 429


# ---- Google ----

def test_google_apagado_sin_id_de_cliente(client, monkeypatch):
    monkeypatch.setattr("config.GOOGLE_CLIENT_ID", "")
    assert client.post("/auth/google", json={"credencial": "x" * 40}).status_code == 404
    assert client.get("/configuracion-publica").json()["google_client_id"] == ""


def test_google_rechaza_una_credencial_que_no_firmo_google(client, monkeypatch):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    buena, ajena = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    monkeypatch.setattr("config.GOOGLE_CLIENT_ID", "zarpi.apps.googleusercontent.com")
    monkeypatch.setattr(identidad_google, "_llave", lambda _c: buena.public_key())
    import time
    datos = {"iss": "https://accounts.google.com", "aud": "zarpi.apps.googleusercontent.com", "sub": "1",
             "email": "laura@example.com", "email_verified": True, "given_name": "Laura",
             "iat": int(time.time()), "exp": int(time.time()) + 600}

    def pedir(llave, **cambios):
        return client.post("/auth/google", json={"credencial": jwt.encode({**datos, **cambios}, llave, algorithm="RS256")})

    assert pedir(ajena).status_code == 400
    assert pedir(buena, aud="otra-app").status_code == 400
    assert pedir(buena, iss="https://ejemplo.com").status_code == 400
    assert pedir(buena, email_verified=False).status_code == 400
    assert pedir(buena, exp=int(time.time()) - 600).status_code == 400
    assert pedir(buena).json() == {"nuevo": True, "email": "laura@example.com", "nombre": "Laura", "apellido": ""}


def test_google_nuevo_pide_celular_y_terminos(client, db_session, monkeypatch):
    peticion = _google(monkeypatch)
    assert client.post("/auth/google", json=peticion).json()["nuevo"] is True
    assert db_session.query(Usuario).filter_by(email="laura@example.com").count() == 0
    datos = {k: v for k, v in _datos().items() if k not in ("email", "password")}
    r = client.post("/auth/google/crear-cuenta", json={**peticion, **datos})
    assert r.status_code == 201 and r.json()["access_token"]
    usuario = db_session.query(Usuario).filter_by(email="laura@example.com").one()
    assert usuario.google_sub == "g-1" and usuario.email_verificado and usuario.telefono == "3100000000"
    # La segunda vez entra de una.
    r = client.post("/auth/google", json=peticion).json()
    assert r["nuevo"] is False and r["sesion"]["rol"] == "solicitante"


def test_google_se_une_a_la_cuenta_que_ya_existe(client, db_session, monkeypatch):
    usuario, _ = crear_usuario_con_token(db_session, email="laura@example.com")
    r = client.post("/auth/google", json=_google(monkeypatch)).json()
    assert r["nuevo"] is False and r["sesion"]["user_id"] == usuario.id
    db_session.refresh(usuario)
    assert usuario.google_sub == "g-1" and verify_password(CLAVE, usuario.password_hash)


def test_google_no_hereda_la_contrasena_de_quien_nunca_confirmo_el_correo(client, db_session, monkeypatch):
    """Alguien registró la empresa con un correo ajeno; cuando su dueño entra con Google, esa clave ya no sirve."""
    importador, usuario = crear_empresa_importadora(db_session)
    usuario.email_verificado = False
    db_session.commit()
    vieja = usuario.password_hash
    assert client.post("/auth/google", json=_google(monkeypatch, usuario.email)).json()["nuevo"] is False
    db_session.refresh(usuario)
    assert usuario.password_hash != vieja


# ---- Dos perfiles en un correo ----

def _con_dos_perfiles(client, db_session, correo):
    _crear(client, correo)
    r = client.post("/auth/register-importador", json=_empresa())
    assert r.status_code == 201 and r.json()["requiere_verificacion"] is False, r.text
    return client.post("/auth/login", json={"email": "laura@example.com", "password": CLAVE, "device_token": DISPOSITIVO}).json()


def test_agregar_empresa_pide_la_contrasena_de_la_cuenta(client, db_session, correo):
    _crear(client, correo)
    r = client.post("/auth/register-importador", json=_empresa(password="OtraClave9"))
    assert r.status_code == 400 and "contraseña de esa cuenta" in r.json()["detail"]
    assert db_session.query(Usuario).filter_by(email="laura@example.com").count() == 1


def test_con_dos_perfiles_elige_y_se_recuerda(client, db_session, correo):
    sesion = _con_dos_perfiles(client, db_session, correo)
    if sesion.get("requiere_otp"):
        sesion = client.post("/auth/login/verificar-otp", json={"challenge_token": sesion["challenge_token"], "otp": correo["otp"]}).json()
    assert sesion["elegir_perfil"] is True
    yo = client.get("/usuarios/me", headers=_cabecera(sesion)).json()
    assert [(p["perfil"], p["empresa"]) for p in yo["perfiles"]] == [("comprador", None), ("empresa", "Importadora Arango")]

    empresa = client.post("/auth/perfil", json={"perfil": "empresa", "recordar": True}, headers=_cabecera(sesion)).json()
    assert empresa["rol"] == "importador" and empresa["elegir_perfil"] is False
    otra = client.post("/auth/login", json={"email": "laura@example.com", "password": CLAVE, "device_token": DISPOSITIVO}).json()
    assert (otra["rol"], otra["elegir_perfil"]) == ("importador", False)

    # Cambiar desde la foto conserva que había pedido recordar.
    comprador = client.post("/auth/perfil", json={"perfil": "comprador"}, headers=_cabecera(otra)).json()
    assert comprador["rol"] == "solicitante"
    otra = client.post("/auth/login", json={"email": "laura@example.com", "password": CLAVE, "device_token": DISPOSITIVO}).json()
    assert (otra["rol"], otra["elegir_perfil"]) == ("solicitante", False)


def test_la_contrasena_cambia_en_los_dos_perfiles(client, db_session, correo):
    _con_dos_perfiles(client, db_session, correo)
    comprador = perfiles.cuenta(db_session, "laura@example.com", "comprador")
    r = client.post("/usuarios/me/contrasena", json={"actual": CLAVE, "nueva": "ClaveNueva2"}, headers=auth_headers_for(comprador))
    assert r.status_code == 204, r.text
    db_session.expire_all()
    assert all(verify_password("ClaveNueva2", u.password_hash) for u in perfiles.cuentas(db_session, "laura@example.com"))


def test_no_se_entra_a_un_perfil_ajeno_ni_desactivado(client, db_session, correo):
    _, solo = crear_usuario_con_token(db_session, email="solo@example.com")
    assert client.post("/auth/perfil", json={"perfil": "empresa"}, headers=solo).status_code == 404
    _con_dos_perfiles(client, db_session, correo)
    empresa = perfiles.cuenta(db_session, "laura@example.com", "empresa")
    empresa.activo = False
    db_session.commit()
    comprador = auth_headers_for(perfiles.cuenta(db_session, "laura@example.com", "comprador"))
    assert client.post("/auth/perfil", json={"perfil": "empresa"}, headers=comprador).status_code == 404
    assert len(client.get("/usuarios/me", headers=comprador).json()["perfiles"]) == 1


def test_una_empresa_agrega_su_perfil_de_comprador(client, db_session):
    _, duena = crear_empresa_importadora(db_session)
    cabecera = auth_headers_for(duena)
    si = {"acepto_terminos": True, "acepto_politica_datos": True}
    r = client.post("/auth/perfil/comprador", json=si, headers=cabecera)
    assert r.status_code == 201 and [p["perfil"] for p in r.json()["perfiles"]] == ["comprador", "empresa"]
    assert client.post("/auth/perfil/comprador", json=si, headers=cabecera).status_code == 409
    assert client.post("/auth/perfil", json={"perfil": "comprador"}, headers=cabecera).json()["rol"] == "solicitante"


# ---- Registro de empresa y datos del negocio ----

def test_registro_para_vender_lotes(client, db_session, correo):
    assert client.post("/auth/register-importador", json=_empresa(vende_lotes=True)).status_code == 201
    r = client.post("/auth/verificar-email", json={"email": "laura@example.com", "otp": correo["otp"], "device_token": DISPOSITIVO})
    assert client.get("/usuarios/me", headers=_cabecera(r.json())).json()["vende_lotes"] is True


def test_la_primera_solicitud_pide_los_datos_del_negocio(client, db_session):
    importador, _ = crear_empresa_importadora(db_session)
    usuario, cabecera = crear_usuario_con_token(db_session, tipo_persona=None)
    from tests.test_tiers_notificaciones_perfil import _payload

    r = client.post("/cotizaciones", json=_payload(importador.id), headers=cabecera)
    assert r.status_code == 409 and "como persona o como empresa" in r.json()["detail"]

    falta = client.put("/usuarios/me/negocio", json={"tipo_persona": "juridica", "ciudad": "Cali"}, headers=cabecera)
    assert falta.status_code == 422
    r = client.put("/usuarios/me/negocio", headers=cabecera, json={
        "tipo_persona": "juridica", "nit": "900111222-3", "nombre_negocio": "Tienda Laura SAS", "ciudad": "Cali"})
    assert r.status_code == 200 and r.json()["faltan_datos_negocio"] is False
    db_session.refresh(usuario)
    assert usuario.razon_social == "Tienda Laura SAS" and usuario.organizacion_id
    assert client.post("/cotizaciones", json=_payload(importador.id), headers=cabecera).status_code == 201
    otra = client.put("/usuarios/me/negocio", json={"tipo_persona": "natural", "ciudad": "Cali"}, headers=cabecera)
    assert otra.status_code == 409


def test_una_empresa_en_revision_ve_su_propia_ficha(client, db_session):
    empresa, duena = crear_empresa_importadora(db_session, "Empresa en revisión")
    empresa.estado_expediente = "en_revision"
    db_session.commit()
    _, ajeno = crear_usuario_con_token(db_session, email="otra@example.com")
    ruta = f"/importadores/{empresa.id}"
    assert client.get(ruta, headers=auth_headers_for(duena)).json()["nombre_empresa"] == "Empresa en revisión"
    assert client.get(ruta, headers=ajeno).status_code == 404
    assert client.get(ruta).status_code == 404
