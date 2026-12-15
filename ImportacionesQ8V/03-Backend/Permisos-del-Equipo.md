# Permisos del equipo de la importadora

Desde el 15 dic 2026. Cada persona del equipo tiene uno o más roles y trabaja sobre **toda la empresa** según ellos. La asignación de una solicitud solo indica quién la lleva y a quién se le avisa.

| Acción | Clave | Admin | Cotizador | Operaciones | Lectura |
|---|---|---|---|---|---|
| Ver solicitudes y operaciones | `ver_solicitudes` | ✓ | ✓ | ✓ | ✓ |
| Crear, editar y enviar propuestas; reclamar o rechazar solicitudes; aclaraciones y preguntas | `propuestas` | ✓ | ✓ | – | – |
| Confirmar cuando el comprador elige | `confirmar_eleccion` | ✓ | – | – | – |
| Subir etapas, fotos y documentos; confirmar o rechazar comprobantes | `operar` | ✓ | – | ✓ | – |
| Chat con el comprador | `chat` | ✓ | ✓ | ✓ | – |
| Ver pagos de la operación | `ver_pagos` | ✓ | – | ✓ | ✓ |
| Aceptar cambios de precio o alcance; pedir anular y recrear | `aceptar_cambios` | ✓ | – | – | – |
| Subir la factura y cerrar | `cerrar` | ✓ | – | – | – |
| Mi empresa, Cuenta Registrada, comisiones, reseñas y Equipo | `empresa` | ✓ | – | – | – |

## Dónde vive

- `services/permisos_empresa.py`: la tabla (`PERMISOS`), `puede(usuario, accion)`, `exigir(...)` y las consultas `administradores_de`, `cuenta_duena` y `cuentas_con(db, empresa, accion)` (a quién se le avisa).
- `utils/dependencies.py`: `Depends(requiere("accion"))` para las rutas. `get_current_user` relee a la persona en cada petición, así que un cambio de rol vale desde la siguiente acción.
- Administrador = `rol="importador"` (puede haber varios). Los demás = `rol="asesor"` + `usuarios.roles_empresa` («cotizador,operaciones»). `NULL` es una cuenta anterior a los roles: cotizador + operaciones.
- `GET /usuarios/me` devuelve `roles_equipo` y `permisos`.

Una ruta nueva de la importadora usa `requiere(...)`, no `require_rol_in("importador", "asesor")`, salvo que cualquiera del equipo pueda usarla.

## Reglas

- **Siempre queda un administrador activo.** Desactivar o bajar de rol al último responde 409. `services/equipo_importadora.py` bloquea la fila de la empresa para que dos cambios a la vez no la dejen sin ninguno.
- **Desactivar corta al momento:** cierra las sesiones, el chat en vivo (se revisa en cada mensaje) y el stream de avisos (en cada aviso y cada 25 s). El trabajo en curso pasa a un administrador y el historial se conserva.
- **Cuenta Registrada:** en los pagos, operaciones y lectura solo saben que existe (`tiene_cuenta_registrada`). Los datos los ven el comprador y los administradores.
- **Liquidaciones y Maquilas:** actúan administradores y operaciones; el resto solo mira. El candado (`solo_operan`) está en el router completo y cubre las rutas nuevas.
- «Cambios de precio o alcance» todavía no tiene pantalla; el permiso ya existe.

## Rutas del equipo

- `PUT /importadores/asesores/{id}/roles` con `{"roles": ["cotizador", "operaciones"]}`.
- `PUT /importadores/asesores/{id}/estado` con `{"activo": false}`.
- `GET /importadores/equipo` → `{empresa, personas[], invitaciones[], actividad[]}`: todo lo de la pantalla Equipo. La actividad son las últimas 20 acciones, leídas de `eventos`.
- `POST /importadores/invitaciones` `{nombre, email, roles}`, `POST …/{id}/reenviar` y `DELETE …/{id}`.
- `POST /auth/invitacion` `{token}`: lo que ve quien abre el enlace. `POST /auth/aceptar-invitacion` `{token, password, acepta_terminos, nombre?}`: crea la cuenta y guarda la aceptación de Términos y datos.

## Invitaciones

- Vencen a las 72 horas y sirven una vez. Reenviar crea un enlace nuevo y el anterior deja de funcionar.
- Un correo de otra empresa o de una cuenta de comprador se rechaza. Quien ya fue de la misma empresa se reactiva al aceptar.
- A quien desactivó el admin de Zarpi, la empresa no lo puede reactivar.

## Frontend

- El rol `asesor` del backend entra al portal de la importadora. No hay portal de asesor; `/asesor…` y `/empresa/asesores` llevan a la pantalla de hoy.
- `src/shared/permisos/permisos.ts`: `usePuede()("accion")` para esconder botones y `PERMISO_DE_PANTALLA` para menús y direcciones. Solo esconde: quien decide es el backend.
- Pantalla: `src/apps/importaciones/features/equipo/EquipoScreen.tsx` (`/empresa/equipo`).
- Quién lo hizo: `por` en historial, documentos y soportes de la operación, y `enviada_por` en la propuesta. Solo se envía a la empresa.

Pruebas: `tests/test_permisos_equipo.py` llama a cada ruta con los cuatro roles; `tests/test_invitaciones_equipo.py` cubre las invitaciones.
