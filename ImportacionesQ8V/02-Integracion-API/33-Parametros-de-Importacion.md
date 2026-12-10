# Parámetros de Importación (plazos, cupos y rotación)

> Backend: `services/parametros_importacion.py`, `routers/admin.py` (`/admin/parametros-importacion`), `main.py` (`/configuracion-publica`). Migración `20261208_0061`.
> Frontend: *Admin › Configuración › Parámetros* (`features/admin/ParametrosImportacion.tsx`), `services/parametrosImportacion.service.ts`, `hooks/usePlatformConfig.ts`.

Desde el 2026-12-08 los plazos y cupos del flujo de Importación se editan desde el admin, sin desplegar. Se guardan en `configuracion_plataforma` con la clave `importacion.<nombre>`. Si la clave no existe vale el valor por defecto del código, así que una base nueva funciona sin sembrar nada.

Un cambio aplica a lo que ocurra después. Los plazos ya fijados en una solicitud (`fecha_limite_propuestas`), una elección (`confirmar_hasta`), una fracción (`vence_en`) o una suspensión (`datos.hasta`) conservan su fecha. El plazo de las preguntas se calcula al leer, así que sí se mueve.

## Parámetros

| Clave | Por defecto | Rango | Dónde se usa |
|---|---|---|---|
| `dias_revision_solicitud` | 1 día hábil | 1–10 | Se le muestra al comprador al crear la solicitud |
| `dias_propuestas` | 3 días hábiles | 1–15 | `fecha_limite_propuestas` al publicar (Z1) |
| `dias_responder_pregunta` | 1 día hábil | 1–5 | Aviso y «Por vencer» de las preguntas sobre una propuesta |
| `dias_confirmar_eleccion` | 2 días hábiles | 1–10 | `confirmar_hasta` cuando el comprador elige |
| `dias_pagar_fraccion` | 2 días hábiles | 1–15 | `vence_en` de cada fracción de comisión |
| `dias_revision_expediente` | 5 días hábiles | 1–20 | Plazo que ve la importadora mientras revisan su alta |
| `dias_cierre_sin_eleccion` | 5 días hábiles | 1–30 | Decisión E: cierre automático sin elección (fase 7) |
| `dias_confirmar_recibido` | 5 días hábiles | 1–15 | Desde «Entregado»: el comprador confirma el recibido o reporta una novedad; sin respuesta se confirma solo ([[30-Pago-de-Ordenes]]) |
| `abiertas_por_comprador` | 2 | 1–10 | Límite de solicitudes abiertas en curso (409 al crear la siguiente) |
| `propuestas_por_abierta` | 2 | 1–10 | Cupos de propuesta por abierta: la siguiente da 409 ([[05-Cotizaciones-y-Propuestas#Cupos de propuesta y versiones (desde 2026-12-08)]]) |
| `cerrar_cupo_al_elegir` | apagado | sí / no | Decisión J (abierta): encendido, al elegir el comprador la abierta deja de recibir propuestas aunque quede cupo |
| `rotacion_fallos` | 3 | 2–10 | Elecciones sin confirmar que sacan de la rotación; un fallo antes llega el aviso |
| `rotacion_meses` | 12 | 1–24 | Ventana en que se cuentan los fallos |
| `rotacion_dias_fuera` | 30 días | 1–180 | Días calendario fuera de la rotación (la suspensión guarda su fin) |
| `lugares_recepcion` | Bodega o local comercial · Oficina · Domicilio · Lo recojo en la bodega de la importadora | 1–12 opciones de hasta 80 caracteres | «¿Dónde lo recibes?» en la nueva solicitud (fase 5). El documento las deja **por confirmar con comercio exterior** |

Los días hábiles excluyen fines de semana y festivos de Colombia (`utils/dias_habiles.py`).

## Endpoints

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| GET | `/admin/parametros-importacion` | Admin | `{valores, numeros[], listas[], sino[], cambios[]}`: valores actuales, etiqueta, ayuda, grupo, rango y valor por defecto de cada uno, y los últimos 30 cambios |
| PUT | `/admin/parametros-importacion` | Admin | Body con solo los campos que cambian. Valida todo antes de guardar: un valor fuera de rango, un tipo distinto (los interruptores solo aceptan `true`/`false`) o una clave desconocida responde **422** y no guarda nada |
| GET | `/configuracion-publica` | Todos | `parametros_importacion` trae los que muestran las pantallas: revisión, propuestas, confirmar elección, abiertas por comprador, propuestas por abierta y lugares de recepción |

**Bitácora.** Cada cambio real (no se registra guardar el mismo valor) queda en `cambios_configuracion_plataforma` con la clave `importacion.<nombre>`, el valor anterior, el nuevo, quién y cuándo. La migración `20261208_0061` pasó `valor_anterior` y `valor_nuevo` de VARCHAR(10) a TEXT para guardar las listas en JSON. La pantalla muestra los últimos cambios con el nombre del admin y la hora local.

## Frontend

- La pantalla arma los campos con la descripción que manda el backend, agrupados en Plazos, Cupos y Rotación, más el editor de la lista de lugares. Los interruptores (`sino`) salen como switch dentro de su grupo y en la bitácora se leen «Sí»/«No». Solo envía lo que cambió, con «Guardar cambios» y «Descartar».
- `usePlatformConfig` trae `parametros_importacion` con los mismos valores por defecto mientras carga. Lo usan la nueva solicitud («Tienes N de M solicitudes abiertas») y las condiciones de la empresa («Propuesta completa en máximo N días hábiles»).
