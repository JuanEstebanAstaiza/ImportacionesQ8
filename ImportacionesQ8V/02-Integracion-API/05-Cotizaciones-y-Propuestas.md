# APIs — Cotizaciones y propuestas

> Endpoints REST generados desde OpenAPI (`/openapi.json`). Base URL local: `http://localhost:8000`.
> Lo escrito a mano va en `_preambulos/05-Cotizaciones-y-Propuestas.md`; el resto se sobrescribe.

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
a `vencida` y deja de ocupar un cupo de abiertas. Las solicitudes con propuestas se
mantienen disponibles para elegir hasta que el comprador elige o cierra sin
elegir (ver «Cierre sin elección»).

**Solicitudes publicadas sin plazo (2026-12-10, revisión del 9 dic, punto 7).** Había
solicitudes abiertas desde hacía semanas sin `fecha_limite_propuestas`, que nunca vencían.
La migración `20261210_0067` llama a `services/plazo_solicitud.rellenar_plazos`: a cada
solicitud `abierta`, `dirigida` o `propuestas_recibidas` sin plazo le pone `dias_propuestas`
días hábiles desde la publicación (o la creación) y registra el evento
`plazo_propuestas_asignado` con `relleno: true`. Desde ahí la pasada periódica las vence
(«Vencida sin propuestas») o corre el cierre sin elección como a cualquier otra.

**Cola de revisión del admin (2026-12-10, punto 46).** `GET /cotizaciones/revision/pendientes` trae `importador_destino_nombre`: la fila dice «Dirigida a {empresa}». Al publicar, devolver o rechazar, la pantalla confirma «Publicada: …», «Devuelta al comprador: …» o «Rechazada: …».

**Una sola lista de líneas (2026-12-10, punto 38).** «Línea de producto» en la nueva solicitud usa `CATEGORIAS_PRODUCTO` (`utils/categorias.ts`), la misma de las especialidades de las importadoras; ya no existe la lista aparte (Hogar, Moda, Belleza…). En una dirigida, si la importadora no trabaja la línea elegida, el formulario lo avisa. No hizo falta migración: las solicitudes guardadas solo traían «Textiles»/«Textil», que `utils/categorias.py` ya trata como la misma.

**Aviso de la revisión (2026-12-10, punto 46).** `services/revision_solicitud.py`:
- Al crearla en revisión (o reenviarla tras una devolución) el comprador recibe
  «Recibimos tu solicitud» en la app y por correo: Zarpi la revisa en máximo
  `dias_revision_solicitud` días hábiles. El detalle de la solicitud muestra el mismo plazo
  mientras está «En revisión».
- La pasada periódica (cada minuto, junto a los otros plazos) busca las que siguen en
  revisión después de ese plazo, contado desde el último envío, y avisa **una vez por envío**
  al equipo («Solicitud con la revisión atrasada») y al comprador («Tu solicitud sigue en
  revisión»). Queda el evento `revision_atrasada`.

## Campos de la nueva solicitud (desde 2026-12-08)

El formulario del comprador (C1) pide primero lo obligatorio y pliega el resto
en «Más detalles (opcional)». Migración `20261208_0062` agrega cuatro columnas a
`cotizaciones`; las solicitudes anteriores las tienen vacías.

| Campo | Tipo | Obligatorio | Regla |
|-------|------|-------------|-------|
| `lugar_recepcion` | `string(80)` | para publicar | Una de las opciones de `importacion.lugares_recepcion` ([[33-Parametros-de-Importacion]]), sin distinguir mayúsculas; se guarda como la escribió el admin. Otro valor → `422` con las opciones válidas. |
| `medidas` | `string(300)` | no | Texto libre. Pasa por el filtro de contacto en la vista de la importadora. |
| `color` | `string(120)` | no | Igual que `medidas`. |
| `fecha_requerida` | `date` | no | Hoy o después; una fecha pasada → `422`. |

- **País de origen:** `pais_importacion` rechaza «Colombia» (con o sin tilde):
  la importación viene de fuera. El formulario tampoco lo ofrece.
