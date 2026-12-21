# Routing y roles (Frontend)

> **Última actualización:** 2026-10-03 · Fuente: `proyecto/frontend/src/app/rutas.ts` y los menús `NAV_*` de `src/app/App.tsx`.

Reglas de navegación por rol del frontend de Zarpi.

## Roles

`solicitante`, `importadora` (todo el equipo de la empresa: `importador` y `asesor` en el backend, con permisos por rol en [[Permisos-del-Equipo]]), `admin` y `soporte`.

## Cómo funciona la navegación

- **Cada pantalla tiene su URL.** `rutas.ts` define la tabla pantalla ↔ ruta.
  - `rutaDe(pantalla, id)` construye la URL.
  - `destinoDe(pathname)` resuelve la pantalla (y el id, si lo hay) a partir de la URL.
  - Si `destinoDe` no reconoce la dirección (y no es `/`), se muestra «Esta página no existe» (`pages/public/PaginaNoEncontrada.tsx`, desde 2026-12-10) con un botón al inicio o al panel. Antes llevaba al inicio sin decir nada.
  - `esPantalla()` valida nombres.
- Antes de mostrar una pantalla, `App.tsx` comprueba que el rol activo la tenga permitida (`screenAllowedByRole`); si no, redirige a una permitida.
- El frontend oculta y bloquea vistas, pero **la seguridad real de los datos la aplica el backend**.

---

## Menú lateral por rol

| Rol | Entradas del menú (en orden) |
|-----|------------------------------|
| Solicitante | Dashboard · Cotizaciones · Respuestas · Chats · Órdenes · Cursos · Documentos · Pagos |
| Importadora (administrador; el resto ve lo que permite su rol) | Dashboard · **Solicitudes** · Equipo · **Mi empresa** · Órdenes · Chats · Cursos · Documentos |
| Admin | Resumen · Empresas · **Asignación** · Usuarios · Cotizantes · Correos · Soporte · Certificaciones · **Respaldos** · Landing · Chats · Documentos |
| Soporte | Bandeja · Tickets · Documentos |

Además, en el header: notificaciones, chats, ayuda (no-admin) y perfil.

**Menú del admin (2026-12-10, revisión del 9 dic, punto 31).**
- En escritorio el menú del admin va por grupos (`adminGroups` en `shared/layout/Sidebar.tsx`). Una entrada de `NAV_ADMIN` que no esté en ningún grupo **no se pinta**, y así se perdía «Comisiones». Ahora está en el grupo «Cobros y planes», que antes se llamaba «Suscripciones».
- Los nombres largos de los grupos se parten en dos líneas en vez de cortarse.
- En el celular, «Más» del admin muestra los mismos grupos con su título, no una lista plana.

**Encabezado a 390 px (punto 55).** Con la ruleta de la suite y los íconos de la derecha, la píldora «Cotizar es gratis» se partía. Ahora no se parte (`whitespace-nowrap`) y el encabezado usa menos relleno en celular.

**Título del inicio en celular (punto 16).** En modo oscuro el héroe es lila claro y la mancha difuminada sale del recuadro del recorte de `DynamicAccentText`, así que el amarillo quedaba sobre amarillo. En celular y modo oscuro el título va todo en morado (`styles/theme.css`). En modo claro el fondo es morado y queda como estaba.

**Avisos en la rueda de la suite sin sesión (2026-12-10).** Al cerrar sesión, o al vencer, la lista de avisos de la cuenta seguía en memoria y la rueda de módulos mostraba sus contadores («13», «1») a quien ya no tenía sesión. Ahora `suiteNotificationCounts` cuenta solo con sesión y la lista se vacía cuando `isAuthenticated` pasa a falso (`app/App.tsx`).

## Tabla de rutas

| Pantalla | Ruta | Para |
|----------|------|------|
| `landing` | `/` | Pública |
| `login`, `entrar-codigo`, `crear-cuenta`, `puerta-empresas`, `register`, `reset-password` | `/entrar`, `/entrar/codigo`, `/crear-cuenta`, `/empresas`, `/empresas/registro`, `/restablecer-password` | Pública ([[36-Entrar-sin-Elegir-Rol]]) |
| `policy-data`, `policy-terms` | `/politica-de-datos`, `/terminos` | Pública |
| `dashboard` | `/inicio` | Solicitante |
| `quotes`, `new-quote`, `quote-detail` | `/cotizaciones`, `/cotizaciones/nueva`, `/cotizaciones/:id` | Solicitante |
| `responses`, `response-detail` | `/respuestas`, `/respuestas/:id` | Solicitante |
| `orders`, `order-detail` | `/ordenes`, `/ordenes/:id` | Solicitante, importadora |
| `importer-profile` | `/empresas/:id` | Ficha pública de una empresa |
| `chats` | `/chats`, `/chats/:conversacion` | Todos los roles con sesión |
| `documentos` | `/documentos` | Todos los roles con sesión |
| `pagos` | `/pagos` | Solicitante |
| `courses` | `/cursos` | Según `MODULO_EDUCATIVO_HABILITADO` |
| `notifications`, `user-profile`, `help-support` | `/notificaciones`, `/perfil`, `/ayuda` | Usuarios con sesión |
| `imp-dashboard`, `imp-quotes`, `imp-advisors`, `imp-profile` | `/empresa`, `/empresa/cotizaciones`, `/empresa/equipo`, `/empresa/perfil` | Importadora |
| `create-response` | `/empresa/responder/:cotizacion` | Importadora con permiso de propuestas (responder o convertir una estimación en propuesta) |
| `admin-dashboard` … `admin-correos` | `/admin`, `/admin/empresas`, `/admin/asignacion`, `/admin/usuarios`, `/admin/cotizantes`, `/admin/soporte`, `/admin/certificaciones`, `/admin/respaldos`, `/admin/landing`, `/admin/correos` | Admin (`/admin/soporte` también soporte) |

---

## Subtítulo del header por rol

Centralizado en `header-profile-subtitle.ts`:

| Rol | Subtítulo |
|-----|-----------|
| solicitante | "Solicitante" |
| importadora | "<empresa> · Empresa importadora" |
| equipo de la importadora | "<empresa> · Cotizador, Operaciones" (sus roles) |
| admin | "Administrador del sistema" |

## Checklist al cambiar rutas

1. Login con cada rol (el rol elegido debe coincidir con el de la cuenta) y pantalla inicial correcta.
2. Menú lateral y header sin pantallas huérfanas.
3. Las URL directas a pantallas no permitidas redirigen a una permitida.
4. Recargar en una URL profunda (p. ej. `/chats/<id>`) vuelve a la misma pantalla.
5. Al añadir una pantalla, actualizar los 5 sitios:
   - tipo `Screen` y tabla de rutas en `rutas.ts`;
   - menú `NAV_*` en `App.tsx`;
   - `screenAllowedByRole` en `App.tsx`;
   - el `if(screen===…)` de render en `App.tsx`;
   - esta nota.

## Referencias

- [[Arquitectura-Frontend]]
- [[Contrato-Shell-Header-Sidebar]]
- [[Pantallas-Solicitante]] · [[Pantallas-Importador]] · [[Pantallas-Admin]]

← Volver a [[Indice-Frontend]]
