"""Migración 0073: copia a la empresa el NIT que quedó solo en su cuenta dueña."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

RUTA = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "20261216_0073_nit_de_empresas.py"


def test_completa_el_nit_sin_pisar_ni_repetir(tmp_path):
    spec = importlib.util.spec_from_file_location("migracion_0073", RUTA)
    migracion = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migracion)
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'nit.db'}")
    with engine.begin() as c:
        c.execute(sa.text("CREATE TABLE importadores (id TEXT, nit TEXT UNIQUE)"))
        c.execute(sa.text("CREATE TABLE usuarios (importador_id TEXT, rol TEXT, nit TEXT, fecha_creacion TEXT)"))
        for id_, nit in (("sin", None), ("con", "800"), ("repetida", None), ("nada", None)):
            c.execute(sa.text("INSERT INTO importadores VALUES (:i, :n)"), {"i": id_, "n": nit})
        for id_, rol, nit in (("sin", "asesor", "111"), ("sin", "importador", " 900 "), ("con", "importador", "222"),
                              ("repetida", "importador", "800"), ("nada", "importador", None)):
            c.execute(sa.text("INSERT INTO usuarios VALUES (:i, :r, :n, '2026')"), {"i": id_, "r": rol, "n": nit})
    for _ in range(2):
        with engine.begin() as c, Operations.context(MigrationContext.configure(c)):
            migracion.upgrade()
        with engine.connect() as c:
            assert dict(c.execute(sa.text("SELECT id, nit FROM importadores")).fetchall()) == {
                "sin": "900", "con": "800", "repetida": None, "nada": None}