- **Incoterm:** ya no se pide. El formulario manda siempre `DDP` (puerta a
  puerta: la importadora trae, nacionaliza y entrega con factura).
- **Precio objetivo:** opcional, en COP por defecto (antes USD).
- **Calidad, personalización, propósito, notas y shipping mark** pasan al
  bloque opcional. Sin calidad elegida se guarda `estandar`.
- **Reenvío de una devuelta** (`PUT /cotizaciones/{id}/reenviar`): exige
  `lugar_recepcion` (si la solicitud no lo tiene y no llega → `422` «Indica
  dónde recibes el producto.»). `medidas`, `color` y `fecha_requerida` solo
  cambian si vienen en el cuerpo; `null` o vacío los borra.
- **Dónde se ven:** resumen del paso 3, revisión Z1 (`SolicitudesRevision.tsx`,
  con aviso si falta el lugar), detalle de la importadora y reenvío.

## Cupos de propuesta y versiones (desde 2026-12-08)

**Cupos.** Una abierta recibe hasta `propuestas_por_abierta` propuestas (2 por
defecto, [[33-Parametros-de-Importacion]]). Es distinto de `cupo_por_solicitud`,
que es a cuántas empresas se reparte.

- Una propuesta ocupa cupo al **enviarse** (`POST /propuestas` o
  `POST /propuestas/{id}/enviar`); el borrador no. Los dos caminos bloquean la
  fila de la solicitud, así dos envíos a la vez no pasan los dos.
- Con el cupo lleno, enviar responde **409** «Ya llegaron las propuestas que
  pidió el comprador: esta solicitud no recibe más.»
- Al llenarse, las demás empresas asignadas que no enviaron reciben la
  notificación «Esta solicitud ya recibió sus propuestas». Su borrador queda
  guardado sin enviar.
- `cerrar_cupo_al_elegir` (decisión J, apagado por defecto): encendido, si el
  comprador ya eligió una propuesta, enviar otra responde 409 «El comprador ya
  eligió una propuesta…».
- `CotizacionResponse` trae en las abiertas `propuestas_enviadas` y
  `cupo_propuestas` (en las dirigidas, `null`). Lo ven el comprador («1 de 2
  propuestas») y las empresas («Quedan 1 de 2 cupos», «Cupo lleno»). Las
  propuestas siguen selladas: nadie ve de quién son las otras ni su precio.

**Versiones.** `GET /propuestas/{id}/versiones` devuelve la versión actual y las
anteriores a cada edición, de la más nueva a la más vieja:
`{version, actual, elegida, precio_ofrecido_usd, tiempo_estimado_entrega,
condiciones_adicionales, cantidad, moq_unit, vigente_desde, vigente_hasta}`.

- Las anteriores salen de los eventos `propuesta_editada`
  (`datos.version_anterior`); la versión N es `revisiones + 1`.
- `elegida` marca la `version_elegida` de la propuesta.
- Las condiciones pasan por `proyectar_condiciones_adicionales` según el rol:
  el comprador nunca recibe el desglose privado de la empresa.
- Lo ven el comprador dueño (si no es borrador), la empresa que la envió y el
  admin; cualquier otro recibe 404.
- Front: «Ver versiones anteriores» en la tarjeta de la propuesta del
  comprador y en el aviso de «versión nueva» de la importadora
  (`VersionesPropuesta.tsx`), con lo que cambió frente a la versión previa:
  total, precio por unidad, tiempo, cantidad, entrega, pagos, vigencia y nota.

## Estado para el comprador: `estado_publico` (desde 2026-12-08)

`CotizacionResponse.estado_publico` resume el estado interno en los del
documento «Flujos en pantallas». Solo lo recibe el comprador (y el admin): en la
vista de la importadora llega `null`.

| `estado` interno | `estado_publico` |
|---|---|
| `creada`, `en_revision` | `en_revision` |
| `abierta`, `dirigida` | `publicada` |
| `propuestas_recibidas` | `elegida_por_confirmar` si hay elección en curso; si no, `con_propuestas` |
| `cotizacion_aceptada`, `orden_activa` | `conectada` |
| `vencida` | `vencida_sin_propuestas` |
| `rechazada_revision` | `rechazada` |
| `rechazada` | `rechazada_por_importadora` |
| `devuelta`, `cerrada_sin_eleccion`, `cancelada` | igual |

