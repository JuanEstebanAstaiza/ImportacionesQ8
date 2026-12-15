"""Migración 0072: reemplaza los artículos que nadie editó y respeta los editados."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from models.ayuda import ArticuloAyuda

RUTA = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "20261215_0072_ayuda_roles_equipo.py"


def test_reemplaza_solo_los_articulos_sin_editar(tmp_path, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("migracion_0072", RUTA)
    migracion = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migracion)
    for _anterior, _huella, titulo, resumen, _contenido, _roles in migracion.ARTICULOS:
        assert len(titulo) <= 200 and len(resumen) <= 400

    nuevo = ("Título nuevo", "Resumen nuevo", "Texto nuevo", ["importadora"])
    monkeypatch.setattr(migracion, "ARTICULOS", [
        ("Título viejo", migracion.huella("Resumen de Zarpi", "Texto\nviejo"), *nuevo),
    ])

    engine = sa.create_engine(f"sqlite:///{tmp_path / 'ayuda.db'}")
    tabla = ArticuloAyuda.__table__
    tabla.create(engine)
    with engine.begin() as c:
        for id_, resumen, contenido in (
            ("igual", "Resumen de Zarpi", "Texto\nviejo"),
            ("marca-anterior", "Resumen de ImportacionesQ8", "Texto\r\nviejo"),
            ("editado", "Resumen de Zarpi", "Texto que escribió soporte"),
        ):
            c.execute(tabla.insert().values(
                id=id_, titulo="Título viejo", resumen=resumen, contenido=contenido, categoria="Chats", roles=["asesor"],
            ))

    for _ in range(2):
        with engine.begin() as c, Operations.context(MigrationContext.configure(c)):
            migracion.upgrade()
    with engine.connect() as c:
        filas = {f.id: (f.titulo, f.resumen, f.contenido, f.roles) for f in c.execute(sa.select(tabla))}
    assert filas["igual"] == filas["marca-anterior"] == nuevo
    assert filas["editado"] == ("Título viejo", "Resumen de Zarpi", "Texto que escribió soporte", ["asesor"])
    assert "Título viejo" in capsys.readouterr().out
