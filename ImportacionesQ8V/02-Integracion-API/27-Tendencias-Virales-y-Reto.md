# APIs — Tendencias v2 (productos virales) y reto comunitario

> Backend: `models/tendencias_virales.py`, `models/reto.py`, `services/enlaces_video.py`, `services/tendencias_virales.py`, `services/reto.py`, `services/origen_cotizacion.py`, `utils/cifrado.py`, `routers/tendencias_virales.py`, `routers/reto.py`.
> Frontend: `features/tendencias/*` (feed, ficha, envío, panel de aprobación, recomendados), `features/reto/*`, `services/tendencias.service.ts`, `services/reto.service.ts`.
> Guía de producto: `docs/Tendencias · Guía de construcción.html`. Migraciones `20261008_0030` y `20261009_0034` (diseño). Desde el 2026-10-08.

## Qué es

Una sección con productos virales para importar, alimentada de tres lados:
- **El equipo de Zarpi.**
- **Las importadoras**, que recomiendan productos.
- **La comunidad**, a la que se le paga por subir productos que terminen aprobados.

Cada producto entra como un **enlace** a TikTok, Instagram, YouTube o Pinterest. El equipo aprobador decide si entra (nombre, categoría, textos) y lo manda a **diseño**: un **designer** de Zarpi le pone la portada y las imágenes con la identidad de marca, y lo publica. **Nunca se descarga ni se guarda el video** ni su miniatura. La ficha **no muestra precio**: su única acción es pedir propuestas.

## Reglas que viven en el código

| Regla | Dónde |
|-------|-------|
| Solo TikTok, Instagram, YouTube y Pinterest. Los enlaces cortos (`vm.tiktok.com`, `pin.it`) se resuelven sin salir de esos dominios (evita SSRF). En Pinterest se aceptan los dominios por país (`co.pinterest.com`, `pinterest.es`…) y la forma `/pin/titulo--123…/`; todo se guarda como `https://www.pinterest.com/pin/{id}/` | `enlaces_video.normalizar` / `resolver_corto` |
| **Dueño del contenido.** TikTok y YouTube: `author_name` del oEmbed. Pinterest: el oEmbed oficial más el widget de pines (`widgets.pinterest.com/v3/pidgets/pins/info`, el que usa el botón oficial), que dice quién creó el pin (`native_creator`); si Pinterest no lo sabe, la cuenta que lo publicó. Se guarda como «Nombre (@usuario)» en `autor_plataforma` | `enlaces_video.consultar_oembed` / `_dueno_pinterest` |
| Mismo video con o sin parámetros = una sola ficha (`url_normalizada` UNIQUE). Al repetido se le responde quién lo subió, sin decir su nombre | `tendencias_virales.enviar` |
| El reproductor es un iframe oficial armado desde el id validado. Nunca se inyecta el HTML del oEmbed. Para Instagram, el código pegado debe ser del mismo post. Pinterest usa `assets.pinterest.com/ext/embed.html?id=`; como el pin es una tarjeta (imagen + pie de ~100 px), la ficha trae `proporcion_pin` y el frontend (`MarcoPin`) arma el marco del tamaño justo | `enlaces_video.embed_url`, `tendencias_virales.editar` |
| Aprobar no publica: pasa a `en_diseno` y se avisa a los designers. Publica el designer, con portada. El admin puede publicar directo (`publicar: true`) si ya hay portada | `tendencias_virales.aprobar` / `publicar_diseno` |
| El designer solo usa imágenes que subió él o las que el producto ya tenía (la foto propuesta por la importadora); máximo 8 imágenes extra | `_validar_imagen_diseno` |
| El feed no devuelve el reproductor; la ficha sí | `tarjeta` / `ficha` |
| La solicitud nacida de una ficha queda atribuida (`cotizaciones.tendencia_item_id`) y suma `cotizaciones_count` | `origen_cotizacion` |
| Si la ficha la recomienda una importadora, la solicitud **debe** ir dirigida a ella (si no, 400): el cliente es suyo | `origen_cotizacion.validar_origen` |
| Las cuentas de importadora o asesor no ven el botón de cotizar | `features/tendencias/piezas.tsx::puedeCotizar` |
| Portadas: públicas una vez publicadas; antes solo las ve el equipo aprobador. Una importadora solo puede usar sus propias fotos | `routers/documentos.py`, `validar_archivo_propio` |

