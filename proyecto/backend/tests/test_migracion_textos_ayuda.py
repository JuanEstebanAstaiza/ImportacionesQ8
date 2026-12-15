"""Migración 0071: pone al día los artículos de ayuda al arrancar, sin script."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from models.ayuda import ArticuloAyuda
from scripts.seed_ayuda import ARTICULOS_POR_CATEGORIA

RUTA = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "20261215_0071_textos_ayuda.py"


def _migracion():
    spec = importlib.util.spec_from_file_location("migracion_0071", RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _correr(engine, paso):
    with engine.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            paso()


def _contenidos(engine):
    with engine.connect() as c:
        return dict(c.execute(sa.text("SELECT id, contenido FROM articulos_ayuda")).fetchall())


def test_cambia_solo_la_linea_vieja_y_queda_igual_al_script(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'ayuda.db'}")
    ArticuloAyuda.__table__.create(engine)
    migracion = _migracion()
    del_script = {a[0]: a[2] for articulos in ARTICULOS_POR_CATEGORIA.values() for a in articulos}

    with engine.begin() as c:
        for i, (titulo, viejo, nuevo) in enumerate(migracion.CAMBIOS):
            assert nuevo in del_script[titulo]
            for clave, contenido in (
                (f"viejo-{i}", del_script[titulo].replace(nuevo, viejo)),
                (f"editado-{i}", "Texto que escribió soporte"),
                (f"vacio-{i}", None),
            ):
                c.execute(ArticuloAyuda.__table__.insert().values(
                    id=clave, titulo=titulo, resumen="r", contenido=contenido, categoria="Cotizaciones",
                ))

    antes = _contenidos(engine)
    for _ in range(2):  # repetirla no cambia nada más
        _correr(engine, migracion.upgrade)
        despues = _contenidos(engine)
        for i, (titulo, _viejo, _nuevo) in enumerate(migracion.CAMBIOS):
            assert despues[f"viejo-{i}"] == del_script[titulo]
            assert despues[f"editado-{i}"] == "Texto que escribió soporte"
            assert despues[f"vacio-{i}"] is None

    _correr(engine, migracion.downgrade)
    assert _contenidos(engine) == antes


def test_sin_la_tabla_de_ayuda_no_falla(tmp_path):
    _correr(sa.create_engine(f"sqlite:///{tmp_path / 'vacia.db'}"), _migracion().upgrade)
