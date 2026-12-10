"""Módulos de la plataforma que el admin enciende o apaga sin redesplegar.

Cada módulo tiene su valor por defecto en el `.env` (p. ej.
`MODULO_EDUCATIVO_HABILITADO`); lo que el admin elija en *Módulos* se guarda en
`configuracion_plataforma` y manda sobre el `.env`.
"""
from __future__ import annotations

from typing import Dict
from uuid import uuid4

from sqlalchemy.orm import Session

import config
from services import configuracion
from models.configuracion import CambioConfiguracionPlataforma

# Productos de la suite. Un ticket de la mesa de ayuda dice de cuál viene; los que
# no lo dicen (anteriores a la suite) son de Importaciones.
MODULOS_SUITE = ("importaciones", "liquidaciones", "maquilas")
MODULO_POR_DEFECTO = "importaciones"

# clave pública → (clave en configuracion_plataforma, nombre, descripción)
MODULOS = {
    "academico": (
        "modulos.academico",
        "Módulo académico",
        "Cursos y formación para importadores. Apagado, desaparece del menú y su API responde 404.",
    ),
    "registro": (
        "modulos.registro",
        "Registro público",
        "Que los cotizantes se creen la cuenta y publiquen solos. Apagado, quien se registra entra pero queda "
        "en la lista de espera: no publica solicitudes hasta que lo enciendas (se habilitan todas) o el "
        "equipo lo deje entrar desde Usuarios.",
    ),
    "solo_con_plan": (
        "modulos.solo_con_plan",
        "Solo publican con plan",
        "Mientras el acceso es por lista cerrada, solo publican solicitudes los cotizantes con un plan "
        "vigente. Las importadoras siguen igual. Apágalo al abrir al público.",
    ),
    "cotizaciones_abiertas": (
        "modulos.cotizaciones_abiertas",
        "Cotizaciones abiertas",
        "Que el comprador publique una cotización abierta, repartida entre las importadoras compatibles. "
        "Apagado, solo puede elegir una empresa (dirigida); las abiertas que ya existen siguen su curso.",
    ),
    "publicar_sin_revision": (
        "modulos.publicar_sin_revision",
        "Publicar sin revisión",
        "Encendido, la solicitud se publica al enviarla, sin pasar por Solicitudes por revisar, con el mismo "
        "reparto, plazos y avisos. Apagado (lo normal), el equipo de Zarpi la revisa antes de publicarla.",
    ),
    "cobro_cotizaciones": (
        "modulos.cobro_cotizaciones",
        "Cobro por cotización",
        "Cada cotización consume 1 token (primero las gratis del reto). Los tokens se compran subiendo "
        "el comprobante en Pagos.",
    ),
    "pago_manual_cursos": (
        "modulos.pago_manual_cursos",
        "Pago manual de cursos",
        "Cada curso con precio se desbloquea por persona cuando el equipo aprueba el comprobante de pago "
        "(o da el acceso a mano en Accesos a cursos). Apágalo cuando haya pasarela: la compra vuelve a ser directa.",
    ),
    "pagos_importaciones": (
        "modulos.pagos_importaciones",
        "Pagos en Importaciones",
        "Encendido, el comprador sube el comprobante de cada pago acordado y la importadora lo confirma "
        "antes de pasar a la siguiente etapa. Apagado, el pago es opcional y no frena las etapas; la "
        "comisión de Zarpi de cada pago se causa igual cuando la operación deja su etapa.",
    ),
    "pagos_maquilas": (
        "modulos.pagos_maquilas",
        "Pagos en Maquilas",
        "Encendido, el cliente sube el comprobante de cada hito y la maquila lo confirma antes de enviar la "
        "muestra, producir o despachar. Apagado, el pago es opcional y no frena el pedido.",
    ),
    "pagos_liquidaciones": (
        "modulos.pagos_liquidaciones",
        "Pagos en Liquidaciones",
        "Encendido, el vendedor confirma el comprobante del comprador y no entrega el lote (listo para "
        "recoger o despachado) sin un pago confirmado. Apagado, el comprobante es opcional y no frena la entrega.",
    ),
    "liquidaciones": (
        "modulos.liquidaciones",
        "Zarpi Liquidaciones",
        "Marketplace de lotes a precio fijo entre empresas. Apagado, desaparece del selector de producto "
        "y del panel, y su API responde 404; los datos se conservan en su base aparte.",
    ),
    "maquilas": (
        "modulos.maquilas",
        "Zarpi Maquilas",
        "Conecta a clientes con maquiladoras verificadas para fabricar su marca. Apagado, desaparece del "
        "selector y del panel, y su API responde 404; los datos se conservan en su base aparte.",
    ),
    "vista_maquilas": (
        "modulos.vista_maquilas",
        "Maquilas visible al público",
        "Apagado, Maquilas sale en gris («Próximamente») en el selector de productos y su página pública y el "
        "registro de maquilas no abren. Las maquiladoras y el equipo siguen entrando a lo suyo.",
    ),
    "vista_marketplace": (
        "modulos.vista_marketplace",
        "Marketplace visible al público",
        "Apagado, Marketplace sale en gris («Próximamente») en el selector de productos y su página no abre.",
    ),
    "venta_planes": (
        "modulos.venta_planes",
        "Venta de planes",
        "Encendida, el inicio muestra los planes y se aceptan inscripciones. Apagada (planes en pausa), el "
        "sitio público deja de mostrar planes y precios y no recibe inscripciones; los planes vigentes siguen.",
    ),
    "sellos_tier": (
        "modulos.sellos_tier",
        "Sellos de nivel del comprador",
        "Encendido, se ven los sellos Bronze, Silver, Gold y Élite y el «nivel mínimo» que pide cada importadora. "
        "Apagado (por ejemplo, con los planes en pausa), no se muestran en ninguna pantalla y el nivel mínimo "
        "no se exige al enviar una solicitud dirigida. El nivel se sigue calculando por detrás.",
    ),
}

