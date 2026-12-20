---
tags: [api, propuestas, operaciones]
fecha: 2026-12-20
---
# Propuesta con precio en bodega

Un solo formato para todas las importadoras. El precio sale de cinco líneas por unidad, en pesos: producto en China, flete internacional, aranceles y nacionalización, transporte a la bodega y servicio. Los nombres están por validar con TCI.

## Reglas
- La suma más el IVA es el precio por unidad. El total es ese precio por la cantidad. Ejemplo: 12.520 + 2.379 = $14.899 c/u; 650 u = $9.684.350.
- No se envía sin las cinco líneas, 3 fotos reales, «es el mismo» o «alternativa similar» con explicación, una especificación, empaque, días y anticipo (0 a 50 %). El borrador sí se puede guardar.
- Lo que no se marca en «Incluye» no se cobra y sale como «No incluye». Sin entrega, el precio es «puesto en» la ciudad de la importadora.
- «Menor precio en bodega» y «Llega primero» solo comparan propuestas vigentes con todo incluido.
- `SOLO_FORMATO_UNICO` rechaza precios sueltos por la API. Las propuestas anteriores se siguen leyendo.
- Vencida: no se elige. `POST /propuestas/{id}/pedir-actualizacion` avisa una sola vez.

## Solicitud
- Lleva al menos una referencia: foto o enlace. Las de Tendencias y catálogo ya traen el producto.
- `no_puede_cambiar` (300 caracteres). Los enlaces a productos se muestran; los de contacto (WhatsApp, perfiles) se ocultan (`utils/enlace_referencia.py`).

## Fotos de la operación
Solo en operaciones nacidas de este formato (`services/fotos_operacion.py`, tabla `fotos_orden`, migración 0079).
- Antes de «En tránsito», la importadora sube fotos: `POST /ordenes/{id}/fotos-lote`.
- El comprador tiene `importacion.dias_objetar_fotos` días calendario (2): `/duda`, `/aceptar`; la empresa usa `/respuesta`. No tiene que aprobar: si pasa el plazo sin dudas, se despacha. Una duda abierta frena el despacho.
- Al recibir: «¿Llegó lo de la foto?». «No coincide» exige fotos, abre una novedad y cuenta en la calidad de la importadora (`no_coincidieron`).

## Frontend
`apps/importaciones/features/propuestas/`: `calculo.ts` (el mismo cálculo del servidor), `FormularioPropuesta`, `SeccionProducto`, `SeccionPrecio`, `PrecioBodega`, `ProductoOfrecido`, `TarjetaPropuesta`, `ComparadorPropuestas`, `BotonEleccion`. Operación: `features/ordenes/FotosOperacion.tsx`.

En modo oscuro, `theme.css` pinta `emerald` y `amber` del mismo color: para distinguir «mejor» de «aviso» aquí se usan `green` y `yellow`.
