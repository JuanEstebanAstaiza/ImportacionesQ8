# APIs — Usuarios, asesores y perfil

> Endpoints REST generados desde OpenAPI (`/openapi.json`). Base URL local: `http://localhost:8000`.
> Lo escrito a mano va en `_preambulos/03-Usuarios-Asesores-y-Perfil.md`; el resto se sobrescribe.

## «Equipo de la importadora», antes «asesor» (desde 2026-12-08)

Lo que la plataforma llamaba asesor se muestra ahora como **persona del equipo
de la importadora**. Desde el 15 dic 2026 cada una tiene además sus roles
(cotizador, operaciones, solo lectura): ver [[Permisos-del-Equipo]].

- El rol sigue siendo `asesor` en usuarios, tokens, permisos y respuestas
  (`rol`, `asesor_asignado_id`, `contacto_asesor`…): no cambia ningún contrato.
- **Login.** La pestaña «Asesor» desaparece: la persona del equipo entra por
  «Importadora» con su cuenta de siempre. `POST /auth/login` trata `rol`
  `importador`, `importadora` y `asesor` como el mismo
  (`auth_service._normalizar_rol_login`), así un cliente viejo que mande
  `asesor` sigue entrando.
- **Textos.** Los mensajes de la API dicen «persona del equipo» donde decían
  «asesor» (chat, órdenes, pagos, importadores). En el front: menú «Equipo»,
  «Equipo conectado» en el panel y etiquetas del admin.
- **Conexión.** El comprador ve «Te atiende: [nombre]» con el contacto de quien
  lleva su operación (`ChatsScreen.tsx`, `ROL_ASESOR_PUBLICO`).

### `GET /asesores/dashboard/stats`

- **Resumen:** Dashboard Stats Asesor
- **Auth:** Bearer JWT
- **Códigos:** 200

---

### `GET /asesores/me/cotizaciones`

- **Resumen:** Listar Mis Cotizaciones Asignadas
- **Auth:** Bearer JWT
- **Códigos:** 200

**Respuesta (`array[CotizacionAsignadaItem]`)**

Array de `CotizacionAsignadaItem`:

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `solicitante_id` | `string` | sí |  |
| `modalidad` | `string` | sí |  |
| `nombre_producto` | `string` | sí |  |
| `descripcion_cliente` | `string` | sí |  |
| `cantidad_minima` | `number` | sí |  |
| `precio_objetivo_usd` | `Optional[number]` | no |  |
| `incoterm` | `string` | sí |  |
| `estado` | `string` | sí |  |
| `fecha_creacion` | `string` | sí |  |
| `asesor_asignado_id` | `Optional[string]` | no |  |

---

### `GET /usuarios/me`

- **Resumen:** Obtener Mi Perfil
- **Auth:** Bearer JWT
- **Códigos:** 200

**Respuesta (`UsuarioMeResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `email` | `string` | sí |  |
| `rol` | `string` | sí |  |
| `tier` | `string` | no |  |
| `puntos_cotizacion` | `integer` | no |  |
| `importaciones_fuera_plataforma` | `integer` | no |  |
| `importador_id` | `Optional[string]` | no |  |
| `nombre` | `Optional[string]` | no |  |
| `telefono` | `Optional[string]` | no |  |
| `foto_url` | `Optional[string]` | no |  |
| `whatsapp` | `Optional[string]` | no |  |
| `activo` | `boolean` | sí |  |
| `perfil_completo` | `boolean` | sí |  |
| `fecha_creacion` | `string` | sí |  |

---

### `PUT /usuarios/me`

- **Resumen:** Actualizar Mi Perfil
- **Auth:** Bearer JWT
- **Códigos:** 200, 422

**Body (`UsuarioMeUpdate`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `nombre` | `Optional[string]` | no |  |
| `telefono` | `Optional[string]` | no |  |
| `foto_url` | `Optional[string]` | no |  |
| `whatsapp` | `Optional[string]` | no |  |
| `importaciones_fuera_plataforma` | `Optional[integer]` | no |  |

```json
{
  "nombre": "<nombre>",
  "telefono": "<telefono>",
  "foto_url": "<foto_url>",
  "whatsapp": "<whatsapp>",
  "importaciones_fuera_plataforma": 0
}
```

**Respuesta (`UsuarioMeResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `id` | `string` | sí |  |
| `email` | `string` | sí |  |
| `rol` | `string` | sí |  |
| `tier` | `string` | no |  |
| `puntos_cotizacion` | `integer` | no |  |
| `importaciones_fuera_plataforma` | `integer` | no |  |
| `importador_id` | `Optional[string]` | no |  |
| `nombre` | `Optional[string]` | no |  |
| `telefono` | `Optional[string]` | no |  |
| `foto_url` | `Optional[string]` | no |  |
| `whatsapp` | `Optional[string]` | no |  |
| `activo` | `boolean` | sí |  |
| `perfil_completo` | `boolean` | sí |  |
| `fecha_creacion` | `string` | sí |  |

---

### `GET /usuarios/{solicitante_id}/perfil-publico`

- **Resumen:** Obtener Perfil Publico Cotizante
- **Auth:** Bearer JWT
- **Códigos:** 200, 422
- **Path params:** `solicitante_id`

**Respuesta (`CotizantePerfilPublicoResponse`)**

| Campo | Tipo | Req | Descripción |
|-------|------|-----|-------------|
| `solicitante_id` | `string` | sí |  |
| `nombre` | `string` | sí |  |
| `tier` | `string` | no |  |
| `volumen_total_importaciones` | `VolumenImportacionesResponse` | sí |  |
| `cantidad_importaciones` | `CantidadImportacionesResponse` | sí |  |
| `valor_promedio_importacion_usd` | `number` | no |  |
| `actividad_plataforma` | `ActividadPlataformaResponse` | sí |  |

---
