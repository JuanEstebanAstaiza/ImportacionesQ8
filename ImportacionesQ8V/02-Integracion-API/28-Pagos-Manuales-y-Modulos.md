# Pagos manuales (comprobantes), tokens por cotización y módulos

> Backend: `models/comprobante.py`, `services/comprobantes.py`, `services/acceso_cursos.py`, `services/tokens_cotizacion.py`, `services/modulos.py`, `routers/comprobantes.py`. Migraciones `20261011_0036` y `20261013_0038`.
> Frontend: *Pagos* (`features/pagos/CargueDescarguePagos.tsx`), *Admin › Pagos* (`features/admin/RevisionPagos.tsx`), *Admin › Accesos a cursos* (`features/admin/AccesosCursos.tsx`), *Admin › Módulos* (`features/admin/ModulosPlataforma.tsx`).

## Cargue y descargue de pagos

Mientras se habilita la pasarela, los pagos se hacen por transferencia. El precio por token y los datos de la cuenta los fija el admin en *Admin › Pagos › Configuración*.

**Carpetas.** Se ven en *Pagos* y se guardan en gestión documental bajo «Pagos/…»:

| Carpeta | Quién sube | Al aprobar |
|---|---|---|
| Comprobantes de cotizaciones (`tokens`) | El usuario | Se suman N tokens (`usuarios.puntos_cotizacion`) y queda un movimiento `recarga` |
| Suscripción Tendencias (`suscripcion`) | El comprador | N días de acceso a Tendencias (`otorgar_acceso`, origen `pago`) |
| Cursos (`curso`, con `curso_id`) | El usuario, con el pago manual de cursos encendido | Acceso al curso (fila en `compras_curso`, origen `comprobante`) |
| Pagos del reto (`reto`) | El equipo, al marcar «Pagado» o después | Nada: el participante solo lo ve y lo descarga |

**Revisión.**
- El admin aprueba, poniendo cuántos tokens o días acredita, o rechaza con un motivo. El usuario recibe una notificación y un correo.
- El archivo de un comprobante solo lo pueden descargar quien pagó (o quien recibió el pago, en el reto) y el admin.
- **Copia a pagos@.** Cada comprobante que sube un usuario (tokens, suscripción o curso) llega a `PAGOS_EMAIL` (pagos@zarpi.co). Lleva adjuntos el comprobante y un PDF con el concepto (qué paga, valor, usuario, fecha, nota). «Responder» le escribe al usuario. Si el archivo pasa de `MAX_ADJUNTO_CORREO_BYTES` (10 MB), el correo dice que se abra desde *Admin › Pagos*. Si el correo no sale, el comprobante igual queda para revisar.

**Endpoints.**
- Usuario: `GET /comprobantes/resumen` (incluye `cursos_pago_manual`), `GET /comprobantes?tipo=`, `GET /comprobantes/cursos` (cursos con precio que aún no tiene; `pendiente` si ya mandó el comprobante) y `POST /comprobantes` (para un curso: `tipo="curso"` y `curso_id`; el valor es el precio del curso). El archivo se sube antes, con `origen=comprobante-pago`.
- Admin: `GET /comprobantes/admin`, `POST /comprobantes/{id}/aprobar|rechazar` (un curso se aprueba sin `cantidad`), `POST /comprobantes/admin/reto` y `GET|PUT /comprobantes/admin/config`.
- Reto: `PATCH /reto/participaciones/{id}/pagado` acepta `archivo_id`.

## Pago manual de cursos

Con el módulo `pago_manual_cursos` encendido (y el académico), cada curso con precio se desbloquea por persona:

1. En *Cursos*, «Comprar acceso» lleva a *Pagos* con una ventana: el concepto (el curso), el valor, los datos para transferir y la subida del comprobante. `POST /cursos/{id}/comprar` responde **402** para estos cursos.
2. Al usuario le llega el acuse desde pagos@, y a pagos@ la copia con los adjuntos.
3. En *Admin › Pagos* el admin aprueba («Dar acceso») o rechaza. Al aprobar, el usuario recibe un correo desde pagos@: «Ya tienes acceso a tu curso».
4. En *Admin › Accesos a cursos* el admin también da el acceso a mano por correo de la cuenta (por ejemplo, si el pago llegó por otro lado), ve quién tiene acceso a cada curso y de dónde salió, y lo quita.

Los cursos gratis siguen siendo de inscripción directa. Al apagar el módulo, cuando haya pasarela, la compra vuelve a ser directa y los accesos ya dados se mantienen. Los precios de los cursos están en COP (hasta 100.000.000).

