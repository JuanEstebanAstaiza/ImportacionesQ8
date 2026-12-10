# APIs — Notificaciones in-app

> Backend real: `routers/notificaciones.py` + `services/notificacion_service.py`.  
> Sustituye la agregación local del Frontend (eventos de chat/órdenes/propuestas en memoria).

Base URL local: `http://localhost:8000`.

---

## Resumen

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `GET` | `/notificaciones` | JWT | Lista notificaciones del usuario |
| `PUT` | `/notificaciones/{id}/leer` | JWT | Marca una como leída |
| `PATCH` | `/notificaciones/{id}/leida` | JWT | Igual que `PUT .../leer` (idempotente) |
| `PUT` | `/notificaciones/leer-todas` | JWT | Marca todas como leídas |
| `POST` | `/notificaciones/stream-ticket` | JWT | Ticket de un solo uso (60 s) para el stream |
| `GET` | `/notificaciones/stream` | `?ticket=` o JWT | Stream SSE en tiempo real |

---

## `GET /notificaciones`

**Query**

| Param | Tipo | Default | Descripción |
|-------|------|---------|-------------|
| `solo_no_leidas` | bool | false | Filtra solo no leídas |
| `limit` | int | 50 | 1–200 |
| `offset` | int | 0 | Paginación |

**Respuesta**

```json
{
  "items": [
    {
      "id": "uuid",
      "usuario_id": "uuid",
      "tipo": "orden",
      "titulo": "Actualización de tu orden",
      "mensaje": "La orden pasó de en_proceso a embarcada.",
      "cuerpo": "La orden pasó de en_proceso a embarcada.",
      "data": { "orden_id": "...", "estado_nuevo": "embarcada" },
      "cotizacion_id": null,
      "conversacion_id": null,
      "leida": false,
      "fecha_creacion": "2026-07-28T12:00:00",
      "fecha_lectura": null
    }
  ],
  "total": 12,
  "no_leidas": 3
}
```

**Tipos habituales:** `sistema`, `chat`, `cotizacion`, `propuesta`, `orden`, `curso`, `negociacion`.

El campo `data` es JSON libre para deep-links en el Frontend (`orden_id`, `cotizacion_id`, `curso_id`, `conversacion_id`, …).
`cotizacion_id` y `conversacion_id` además se guardan como columnas (se copian de `data`). `cuerpo` es alias de `mensaje`.

---

## `PUT /notificaciones/{id}/leer`

Marca una notificación **propia** como leída. 404 si no existe o no es del usuario.

`PATCH /notificaciones/{id}/leida` hace exactamente lo mismo; devuelve la notificación actualizada.

---

## Tiempo real: `GET /notificaciones/stream` (SSE)

Cada notificación se emite **después del commit** de la transacción que la creó (si hay rollback no se emite nada).

```js
const { ticket } = await api.post("/notificaciones/stream-ticket");
const es = new EventSource(`${API}/notificaciones/stream?ticket=${ticket}`);
es.addEventListener("notificacion", (e) => {
  const notif = JSON.parse(e.data); // misma forma que un item de GET /notificaciones
});
```

- `EventSource` no envía headers, por eso el ticket (de un solo uso; pedir uno nuevo al reconectar). Con `fetch` se puede usar `Authorization: Bearer`.
- Comentario `: ping` cada 25 s para mantener viva la conexión.
- Con Redis viaja por el canal `usuario:{id}:notificaciones` (sirve con varios workers); sin Redis se reparte en memoria del proceso.

---

## `PUT /notificaciones/leer-todas`

```json
{ "actualizadas": 5, "mensaje": "Notificaciones marcadas como leídas" }
```

---

## Origen de las notificaciones (backend)

Se persisten (best-effort, no rompen el flujo de negocio) al menos en:

