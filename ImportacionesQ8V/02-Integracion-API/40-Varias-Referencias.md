# Varias referencias en una operación

Punto 7 del Bloque 1 (20 dic 2026). Botella, tapa y caja del mismo proveedor van en una solicitud, una propuesta y una
operación: un total, un volumen, un anticipo, un embarque y una factura.

Decisión del dueño (20 dic): los escalones y el presupuesto ([[39-Cotizar-por-Presupuesto]]) solo existen con **una
referencia**. Con varias, cada línea tiene su precio y el comprador puede ajustar la cantidad de cada una; la importadora confirma.

## Solicitud

- La primera referencia sigue en los campos de siempre (`nombre_producto`, `cantidad_minima`, fotos, enlace). Las demás,
  hasta 9 más, van en `cotizaciones.referencias_extra` (JSON, migración `20261222_0081`):
  `[{id, nombre, descripcion, cantidad, fotos, enlace}]`. El `id` es corto (8 caracteres) y lo usa la propuesta.
- Cada una pide nombre, cantidad entera y una foto o un enlace. Con referencias extra no se acepta «Tengo un presupuesto».
- Validación: `schemas/cotizacion.validar_referencias` (crear y reenviar). Más de 10: «Llegaste al máximo de 10
  referencias. Crea otra solicitud para las demás.»
- Pantalla: «Agregar otra referencia» en el paso Producto (`OtrasReferencias.tsx`). Las ven el comprador, la importadora y
  el admin en el detalle de la solicitud (`ListaReferencias.tsx`).

## Propuesta

En el JSON de la propuesta ([[38-Propuesta-en-Bodega]]):

- La primera referencia es la de `lineas` (el desglose de siempre).
- `formulario.referencias`: una por cada referencia extra, en el orden de la solicitud:
  `{ref_id, nombre, no_la_trabajo, motivo, cantidad, cantidad_cotizada, precio_unidad, unidades_por_caja, caja_*}`.
  `precio_unidad` es sin IVA y puesto en la bodega del comprador. El servidor copia los nombres y pone
  `formulario.nombre_principal`.
- Al enviar, cada referencia de la solicitud tiene que estar: cotizada (cantidad, precio y empaque) o «No la trabajo» con
  el motivo. Falta una o sobra una: «Cotiza cada referencia de la solicitud o márcala «No la trabajo».» (422).
- `totales` suma todas las cotizadas; además trae `principal_total_cop` y `referencias[]` con el total de cada una.
  `empaque` suma cajas, m³ y peso, con el detalle en `empaque.referencias[]`. Pagos y comisión leen `total_cop` y
  `subtotal_cop`, así que salen de la suma sin cambios.
- Pantalla de la importadora: `SeccionReferencias.tsx` (en lugar de los escalones).

## El comprador

- Ve una línea por referencia y el total (`LineasReferencias.tsx`); las que no se trabajan van tachadas, con el motivo,
  y el botón dice «Elegir sin «Tapa de bambú»».
- Puede cambiar la cantidad de cada referencia, de lo cotizado al doble (`rango_de_referencia`). Va en
  `POST /propuestas/{id}/pre-aceptar` con `cantidades: {ref_id: n}`; queda una versión nueva con
  `cantidades_del_comprador`. La importadora ve «El comprador ajustó las cantidades» y confirma.
- El comparador agrega la fila «Referencias» («2 de 3 · sin «Tapa de bambú»») y solo marca el menor total si las
  propuestas cotizan lo mismo.

## Operación

Se copia la propuesta: una operación, un anticipo por el total. El resumen comercial muestra «Botella de vidrio 1 L y 2
referencias más» y una línea por referencia. Las operaciones que ya existían siguen con una sola.

Pruebas: `tests/test_varias_referencias.py`.

## Juntar operaciones

La importadora junta propuestas ya aceptadas del mismo comprador en una sola operación; el comprador confirma.
Pantalla: `/operaciones/juntar`, con el botón «Juntar operaciones» en Operaciones. El botón y la pantalla son solo para el
Administrador: el permiso es `aceptar_cambios`, porque juntar cambia el precio y el alcance.

**Reglas** (`services/juntar_operaciones.py`, mensajes 409 que dicen cuál y por qué):

- Mismo comprador y misma importadora, al menos dos operaciones y como máximo 10 referencias en total.
- Todas en «Anticipo pendiente», sin pago confirmado ni en revisión: «ORD-X ya tiene el anticipo pagado. Solo se juntan
  propuestas sin anticipo.»
- Formato de precio en bodega ([[38-Propuesta-en-Bodega]]), el mismo IVA y la misma ciudad de entrega, sin disputa y en
  ninguna otra propuesta pendiente de juntar.
- Todo se revisa de nuevo cuando el comprador confirma: si el anticipo entró mientras tanto, no se juntan.

**Datos** (migración `20261223_0082`):

- Tabla `uniones_operacion`: importadora, comprador, `orden_base_id`, `ordenes_ids`, estado
  (`pendiente` → `confirmada` | `rechazada` | `retirada`), quién y cuándo.
- `ordenes.unida_a_orden_id` en las operaciones que pasaron a otra.

**Al confirmar**

- La base es la operación más antigua. Su propuesta recibe como referencias extra la línea principal de las demás, a su
  mismo precio por unidad sin IVA, y las referencias que cotizaron. El total es exactamente la suma, porque el IVA por unidad
  se redondea igual.
- El plazo es el más largo. Las cajas, el volumen y el peso se suman.
- Los hitos de pago de la base se reparten de nuevo sobre el total.
- La comisión de la base se recalcula sobre el subtotal nuevo; antes del anticipo no tiene fracciones. Las demás anulan la
  suya.
- Las demás quedan canceladas, con la etiqueta «Juntada» y el enlace a la operación conjunta. La conjunta dice «También
  incluye COT-… (antes ORD-…)».

**Rutas**

| Ruta | Quién | Qué hace |
|---|---|---|
| `GET /ordenes/juntar/candidatas` | Importadora | Operaciones aceptadas por comprador, con `se_puede` y `motivo`, y las propuestas de juntar |
| `POST /ordenes/juntar` | Importadora | `{orden_ids}`: propone juntar y avisa al comprador |
| `POST /ordenes/juntar/{id}/retirar` | Importadora | Retira la propuesta |
| `GET /ordenes/juntar/pendientes` | Comprador | Las propuestas que esperan su respuesta, con `vista_previa` (líneas, total, anticipo, plazo) |
| `POST /ordenes/juntar/{id}/confirmar` | Comprador | Junta las operaciones y devuelve `orden_id` |
| `POST /ordenes/juntar/{id}/rechazar` | Comprador | `{motivo}`: siguen por separado y se avisa a la importadora |
| `GET /ordenes/juntar/de/{orden_id}` | Cualquiera que vea la operación | Las operaciones que se juntaron en ella |

Este router va antes del de órdenes en `main.py`, para que «juntar» no se lea como un `{orden_id}`.

El comprador ve la propuesta arriba de Operaciones y en el detalle de cada operación incluida, con «Juntar» y
«Prefiero separadas».

Pruebas: `tests/test_juntar_operaciones.py`.