**Cursos de Zarpi.** El admin crea, edita y elimina los cursos propios de la plataforma en *Admin › Cursos de Zarpi*, con el mismo editor que usan las importadoras (`POST|PUT|DELETE /cursos` aceptan el rol `admin`). Esos cursos no tienen empresa (`importador_id` vacío, migración `20261014_0039`) y en el catálogo salen como publicados por «Zarpi». El admin solo edita los de Zarpi, y cada importadora solo los suyos.

`CursoListItem.pago_manual` indica si el curso se paga así, y `CursoDetailResponse.comprobante_pendiente` si ya mandó el comprobante.

Endpoints de admin (`require_rol("admin")`; con el académico apagado, responden 404):
- `GET /admin/cursos/catalogo`: cursos publicados.
- `GET /admin/cursos/accesos?curso_id=&q=`: accesos con `origen` (`inscripcion`, `comprobante` o `manual`), quién lo dio y la nota.
- `POST /admin/cursos/accesos` con `{curso_id, email, nota?}`: 404 si no hay cuenta con ese correo y 409 si ya tiene acceso.
- `DELETE /admin/cursos/accesos/{id}`: quita el acceso. El progreso queda guardado.

## Categorías de cotizante (lista privada)

En *Admin › Cotizantes* el admin crea categorías (`categorias_cotizante`, migración `20261016_0041`). Cada una trae:
- **Tier**: queda fijo (`tier_manual`), como un tier puesto a mano. Vacío: no lo toca.
- **Días de Tendencias**: una cortesía de N días que empieza el día en que se asigna (`AccesoTendencias`, origen `cortesia`). Vacío: sin Tendencias.

Se asigna al crear el cotizante (`POST /admin/solicitantes` con `categoria_id`; si además viene `tier`, manda ese) o después (`PUT /admin/cotizantes/{id}/categoria`; los días se suman a los que tenga). Editar una categoría no cambia a quienes ya la tienen. Archivada (`activa=false`) ya no se asigna.

Endpoints: `GET|POST /admin/categorias-cotizante`, `PUT /admin/categorias-cotizante/{id}`. El listado de cotizantes trae `categoria_id` y `categoria`.

## 1 token por cotización

Con el módulo `cobro_cotizaciones` encendido, cada cotización de un comprador consume 1:
- primero una de las «cotizaciones gratis» del reto;
- si no le quedan, un token.

El token también desbloquea a las empresas de nivel superior, así que no se cobra dos veces. Sin saldo, la API responde **402** y el formulario manda a *Pagos*. El descuento es un UPDATE condicional en la misma transacción que crea la cotización.

## Módulos (`/admin/modulos`)