GRATUIDADES = {
    "gratuidad_cotizaciones": (
        "modulos.gratuidad_cotizaciones",
        "Cotizaciones y créditos gratis",
        "Activa, publicar solicitudes no consume créditos ni exige el cobro por cotización. "
        "Apagada, vuelve el mecanismo de cobro de cotizaciones ya configurado.",
    ),
    "gratuidad_cursos": (
        "modulos.gratuidad_cursos",
        "Cursos gratis",
        "Activa, todos los cursos publicados se pueden tomar sin pago. Apagada, cada curso conserva "
        "su modalidad y precio configurados.",
    ),
    "gratuidad_planes": (
        "modulos.gratuidad_planes",
        "Planes y membresías gratis",
        "Activa, las nuevas inscripciones no requieren transferencia ni comprobante. Se mantienen los "
        "cupos y la revisión de acceso; las inscripciones existentes no cambian.",
    ),
    "gratuidad_tendencias": (
        "tendencias.gratis",
        "Tendencias gratis",
        "Activa, el contenido es de acceso libre y no se puede comprar una suscripción. Apagada, "
        "se mantiene el acceso por suscripción o cortesía y el precio configurado.",
    ),
    "gratuidad_comisiones": (
        "modulos.gratuidad_comisiones",
        "Comisiones Zarpi gratis",
        "Activa, no se causan comisiones nuevas por operaciones. Las comisiones ya registradas "
        "y sus pagos pendientes se conservan.",
    ),
}


