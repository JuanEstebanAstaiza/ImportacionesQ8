## Shipping mark (marca de embarque)

Es la etiqueta que va rotulada en las cajas para distinguir la mercancía de un
cliente dentro del contenedor de la empresa importadora. Se compone de dos
partes que viven en sitios distintos:

| Parte | Quién la pone | Dónde | Ejemplo |
|---|---|---|---|
| Prefijo | La empresa importadora | `PUT /importadores/{id}` → `shipping_mark_prefijo` | `ctl` |
| Sufijo | El cliente, al cotizar | `POST /cotizaciones` → `shipping_mark_sufijo` | `prendas control` |

El resultado es **`ctl-prendascontrol`**. Ambas partes se normalizan a `[a-z0-9]`
(sin tildes, sin eñes, sin espacios ni signos) porque la marca acaba impresa o
estarcida sobre cartón y la leen operarios de bodega y agentes de aduana en
varios países.

Dónde aparece cada campo:

- `CotizacionResponse.shipping_mark_sufijo` — lo que escribió el cliente, tal cual
  (`"prendas control"`), para poder mostrárselo de vuelta.
- `CotizacionResponse.shipping_mark` — la marca ya compuesta. Es `null` mientras no
  se sepa qué empresa importará: en modalidad **abierta** no hay prefijo hasta que
  una empresa gana la propuesta.
- `OrdenResponse.shipping_mark` — **copia congelada** en el momento de crear la
  orden. No se recalcula: si la empresa cambia su prefijo más adelante, las cajas
  ya rotuladas y los documentos emitidos tienen que seguir cuadrando.
- `ImportadorResponse.shipping_mark_prefijo` — público a propósito, para que el
  solicitante vea cómo quedará rotulada su carga antes de pedir la cotización.

Ambas partes son opcionales. Si falta cualquiera de las dos, `shipping_mark` es
`null`: media marca (`ctl-`) en un documento de embarque es peor que ninguna.

## Congruencia de categoría

Una empresa solo puede responder cotizaciones de su especialidad
(`Importador.especialidad_producto` frente a `Cotizacion.linea_producto`). La
comparación **no es de cadena exacta**: tolera mayúsculas, tildes, plurales y
variantes léxicas, de modo que `"Químicos"` y `"Química"`, o `"Textiles"` y
`"Textil"`, se consideran la misma categoría (ver `backend/utils/categorias.py`).

Consecuencias para quien integra:

- `POST /cotizaciones` en modalidad **dirigida** devuelve `400` si la empresa
  destino no trabaja esa línea de producto. El aviso llega al cliente al crearla,
  no a la empresa al intentar responderla.
- `GET /cotizaciones` para una cuenta de empresa (`importador` / `asesor`) solo
  devuelve las abiertas **asignadas** a esa empresa que además puede responder
  (ver [[23-Asignacion-de-Solicitudes]]). Las dirigidas a ella se listan siempre.
- Una empresa **sin especialidades declaradas** no queda bloqueada al responder,
  pero tampoco entra en el reparto automático de cotizaciones abiertas.

## Cantidad y unidad (desde 2026-10-03)

- `cantidad_minima` admite decimales y va acompañada de `unidad_cantidad`:
  `"unidades"` (por defecto, debe ser entera; si no, `422`) o `"m3"`.
- La propuesta puede traer `cantidad` (la que cubre el precio). Si no la trae, se
  entiende la pedida. `precio_ofrecido_usd` es el **total** de la propuesta.

## Asignación, propuestas selladas y motivo de elección (desde 2026-10-03)

- Una abierta solo la ve, reclama y responde una empresa que la tenga asignada; si
  no, `403`.
- Para una empresa, la cotización abierta oculta datos de la competencia:
  responsable, contacto, chat, y que ya haya propuestas.
- El solicitante recibe las propuestas en orden de llegada, con un campo `empresa`
  que trae el cumplimiento de cada una. Al aceptar puede enviar `motivo_eleccion`
  (`precio`, `tiempo`, `condiciones`, `otro`) y `motivo_detalle`, que pasan a
  `motivo_descarte` de las propuestas perdedoras.
- `POST /cotizaciones/{id}/vista` marca que la empresa abrió la solicitud (para la
  bitácora).

Detalle en [[23-Asignacion-de-Solicitudes]] y [[24-Eventos-y-Panel-Empresa]].

## Preguntas por propuesta

- Una elección vencida o declinada cuenta como no confirmada. Tres en doce
  meses suspenden las nuevas asignaciones abiertas durante 30 días; se notifica
  a la empresa al segundo caso y al aplicar la suspensión. Las asignaciones
  existentes y las solicitudes dirigidas no se retiran.
- Al editar una propuesta enviada se conserva en la bitácora la versión anterior
  completa, en la misma transacción; las versiones anteriores a esta función no
  pueden reconstruirse si no quedaron registradas. Los borradores no generan
  versiones visibles para el comprador.
- `GET /propuestas/{id}/preguntas` lista las preguntas y respuestas de una
  propuesta enviada. Solo acceden el comprador y la empresa de esa propuesta.
- `POST /propuestas/{id}/preguntas` recibe `{"texto": "..."}` del comprador.
- `POST /propuestas/{id}/preguntas/{pregunta_id}/responder` recibe el mismo
  formato desde la importadora. Cada pregunta admite una respuesta.
