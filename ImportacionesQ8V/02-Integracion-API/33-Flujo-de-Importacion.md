# Flujo de Importación, de punta a punta

Implementa la sección 1 del documento «Zarpi · Flujos en pantallas» (25 nov 2026, versión 2): una solicitud entra, el equipo de Zarpi la revisa, dos importadoras cotizan, el comprador elige, la importadora confirma (Conexión), arranca la Operación y Zarpi causa su comisión. Complementa a [[05-Cotizaciones-y-Propuestas]], [[06-Ordenes]] y [[08-Chat-y-WebSocket]]: esos endpoints siguen, y los que cambiaron de comportamiento están anotados abajo.

Código: paquete `proyecto/backend/importacion/` (router en `importacion/router.py`, prefijo `/importacion`), utilidades `utils/dias_habiles.py` y `services/filtro_contacto.py`, migración `20261204_0048_importacion_flujo`. Frontend: `src/apps/importaciones/flujo/` (pantallas `imf-*`, ver `rutas.ts`).

## Reglas que atraviesan todo

- **Días hábiles de Colombia.** Todos los plazos se cuentan en días hábiles sin festivos (fijos, Ley Emiliani y los que dependen de Pascua), y vencen al **fin del día** en hora de Colombia (`utils/dias_habiles.limite_habil`). Las fechas viajan en UTC sin zona; el front les agrega la `Z` (`formato.aFecha`).
- **Vencer al leer.** Como en [[31-Liquidaciones]]: cada lectura de una solicitud o listado aplica primero los vencimientos (`ciclo.vencer`, `ciclo.vencer_pendientes`). El bucle horario de `main.py` hace lo mismo para que los avisos salgan aunque nadie entre.
- **Sin contacto antes de la Conexión.** No hay chat, «tomar/reclamar» ni perfil del comprador con nombre. Los textos libres (descripción, aclaraciones, preguntas, notas de la propuesta) pasan por el filtro de contacto: teléfonos (también con dígitos separados o escritos), correos (también «arroba … punto»), enlaces, @usuarios y redes se reemplazan por «[dato de contacto oculto]».
- **Un solo juego de estados** para el comprador (`Cotizacion.estado_publico`): En revisión · Devuelta para completar · Publicada · Con propuestas · Elegida, por confirmar · Conectada · Cerrada sin elección · Vencida sin propuestas (y «No publicada» si el equipo la rechaza). Internamente se conservan `dirigida`/`abierta` (= publicada) y `propuestas_recibidas` (= con propuestas).
- **Todo en pesos.** La propuesta es en COP antes de IVA; la Operación hereda subtotal, IVA y total.
- **Cobros por interruptor.** Tokens, planes y créditos no se quitaron: se gobiernan en Admin › Módulos (`cobro_cotizaciones`, `solo_con_plan`). Apagados, no se muestra saldo ni el menú «Pagos» del comprador y las pantallas dicen «Cotizar es gratis». Encendidos, el cobro sigue igual (se descuenta al enviar y se devuelve si el equipo la rechaza o vence sin propuestas).

## Interruptores nuevos (Admin › Módulos)

| Clave | Por defecto | Apagado |
|---|---|---|
| `revision_solicitudes` (`REVISION_SOLICITUDES`) | encendido | La solicitud se publica al enviarla, como antes |
| `comision_importacion` (`COMISION_IMPORTACION`) | encendido | No se causa comisión ni bloquea Conexiones; «Mi cuenta con Zarpi» dice que está en pausa |

## Parámetros (Admin › Importación › Parámetros)

`GET/PUT /importacion/admin/parametros` (solo admin). Claves `importacion.*` en `configuracion_plataforma`; lo «Por confirmar» del documento queda aquí con la recomendación como valor inicial.

| Parámetro | Valor inicial | Qué controla |
|---|---|---|
| `propuestas_abierta` | 2 | Cupos de una abierta (decisión A) |
| `max_solicitudes_en_curso` | 2 | Solicitudes en curso por comprador (AH) |
| `dias_propuestas` | 3 | Días hábiles para recibir propuestas desde la publicación |
| `dias_revision` | 1 | Días hábiles del equipo para revisar (H) |
| `dias_confirmar` | 2 | Días hábiles de la importadora para confirmar la elección |
| `dias_respuesta` | 1 | Días hábiles para responder aclaraciones y preguntas |
| `dias_acuse_dirigida` | 1 | Acuse de una dirigida |
| `sin_confirmar_max` / `dias_fuera_rotacion` | 3 / 30 | Elecciones sin confirmar en 12 meses → días fuera de rotación |
| `dias_reporte_faltantes_min` | 3 | Mínimo para reportar faltantes en la propuesta |
| `lugares_recepcion` | Bodega propia, Local comercial, … | Opciones de «¿Dónde lo recibes?» |