**Aprobadores:** el admin y quien tenga la capacidad `usuarios.es_curador`. Se asignan en *Aprobación › Equipo*.

**Designers** (`usuarios.rol = "designer"`):
- **Alta:** las cuentas las crea el admin en *Aprobación › Equipo* (`POST /admin/disenadores`).
- **Pantalla:** tienen su propia pantalla, *Diseño* (`/diseno`), con la cola de lo aprobado, la portada, las imágenes y el botón para publicar.
- **Chat:** entran al canal del equipo. `ROLES_EQUIPO` = admin, soporte y designer; la bandeja de soporte sigue siendo solo `ROLES_PLATAFORMA`. No ven tickets ni conversaciones de clientes.
- **Publicados:** pueden retocar portada e imágenes de cualquier producto publicado. Lo que salió sin pasar por diseño (`disenado_por` vacío: publicado directo por el admin o de antes del equipo) aparece como «Sin identidad Zarpi». Guardar cambios o marcarlo «revisado» lo deja con la identidad de Zarpi.
- **Navegación:** solo entran a sus pantallas; el frontend los devuelve a *Diseño* si intentan abrir otra.

## Reto comunitario

- **Rondas de cupos limitados:** por defecto 20 personas, umbral de 10 aprobados, $50.000 o 5 cotizaciones gratis, y fecha límite.
- **Inscripción:** se bloquea la fila de la ronda (`SELECT … FOR UPDATE`) y hay UNIQUE(ronda, usuario), así que dos inscripciones simultáneas al último cupo no superan el máximo.
- **Al llenarse:** la ronda pasa a `llena` y, si `abrir_siguiente_al_llenarse`, se abre otra igual y se avisa a la lista de espera.
- **Qué cuenta:** solo los envíos hechos estando inscrito en una ronda vigente. **Una recompensa por persona y ronda.**
- **Hitos:** con 7 aprobados se avisa «te faltan 3»; con 10, la recompensa queda `reclamable`.
- **Reclamo:**
  - **cotizaciones:** suma `usuarios.cotizaciones_gratis`, un saldo que se descontará cuando exista el cobro por cotización;
  - **efectivo:** se piden los datos bancarios, cifrados con Fernet (`CLAVE_CIFRADO_DATOS`; obligatoria en producción). El admin transfiere a mano y marca «Pagado» con la referencia.
- **Cuenta bancaria temporal:** no vive en el perfil. Se pide al reclamar en efectivo (`PUT /reto/participaciones/{id}/cuenta-pago`) y se puede corregir mientras el pago no sale. Al marcar «Pagado» se borra; en la participación quedan solo banco, tipo y últimos 4 dígitos como comprobante (migración `20261009_0032`).
- **Presupuesto dinámico** (`reto.presupuesto`):
  - `presupuesto_cop` = inscritos × recompensa;
  - `presupuesto_maximo_cop` = cupos × recompensa;
  - `por_pagar_cop` = quienes llegaron y no cobraron;
  - `pagado_cop` = suma de `monto_pagado_cop`, guardado al marcar «Pagado» (migración `20261009_0031`).

  El admin puede cambiar recompensa y umbral de una ronda: lo pagado no se mueve, y bajar el umbral habilita a quien ya lo alcanza.
- **Notificaciones:** van por el módulo existente (`notificar`), con tipo `tendencias` o `reto` y correo según la tabla de la guía.

### Tarea diaria (`TENDENCIAS_TAREA_HORAS`, 24 por defecto)

Corre en un solo worker gracias a un candado en Redis:
- Vuelve a consultar el oEmbed de lo publicado en TikTok, YouTube y Pinterest; si el video ya no está, la ficha pasa a «caído» y se avisa a quien la aprobó.
- Avisa a quien lleva 7 días sin enviar.
- Cierra las rondas vencidas.