- Solo se pueden crear o responder preguntas mientras la propuesta está
  pendiente. El servidor rechaza formatos comunes de teléfonos, correos,
  enlaces y redes sociales; el filtro no garantiza detectar toda posible
  forma de ocultar datos de contacto.
- Las preguntas y respuestas generan notificaciones en la aplicación, sin abrir
  el chat de operación.
- `responder_hasta` indica el final del siguiente día hábil colombiano. El
  plazo se muestra y se notifica; una respuesta tardía sigue siendo posible.

## Protección parcial de texto previo a la Conexión (actualizado 2026-12-08)

Antes de la Conexión, la vista de la importadora tapa **solo el dato** de contacto
dentro del nombre, la descripción, las notas y los campos del formulario de la
empresa: lo reemplaza por `[dato de contacto oculto]` y deja el resto legible. El
enlace de referencia, si trae contacto, no se muestra. No depende de
`CHAT_SOLO_TRAS_CONEXION`. El comprador y el equipo conservan el contenido
original; la empresa conectada lo ve después de confirmar.

El motor es `utils/contacto_prohibido.py` (`contiene_contacto`, `filtrar`):

- Detecta teléfonos (también con espacios, guiones, puntos, caracteres invisibles
  o escritos en letras), cualquier `@` o «arroba», enlaces y dominios («punto com»),
  y nombres de redes (WhatsApp, Instagram, Telegram…).
- No confunde precios ni cantidades: «$12.500.000», «1.000.000 unidades» o
  «2500 kg» no son contacto.
- Preguntas y aclaraciones con contacto se rechazan con `422`.

La detección es heurística: no inspecciona adjuntos ni garantiza detectar todas
las formas de ocultar datos de contacto.

## Revisión de Zarpi y «Publicar sin revisión» (desde 2026-12-08)

Una solicitud nace `en_revision`. El admin la resuelve con
`POST /cotizaciones/{id}/revision` y `{accion: "publicar" | "devolver" | "rechazar"}`:

- **Publicar** fija la categoría, el plazo de 3 días hábiles y la entrega: la
  dirigida a su empresa (respeta el cupo diario) y la abierta al reparto.
- **Devolver** la deja `devuelta` para que el comprador la complete y la reenvíe.
  No devuelve lo cobrado.
- **Rechazar** la cierra como `rechazada_revision`. Si costó una unidad (gratis,
  del plan o token), esa unidad vuelve al saldo del comprador. El aviso lo dice.

En Admin › Módulos, **Publicar sin revisión** (`publicar_sin_revision`, por defecto
apagado, `.env` `PUBLICAR_SIN_REVISION`) publica la solicitud al crearla, con el
mismo plazo, reparto y avisos. El evento `solicitud_publicar` lleva
`datos.sin_revision = true`. Hay una excepción: la solicitud que trae la
cotización del proveedor sigue pasando por revisión, porque el filtro de
contacto no lee archivos. El cupo diario de la dirigida se comprueba antes de
guardarla. Si la publicación falla, no queda nada guardado (ni la solicitud ni
la unidad cobrada).

## Confirmación de la elección

La elección registra fecha, versión y `confirmar_hasta` en UTC. El plazo termina
al final del segundo día hábil colombiano; la empresa no puede editar la
propuesta elegida mientras espera. Una tarea periódica cancela elecciones
vencidas, y el endpoint también impide confirmarlas después del plazo. Las
elecciones históricas sin fecha conservan su estado, pues no existe una fecha
fiable para reconstruir el plazo.
La empresa puede declinar una elección con
`POST /propuestas/{id}/no-confirmar`, indicando `{"motivo": "..."}`; se registra
el motivo y se notifica al comprador.

## Plazo de recepción

Las solicitudes nuevas quedan `en_revision`; no se asignan ni se entregan a
importadoras hasta que un administrador las publique. `GET
/cotizaciones/revision/pendientes` lista las pendientes y `POST
/cotizaciones/{id}/revision` acepta `publicar` (con categoría), `devolver` o
`rechazar` (ambas con mensaje). La persona compradora puede corregir y
reenviar una solicitud devuelta mediante `PUT /cotizaciones/{id}/reenviar`.
Cada acción queda en la bitácora. Para publicar se exige foto y ciudad.
El comprador indica `tiene_proveedor` y, si corresponde, adjunta
`cotizacion_proveedor_archivo_id` de un archivo suyo. Antes de publicar el
administrador debe inspeccionar el documento y declarar `proveedor_revisado`:
solo después pueden descargarlo las importadoras destinatarias. La revisión
manual no garantiza detectar todos los datos de contacto.
`GET /cotizaciones/revision/por-vencer` reúne recepciones, elecciones y
preguntas pendientes cuyo plazo termina hasta el próximo día hábil; incluye
también las que ya vencieron y aún están pendientes.

La publicación registra `fecha_publicacion` y `fecha_limite_propuestas` en
UTC, con tres días hábiles colombianos desde la publicación. Al vencer el
plazo no se aceptan nuevas propuestas; si no llegó ninguna, la solicitud pasa
a `vencida` y deja de ocupar un cupo de abiertas. Las históricas sin fecha de
publicación no se vencen automáticamente. Las solicitudes con propuestas se
mantienen disponibles para elegir; su cierre por falta de elección aún está
pendiente de decisión.
