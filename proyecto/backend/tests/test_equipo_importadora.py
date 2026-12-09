"""El asesor pasa a ser «Equipo de la importadora» y entra por la pestaña Importadora."""
from conftest import crear_empresa_importadora, crear_usuario_con_token


def test_el_equipo_entra_por_la_pestana_importadora(client, db_session):
    empresa, _ = crear_empresa_importadora(db_session)
    equipo, _ = crear_usuario_con_token(db_session, rol="asesor", importador_id=empresa.id)
    comprador, _ = crear_usuario_con_token(db_session, rol="solicitante")

    for rol in ("importador", "importadora", "asesor"):
        r = client.post("/auth/login", json={"email": equipo.email, "password": "ClaveSegura1", "rol": rol})
        assert r.status_code == 200, (rol, r.text)

    # Un comprador sigue sin poder entrar por la pestaña de la importadora.
    r = client.post("/auth/login", json={"email": comprador.email, "password": "ClaveSegura1", "rol": "importador"})
    assert r.status_code == 403
