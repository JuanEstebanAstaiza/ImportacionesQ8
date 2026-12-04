#!/usr/bin/env python3
"""Datos de prueba del flujo de Importación (documento «Flujos en pantallas», sección 1).

Deja tres solicitudes del comprador de prueba para recorrer el flujo a mano:

1. «En revisión», con un teléfono en la descripción (para ver en Z1 cómo se
   detecta y se oculta al publicar).
2. Abierta publicada con una propuesta y un cupo libre.
3. La operación de ejemplo del documento: 1.000 camisetas a $24.405 + IVA →
   subtotal $24.405.000, total $29.041.950; la importadora la confirmó, el
   anticipo (30 %) quedó registrado y confirmado, y la comisión es
   $1.132.150 + IVA en fracciones de $339.645 / $452.860 / $339.645 (la primera
   ya por pagar).

Usa las cuentas de `seed_usuarios_prueba.py` (comprador, admin y «Control
Textil») y crea una segunda importadora textil para que la abierta tenga dos
propuestas. Es idempotente: si ya existen las solicitudes de demo, no hace nada.

    docker compose exec backend sh -c 'cd /app && PYTHONPATH=/app python scripts/seed_usuarios_prueba.py && PYTHONPATH=/app python scripts/seed_importacion_demo.py'
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal  # noqa: E402
from importacion import ciclo, eleccion, operacion  # noqa: E402
from importacion.propuesta import FormularioPropuestaV3, armar, datos_version  # noqa: E402
from models.cotizacion import Cotizacion, EstadoCotizacion  # noqa: E402
from models.importacion import VersionPropuesta  # noqa: E402
from models.importador import Importador  # noqa: E402
from models.propuesta import EstadoPropuesta, Propuesta  # noqa: E402
from models.recepcion_cotizacion import RecepcionCotizacion  # noqa: E402
from models.usuario import Usuario  # noqa: E402
from scripts.seed_usuarios_prueba import _upsert_empresa, _upsert_usuario  # noqa: E402

PREFIJO = "[Demo] "
TRM_DEMO = 4000.0

SEGUNDA_EMPRESA = {
    "nombre_empresa": "Puerto Sur Importaciones S.A.S.",
    "shipping_mark_prefijo": "psi",
    "especialidad_producto": ["Textil", "Confección"],
    "paises_origen": ["China"],
    "tiempo_respuesta_promedio": None,
    "capacidad_volumen": 15000,
    "calificacion_promedio": 0,
    "verificado": True,
    "dueño": {"email": "empresa3@q8demo.com", "nombre": "Laura Mejía"},
    "asesores": [],
}


def _formulario(precio: float, *, dias: int = 45) -> FormularioPropuestaV3:
    return FormularioPropuestaV3(
        precio_unitario_cop=precio, cantidad=1000, cantidad_minima=500, iva_pct=19,
        lugar_entrega="Bodega del comprador en Medellín", dias_entrega=dias,
        incluye=["compra_origen", "flete_internacional", "seguro", "nacionalizacion", "transporte_ciudad"],
        permisos="Ninguno", supuestos="Tasa de cambio ±3 %", tolerancia_pct=3,
        seguro_transporte="Incluido hasta la bodega", dias_reporte_faltantes=3,
        documentos="Factura electrónica y declaración de importación al entregar",
        descargue="Lo hace el comprador", vigencia_dias=15,
    )


def _solicitud(db, comprador: Usuario, nombre: str, descripcion: str, *, estado: str) -> Cotizacion:
    cot = Cotizacion(
        solicitante_id=comprador.id, modalidad="abierta", pais_importacion="China",
        nombre_producto=PREFIJO + nombre, descripcion_cliente=descripcion, linea_producto="Textil",
        tipo_calidad="estandar", cantidad_minima=1000, unidad_cantidad="unidades", moneda_precio_objetivo="COP",
        fotos_producto=[], proveedor_exterior=False, lugar_recepcion="Bodega propia",
        campos_personalizados_valores={Cotizacion.CLAVE_CIUDAD_ENTREGA: "Medellín"}, estado=estado,
    )
    db.add(cot)
    db.flush()
    return cot


def _publicar_para(db, cot: Cotizacion, empresas) -> None:
    ciclo.marcar_publicada(db, cot)
    for empresa in empresas:
        db.add(RecepcionCotizacion(importador_id=empresa.id, cotizacion_id=cot.id, modalidad="abierta",
                                   entregada=True, origen="manual"))


def _proponer(db, cot: Cotizacion, empresa: Importador, dueño: Usuario, precio: float, **kw) -> Propuesta:
    prop = Propuesta(cotizacion_id=cot.id, importador_id=empresa.id, creado_por_usuario_id=dueño.id,
                     estado=EstadoPropuesta.pendiente.value, fecha_envio=datetime.utcnow())
    for campo, valor in armar(_formulario(precio, **kw), trm=TRM_DEMO).items():
        setattr(prop, campo, valor)
    db.add(prop)
    db.flush()
    db.add(VersionPropuesta(propuesta_id=prop.id, version=1, total_cop=prop.total_cop, datos=datos_version(prop),
                            creada_por=dueño.id))
    cot.estado = EstadoCotizacion.propuestas_recibidas.value
    return prop


def main() -> None:
    db = SessionLocal()
    try:
        if db.query(Cotizacion.id).filter(Cotizacion.nombre_producto.like(PREFIJO + "%")).first():
            print("Las solicitudes de demo ya existen; no se crea nada.")
            return
        comprador = db.query(Usuario).filter(Usuario.email == "cliente@q8demo.com").first()
        admin = db.query(Usuario).filter(Usuario.email == "admin@q8demo.com").first()
        dueño_1 = db.query(Usuario).filter(Usuario.email == "empresa@q8demo.com").first()
        if not (comprador and admin and dueño_1 and dueño_1.importador_id):
            sys.exit("Faltan las cuentas de prueba: corre antes scripts/seed_usuarios_prueba.py")
        empresa_1 = db.query(Importador).filter(Importador.id == dueño_1.importador_id).first()
        empresa_2, _ = _upsert_empresa(db, SEGUNDA_EMPRESA)
        dueño_2, _ = _upsert_usuario(db, email=SEGUNDA_EMPRESA["dueño"]["email"], rol="importador",
                                     nombre=SEGUNDA_EMPRESA["dueño"]["nombre"], importador_id=empresa_2.id)
        db.flush()

        # 1. En revisión, con un teléfono que el equipo verá resaltado.
        _solicitud(db, comprador, "Gorras bordadas",
                   "Gorras de dril con logo bordado al frente, 6 colores. Cualquier duda al 310 555 1234.",
                   estado=EstadoCotizacion.en_revision.value)

        # 2. Publicada con una propuesta y un cupo libre.
        abierta = _solicitud(db, comprador, "Medias deportivas",
                             "Medias deportivas tobilleras, algodón y licra, tallas 36 a 42, paquetes de 3.",
                             estado=EstadoCotizacion.en_revision.value)
        _publicar_para(db, abierta, [empresa_1, empresa_2])
        _proponer(db, abierta, empresa_2, dueño_2, 6900, dias=40)

        # 3. La operación del ejemplo del documento.
        cot = _solicitud(db, comprador, "Camisetas de algodón",
                         "Camisetas blancas 100 % algodón, 180 g, tallas M y L, para estampar.",
                         estado=EstadoCotizacion.en_revision.value)
        _publicar_para(db, cot, [empresa_1, empresa_2])
        elegida = _proponer(db, cot, empresa_1, dueño_1, 24405)
        _proponer(db, cot, empresa_2, dueño_2, 25900, dias=50)
        db.commit()

        eleccion.elegir(db, cot, elegida, {"user_id": comprador.id, "rol": "solicitante"}, motivo="precio")
        db.commit()
        orden = eleccion.confirmar(db, cot, elegida,
                                   {"user_id": dueño_1.id, "rol": "importador", "importador_id": empresa_1.id})
        db.commit()
        anticipo = operacion.hitos_de(db, orden.id)[0]
        operacion.registrar_pago(db, anticipo, usuario_id=dueño_1.id,
                                 comprobante_url="/documentos/archivos/demo-anticipo/descargar",
                                 nota="Transferencia del anticipo (demo)")
        operacion.confirmar_pago(db, anticipo, usuario_id=comprador.id, confirmar=True, observacion=None)
        db.commit()
        print("Listo:")
        print(f"  En revisión (con teléfono):  {PREFIJO}Gorras bordadas")
        print(f"  Publicada con cupo libre:    {PREFIJO}Medias deportivas")
        print(f"  Operación del documento:     {PREFIJO}Camisetas de algodón → {orden.id}")
        print("  Comisión esperada: $1.132.150 + IVA (fracciones $339.645 / $452.860 / $339.645)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