| Módulo | Por defecto (`.env`) | Apagado |
|---|---|---|
| `academico` | `MODULO_EDUCATIVO_HABILITADO` | Cursos fuera del menú; `/cursos` responde 404 |
| `registro` | `REGISTRO_PUBLICO_HABILITADO` (apagado, salvo en tests) | `/auth/register` crea la cuenta y la deja en la **lista de espera de apertura** (`usuarios.en_lista_espera`; `en_lista_espera: true` en la respuesta). Desde 2026-12-08 la lista frena de verdad: la cuenta entra y navega, pero `POST /cotizaciones` responde 403 «Tu cuenta está en la lista de espera de apertura…» (`services/lista_espera.py`). Al **encender** el módulo se liberan todas las cuentas que esperaban y cada una recibe el aviso «Ya puedes publicar solicitudes» (in-app y correo). El login ofrece «Crear cuenta y quedar en lista de espera». Las importadoras y el equipo no se ven afectados |
| `solo_con_plan` | `PUBLICAR_SOLO_CON_PLAN` (encendido, salvo en tests) | Encendido, `POST /cotizaciones` responde 403 a un comprador sin plan vigente (`plan_vence_en` en el futuro), aunque tenga tokens sueltos. El formulario de «Nueva solicitud» muestra el aviso y no deja enviar. Las importadoras no cambian. Se apaga al abrir al público |
| `publicar_sin_revision` | `PUBLICAR_SIN_REVISION` (apagado) | Lo normal: la solicitud nace «en revisión» y el equipo la publica, la devuelve o la rechaza. Encendido, se publica al crearla con el mismo plazo y reparto, salvo si trae la cotización del proveedor. Ver [[05-Cotizaciones-y-Propuestas]] |
| `cotizaciones_abiertas` | `COTIZACIONES_ABIERTAS` (encendido) | `POST /cotizaciones` con `modalidad: "abierta"` responde 400. El formulario de «Nueva solicitud» solo ofrece la cotización dirigida. Las abiertas que ya existen siguen su curso |
| `cobro_cotizaciones` | `COBRO_COTIZACIONES_TOKENS` (encendido, salvo en tests) | Cotizar no consume tokens |
| `pagos_importaciones` · `pagos_maquilas` · `pagos_liquidaciones` | Encendidos | Desde 2026-12-08. Apagado, el pago de ese producto es opcional: el comprobante sigue disponible pero no frena etapas ni entregas. En Importaciones la comisión de cada hito se causa igual al dejar su etapa. Ver [[30-Pago-de-Ordenes]], [[32-Maquilas]] y [[31-Liquidaciones]] |
| `pago_manual_cursos` | `PAGO_MANUAL_CURSOS` (encendido, salvo en tests) | Los cursos se compran directo, como antes |
| `vista_maquilas` · `vista_marketplace` | Encendidos | Desde 2026-12-10 (revisión del 9 dic). «Visible al público». Apagado, en el selector de la suite (la ruleta del encabezado, el menú lateral y el selector del inicio) la app sale en gris con «Próximamente» y no deja entrar; `/maquilas` y `/marketplace` (y sus pantallas internas) llevan al inicio. Las cuentas de maquiladora, el admin y soporte siguen entrando a Maquilas; el admin sigue viendo Marketplace. `vista_maquilas` público = `modulo_maquilas_habilitado` **y** el interruptor |
| `sellos_tier` | Encendido | Desde 2026-12-10 (revisión del 9 dic, 30). «Sellos de nivel del comprador». Apagado (p. ej. con los planes en pausa), no se muestran los sellos Bronze/Silver/Gold/Élite ni el «nivel mínimo» de la importadora (Mi empresa, Solicitudes, Nueva solicitud) y `POST /cotizaciones` **no exige** el nivel mínimo en las dirigidas. El nivel se sigue calculando. `/configuracion-publica` trae `sellos_tier`; el frontend lo fija con `fijarSellosTierVisibles` |
| `venta_planes` | Encendido | Desde 2026-12-10. Apagado, el inicio oculta la sección y la pestaña «Planes» y los enlaces del pie; `/planes/inscripcion` lleva a la lista de espera; `GET /planes` trae `venta_activa: false` y `POST /planes/{clave}/inscripciones` responde 409 «La venta de planes está en pausa…». Las cuentas con plan lo conservan |

`/configuracion-publica` expone `pagos_importaciones`, `pagos_maquilas`, `pagos_liquidaciones`, `registro_abierto`, `cobro_cotizaciones`, `solo_con_plan`, `cotizaciones_abiertas`, `vista_maquilas`, `vista_marketplace`, `venta_planes` y `correo_contacto`. Mientras carga, el frontend supone los tres últimos apagados, para que /maquilas no se asome un instante. `/usuarios/me` trae `plan_vigente`, `solicitudes_plan_vigentes` y `en_lista_espera`; el formulario de «Nueva solicitud» cuenta esas solicitudes como saldo, junto con los tokens y las gratis.

### Lista de espera de apertura

- Comprador en espera: *Solicitudes* muestra «Estás en la lista de espera…» y deja «Nueva solicitud» deshabilitado; el formulario muestra el mismo aviso y no envía (`AvisoListaEspera.tsx`).
- *Admin › Usuarios*: el filtro de estado tiene «en lista de espera» (`GET /admin/usuarios?en_lista_espera=true`) y cada cuenta en espera trae **«Dejar entrar»** (`PUT /admin/usuarios/{id}/lista-espera` con `{"en_lista_espera": false}`), que la libera antes de abrir y le avisa una sola vez. Con `true` la vuelve a poner en espera, sin aviso.
- Es independiente de `solo_con_plan` y de la gratuidad (decisión del 8 dic 2026): quien sale de la lista sigue sin publicar si «Solo publican con plan» está encendido y no tiene plan. La lista de interesados sin cuenta de `/planes/lista-espera` ([[29-Planes]]) es otra cosa y no se toca.

## Carpetas por módulo en gestión documental

Lo que se sube sin carpeta desde un módulo va a la suya (`documental_service.CARPETA_POR_ORIGEN`):

| Origen | Carpeta |
|---|---|
| `tendencias` | «Tendencias» |
| `catalogo` | «Catálogos» |
| `perfil-usuario` | «Perfil» |
| `presentacion-empresa` | «Presentación de empresa» |
| `comprobante-pago` | «Pagos» |

La migración `0036` movió a su carpeta lo que ya estaba suelto en la raíz.