**Premio y tono (2026-12-10, revisión del 9 dic, punto 17).**
- Las solicitudes son gratis en el lanzamiento, así que la página del Reto ofrece **solo el premio en efectivo**: «Reclama tu recompensa» ya viene con efectivo elegido y los textos dejaron de mencionar «cotizaciones gratis».
- El backend todavía acepta `eleccion: "cotizaciones"`, y los reclamos ya pagados de ese tipo se siguen mostrando.
- Los textos del Reto (`RetoPagina`, `RetoAdmin`, `EnviarEnlace`) pasaron del voseo («Probá», «Tenés», «Subí») al tuteo, como el resto de Zarpi.

## Endpoints

| Método | Ruta | Acceso |
|--------|------|--------|
| GET | `/tendencias/feed?semana=&categoria=&importador_id=` | Público |
| GET | `/tendencias/items/{id}` | Público (solo publicados) |
| POST | `/tendencias/enviar` | Sesión. Límite `RATE_LIMIT_TENDENCIAS_ENVIO` |
| GET | `/tendencias/mis-envios` | Sesión |
| GET | `/tendencias/aprobacion/cola?estado=` · `contadores` · `motivos` · `publicados` | Aprobador |
| PATCH | `/tendencias/items/{id}` | Aprobador |
| GET | `/tendencias/diseno/cola` · `contadores` | Designer o admin |
| GET | `/tendencias/diseno/publicados?filtro=sin_diseno\|todos\|mios&q=` | Designer o admin: todo lo publicado, para retocarlo |
| POST | `/tendencias/diseno/items/{id}/revisado` | Designer o admin: ya tiene la identidad de Zarpi |
| PATCH | `/tendencias/diseno/items/{id}` (`portada_url`, `imagenes`) | Designer o admin |
| POST | `/tendencias/diseno/items/{id}/publicar` | Designer o admin |
| GET · POST | `/admin/disenadores` | Admin |
| POST | `/tendencias/items/{id}/aprobar` · `rechazar` · `archivar` | Aprobador |
| GET | `/reto/rondas/abierta` | Público, sin caché |
| POST | `/reto/lista-espera` | Público |
| POST | `/reto/rondas/{id}/inscribirme` | Sesión |
| GET | `/reto/mi-participacion` | Sesión |
| POST | `/reto/participaciones/{id}/reclamar` | Sesión |
| PUT | `/reto/participaciones/{id}/cuenta-pago` | Sesión |
| GET | `/reto/rondas` | Admin |
| POST | `/reto/rondas` | Admin |
| PATCH | `/reto/rondas/{id}` | Admin |
| GET | `/reto/rondas/{id}/participantes` | Admin; devuelve los datos bancarios descifrados |
| PATCH | `/reto/participaciones/{id}/pagado` | Admin |

## Datos de mercado y «Demanda» (2026-12-10, revisión del 9 dic, punto 52)

**Datos de mercado.** `tendencias_items` tiene seis columnas opcionales (migración `20261210_0068`): `precio_fob_usd`, `precio_venta_cop`, `cantidad_minima`, `cantidad_unidad`, `requisitos` (JSON, máx. 6: «INVIMA», «RETIE»…) y `tiempo_embarque`.
- Se llenan en el alta y la edición del equipo (`AdminTendencias.tsx`, recuadro «Datos de mercado (opcionales)»). Las cifras las define Juan Pablo.
- La ficha trae `mercado` (`services/tendencias_virales.datos_mercado`), o `null` si no hay ningún dato.
- El **margen** no se guarda. Se calcula al leer contra FOB × TRM del día (`services/trm.obtener_trm`) y la ficha aclara que no incluye flete, aranceles ni IVA.
- En la ficha sale como «Antes de pedir», entre «Por qué está en tendencia» y «Ojo antes de traerlo».

**Cuántos lo pidieron.** `textoCotizaciones(semana, total)` en `piezas.tsx` dice «N comerciantes lo pidieron esta semana». Si esa semana no hay, dice el total histórico («lo han pedido»). Solo con cero en los dos dice «Sé el primero en cotizarlo»; antes salía aunque ya hubiera pedidos. Lo usan el feed y la ficha.

