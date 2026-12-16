"""Migración 0074: parte del artículo que dejó la 0072 y respeta el que se editó."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from models.ayuda import ArticuloAyuda

VERSIONES = Path(__file__).resolve().parent.parent / "alembic" / "versions"


def _cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre[:13], VERSIONES / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_actualiza_el_articulo_de_verificacion(tmp_path):
    migracion = _cargar("20261216_0074_ayuda_verificacion")
    anterior = next(a for a in _cargar("20261215_0072_ayuda_roles_equipo").ARTICULOS if a[2] == migracion.TITULO)
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'ayuda.db'}")
    tabla = ArticuloAyuda.__table__
    tabla.create(engine)
    with engine.begin() as c:
        for id_, contenido in (("igual", anterior[4]), ("editado", "Texto que escribió soporte")):
            c.execute(tabla.insert().values(id=id_, titulo=migracion.TITULO, resumen=anterior[3], contenido=contenido,
                                            categoria="Empresas", roles=["importadora"]))
    for _ in range(2):
        with engine.begin() as c, Operations.context(MigrationContext.configure(c)):
            migracion.upgrade()
    with engine.connect() as c:
        filas = {f.id: (f.resumen, f.contenido) for f in c.execute(sa.select(tabla))}
    assert filas["igual"] == (migracion.RESUMEN, migracion.CONTENIDO)
    assert "NIT" in migracion.CONTENIDO and "Cuenta Registrada" in migracion.CONTENIDO
    assert len(migracion.RESUMEN) <= 400
    assert filas["editado"] == (anterior[3], "Texto que escribió soporte")
