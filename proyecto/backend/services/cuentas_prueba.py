"""Cuentas de prueba: siguen activas, pero nadie más las ve ni suman en las cifras.

La marca vive en la persona (`usuarios.es_prueba`) o en la empresa (`importadores.es_prueba`;
cubre a todo su equipo). Lo que crean (solicitudes, operaciones, comisiones, lotes, reseñas,
tickets) no se marca fila por fila: es de prueba si una de sus partes lo es. Así la marca
alcanza también lo que ya existía, y quitarla lo devuelve todo sin tocar ningún dato.

Regla de visibilidad: una cuenta de prueba solo ve y cotiza con otras de prueba, y al revés.
El equipo de Zarpi ve todo, con la etiqueta «Prueba».
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Set

from sqlalchemy import and_, or_, select, true
from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion
from models.importador import Importador
from models.orden import Orden
from models.usuario import ROLES_EQUIPO, Usuario
from services.eventos import registrar_evento


# ---------- Quién es de prueba ----------

def _empresas():
    return select(Importador.id).where(Importador.es_prueba.is_(True))


def _usuarios():
    return select(Usuario.id).where(or_(Usuario.es_prueba.is_(True), Usuario.importador_id.in_(_empresas())))


def ids_empresas(db: Session) -> Set[str]:
    return {str(i) for (i,) in db.execute(_empresas())}


def ids_usuarios(db: Session) -> Set[str]:
    return {str(i) for (i,) in db.execute(_usuarios())}


def usuario_es_prueba(db: Session, usuario: Optional[Usuario]) -> bool:
    if usuario is None:
        return False
    if usuario.es_prueba:
        return True
    if not usuario.importador_id:
        return False
    return bool(db.query(Importador.es_prueba).filter(Importador.id == usuario.importador_id).scalar())


def id_es_prueba(db: Session, usuario_id: Optional[str]) -> bool:
    return usuario_es_prueba(db, db.query(Usuario).filter(Usuario.id == str(usuario_id)).first()) if usuario_id else False


def _de_sesion(usuario: Any) -> tuple:
    """(rol, es de prueba) de la sesión (dict de `get_current_user`) o de un `Usuario`; sin sesión, real."""
    if usuario is None:
        return None, False
    if isinstance(usuario, dict):
        return usuario.get("rol"), bool(usuario.get("es_prueba"))
    return usuario.rol, usuario.cuenta_prueba


# ---------- Filtros SQL ----------

def empresas_visibles(usuario: Any = None):
    """Empresas que le tocan a quien mira: al equipo, todas; al resto, las de su lado."""
    rol, prueba = _de_sesion(usuario)
    return true() if rol in ROLES_EQUIPO else Importador.es_prueba.is_(prueba)


def usuarios_reales():
    return Usuario.id.notin_(_usuarios())


def cotizaciones_de(prueba: bool):
    de_prueba = or_(Cotizacion.solicitante_id.in_(_usuarios()),
                    and_(Cotizacion.importador_id.isnot(None), Cotizacion.importador_id.in_(_empresas())))
    reales = and_(Cotizacion.solicitante_id.notin_(_usuarios()),
                  or_(Cotizacion.importador_id.is_(None), Cotizacion.importador_id.notin_(_empresas())))
    return de_prueba if prueba else reales


def ordenes_reales():
    return and_(Orden.solicitante_id.notin_(_usuarios()), Orden.importador_id.notin_(_empresas()))


def autores_reales(columna):
    return columna.notin_(_usuarios())


# ---------- Liquidaciones y Maquilas (cuentas «empresa:id» / «usuario:id») ----------

def cuentas_modulo(db: Optional[Session]) -> List[str]:
    if db is None:
        return []
    return [f"empresa:{i}" for i in sorted(ids_empresas(db))] + [f"usuario:{i}" for i in sorted(ids_usuarios(db))]


def filtro_cuentas(db: Optional[Session], usuario: Any, campo: str) -> Dict[str, Any]:
    """Filtro de Mongo por la cuenta dueña. Al equipo no le filtra nada."""
    rol, prueba = _de_sesion(usuario)
    if rol in ROLES_EQUIPO:
        return {}
    return {campo: {"$in" if prueba else "$nin": cuentas_modulo(db)}}


def cuenta_visible(db: Optional[Session], usuario: Any, cuenta: Optional[str]) -> bool:
    rol, prueba = _de_sesion(usuario)
    return rol in ROLES_EQUIPO or (cuenta in cuentas_modulo(db)) == prueba


# ---------- Marcar y quitar (solo el admin) ----------

def marcar_usuario(db: Session, usuario: Usuario, es_prueba: bool, admin: dict) -> None:
    """Marca la cuenta. La de alguien de una importadora marca a la empresa entera. Sin commit."""
    if usuario.rol in ROLES_EQUIPO:
        raise ValueError("Las cuentas del equipo de Zarpi no se marcan como prueba")
    if usuario.importador_id:
        empresa = db.query(Importador).filter(Importador.id == usuario.importador_id).first()
        if empresa is not None:
            usuario.es_prueba = False
            marcar_empresa(db, empresa, es_prueba, admin)
            return
    if bool(usuario.es_prueba) == es_prueba:
        return
    _poner(usuario, es_prueba, admin)
    db.flush()
    _recalcular_resenas(db, usuario)
    registrar_evento(db, "cuenta_prueba_marcada" if es_prueba else "cuenta_prueba_quitada",
                     usuario=admin, datos={"usuario_id": str(usuario.id)})


def _recalcular_resenas(db: Session, usuario: Usuario) -> None:
    from models.resena import ResenaImportador
    from services.resena_service import recalcular_calificacion

    for (empresa_id,) in db.query(ResenaImportador.importador_id).filter(
            ResenaImportador.autor_usuario_id == usuario.id).distinct().all():
        recalcular_calificacion(db, empresa_id)


def marcar_empresa(db: Session, empresa: Importador, es_prueba: bool, admin: dict) -> None:
    if bool(empresa.es_prueba) == es_prueba:
        return
    _poner(empresa, es_prueba, admin)
    registrar_evento(db, "cuenta_prueba_marcada" if es_prueba else "cuenta_prueba_quitada",
                     importador_id=str(empresa.id), usuario=admin)


def _poner(fila, es_prueba: bool, admin: dict) -> None:
    fila.es_prueba = es_prueba
    fila.prueba_marcada_por = str(admin["user_id"])
    fila.prueba_marcada_en = datetime.utcnow()


def alcance(db: Session, *, usuario: Optional[Usuario] = None, empresa: Optional[Importador] = None,
            mongo=None) -> Dict[str, int]:
    """Cuánto deja de contar (o vuelve a contar): lo que dice la ventana antes de marcar."""
    if usuario is not None and usuario.importador_id:
        empresa = db.query(Importador).filter(Importador.id == usuario.importador_id).first() or empresa
    if empresa is not None:
        from models.propuesta import Propuesta

        solicitudes = db.query(Cotizacion).filter(Cotizacion.importador_id == empresa.id).count()
        ordenes = db.query(Orden).filter(Orden.importador_id == empresa.id).count()
        propuestas = db.query(Propuesta).filter(Propuesta.importador_id == empresa.id).count()
        cuenta = f"empresa:{empresa.id}"
    else:
        solicitudes = db.query(Cotizacion).filter(Cotizacion.solicitante_id == usuario.id).count()
        ordenes = db.query(Orden).filter(Orden.solicitante_id == usuario.id).count()
        propuestas = 0
        cuenta = f"usuario:{usuario.id}"
    lotes = 0
    if mongo is not None:
        try:
            lotes = mongo.lotes.count_documents({"cuenta_vendedor": cuenta})
        except Exception:  # Liquidaciones apagado o Mongo caído: el resto del aviso sigue sirviendo.
            lotes = 0
    return {"solicitudes": solicitudes, "propuestas": propuestas, "operaciones": ordenes, "lotes": lotes}


def marcas(db: Session, filas: Iterable, *, solicitante: str = "solicitante_id",
           empresa: str = "importador_id") -> Set[str]:
    """Ids de las filas que son de prueba (una de sus partes lo es), para pintar la etiqueta."""
    usuarios, empresas = ids_usuarios(db), ids_empresas(db)
    return {
        str(f.id) for f in filas
        if str(getattr(f, solicitante, None) or "") in usuarios or str(getattr(f, empresa, None) or "") in empresas
    }
