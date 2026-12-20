# Cotizar por presupuesto y ajustar la cantidad

Punto 9 del Bloque 1 (20 dic 2026). El comprador puede pedir con un presupuesto en vez de una cantidad, la importadora
cotiza hasta tres escalones y el comprador elige cuántas unidades quiere antes de que nazca la operación.

Decisiones del dueño (20 dic): los escalones solo existen cuando la solicitud tiene **una referencia**; el plazo para
confirmar la cantidad es el mismo `dias_confirmar_eleccion` de siempre (2 días hábiles, editable en el admin).

## Solicitud

| Campo (`cotizaciones`) | Qué guarda |
|---|---|
| `modo_cantidad` | `exacta`, `aproximada`, `no_se` o `presupuesto` (por defecto `exacta`) |
| `cantidad_minima` | Ahora opcional: con presupuesto o «No sé» puede ir vacía |
| `presupuesto_min_cop`, `presupuesto_max_cop` | Rango «puesto en tu bodega, IVA incluido»; «hasta» debe ser mayor que «desde» |

Migración `20261221_0080`. La validación vive en `schemas/cotizacion.validar_cantidad` (crear y reenviar). La asignación
automática no castiga a una solicitud sin cantidad (`_criterio_pedido_minimo` y `_criterio_capacidad` devuelven «sin dato»).
Pantalla: `CampoCantidad.tsx` («Sé la cantidad» con Exacta / Aprox. / No sé, o «Tengo un presupuesto»).

## Propuesta con escalones

En el JSON de la propuesta ([[38-Propuesta-en-Bodega]]):

- `formulario.escalones`: de 1 a 3, ordenados. El primero lleva las `lineas` completas; los demás solo `precio_unidad` sin IVA
  y el servidor escala sus líneas en proporción (las otras líneas con piso, el producto se queda con el resto).
- `formulario.cantidad` es la que se muestra o eligió el comprador, y `lineas` son las del escalón que le toca (el mayor
  escalón que no la supera).
- El formulario marca «En tu presupuesto», avisa en ámbar si el precio por unidad sube con la cantidad (no bloquea) y dice
  cuándo ningún escalón cabe en el presupuesto.

Funciones: `services/formulario_propuesta.py` (`escalones_de`, `rango_de_cantidad`, `con_cantidad`) y su espejo en
`propuestas/calculo.ts`. El comparador usa el escalón más cercano al presupuesto.

## El comprador elige la cantidad

`ElegirCantidad.tsx` en el detalle de la propuesta: toca un escalón o escribe cualquier cantidad, y precio, cajas, total y
anticipo se recalculan.

- **Dentro del rango** (del primer escalón, o el mínimo del proveedor si es mayor, hasta 2× el último): «Elegir N
  unidades» → `POST /propuestas/{id}/pre-aceptar` con `cantidad`. El servidor escribe una versión nueva de la propuesta
  (`PROPUESTA_EDITADA` con `por: comprador`) y guarda `datos.cantidad_del_comprador`.
- **Fuera del rango**: «Pedir precio para N u» → `POST /propuestas/{id}/pedir-actualizacion` con `cantidad`. Queda en
  `propuestas.cantidad_pedida` y la importadora recibe «Te piden precio para N unidades». Ella edita la misma propuesta.
- Con la elección hecha no se cambia la cantidad: primero se retira (409).

## La importadora responde

En el detalle de la solicitud, cuando hay `cantidad_del_comprador`:

| Botón | Qué pasa |
|---|---|
| Confirmar N u | Crea la operación con esa cantidad y sus totales |
| Actualizar precio | Abre la propuesta para editar; la elección se retira y el comprador ve «Actualizaron el precio de la propuesta que elegiste» |
| No puedo con esa cantidad | `POST /propuestas/{id}/no-confirmar` con `solo_cantidad`: libera la elección **sin penalidad**, la propuesta sigue pendiente y el comprador puede elegir otra cantidad |

Una propuesta vencida se renueva con «Pedir que la actualice», como antes. La operación solo nace cuando la importadora confirma.

Pruebas: `tests/test_cotizar_por_presupuesto.py`.