## Ciclo de la solicitud

```
en_revision ⇄ devuelta → publicada → con_propuestas → elegida_por_confirmar → conectada
     ↓                       ↓              ↓
  rechazada     vencida_sin_propuestas  cerrada_sin_eleccion
```

- **Crear** sigue siendo `POST /cotizaciones` con campos nuevos: `proveedor_exterior` (obligatorio), `cotizacion_proveedor_url` (si tiene proveedor), `lugar_recepcion`, `medidas`, `color`, `fecha_requerida`. Con la revisión encendida exige al menos una foto, la ciudad y el dato del proveedor (400 con lo que falta) y el tope de solicitudes en curso (409). Queda `en_revision`, sin reparto ni avisos a empresas.
- **Publicar** (equipo): filtra los textos, exige categoría, fija cupos y plazo, entrega la dirigida o reparte la abierta y avisa. Cada acción queda en `eventos` con quién y cuándo.
- **Devolver** (mensaje ≥ 5): Zarpi no edita el contenido; el comprador corrige con `PUT /importacion/solicitudes/{id}` y vuelve a revisión. **Rechazar** devuelve la unidad cobrada si había cobro.
- **Cupo:** se ocupa al **enviar**, no al abrir el formulario, con bloqueo de fila. Si se llenó mientras la importadora escribía, 409 y no se envía. Editar la propia no ocupa otro.
- **Aclaraciones** (importadora → comprador): en una dirigida pausan el plazo hasta que el comprador responde. En una abierta, las respondidas las ven todas las importadoras que la recibieron, sin decir quién preguntó (D).
- **Vence** a los `dias_propuestas` hábiles sin propuestas → `vencida_sin_propuestas` (y se avisa). Con propuestas cuya vigencia pasó sin elección → `cerrada_sin_eleccion`.

## Propuesta (schema `propuesta-v3`)

`POST /importacion/solicitudes/{id}/propuesta` con `{formulario, enviar, desglose?, compartir_desglose_con_zarpi?}`. El asesor solo guarda borrador; envía la cuenta dueña.

- Precio cerrado por unidad **antes de IVA**; el backend calcula subtotal, IVA (0/5/19 %), total, unitario con IVA y el monto de cada pago.
- Pagos por etapas (1 a 4, suman 100 %, en orden al confirmar → al embarcar → contra entrega). Por defecto 30/40/30.
- Incluye (opciones fijas), permisos, supuestos, y las condiciones de la cl. 7.3: tolerancia, seguro, días para reportar faltantes (≥ 3), cancelación por etapa (0 % / hasta 30 % / hasta 70 %), documentos, descargue, responsable operativo y agencia (opcionales), vigencia.
- **Desglose privado** en `propuestas.desglose_privado`: nunca sale en una respuesta al comprador (ni en `/importacion` ni en `GET /cotizaciones/{id}/propuestas`, que ahora pasa `condiciones_adicionales` por `propuesta.para_comprador`).
- **Versiones:** cada envío o cambio guarda una fila en `versiones_propuesta`; la anterior queda visible. Una propuesta ya enviada no vuelve a borrador (409): cambiarla es enviar una versión nueva.

## Elección, confirmación y Conexión

- `POST /importacion/propuestas/{id}/elegir` (comprador, motivo opcional): estado «Elegida, por confirmar» con versión, fecha y límite de `dias_confirmar` hábiles; aviso a la importadora.
- `POST /importacion/propuestas/{id}/confirmar` (cuenta dueña): crea la **Conexión**: rechaza las otras propuestas, crea la Operación con los valores en pesos y sus hitos, causa la comisión, abre el chat con un primer mensaje del sistema y avisa. 409 si tiene una fracción de comisión vencida.
- `POST /importacion/propuestas/{id}/declinar` (motivo obligatorio). Si vence sin confirmar, la elección se cancela sola y la solicitud vuelve a «Con propuestas» (o «Publicada» si aún hay plazo).
- **Rotación:** `sin_confirmar_max` elecciones vencidas o declinadas en 12 meses dejan a la importadora fuera del reparto (`importadores.fuera_rotacion_hasta`) por `dias_fuera_rotacion` días.
- `PUT /cotizaciones/{id}/propuestas/pre-aceptar` se conserva por compatibilidad y delega en lo anterior (lado comprador = elegir/retirar, lado empresa = confirmar/declinar).
- `GET /importacion/conexion/{cotizacion_id}`: «Te atiende», WhatsApp, correo y **Cuenta Registrada** (número descifrado) para el comprador; nombre, WhatsApp y correo del comprador para la importadora. 403 antes de la Conexión.
- **Cuenta Registrada:** `PUT /importacion/mi-empresa/cuenta-registrada` (cuenta dueña; número cifrado con `utils/cifrado`, certificación bancaria). Cambiarla la deja sin verificar hasta que el equipo la verifique (`POST /importacion/admin/empresas/{id}/cuenta-registrada/verificar`).
- **Chat:** solo existe desde la Conexión. `POST /chat/iniciar` responde 409 antes; reclamar y negociar ya no lo abren. Un mensaje que habla de cambiar la cuenta bancaria con un número queda con `metadata.advertencia_cuenta = true` y el chat muestra el aviso «un cambio de cuenta nunca se hace por chat; paga solo a la Cuenta Registrada».