Front: `apps/importaciones/features/solicitudes/EstadoSolicitud.tsx`
(`ESTADOS_PUBLICOS`), usado en la lista y el detalle del comprador; el filtro por
estado de «Mis solicitudes» usa estos valores.

## Cierre sin elección, decisión E (desde 2026-12-08)

**Manual.** `POST /cotizaciones/{id}/cerrar-sin-elegir`, solo el comprador
dueño (otro usuario recibe 404):

```json
{ "motivo": "precio | tiempo | condiciones | ya_no_lo_necesito | otro", "detalle": "obligatorio con «otro», máx. 500" }
```

- 409 si la solicitud no está en `propuestas_recibidas`.
- 409 «Ya elegiste una propuesta. Retira esa elección antes de cerrar la
  solicitud.» si hay una elección en curso.

**Automático.** Se cierra a los `dias_cierre_sin_eleccion` días hábiles (5 por
defecto, [[33-Parametros-de-Importacion]]) contados desde la base: el mayor entre
`fecha_limite_propuestas` y el `confirmar_hasta` de sus propuestas. Un día hábil
antes llega al comprador el aviso «Elige una propuesta o tu solicitud se
cerrará», con la fecha. No corre con el plazo suspendido ni con una elección en
curso. Lo revisa la pasada periódica de `main.py`
(`services/cierre_sin_eleccion.revisar_pendientes`) y, a demanda, el límite de
abiertas al crear otra.

**Efecto, en los dos casos:**

- `estado = cerrada_sin_eleccion`, `motivo_cierre` (`sin_respuesta` si fue
  automático), `motivo_cierre_detalle`, `cerrada_en`. Migración `20261208_0063`.
- Las propuestas pendientes o en borrador pasan a `rechazada` con
  `motivo_descarte = sin_eleccion`; cada empresa recibe una vez «La solicitud se
  cerró sin elección». El motivo del comprador lo ve solo Zarpi.
- Deja de contar para el límite de abiertas en curso.
- `CotizacionResponse.cierre_sin_eleccion_en` dice al comprador cuándo se
  cerrará sola (`null` si no aplica).

Front: `apps/importaciones/features/solicitudes/CerrarSinElegir.tsx` en el
detalle del comprador (fecha del cierre automático, botón con motivos y la
tarjeta «Solicitud cerrada sin elección»).

## Resumen anónimo del comprador (desde 2026-12-08)

En la vista de la importadora (`_vista_para_empresa`) llega
`resumen_comprador`: `{tipo_negocio, ciudad, ha_importado}`. `ha_importado` es
verdadero si el comprador declaró importaciones fuera de la plataforma o tiene
una orden entregada o cerrada. Los textos pasan por el filtro de contacto; nunca
lleva nombre, correo ni teléfono. Se ve en «Por cotizar» y en el detalle
(«Quién pide»), y deja de mostrarse cuando la propuesta queda aceptada.

## Revisión Z1 con contexto (desde 2026-12-08)

- `GET /cotizaciones/revision/pendientes` trae además `solicitante_nombre`.
- `GET /cotizaciones/revision/{id}/contexto` (solo admin):
  - `comprador`: `{nombre, email, tipo_negocio, ciudad}`;
  - `llego_en`: fecha de creación;
  - `contactos_detectados`: `[{campo, tipo, valor}]`, lo que el filtro de
    contacto oculta al publicar (campos de la solicitud y campos personalizados);
  - `historial`: `[{tipo, fecha, quien, rol, estado_nuevo, motivo, detalle}]`
    de la bitácora; `quien` es «Zarpi (automático)» si no hubo usuario.
- Front (`pages/admin/SolicitudesRevision.tsx`): cada fila dice comprador,
  modalidad y hace cuánto llegó; el detalle agrega comprador, aviso de contactos
  detectados e historial plegado.

## Cupo diario reservado al crear (desde 2026-12-08)