**Vista «Demanda»** (`Demanda.tsx`): pestaña «Productos | Demanda» en Tendencias para la importadora, el asesor y el admin.
- `GET /tendencias/demanda` (`services/demanda_tendencias.py`) devuelve lo pedido desde el día 1 del mes en Bogotá:
  - por producto de Tendencias (`cotizaciones.tendencia_item_id`) y por línea (`clave_categoria`);
  - con solicitudes, unidades (solo las pedidas en «unidades») y las 5 ciudades de entrega más pedidas.
- No cuenta creadas sin revisar, devueltas, rechazadas en revisión ni canceladas.
- **Nunca lleva nombres ni datos del comprador**; hay una prueba que lo exige.
- `en_mis_lineas` compara contra `especialidad_producto` de la empresa (es `null` para el admin).
- `POST /tendencias/demanda/lineas {linea}` («Agregar a mis líneas», solo la cuenta dueña) suma la línea canónica a `especialidad_producto`, y desde entonces le llegan esas solicitudes abiertas. No existe un catálogo de productos de la importadora: «agregar a mi catálogo» se resolvió como sumar la línea.
- Pruebas: `tests/test_demanda_tendencias.py`.

## Lo que se retiró de Tendencias v1

Se retiraron:
- las ediciones semanales y su panel de curador;
- las temporadas, el calendario y las fechas ideales;
- los videos subidos al servidor;
- los guardados, el aviso semanal y el muro de pago en la interfaz.

Se conservan:
- **Tablas y datos.**
- **`services/tendencias_calculo.py`**, que lo usan las migraciones.
- **El acceso por suscripción** (`/tendencias/acceso`, checkout, simulación, webhook), **la cortesía y el acceso libre**, listos para cobrar por ver Tendencias más adelante.

## Catálogo del equipo, muro de pago y módulos (2026-10-10)

**Admin › Tendencias** (`features/tendencias/AdminTendencias.tsx`). El equipo sube productos a su catálogo sin pasar por aprobación:
- **Datos del producto:** video externo, nombre, categoría, descripción (`tendencias_items.descripcion`, migración `20261010_0035`), dueño del video (`autor_plataforma`), portada e imágenes.
- **Publicación:** con portada se publica de una vez; sin ella pasa a diseño. También se archiva y se vuelve a publicar.
- **Endpoints:** `POST/GET /tendencias/catalogo` y `POST /tendencias/items/{id}/republicar`.
- **Un solo catálogo:** lo del reto y las importadoras (aprobación → diseño) cae en la misma cuadrícula.

**Muro de pago** (`services/tendencias.py::acceso_completo`):
- **Interruptor «gratis»:** `tendencias.gratis`, encendido por defecto. Encendido, todo el mundo ve todo, incluso sin sesión. Se maneja en *Admin › Tendencias › Acceso y precio* con `PUT /tendencias/admin/suscripcion {gratis}`.
- **Con el interruptor apagado:** quien no tiene acceso recibe del feed solo la vista previa (`LIMITE_VISTA_PREVIA` = 8 portadas y nombres, `acceso.completo = false`). La ficha responde **402** con `{codigo: "requiere_suscripcion", producto}`.
- **Quién tiene acceso:** suscriptores, cortesías, acceso libre, aprobadores y diseño.
- **Frontend:** `MuroPago.tsx` se muestra en el feed y en la ficha. `apiRequest` lanza `ApiError` con `status` y `detail`.
- **Landing:** `SeccionTendenciasLanding.tsx` muestra los 8 más recientes de todas las semanas (`GET /tendencias/feed?recientes=true&limite=8`) y no aparece si no hay productos.

**Módulos** (`services/modulos.py`, *Admin › Módulos*):
- **Endpoints:** `GET/PUT /admin/modulos`.
- **Por ahora:** solo `academico` (cursos).
- **Prioridad:** lo que elige el admin manda sobre `MODULO_EDUCATIVO_HABILITADO` del `.env`.
- **Al apagarlo:** desaparece del menú y `/cursos` responde 404. `/configuracion-publica` lo refleja sin redesplegar.