## Operación

`GET /importacion/operaciones/{id}` devuelve todo en pesos (subtotal, IVA, total, unitario «+ IVA» y «con IVA»), hitos, soportes, línea de etapas, la siguiente etapa y lo que le falta. Código visible «OP-XXXXXXXX» (nunca «orden» ni «ORD»).

| Etapa | Soporte obligatorio |
|---|---|
| Anticipo pagado | Orden al proveedor (sin precios) + primer pago confirmado |
| En producción | Fotos o video |
| En tránsito | BL o guía aérea + lista de empaque (habilita el pago «al embarcar» y avisa al comprador) |
| En aduana | Declaración de importación con levante |
| En bodega / En ruta | Aviso de arribo o despacho (habilita «contra entrega») |
| Entregado | Acta firmada + fotos (se pide la calificación) |
| Cerrada | Factura electrónica por el total + todos los pagos confirmados |

- Soportes: `POST /importacion/operaciones/{id}/soportes` (importadora). Una Operación de una propuesta anterior (sin pagos por etapas) recibe además en el chat la «Solicitud de pago» única en pesos. Etapas: `PUT /ordenes/{id}/estado` responde 409 con lo que falta (las Operaciones antiguas siguen con sus reglas de pago único).
- Pagos: la importadora registra con comprobante (`…/hitos/{hito}/registrar`); el comprador confirma u observa (`…/hitos/{hito}/confirmar`). Un pago parcial se lee «Anticipo confirmado», no «Pago confirmado».
- Archivos: comprobantes, soportes y la cotización del proveedor solo los descargan las partes y el equipo (`importacion/router.puede_ver_archivo` en `GET /documentos/archivos/{id}/descargar`).

## Comisión (Mi cuenta con Zarpi)

- **Marginal por tramos** sobre el Valor Base (subtotal sin IVA de la versión aceptada). Tramos por defecto (Anexo 1.3): 5 % hasta $20.000.000, 3 % hasta $100.000.000, 2 % sobre eso.
- **Editable a mano** por el admin (`GET/PUT /importacion/admin/comision/configuracion`): tramos o un % único, IVA, nota. Accesos rápidos (Anexo 1.3, 3 % plano, 5 % plano) solo llenan el editor. Simulador `POST /importacion/admin/comision/simular`. Cada cambio guarda quién, cuándo y nota (`cambios_config_comision`). La comisión de una Operación se calcula con la configuración vigente al causarse y queda fija.
- **Fracciones** en la proporción de cada pago del comprador; cada una pasa a «por pagar» cuando el comprador confirma ese pago y vence 2 días hábiles después.
- **Estados:** pendiente · vencida (bloquea confirmar nuevas Conexiones) · en revisión (objeción con soporte, 5 días hábiles) · pagada.
- Importadora: `GET /importacion/mi-cuenta`, `POST /importacion/comisiones/{id}/objetar`. Equipo: `GET /importacion/admin/comisiones`, `POST …/fracciones/{id}/pagada` (solo fracciones «por pagar»; 409 en las demás), `POST …/comisiones/{id}/resolver`. El comprador nunca la ve.
- Ejemplo del documento: base $24.405.000 → $1.000.000 + $132.150 = **$1.132.150 + IVA**, fracciones $339.645 / $452.860 / $339.645.