La dirigida ocupa el cupo diario de la empresa del día en que se crea, también
cuando pasa por revisión: el cupo se mira al crearla y publicarla después no lo
vuelve a mirar, aunque la empresa haya llenado el cupo de ese otro día. Mientras
espera la revisión no se le entrega a la empresa (no hay recepción); rechazada en
revisión, libera su lugar. Detalle en [[19-Limite-Diario-Cotizaciones]].

## Recreación aprobada (desde 2026-12-08)

`PUT /admin/recreaciones/{id}/resolver` con `aprobado: true`, además de
cancelar la solicitud, cancela su orden (`EstadoOrden.cancelada`, con historial
y evento) y anula las fracciones de comisión sin pagar. Detalle en
[[30-Pago-de-Ordenes]].

### `GET /cotizaciones`

- **Resumen:** Listar Cotizaciones
- **Auth:** Bearer JWT
- **Códigos:** 200

**Respuesta (`array[CotizacionResponse]`)**

Array de `CotizacionResponse`:

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `POST /cotizaciones`

- **Resumen:** Crear Cotizacion
- **Auth:** Bearer JWT
- **Códigos:** 201, 422

**Body (`CotizacionCreate`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `modalidad` | `string` | sí | Modalidad de cotización: 'dirigida' o 'abierta' |
| `tier_minimo_requerido` | `Optional[string]` | no | Ignorado. El tier exigido lo define la empresa (Importador.tier_minimo_requerido) |
| `importador_id` | `Optional[string]` | no |  |
| `foto_producto` | `Optional[string]` | no |  |
| `pais_importacion` | `string` | sí | País de origen; «Colombia» se rechaza |
| `nivel_personalizacion` | `Optional[string]` | no |  |
| `nombre_producto` | `string` | sí | Nombre del producto a importar |
| `descripcion_cliente` | `string` | sí | Descripción detallada del producto |
| `link_referencia` | `Optional[string]` | no |  |
| `linea_producto` | `string` | sí | Categoría/línea del producto |
| `tipo_calidad` | `string` | sí | Tipo de calidad: 'economica', 'estandar' o 'premium' |
| `modalidad_importacion` | `Optional[string]` | no |  |
| `cantidad_minima` | `number` | sí | Cantidad mínima a importar, en `unidad_cantidad` |
| `unidad_cantidad` | `string` | no | Unidad de la cantidad: 'unidades' o 'm3' (metros cúbicos) |
| `precio_objetivo_usd` | `Optional[number]` | no | Precio objetivo en USD, mayor o igual a cero |
| `precio_objetivo_moneda` | `string` | no | Moneda del precio objetivo (USD, EUR, COP, etc.) |
| `incoterm` | `string` | no | El formulario ya no lo pide y manda `DDP` |
| `notas_adicionales` | `Optional[string]` | no |  |
| `lugar_recepcion` | `Optional[string]` | para publicar | «¿Dónde lo recibes?»; una de `importacion.lugares_recepcion` |
| `medidas` | `Optional[string]` | no | Máx. 300 |
| `color` | `Optional[string]` | no | Máx. 120 |
| `fecha_requerida` | `Optional[date]` | no | AAAA-MM-DD, hoy o después |
| `shipping_mark_sufijo` | `Optional[string]` | no | Tu parte de la marca de embarque (ej. 'prendas control'). Se une al prefijo de la empresa importadora para rotular tus cajas: 'ctl-prenda... |
| `campos_personalizados_valores` | `Optional[object]` | no | Valores de los campos personalizados del importador dirigido, si aplica: {campo_id: valor} |

```json
{
  "modalidad": "abierta",
  "pais_importacion": "China",
  "nombre_producto": "Botellas PET 500ml",
  "descripcion_cliente": "Botellas transparentes con tapa rosca, uso alimentario.",
  "linea_producto": "Empaques",
  "tipo_calidad": "estandar",
  "cantidad_minima": 5000,
  "precio_objetivo_usd": 450,
  "precio_objetivo_moneda": "COP",
  "incoterm": "DDP",
  "ciudad_entrega": "Medellín",
  "lugar_recepcion": "Bodega o local comercial",
  "medidas": "6.5 x 6.5 x 21 cm",
  "fecha_requerida": "2027-02-15"
}
```

**Respuesta (`CotizacionResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `GET /cotizaciones/pool-empresa`

- **Resumen:** Listar Pool Empresa
- **Auth:** Bearer JWT
- **Códigos:** 200

**Respuesta (`array[CotizacionResponse]`)**

Array de `CotizacionResponse`:

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `GET /cotizaciones/{cotizacion_id}`

- **Resumen:** Obtener Cotizacion
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `cotizacion_id`

**Respuesta (`CotizacionResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `POST /cotizaciones/{cotizacion_id}/desbloquear`

- **Resumen:** Desbloquear Cotizacion Por Punto
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `cotizacion_id`

**Respuesta (`CotizacionResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `GET /cotizaciones/{cotizacion_id}/matching-status`

- **Resumen:** Obtener Estado Matching
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `cotizacion_id`

**Respuesta (`MatchingStatusResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `total_matching` | `integer` | sí |  |
| `respondidos` | `integer` | sí |  |
| `pendientes` | `integer` | sí |  |
| `importadores_pendientes` | `array[ImportadorPendienteResponse]` | sí |  |

---

### `GET /cotizaciones/{cotizacion_id}/propuestas`

- **Resumen:** Listar Propuestas
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `cotizacion_id`

**Respuesta (`array[PropuestaResponse]`)**

Array de `PropuestaResponse`:

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_id` | `string` | sí |  |
| `importador_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí |  |
| `tiempo_estimado_entrega` | `string` | sí |  |
| `incoterm` | `string` | sí |  |
| `condiciones_adicionales` | `Optional[string]` | sí |  |
| `estado` | `string` | sí |  |
| `creado_por_usuario_id` | `Optional[string]` | no |  |
| `preaceptada_por_solicitante` | `boolean` | no |  |
| `preaceptada_por_empresa` | `boolean` | no |  |
| `cantidad` | `Optional[number]` | no |  |
| `fecha_envio` | `Optional[string]` | no |  |
| `motivo_descarte` | `Optional[string]` | no |  |
| `motivo_descarte_detalle` | `Optional[string]` | no |  |
| `empresa` | `Optional[EmpresaPropuestaResumen]` | no |  |
| `contacto_asesor` | `Optional[ContactoAsignadoResponse]` | no |  |

---

### `PUT /cotizaciones/{cotizacion_id}/propuestas/aceptar`

- **Resumen:** Ruta heredada deshabilitada
- **Auth:** Bearer JWT
- **Códigos:** 409, 422
- **Path params:** `cotizacion_id`

Esta ruta ya no acepta una propuesta ni abre un chat; responde `409`. El flujo
vigente usa `POST /propuestas/{propuesta_id}/pre-aceptar` para que ambas partes
confirmen. La orden y el chat de Conexión se crean después de la confirmación
mutua.

**Body (`PropuestaAceptadaRequest`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `importador_id` | `string` | sí |  |

```json
{
  "importador_id": "<importador_id>"
}
```

**Respuesta (`CotizacionResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `POST /cotizaciones/{cotizacion_id}/reclamar`

- **Resumen:** Reclamar Cotizacion
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `cotizacion_id`

**Respuesta (`CotizacionResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `importador_id` | `Optional[string]` | sí |  |
| `modalidad` | `string` | sí |  |
| `tier_minimo_requerido` | `string` | no |  |
| `desbloqueada_por_puntos` | `boolean` | no |  |
| `solicitante_tier` | `string` | no |  |
| `solicitante_puntos_cotizacion` | `integer` | no |  |
| `bloqueada` | `boolean` | no |  |
| `foto_producto` | `Optional[string]` | sí |  |
| `pais_importacion` | `string` | sí |  |
| `nivel_personalizacion` | `Optional[string]` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `link_referencia` | `Optional[string]` | sí |  |
| `linea_producto` | `string` | sí |  |
| `tipo_calidad` | `string` | sí |  |
| `modalidad_importacion` | `Optional[string]` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `unidad_cantidad` | `string` | no |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `precio_objetivo_moneda` | `string` | no |  |
| `moneda_precio_objetivo` | `Optional[string]` | no |  |
| `incoterm` | `string` | no |  |
| `notas_adicionales` | `Optional[string]` | sí |  |
| `shipping_mark_sufijo` | `Optional[string]` | no |  |
| `shipping_mark` | `Optional[string]` | no |  |
| `campos_personalizados_valores` | `Optional[object]` | no |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |
| `estado` | `string` | sí |  |
| `costo_creditos` | `Optional[number]` | no |  |
| `cotizacion_origen_id` | `Optional[string]` | no |  |
| `cancelada_por_error` | `Optional[string]` | no |  |
| `motivo_cancelacion` | `Optional[string]` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_eleccion_detalle` | `Optional[string]` | no |  |
| `conversacion_id` | `Optional[string]` | no |  |
| `contacto_asignado` | `Optional[ContactoAsignadoResponse]` | no |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_actualizacion` | `string` | sí |  |

---

### `POST /cotizaciones/{cotizacion_id}/solicitar-recreacion`

- **Resumen:** Solicitar Recreacion
- **Auth:** Bearer JWT
- **Códigos:** 201, 422
- **Path params:** `cotizacion_id`

**Body (`SolicitarRecreacionRequest`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `motivo` | `string` | sí | Explicación de qué salió mal en la negociación |
| `parte_atribuida_sugerida` | `string` | sí |  |

```json
{
  "motivo": "<motivo>",
  "parte_atribuida_sugerida": "<parte_atribuida_sugerida>"
}
```

**Respuesta (`SolicitudRecreacionResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_origen_id` | `string` | sí |  |
| `solicitado_por_usuario_id` | `string` | sí |  |
| `motivo` | `string` | sí |  |
| `parte_atribuida_sugerida` | `string` | sí |  |
| `estado` | `string` | sí |  |
| `parte_atribuida_final` | `Optional[string]` | sí |  |
| `fecha_creacion` | `string` | sí |  |
| `fecha_resolucion` | `Optional[string]` | sí |  |

---

### `POST /cotizaciones/{cotizacion_id}/rechazar`

- **Resumen:** La empresa no toma la cotización y explica por qué (desde 2026-10-12)
- **Auth:** Bearer JWT (`importador` o `asesor`)
- **Códigos:** 200, 403, 404, 409, 422
- **Path params:** `cotizacion_id`
- **Body:** `{ "motivo": string }` (10–1000 caracteres; obligatorio)

**Efectos:**
- **Dirigida a la empresa:** pasa a `estado="rechazada"` y el motivo queda en `motivo_rechazo` (lo ve el cotizante en el detalle).
- **Abierta asignada a la empresa:** sale de su bandeja (`recepciones_cotizacion.rechazada_en`) y sigue para las demás; el estado no cambia.
- Un borrador o una propuesta pendiente de la empresa sobre esa cotización pasa a `rechazada`, y si el responsable era de la empresa se libera.
- Al cotizante le llega el motivo por correo (desde notificaciones@) y en la campana (tipo `cotizacion`, evento `cotizacion_rechazada`).

**Errores:**
- 403: un asesor intenta rechazar una cotización que atiende otro asesor.
- 404: la cotización no es de la empresa.
- 409: ya tiene orden, ya se rechazó o está cerrada.

**Respuesta:** `CotizacionResponse` (incluye `motivo_rechazo`).

---

### `POST /cotizaciones/{cotizacion_id}/vista`

- **Resumen:** Marcar Cotizacion Vista
- **Auth:** Bearer JWT
- **Códigos:** 204, 422
- **Path params:** `cotizacion_id`

---

### `POST /propuestas`

- **Resumen:** Enviar Propuesta
- **Auth:** Bearer JWT
- **Códigos:** 201, 422

**Body (`PropuestaCreate`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `cotizacion_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí | Precio ofrecido por el importador |
| `tiempo_estimado_entrega` | `string` | sí | Tiempo estimado (ej: '45 días') |
| `incoterm` | `string` | sí | Incoterm propuesto (FOB, CIF, EXW, DDP, etc.) |
| `condiciones_adicionales` | `Optional[string]` | no |  |
| `cantidad` | `Optional[number]` | no | Cantidad que cubre el precio, en la unidad de la cotización (por defecto, la pedida) |

```json
{
  "cotizacion_id": "<uuid-cotizacion>",
  "precio_ofrecido_usd": 0.11,
  "tiempo_estimado_entrega": "35-45 días",
  "incoterm": "FOB",
  "condiciones_adicionales": "Incluye inspección pre-embarque"
}
```

**Respuesta (`PropuestaResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_id` | `string` | sí |  |
| `importador_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí |  |
| `tiempo_estimado_entrega` | `string` | sí |  |
| `incoterm` | `string` | sí |  |
| `condiciones_adicionales` | `Optional[string]` | sí |  |
| `estado` | `string` | sí |  |
| `creado_por_usuario_id` | `Optional[string]` | no |  |
| `preaceptada_por_solicitante` | `boolean` | no |  |
| `preaceptada_por_empresa` | `boolean` | no |  |
| `cantidad` | `Optional[number]` | no |  |
| `fecha_envio` | `Optional[string]` | no |  |
| `motivo_descarte` | `Optional[string]` | no |  |
| `motivo_descarte_detalle` | `Optional[string]` | no |  |
| `empresa` | `Optional[EmpresaPropuestaResumen]` | no |  |
| `contacto_asesor` | `Optional[ContactoAsignadoResponse]` | no |  |

---

### `POST /propuestas/borrador`

- **Resumen:** Crear Borrador Propuesta
- **Auth:** Bearer JWT
- **Códigos:** 201, 422

**Body (`PropuestaCreate`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `cotizacion_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí | Precio ofrecido por el importador |
| `tiempo_estimado_entrega` | `string` | sí | Tiempo estimado (ej: '45 días') |
| `incoterm` | `string` | sí | Incoterm propuesto (FOB, CIF, EXW, DDP, etc.) |
| `condiciones_adicionales` | `Optional[string]` | no |  |
| `cantidad` | `Optional[number]` | no | Cantidad que cubre el precio, en la unidad de la cotización (por defecto, la pedida) |

```json
{
  "cotizacion_id": "<uuid-cotizacion>",
  "precio_ofrecido_usd": 0.11,
  "tiempo_estimado_entrega": "35-45 días",
  "incoterm": "FOB",
  "condiciones_adicionales": "Incluye inspección pre-embarque"
}
```

**Respuesta (`PropuestaResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_id` | `string` | sí |  |
| `importador_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí |  |
| `tiempo_estimado_entrega` | `string` | sí |  |
| `incoterm` | `string` | sí |  |
| `condiciones_adicionales` | `Optional[string]` | sí |  |
| `estado` | `string` | sí |  |
| `creado_por_usuario_id` | `Optional[string]` | no |  |
| `preaceptada_por_solicitante` | `boolean` | no |  |
| `preaceptada_por_empresa` | `boolean` | no |  |
| `cantidad` | `Optional[number]` | no |  |
| `fecha_envio` | `Optional[string]` | no |  |
| `motivo_descarte` | `Optional[string]` | no |  |
| `motivo_descarte_detalle` | `Optional[string]` | no |  |
| `empresa` | `Optional[EmpresaPropuestaResumen]` | no |  |
| `contacto_asesor` | `Optional[ContactoAsignadoResponse]` | no |  |

---

### `PUT /propuestas/{propuesta_id}`

- **Resumen:** Editar Propuesta
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `propuesta_id`

**Body (`PropuestaCreate`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `cotizacion_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí | Precio ofrecido por el importador |
| `tiempo_estimado_entrega` | `string` | sí | Tiempo estimado (ej: '45 días') |
| `incoterm` | `string` | sí | Incoterm propuesto (FOB, CIF, EXW, DDP, etc.) |
| `condiciones_adicionales` | `Optional[string]` | no |  |
| `cantidad` | `Optional[number]` | no | Cantidad que cubre el precio, en la unidad de la cotización (por defecto, la pedida) |

```json
{
  "cotizacion_id": "<uuid-cotizacion>",
  "precio_ofrecido_usd": 0.11,
  "tiempo_estimado_entrega": "35-45 días",
  "incoterm": "FOB",
  "condiciones_adicionales": "Incluye inspección pre-embarque"
}
```

**Respuesta (`PropuestaResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_id` | `string` | sí |  |
| `importador_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí |  |
| `tiempo_estimado_entrega` | `string` | sí |  |
| `incoterm` | `string` | sí |  |
| `condiciones_adicionales` | `Optional[string]` | sí |  |
| `estado` | `string` | sí |  |
| `creado_por_usuario_id` | `Optional[string]` | no |  |
| `preaceptada_por_solicitante` | `boolean` | no |  |
| `preaceptada_por_empresa` | `boolean` | no |  |
| `cantidad` | `Optional[number]` | no |  |
| `fecha_envio` | `Optional[string]` | no |  |
| `motivo_descarte` | `Optional[string]` | no |  |
| `motivo_descarte_detalle` | `Optional[string]` | no |  |
| `empresa` | `Optional[EmpresaPropuestaResumen]` | no |  |
| `contacto_asesor` | `Optional[ContactoAsignadoResponse]` | no |  |

---

### `POST /propuestas/{propuesta_id}/enviar`

- **Resumen:** Enviar Borrador Propuesta
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `propuesta_id`

**Respuesta (`PropuestaResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_id` | `string` | sí |  |
| `importador_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí |  |
| `tiempo_estimado_entrega` | `string` | sí |  |
| `incoterm` | `string` | sí |  |
| `condiciones_adicionales` | `Optional[string]` | sí |  |
| `estado` | `string` | sí |  |
| `creado_por_usuario_id` | `Optional[string]` | no |  |
| `preaceptada_por_solicitante` | `boolean` | no |  |
| `preaceptada_por_empresa` | `boolean` | no |  |
| `cantidad` | `Optional[number]` | no |  |
| `fecha_envio` | `Optional[string]` | no |  |
| `motivo_descarte` | `Optional[string]` | no |  |
| `motivo_descarte_detalle` | `Optional[string]` | no |  |
| `empresa` | `Optional[EmpresaPropuestaResumen]` | no |  |
| `contacto_asesor` | `Optional[ContactoAsignadoResponse]` | no |  |

---

### `POST /propuestas/{propuesta_id}/pre-aceptar`

- **Resumen:** Pre Aceptar Propuesta
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `propuesta_id`

**Body (`PreaceptarPropuestaRequest`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `aceptar` | `boolean` | no |  |
| `motivo_eleccion` | `Optional[string]` | no |  |
| `motivo_detalle` | `Optional[string]` | no |  |

```json
{
  "aceptar": true,
  "motivo_eleccion": "<motivo_eleccion>",
  "motivo_detalle": "<motivo_detalle>"
}
```

**Respuesta (`PropuestaResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `cotizacion_id` | `string` | sí |  |
| `importador_id` | `string` | sí |  |
| `precio_ofrecido_usd` | `number` | sí |  |
| `tiempo_estimado_entrega` | `string` | sí |  |
| `incoterm` | `string` | sí |  |
| `condiciones_adicionales` | `Optional[string]` | sí |  |
| `estado` | `string` | sí |  |
| `creado_por_usuario_id` | `Optional[string]` | no |  |
| `preaceptada_por_solicitante` | `boolean` | no |  |
| `preaceptada_por_empresa` | `boolean` | no |  |
| `cantidad` | `Optional[number]` | no |  |
| `fecha_envio` | `Optional[string]` | no |  |
| `motivo_descarte` | `Optional[string]` | no |  |
| `motivo_descarte_detalle` | `Optional[string]` | no |  |
| `empresa` | `Optional[EmpresaPropuestaResumen]` | no |  |
| `contacto_asesor` | `Optional[ContactoAsignadoResponse]` | no |  |

---

### `GET /trm`

- **Resumen:** Trm Vigente
- **Auth:** Bearer JWT
- **Códigos:** 200

**Respuesta (`object`)**

_Sin campos detallados en OpenAPI._

---