def _por_defecto(nombre: str) -> bool:
    if nombre == "academico":
        return bool(config.MODULO_EDUCATIVO_HABILITADO)
    if nombre == "registro":
        return bool(config.REGISTRO_PUBLICO_HABILITADO)
    if nombre == "cotizaciones_abiertas":
        return bool(config.COTIZACIONES_ABIERTAS)
    if nombre == "publicar_sin_revision":
        return bool(config.PUBLICAR_SIN_REVISION)
    if nombre == "solo_con_plan":
        return bool(config.PUBLICAR_SOLO_CON_PLAN)
    if nombre == "cobro_cotizaciones":
        return bool(config.COBRO_COTIZACIONES_TOKENS)
    if nombre == "pago_manual_cursos":
        return bool(config.PAGO_MANUAL_CURSOS)
    if nombre == "liquidaciones":
        return bool(config.MODULO_LIQUIDACIONES_HABILITADO)
    if nombre == "maquilas":
        return bool(config.MODULO_MAQUILAS_HABILITADO)
    return True


def activo(db: Session, nombre: str) -> bool:
    if nombre == "cobro_cotizaciones":
        gratuidad = configuracion.obtener(db, GRATUIDADES["gratuidad_cotizaciones"][0])
        if gratuidad is not None:
            return gratuidad == "0"
    if nombre in GRATUIDADES:
        clave = GRATUIDADES[nombre][0]
        valor = configuracion.obtener(db, clave)
        if valor is not None:
            return valor == "1"
        if nombre == "gratuidad_cotizaciones":
            # Conserva el comportamiento histórico si aún no se ha cambiado
            # desde el panel: gratuidad de lanzamiento o cobro de tokens apagado.
            cobro_anterior = configuracion.obtener(db, MODULOS["cobro_cotizaciones"][0])
            if cobro_anterior is not None:
                return bool(config.COTIZACIONES_GRATIS_LANZAMIENTO) or cobro_anterior != "1"
            return bool(config.COTIZACIONES_GRATIS_LANZAMIENTO) or not _por_defecto("cobro_cotizaciones")
        if nombre == "gratuidad_tendencias":
            return configuracion.obtener(db, clave, "1") != "0"
        return False

    clave = MODULOS[nombre][0]
    valor = configuracion.obtener(db, clave)
    if valor is None:
        return _por_defecto(nombre)
    return valor == "1"


def todos(db: Session) -> Dict[str, Dict]:
    resultado = {
        nombre: {"activo": activo(db, nombre), "nombre": titulo, "descripcion": descripcion, "tipo": "modulo"}
        for nombre, (_, titulo, descripcion) in MODULOS.items()
        if nombre != "cobro_cotizaciones"
    }
    resultado.update({
        nombre: {"activo": activo(db, nombre), "nombre": titulo, "descripcion": descripcion, "tipo": "gratuidad"}
        for nombre, (_, titulo, descripcion) in GRATUIDADES.items()
    })
    return resultado


def fijar(db: Session, nombre: str, valor: bool, usuario_id: str) -> None:
    if nombre == "cobro_cotizaciones":
        nombre = "gratuidad_cotizaciones"
        valor = not valor

    if nombre in GRATUIDADES:
        clave = GRATUIDADES[nombre][0]
    else:
        clave = MODULOS[nombre][0]

    anterior = activo(db, nombre)
    if anterior == valor:
        return

    configuracion.guardar(db, clave, "1" if valor else "0", usuario_id)
    if nombre == "gratuidad_cotizaciones":
        # Mantiene coherentes los consumidores y ajustes antiguos del cobro.
        configuracion.guardar(db, MODULOS["cobro_cotizaciones"][0], "0" if valor else "1", usuario_id)

    db.add(CambioConfiguracionPlataforma(
        id=str(uuid4()),
        clave=nombre,
        valor_anterior="1" if anterior else "0",
        valor_nuevo="1" if valor else "0",
        usuario_id=str(usuario_id),
    ))

    if nombre == "registro" and valor:
        # Abrir el registro habilita a quienes esperaban en la lista de apertura.
        from services import lista_espera

        lista_espera.liberar_todas(db)