## Endpoints (`/importacion`)

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| GET | `/parametros` | sesión | Lugares de recepción, cupos, plazos, interruptores y opciones del formulario |
| GET | `/mis-solicitudes` | comprador | Sus solicitudes con estado público, cupos y plazos |
| GET | `/solicitudes/{id}` | partes, equipo | Detalle; para la importadora, comprador anónimo y `estado_para_mi` |
| PUT | `/solicitudes/{id}` | comprador | Completa una devuelta y la reenvía |
| GET | `/solicitudes/{id}/propuestas` | partes, equipo | En orden de llegada; la importadora solo ve la suya |
| GET | `/propuestas/{id}` · `/propuestas/{id}/versiones` | partes, equipo | Propuesta completa y sus versiones |
| POST | `/propuestas/{id}/elegir` · `/solicitudes/{id}/retirar-eleccion` | comprador | Elegir / retirar |
| POST | `/propuestas/{id}/preguntas` | comprador | Pregunta sobre una propuesta |
| POST | `/preguntas/{id}/responder` | comprador / importadora | Responde aclaración o pregunta |
| GET | `/por-cotizar` | importadora, asesor | Lista por plazo con contadores |
| POST | `/solicitudes/{id}/aclaraciones` | importadora, asesor | Pedir aclaración |
| GET | `/solicitudes/{id}/formulario-propuesta` | importadora, asesor | Valores iniciales (de «Mi empresa»), cupo y si puede enviar |
| POST | `/solicitudes/{id}/propuesta` | importadora (asesor: borrador) | Guardar o enviar |
| GET | `/te-eligieron` | importadora | Elecciones por confirmar |
| POST | `/propuestas/{id}/confirmar` · `/propuestas/{id}/declinar` | cuenta dueña | Conexión / no puedo cumplirla |
| GET | `/conexion/{cotizacion_id}` | partes, equipo | Contactos y Cuenta Registrada |
| GET/PUT | `/mi-empresa/cuenta-registrada` | importadora / dueña | Cuenta Registrada |
| GET | `/operaciones/{id}` | partes, equipo | Operación |
| POST | `/operaciones/{id}/soportes` | importadora | Subir soporte |
| POST | `/operaciones/{id}/hitos/{hito}/registrar` · `/confirmar` | importadora · comprador | Pagos por etapas |
| GET | `/mi-cuenta` · POST `/comisiones/{id}/objetar` | cuenta dueña | Comisión |
| GET | `/admin/revision` | admin, soporte | Cola Z1 con «Por revisar» y «Por vencer» |
| POST | `/admin/solicitudes/{id}/publicar` · `/devolver` · `/rechazar` | admin, soporte | Revisión |
| GET | `/admin/solicitudes/{id}/historial` | admin, soporte | Quién hizo qué y cuándo |
| GET/PUT | `/admin/parametros` | admin | Parámetros |
| GET/PUT | `/admin/comision/configuracion` · POST `/admin/comision/simular` | admin | Porcentajes de comisión |
| GET | `/admin/comisiones` · POST `…/fracciones/{id}/pagada` · `…/comisiones/{id}/resolver` | equipo / admin | Seguimiento de comisiones |
| POST | `/admin/empresas/{id}/cuenta-registrada/verificar` | admin, soporte | Verifica la Cuenta Registrada |

## Pantallas (frontend)

| Paso | Pantalla | Ruta |
|---|---|---|
| 1 | C1 Nueva solicitud | `/solicitudes/nueva` (dirigida: `/solicitudes/nueva/{importadora}`) |
| 2 | Z1 Solicitudes por revisar | `/admin/importacion/revision` |
| 3 | I1 Por cotizar · I2 Detalle | `/empresa/solicitudes` · `/empresa/solicitudes/{id}` |
| 4 | I3 Nueva propuesta | `/empresa/propuesta/{id}` |
| 5–7 | C0 Mis solicitudes · C2/C3/C5 Solicitud | `/solicitudes` · `/solicitudes/{id}` |
| 6 | C4 Propuesta completa | `/propuestas/{id}` |
| 8 | I4 Te eligieron | `/empresa/te-eligieron` |
| 9 | C6 Conexión | `/conexion/{solicitud}` |
| 10 | O1 Operación | `/operaciones/{id}` (la lista «Operaciones» abre aquí las nuevas) |
| 11 | I5 Mi cuenta con Zarpi | `/empresa/mi-cuenta` |
| — | Comisión y Parámetros (admin) | `/admin/importacion/comision` · `/admin/importacion/parametros` |

El comprador entra a «Mis solicitudes»; la importadora y su asesor, a «Por cotizar». El menú de la importadora ya no tiene «Asesores» (el equipo se administra desde «Mi empresa»).

## Datos de prueba

`scripts/seed_importacion_demo.py` (después de `seed_usuarios_prueba.py`) deja una solicitud en revisión con un teléfono, una abierta con cupo libre y la Operación del ejemplo del documento con el anticipo confirmado y la comisión de $1.132.150 + IVA.

## Pruebas

`tests/test_importacion_utilidades.py` (días hábiles, festivos, filtro de contacto) y `tests/test_importacion_flujo.py` (cada «Listo cuando» del documento).