| Evento | Destinatario | Tipo |
|--------|--------------|------|
| Cambio de estado de orden («Tu orden ahora está: …», con producto y estados en palabras) | Solicitante | `orden` |
| Orden de compra creada por doble aceptación («Tu cotización ya es una orden de compra») | Solicitante | `orden` |
| Cotización nueva («Tienes una nueva solicitud de cotización») | Empresa dueña y sus asesores | `cotizacion` |
| La empresa rechaza la cotización, con motivo (`POST /cotizaciones/{id}/rechazar`) | Solicitante | `cotizacion` |
| Asesor/dueño reclama cotización (`POST /cotizaciones/{id}/reclamar`) | Solicitante | `negociacion` (con `cotizacion_id` y `conversacion_id` del chat creado) |
| Solicitante inicia negociación (`PUT .../propuestas/aceptar`) | Asesor asignado | `negociacion` |
| Asesor inicia chat (`POST /chat/iniciar`) | Solicitante | `negociacion` |
| Compra de curso | Comprador | `curso` |

Redis Pub/Sub sigue existiendo para tiempo real; la bandeja REST es la fuente de verdad persistente.

### Desde qué buzón sale cada correo

`notificar(..., buzon=)` elige el remitente (`utils/email.py::BUZONES`, configurados con `EMAIL_FROM_*`):

| Buzón | Qué sale de ahí |
|-------|-----------------|
| `no-reply` | Solo los códigos de acceso: OTP de registro y de inicio de sesión, y recuperación de contraseña. Es el alias de Resend sin buzón; las respuestas van a `EMAIL_REPLY_TO`. No se ofrece en Admin › Correos. |
| `notificaciones` | **Por defecto, para todo aviso automático**, también los que van al equipo (admin, soporte, diseño) y a las empresas (verificación de cuenta y retiro del sello). Eventos del usuario: soporte resuelto, aprobaciones del reto, cotizaciones, órdenes y rechazos. También el aviso del formulario de contacto, el estado de la plataforma y los cambios de términos. Las respuestas llegan a `EMAIL_REPLY_TO` (contacto@). |
| `contacto` | Lo que tiene que ver con el formulario de contacto; se elige en Admin › Correos. |
| `pagos` | Comprobantes (acuse, aprobación, rechazo), retiros del reto y transferencias. |
| `admin` | Solo las campañas que el admin manda a mano desde Admin › Correos y el acuse de la lista privada (que se responde desde admin@). Antes los avisos al equipo y la verificación de empresas salían de aquí, y como las respuestas a admin@ vuelven a admin@, ese buzón se llenaba de notificaciones. |

En Admin › Correos (`POST /admin/correos/masivo`, campo `buzon`) se elige el remitente; `GET /admin/correos/remitentes` lista los buzones con su dirección y su uso.

### Cómo se ve el correo (desde 2026-12-10, revisión del 9 dic, punto 45)

- **Plantilla** (`utils/email.py::construir_html_zarpi`): franja morada de Zarpi (`#4f06eb`), logo en **PNG** (`/brand/zarpi-wordmark.png`; Gmail y Outlook no muestran SVG), «Hola {primer nombre},» y pie «Recibes este correo porque tienes una cuenta en Zarpi».
- **Botón con enlace directo** (`boton_html`, «Abrir en Zarpi»), con el enlace también en texto por si el botón no abre. `notificacion_service.enlace_concreto` cambia el enlace genérico por el del registro: `/ordenes` con `orden_id` → `/ordenes/{id}` (comprador e importadora); `/cotizaciones` con `cotizacion_id` → `/cotizaciones/{id}` solo para el comprador (para la importadora y el equipo esa ruta no es su detalle).
- **Un correo por etapa:** el soporte de una etapa (`pagos_orden.agregar_soporte`) solo avisa en la app; el correo sale cuando la empresa marca la etapa y dice «La importadora adjuntó el soporte de esta etapa». La factura (soporte de «cerrada») sí va por correo, porque puede llegar antes del recibido y no hay otro aviso en ese momento.

---

## Migración

Tabla `notificaciones` en revisión Alembic `20260728_0005`; columnas `cotizacion_id` / `conversacion_id` en `20260929_0023`.
