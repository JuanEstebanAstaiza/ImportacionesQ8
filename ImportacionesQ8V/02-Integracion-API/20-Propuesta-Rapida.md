# APIs — Propuesta rápida (reemplaza la calculadora del chat)

> Backend: `services/formulario_propuesta.py`, `routers/condiciones_propuesta.py`, `routers/cotizaciones.py` (`POST/PUT /propuestas`).
> Frontend: `src/features/propuestas/` (`FormularioPropuesta`, `TarjetaPropuestaChat`, `CondicionesEmpresa`, `calculo.ts`).
> **Sin migración.** Diseño de referencia: «Formulario de propuesta» (3 pantallas, 13 oct 2026).

La importadora responde una cotización con dos precios, el empaque, la entrega, el tiempo y los permisos. El resto sale de sus **Condiciones de tus propuestas**, que llena una vez. El cliente recibe en el chat un **precio cerrado en pesos, IVA incluido**, con todo a la vista.

La calculadora del chat (`/chat/calculadora/calcular`, `/chat/conversaciones/{id}/estimaciones`, `tipo: "estimacion"`) se retiró. Los mensajes viejos con ese tipo se siguen mostrando como texto.

El formulario de tres pasos (Económica / Logística / Observaciones) también se reemplazó: el botón del chat y «Responder cotización» abren el mismo formulario nuevo.

---

## Cálculo

Es el mismo en `formulario_propuesta.calcular` y en `calculo.ts`. El servidor lo rehace al guardar y no acepta totales del navegador.

| Concepto | Cálculo |
|----------|---------|
| Producto | precio por unidad en China (USD) × cantidad × TRM |
| Logística y nacionalización | valor × TRM si va en USD, o el valor tal cual si va en COP. Incluye flete, seguro, aranceles, agenciamiento y la gestión, hasta la bodega |
| Entrega | solo con «Valor fijo»: se suma al subtotal y va en la factura |
| Subtotal | producto + logística + entrega |
| IVA de la venta | subtotal × 19, 5 o 0 % |
| **Total** | subtotal + IVA, en pesos |
| Por unidad | total / cantidad (y su equivalente en USD a la TRM de la propuesta) |

Ejemplo del diseño: USD 4,80 × 600, logística USD 1.700, TRM 3.920 e IVA 19 % dan un total de **$21.364.784** ($35.608 por unidad).

---

## `POST /propuestas`, `POST /propuestas/borrador`, `PUT /propuestas/{id}`

Son los mismos endpoints de antes. Ahora aceptan `formulario`:

```json
{
  "cotizacion_id": "…",
  "formulario": {
    "precio_unitario_usd": 4.8, "cantidad": 600,
    "logistica_valor": 1700, "logistica_moneda": "USD",
    "trm": 3920, "iva_pct": 19,
    "pide_minimo": true, "cantidad_minima": 300, "unidades_por_caja": 50,
    "caja_largo_cm": 60, "caja_ancho_cm": 40, "caja_alto_cm": 45, "caja_peso_kg": 18,
    "bodega_ciudad": "Cali", "bodega_direccion": "Calle 10 # 5-20",
    "ciudad_destino": "Medellín",
    "entrega_modo": "cliente", "entrega_valor_cop": null, "flete_aprox_cop": 220000,
    "via": "maritimo", "dias_min": 40, "dias_max": 50,
    "requiere_permisos": true, "permiso_cual": "Notificación sanitaria INVIMA", "permiso_gestiona": "importadora",
    "nota": null, "mostrar_desglose": false
  }
}
```

**Validaciones (422):**
- con `entrega_modo: "fijo"` hace falta el valor;
- `dias_max` tiene que ser mayor o igual que `dias_min`;
- si requiere permisos, hay que decir cuál;
- el IVA solo puede ser 19, 5 o 0;
- el empaque completo, solo al enviar (ver abajo).

**Lo que guarda el servidor:**
- `precio_ofrecido_usd`: el total convertido a USD con la TRM de la propuesta. Lo que ya suma en USD (métricas, tier, panel) sigue funcionando.
- `tiempo_estimado_entrega`: «De 40 a 50 días desde el anticipo, marítimo».
- `incoterm`: `DDP`, porque el precio queda puesto en Colombia y nacionalizado. Es un dato interno: al comprador la API le responde `null` y ninguna pantalla ni el PDF muestran la sigla.
- `cantidad`.
- `condiciones_adicionales`: JSON `{"schema": "propuesta-v2", formulario, totales, empaque, condiciones, vigencia_hasta, variacion_maxima_pct}`.
  - `condiciones` es una **copia** de las condiciones de la empresa en ese momento: si las cambia después, lo ya enviado no cambia.
  - Al crearse la orden, este JSON se copia a `ordenes.condiciones_adicionales`.

