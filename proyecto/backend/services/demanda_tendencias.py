"""Vista «Demanda» de la importadora (revisión 9 dic, punto 52).

Lo que los comerciantes pidieron este mes, agrupado por producto de Tendencias y
por línea: cuántas solicitudes, cuántas unidades y a qué ciudades. Nunca lleva
nombres, correos ni ningún dato del comprador; solo conteos.
"""
from collections import Counter, defaultdict
from datetime import datetime, time
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from models.cotizacion import Cotizacion, EstadoCotizacion
from models.importador import Importador
from models.tendencias_virales import TendenciaItem
from services.tendencias_calculo import bogota_a_utc, hoy_bogota
from utils.categorias import CATEGORIAS_CANONICAS, categoria_en, clave_categoria

# Lo que no cuenta como demanda: borradores sin revisar y lo que se cayó en la revisión.
ESTADOS_EXCLUIDOS = {
    EstadoCotizacion.creada.value,
    EstadoCotizacion.devuelta.value,
    EstadoCotizacion.rechazada_revision.value,
    EstadoCotizacion.cancelada.value,
}
MAX_CIUDADES = 5
_NOMBRE_CANONICO = {clave_categoria(c): c for c in CATEGORIAS_CANONICAS}


def _inicio_mes(ahora_utc: Optional[datetime]) -> datetime:
    """Primer día del mes en Bogotá, como UTC ingenuo (las fechas se guardan en UTC)."""
    return bogota_a_utc(datetime.combine(hoy_bogota(ahora_utc).replace(day=1), time(0, 0)))


def _grupo() -> Dict:
    return {"solicitudes": 0, "unidades": 0, "ciudades": Counter()}


def _sumar(grupo: Dict, c: Cotizacion) -> None:
    grupo["solicitudes"] += 1
    if (c.unidad_cantidad or "unidades") == "unidades":
        grupo["unidades"] += int(c.cantidad_minima or 0)
    if c.ciudad_entrega:
        grupo["ciudades"][c.ciudad_entrega.strip().title()] += 1


def _salida(grupo: Dict) -> Dict:
    return {
        "solicitudes": grupo["solicitudes"],
        "unidades": grupo["unidades"],
        "ciudades": [{"ciudad": ciudad, "solicitudes": n} for ciudad, n in grupo["ciudades"].most_common(MAX_CIUDADES)],
    }


def demanda_del_mes(db: Session, importador_id: Optional[str] = None,
                    ahora_utc: Optional[datetime] = None) -> Dict:
    from services.cuentas_prueba import cotizaciones_de

    empresa = db.query(Importador).filter(Importador.id == importador_id).first() if importador_id else None
    desde = _inicio_mes(ahora_utc)
    solicitudes: List[Cotizacion] = db.query(Cotizacion).filter(
        Cotizacion.fecha_creacion >= desde,
        Cotizacion.estado.notin_(ESTADOS_EXCLUIDOS),
        cotizaciones_de(bool(empresa and empresa.es_prueba)),
    ).all()

    productos: Dict[str, Dict] = defaultdict(_grupo)
    categorias: Dict[str, Dict] = defaultdict(_grupo)
    nombres_linea: Dict[str, str] = {}
    for c in solicitudes:
        if c.tendencia_item_id:
            _sumar(productos[c.tendencia_item_id], c)
        clave = clave_categoria(c.linea_producto)
        if clave:
            nombres_linea.setdefault(clave, _NOMBRE_CANONICO.get(clave, (c.linea_producto or "").strip()))
            _sumar(categorias[clave], c)

    items = {
        i.id: i for i in db.query(TendenciaItem).filter(TendenciaItem.id.in_(list(productos))).all()
    } if productos else {}
    especialidades = None
    if importador_id:
        especialidades = (empresa.especialidad_producto or []) if empresa else []

    def trabaja(linea: str) -> Optional[bool]:
        if especialidades is None:
            return None
        return bool(especialidades) and categoria_en(linea, especialidades)

    lista_productos = []
    for item_id, grupo in productos.items():
        item = items.get(item_id)
        if item is None:
            continue
        lista_productos.append({
            "item_id": item_id,
            "nombre": item.nombre,
            "categoria": item.categoria,
            "portada_url": item.portada_url,
            "publicado": item.estado == "publicado",
            "en_mis_lineas": trabaja(item.categoria or ""),
            **_salida(grupo),
        })
    lista_categorias = [
        {"categoria": nombres_linea[clave], "en_mis_lineas": trabaja(nombres_linea[clave]), **_salida(grupo)}
        for clave, grupo in categorias.items()
    ]
    orden = lambda d: (-d["solicitudes"], -d["unidades"])  # noqa: E731
    return {
        "desde": desde.isoformat() + "Z",
        "total_solicitudes": len(solicitudes),
        "productos": sorted(lista_productos, key=orden),
        "categorias": sorted(lista_categorias, key=orden),
    }


def agregar_linea(db: Session, importador_id: str, linea: str) -> List[str]:
    """«Agregar a mis líneas»: la empresa empieza a recibir solicitudes de esa línea."""
    empresa = db.query(Importador).filter(Importador.id == importador_id).first()
    if empresa is None:
        raise ValueError("Empresa no encontrada")
    actuales = list(empresa.especialidad_producto or [])
    nombre = _NOMBRE_CANONICO.get(clave_categoria(linea), linea.strip())
    if not nombre or (actuales and categoria_en(nombre, actuales)):
        return actuales
    empresa.especialidad_producto = actuales + [nombre]
    return empresa.especialidad_producto
