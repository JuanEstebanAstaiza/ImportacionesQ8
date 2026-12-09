"""Comprobaciones locales de aislamiento que no necesitan servicios externos."""
import config
import conftest
import pytest


def test_sqlite_usa_un_archivo_exclusivo_de_la_ejecucion():
    assert conftest.DATABASE_PATH.parent == conftest.DB_DIR
    assert conftest.DATABASE_PATH.parent.parent == conftest.TEST_RUN_DIR
    assert conftest.DATABASE_PATH.name == f"test-{conftest.TEST_RUN_ID}.db"


def test_mongo_sin_autorizacion_se_bloquea_antes_de_conectar(monkeypatch):
    from utils import mongo

    monkeypatch.delenv("ZARPI_TEST_MONGO_ISOLATED", raising=False)
    monkeypatch.delenv("ZARPI_TEST_MONGO_URL", raising=False)
    monkeypatch.setattr(mongo, "cliente", lambda: pytest.fail("No debe conectarse a Mongo"))

    with pytest.raises(conftest.MongoTestInfrastructureBlocked, match="Integración Mongo bloqueada"):
        conftest.mongo_test_database("liquidaciones")


def test_mongo_exige_url_explicita_y_nombres_propios_por_modulo(monkeypatch):
    from types import SimpleNamespace
    from utils import mongo

    class ClienteFalso:
        def __getitem__(self, nombre):
            return SimpleNamespace(name=nombre)

    monkeypatch.setattr(conftest, "_AUTHORIZED_TEST_MONGO_URL", None)
    monkeypatch.setattr(config, "MONGO_URL", "mongodb://app-normal")
    monkeypatch.setattr(config, "MONGO_DB", "base-normal")
    monkeypatch.setattr(config, "MONGO_DB_MAQUILAS", "maquilas-normal")
    monkeypatch.setattr(mongo, "_cliente", None)
    monkeypatch.setattr(mongo, "cliente", lambda: ClienteFalso())
    monkeypatch.setenv("ZARPI_TEST_MONGO_ISOLATED", "1")
    monkeypatch.setattr(conftest, "_APPLICATION_MONGO_URL", "mongodb://app-normal")
    monkeypatch.setenv("ZARPI_TEST_MONGO_URL", "mongodb://app-normal")

    with pytest.raises(conftest.MongoTestInfrastructureBlocked, match="URL Mongo normal"):
        conftest.mongo_test_database("liquidaciones")

    monkeypatch.delenv("ZARPI_TEST_MONGO_URL", raising=False)
    with pytest.raises(conftest.MongoTestInfrastructureBlocked, match="falta ZARPI_TEST_MONGO_URL"):
        conftest.mongo_test_database("liquidaciones")

    monkeypatch.setenv("ZARPI_TEST_MONGO_URL", "mongodb://instancia-dedicada")
    liquidaciones = conftest.mongo_test_database("liquidaciones")
    maquilas = conftest.mongo_test_database("maquilas_fase2")

    assert liquidaciones.name.startswith("zarpi_test_liquidaciones_")
    assert maquilas.name.startswith("zarpi_test_maquilas_fase2_")
    assert liquidaciones.name != maquilas.name