Sin `formulario`, los endpoints siguen aceptando el formato anterior (`precio_ofrecido_usd`, `tiempo_estimado_entrega` e `incoterm` obligatorios).

**Quién envía:** administradores y cotizadores ([[Permisos-del-Equipo]]). Cualquiera de los dos puede terminar un borrador de la empresa (`POST /propuestas/{id}/enviar`).

### Empaque y volumen (desde 2026-12-15)

Sección 2 del formulario (`SeccionEmpaque.tsx`). Va en el JSON, sin migración.

- **Obligatorio al enviar:** `pide_minimo`, `cantidad_minima` (solo con `true`), `unidades_por_caja` y las tres medidas. Lo exigen `POST /propuestas`, `POST /propuestas/{id}/enviar` y `PUT` de una ya enviada (**422** con el texto de lo que falta). `POST /propuestas/borrador` y `PUT` de un borrador no.
- **Límites:** enteros mayores que 0; cada lado hasta 300 cm y el peso (opcional) mayor que 0, los dos con un decimal.
- **`empaque`** lo calcula el servidor: `{cajas, m3_por_caja, m3_total, peso_total_kg}`. `cajas` = cantidad ÷ unidades por caja, hacia arriba. El volumen total sale del volumen exacto, no del redondeado a tres decimales. 500 unidades en cajas de 50 de 60 × 40 × 45 cm y 18 kg: 10 cajas, 0,108 m³ cada una, 1,08 m³ y 180 kg. Mismo cálculo en `calcularEmpaque` (`calculo.ts`).
- Si se cotiza menos que el mínimo del proveedor, el formulario avisa y ofrece cotizar el mínimo o explicarlo en la nota; no bloquea.
- El comprador lo ve en la propuesta, en Comparar, en las versiones y en la operación (`resumenEmpaque`). Con `pide_minimo: false` no se muestra ningún mínimo.
- Las propuestas anteriores no lo traen (`empaque` ausente): se abren igual y se completan al enviar una versión nueva.

### Entrega, en palabras (desde 2026-12-15)

Una sola frase en todas partes: `resumenEntrega` (`calculo.ts`) y `texto_entrega` (`formulario_propuesta.py`, para el PDF). En listas, `entregaCorta`.

| `entrega_modo` | Frase | Corta |
|---|---|---|
| `incluida` | Entrega en tu dirección en {ciudad}, todo incluido. | Tu dirección |
| `fijo` | Entrega en tu dirección en {ciudad} por ${valor}, que va en la factura. | Tu dirección |
| `cliente` | Puesto en la bodega de la importadora en {ciudad bodega}. Hasta {ciudad} va por transportadora; el flete, aprox. ${valor}, lo pagas al recibir. | Bodega {ciudad bodega} |

Si la bodega está en la misma ciudad del comprador, la frase de `cliente` es «Entrega en la bodega de la importadora en {ciudad}.», sin transportadora ni flete (2026-12-16; compara sin tildes ni mayúsculas).

Con «Valor fijo» el comprador ve ahora `entrega_valor_cop`. Las propuestas del formato anterior muestran el significado del incoterm, no la sigla.

### Vigencia (desde 2026-12-15)

- `vigencia_hasta` es el último día para elegirla, en hora de Colombia; ese día todavía sirve.
- Empieza a contar al enviarla: enviar un borrador o una versión nueva la renueva.
- Vencida, `POST /propuestas/{id}/pre-aceptar` del comprador responde **409** («Esta propuesta venció el 30/12/2026…») y el botón dice «Propuesta vencida». Si se eligió a tiempo, la importadora puede confirmarla después.

### Propuesta antes y después de la Conexión

La propuesta se muestra en el detalle de la cotización, no como mensaje en el
chat. Enviarla o editarla no crea una conversación ni publica una tarjeta. El
cliente puede elegirla desde ese detalle; la orden y el chat de Conexión aparecen
solo después de que ambas partes confirman. Las preguntas sobre una propuesta
usan sus endpoints propios y no abren el chat de operación.

El detalle (`ResponseDetailScreen.tsx` + `DetallePropuesta.tsx`) muestra, en este
orden: importadora y totales, resumen (entrega, plazo, vigencia y pagos), entrega
y plazo, pagos por etapas con su valor, empaque, qué incluye y qué no, registros,
nota y condiciones. «Comparar» y «Elegir esta propuesta» quedan fijos abajo en
celular y a la derecha en computador. La elección es la misma desde la solicitud
(`useEleccionPropuesta.tsx`). El desglose
interno solo se proyecta según las reglas de privacidad vigentes. Los mensajes
históricos de tipo `propuesta` se conservan para lectura, pero las propuestas
nuevas no generan tarjetas en el chat.

### Al cerrar la orden

La solicitud de pago del chat y el aviso al comprador dicen el monto en pesos, por ejemplo «$21.364.784 (COP, IVA incluido)». El PDF de la propuesta agrega «Precio cerrado». Las propuestas del formato anterior siguen en USD.

---

## `GET /condiciones-propuesta` · `PUT /condiciones-propuesta`

Son las condiciones de la empresa en sesión. Las lee la cuenta dueña o un asesor; solo la dueña las cambia. `GET` agrega `configuradas` (false mientras la empresa no las haya guardado; entonces devuelve las de por defecto).

**Campos y valores por defecto:**
- **Bodega y entrega:**
  - `bodega_ciudad`, `bodega_direccion`;
  - `ciudades_entrega_incluida` (lista), donde la entrega va incluida;
  - `entrega_otras_ciudades`: `cliente` (por defecto), `fijo` o `incluida`.
- **Tiempos e IVA:**
  - `tiempo_maritimo` y `tiempo_aereo` como `{minimo, maximo}`, por defecto 40–50 y 15–20 días;
  - `vigencia_dias` (15);
  - `iva_pct` (19).
- **Pago y recepción:**
  - `forma_pago`: `50-50`, `30-70` o `100`;
  - `seguro_incluido`;
  - `tolerancia_pct` (3);
  - `dias_reclamo` (mínimo 3).
- **Cancelación y supuestos:** `cancelacion` (`antes_orden`, `en_fabricacion`, `despachada`) y `supuestos`.

Se guardan en `configuracion_plataforma` con la clave `empresa.<importador_id>.condiciones_propuesta`.

El formulario llena desde aquí la bodega, la entrega por defecto, los días de cada vía, el IVA y la vigencia.

**Lo mismo para todas las importadoras** (no se configura y se muestra en Mi empresa):
- precio cerrado en pesos con variación máxima de 10 % por supuestos declarados y con aprobación del cliente;
- punto de entrega exacto;
- propuesta en máximo 3 días hábiles (parámetro `dias_propuestas`);
- documentos al cliente;
- pagos solo a la cuenta registrada;
- métricas con la misma fórmula para todas.

---

### Formulario de propuesta (2026-12-10, revisión del 9 dic, punto 39)

- «Llenarlas ahora» abre **Condiciones de tus propuestas en una ventana** dentro del formulario (`CondicionesEmpresa` en un `Modal`): no se sale ni se pierde lo escrito. Al cerrarla, el formulario recarga las condiciones y, si no había bodega, toma la nueva.
- `GET /condiciones-propuesta`: si las condiciones no tienen `bodega_ciudad`, devuelve la **ciudad de la cuenta** (`usuarios.ciudad`) en su lugar.
- La **cuenta dueña también guarda borrador** («Guardar borrador», `POST /propuestas/borrador` o `PUT /propuestas/{id}` sobre su borrador sin enviar). Antes solo el asesor redactaba borradores.
- Las preguntas sobre la propuesta se ven **como conversación** (burbujas de comprador e importadora), sin adjuntos y con el mismo filtro de contacto. No hay chat antes de la Conexión (decisión del 10 dic).
- La TRM sugerida no se redondea y lleva su fuente y hora (ver [[24-Eventos-y-Panel-Empresa]]).

## Ciudad de entrega de la cotización

La ciudad de entrega es la base de la sección «Entrega» del formulario de la empresa.

- **Al crear:** `POST /cotizaciones` acepta `ciudad_entrega`, y el formulario del comprador la pide en el paso del producto.
- **Al leer:** `CotizacionResponse.ciudad_entrega` la devuelve.
- **Cómo se guarda (sin columna propia):** en `campos_personalizados_valores` bajo la clave reservada `_ciudad_entrega`. Las claves que empiezan por `_` no se devuelven entre los campos del formulario de la empresa.
- **Cotizaciones anteriores:** no la tienen, y en esos casos la empresa la escribe en la propuesta.

---

## Pruebas

`tests/test_formulario_propuesta.py`: cálculo del ejemplo, validaciones, condiciones por empresa y permisos, envío y edición sin mensajes ni tarjetas de chat, borrador del asesor, empaque obligatorio solo al enviar, frases de entrega, vigencia, sin sigla para el comprador, cobro en pesos al cerrar la orden, ciudad de entrega y que la calculadora ya no existe.
