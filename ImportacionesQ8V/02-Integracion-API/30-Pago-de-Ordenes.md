# Pago de la orden (cliente → empresa importadora)

Cuando las dos partes aceptan la propuesta se genera la orden, pero todavía no está pagada. La plataforma no recibe ese dinero: solo guarda los comprobantes, los hitos acordados y sus soportes, y avisa a las dos partes.

## Flujo

1. **La orden nace como «Anticipo pendiente» (ORD-XXXXXXXX).**
   - El valor guardado es `cotizacion_aceptada`. No se renombró para no romper los eventos, las métricas ni las órdenes que ya existen.
   - Se crea la **carpeta de pagos de la operación** en la gestión documental del cliente: `Pagos / Operaciones / ORD-XXXXXXXX · <producto>`. Si la orden es anterior a este módulo, la carpeta se crea la primera vez que el cliente abre el pago.
   - **ORD → OP (desde 2026-12-08).** ORD es la orden aceptada por las dos partes. Pasa a operación, **OP-XXXXXXXX con el mismo número**, cuando la empresa confirma el anticipo o, con los pagos apagados, cuando marca la primera etapa. Se guarda en `ordenes.operacion_desde` (`20261208_0060`, que pasa a OP las órdenes que ya salieron de «Orden generada» o tenían un pago confirmado) y la carpeta de pagos se renombra a `OP-…`, sin crear otra. `OrdenResponse`, `GET /ordenes/{id}/pagos` y los hilos del chat (`orden_codigo`) traen el código; el front ya no lo arma.
   - El mensaje del chat y el aviso al cliente le piden pagar y subir el comprobante en la sección «Pago» de la operación.
2. **El cliente envía el comprobante del hito habilitado.**
   - Sube el archivo (imagen o PDF) a esa carpeta con la subida normal.
   - Lo envía con `POST /ordenes/{id}/pagos`, indicando el hito y el monto acordado.
   - Los administradores y quien lleva la operación reciben el aviso, y queda constancia en el chat.
   - Solo se acepta el monto exacto de ese hito. Mientras haya un comprobante por confirmar, no se puede enviar otro.
3. **La empresa lo revisa.** Pueden revisarlo los administradores y quien tiene el rol de operaciones, los mismos que mueven el estado ([[Permisos-del-Equipo]]).
   - **Confirmar:** el pago queda confirmado y se avisa al cliente.
   - **Rechazar con motivo:** el cliente recibe el motivo y puede enviar otro comprobante.
4. **Etapas y soportes.** La empresa adjunta un archivo de respaldo para la siguiente etapa en la sección «Pago». En órdenes del nuevo flujo, cada transición exige el soporte de destino y que estén confirmados los hitos que vencen en la etapa actual. Sin alguna condición, `PUT /ordenes/{id}/estado` responde **409**.

5. **Entregado · por facturar.** «Entregado» no es el final: la operación sigue activa hasta que se cierra con su factura. Todo lo que cuenta entregadas (comparador, tiers, panel, reseñas, perfil del cotizante) cuenta también `cerrada` (`ESTADOS_ENTREGADOS`); las listas de activas excluyen solo `cerrada`.

6. **Recibido del comprador (desde 2026-12-10, revisión del 9 dic, punto 51).** Al marcar «Entregado» queda `entregado_en` y el comprador recibe «¿Recibiste tu pedido completo?» con la fecha límite. Tiene `importacion.dias_confirmar_recibido` días hábiles (5 por defecto, [[33-Parametros-de-Importacion]]) para:
   - **confirmar** (`POST /ordenes/{id}/recibido`): queda `recibido_confirmado_en`; la empresa recibe «Pedido recibido»;
   - **reportar una novedad** (`POST /ordenes/{id}/novedad`, `{motivo}` de 10 a 1000 caracteres): abre una disputa ([[10-Disputas]]), la empresa recibe «Novedad en la entrega» y el plazo se detiene mientras siga abierta. Resuelta, vuelve a contar desde el reporte.
   Sin respuesta, la pasada periódica de plazos (`main._vencer_plazos_periodicamente`, cada minuto) lo confirma solo (`recibido_automatico = true`) y le avisa al comprador.
   **Valoración:** `/resenas/pendientes` y `POST /resenas` exigen el recibido confirmado (o la operación cerrada); antes se habilitaban desde «En bodega».
   Columnas nuevas en `ordenes` (`20261210_0065`): `entregado_en`, `recibido_confirmado_en`, `recibido_automatico`, `novedad_recepcion`, `novedad_reportada_en`. Las cerradas quedan con el recibido en su fecha de cierre.

7. **Factura y cierre (desde 2026-12-15; `services/factura_orden.py`).** Reemplaza el cierre automático. Con el recibido confirmado, un **administrador** de la importadora:
   1. adjunta la factura (`POST /ordenes/{id}/factura`): solo se guarda. El comprador no la ve ni recibe aviso, y se puede cambiar o quitar (`DELETE`);
   2. escribe número, valor y fecha de emisión, los revisa y confirma (`POST /ordenes/{id}/cerrar`).

   El cierre valida número (1 a 30 caracteres), fecha entre la creación de la operación y hoy (hora de Colombia) y valor igual al total con IVA. Se acepta $1 de diferencia por el redondeo del IVA; en las operaciones en USD, sin total en pesos, el valor se guarda sin comparar. La fila de la orden se bloquea: dos peticiones seguidas cierran y avisan una sola vez.
   - El comprador recibe un aviso, «Tu operación OP-… se cerró», con número y valor, y desde ahí ve y descarga la factura.
   - `POST /soportes` y `PUT /estado` con `cerrada` responden **409**.
   - El archivo es PDF o XML de hasta 10 MB, subido con `origen=factura-operacion` (carpeta «Facturas de operaciones»). El XML solo se acepta con ese origen y siempre se descarga. Una factura en uso no se borra desde Documentos (`409`).
   - Tabla `facturas_orden` (una por orden) y columnas `ordenes.cerrada_en` y `cerrada_por` (`20261215_0070`). La migración copia las facturas que estaban como soporte de la etapa `cerrada`; si la operación seguía abierta, el administrador completa los datos.

**Solicitud de pago al crear la orden (punto 42).** El mensaje del chat y el aviso «Orden generada: anticipo pendiente» piden el monto de la **primera etapa de pago** («realiza el pago del anticipo (50 %) de $12.466.440 COP»), no el total, y recuerdan pagar solo a la Cuenta Registrada (`pagos_orden.texto_primer_pago`). Sin calendario de pagos (flujo anterior), piden el total acordado.

**Etapas del documento.** `GET /ordenes/{id}/pagos` y `OrdenResponse` traen `etapa`: Anticipo pendiente, Anticipo pagado, En producción, En tránsito, En aduana, En bodega / En ruta, Entregado · por facturar y Cerrada. El resumen trae además `requiere_factura`.

**Valor acordado (O1, desde 2026-12-08).** `GET /ordenes/{id}/pagos` trae `valor`: `{subtotal_cop, iva_cop, total_cop, unitario_sin_iva_cop, unitario_con_iva_cop}`, sacado de la propuesta aceptada (`null` en las de formato anterior). La sección «Pago» muestra el total con IVA, subtotal + IVA y el precio por unidad «+ IVA» y «con IVA».

**Cuenta Registrada (desde 2026-12-08).** Es la cuenta bancaria de la empresa donde el comprador debe pagar. La empresa la declara junto a la certificación bancaria del expediente; el número se guarda cifrado (`utils/cifrado.py`) y solo se muestran los últimos dígitos fuera de la operación. Tabla `cuentas_registradas` (`20261208_0064`).

**Sin Cuenta Registrada no se paga (punto 43, 2026-12-10).** Mientras la empresa no la registre, `GET /ordenes/{id}/pagos` devuelve `puede_subir: false` (el comprador solo ve el aviso «No pagues…») y `POST /ordenes/{id}/pagos` responde `409`.

**Un solo estado de pagos (punto 49, 2026-12-10).** `GET /ordenes/{id}/pagos` trae `estado_pago: {clave, texto}` (`pagos_orden.estado_pago`): `pendiente` («Anticipo pendiente», con el nombre del primer hito), `en_revision` («Comprobante en revisión»), `parcial` («Anticipo pagado · Saldo pendiente»), `completo` («Pago completo») u `opcional` («Pago opcional», pagos apagados y sin hitos). Lo usan el chip de «Pago» y la nota del chat al confirmar un pago. La nota y el aviso del cambio de etapa leen la etapa anterior con `etiqueta_etapa` (ya no dicen «anticipo pendiente» con el anticipo pagado), y los avisos de comprobante ya no dicen «pasarla a producción».

**Pago recibido, registrado por la importadora (2026-12-16).** `POST /ordenes/{id}/pagos/recibidos` (administrador u operaciones; mismo body que el del comprador) sube el comprobante y lo deja confirmado, con su comisión y su aviso al comprador. El resumen trae `empresa`, `puede_registrar` y, en cada comprobante, `registrado_por_empresa`.

**Saldo pendiente (2026-12-16).** «Pago completo» sale de los números: con saldo, `estado_pago` es `{clave: "saldo", texto: "Saldo pendiente"}`. En operaciones sin calendario con un pago parcial ya confirmado, el saldo se puede pagar (monto libre hasta el saldo; `monto_hito_disponible_cop` va en `null`) hasta el cierre. `FacturaOperacion` trae `saldo_pendiente_cop` para la empresa, y la ventana de cierre avisa «Queda un saldo de $X sin confirmar.» con «Revisar pagos» y «Cerrar igual»: no impide cerrar.

**Confirmaciones (punto 41, 2026-12-10). Elegir propuesta (cuando es la única), retirar la elección, «Confirmar y crear operación», «Marcar «etapa»» (operación y chat) y «Confirmar pago recibido» piden confirmar en una ventana corta (`shared/ui/ConfirmDialog.tsx`, `useConfirmacion`; textos en `ordenes/confirmaciones.ts`).

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| GET | `/importadores/cuenta-registrada` | Cuenta dueña de la importadora | Su cuenta, completa, o `null` |
| PUT | `/importadores/cuenta-registrada` | Cuenta dueña de la importadora | Body: `{banco, tipo_cuenta: "ahorros" \| "corriente", titular, numero_cuenta}` (6 a 20 dígitos, si no `422`). Guardar lo mismo no cambia nada; cualquier cambio quita la verificación y deja el evento `cuenta_registrada_cambiada` con los últimos dígitos |
| PUT | `/admin/importadores/{id}/cuenta-registrada/verificar` | Admin | La marca verificada (`verificada_por`, `verificada_en`) y deja el evento `cuenta_registrada_verificada` |

- Aprobar el alta (`decidir_alta` con «aprobar») verifica la cuenta si aún no lo está. Desde el 2026-12-16 **es obligatoria**, igual que el NIT: sin alguno de los dos, enviar, aprobar o verificar responde con lo que falta.
- `GET /admin/altas-importadoras` y la reverificación traen `cuenta_registrada` para cotejarla con la certificación.
- `GET /ordenes/{id}/pagos` trae `cuenta_registrada` completa: solo llegan a ese endpoint las partes de la operación, ya conectadas. El front la muestra antes de los hitos: «Paga solo a esta cuenta», o un aviso si la empresa no la ha registrado.
- Front: `apps/importaciones/features/importador/CuentaRegistrada.tsx` (expediente de la empresa, pago del comprador y revisión del admin).

**Orden cancelada por recreación (desde 2026-12-08).** Si el admin aprueba la recreación de la solicitud (`PUT /admin/recreaciones/{id}/resolver` con `aprobado: true`), la orden pasa a `cancelada` (fuera de la secuencia de etapas: no se llega avanzando ni se sale de ella), con su historial y su evento. Las fracciones de comisión **sin pagar** pasan a `anulada` (eventos `fraccion_anulada` y `comision_anulada`) y ya no cuentan como deuda vencida; las pagadas quedan como están. Las listas y conteos de activas excluyen `cancelada`.

**Pagos opcionales (módulo `pagos_importaciones`, desde 2026-12-08).** Encendido es lo de arriba. Apagado, el pago es opcional: el cliente puede seguir subiendo comprobantes y la empresa confirmándolos, pero ningún hito sin confirmar frena la etapa (el soporte de etapa sí sigue siendo obligatorio). `GET /ordenes/{id}/pagos` trae `pagos_obligatorios`, y la sección «Pago» lo muestra como «Pago opcional».

## Calendario por propuesta

- La importadora puede declarar etapas, porcentajes y condición por propuesta; no hay porcentajes predeterminados.
- Los porcentajes deben sumar 100 %, iniciar con la aceptación de la operación y seguir el orden de los estados existentes. El servidor congela los montos en COP al crear la orden y ajusta el último hito por redondeo para que la suma coincida exactamente con el total.
- Si la propuesta no declara etapas, se conserva el pago total antes de producción. Órdenes anteriores mantienen su comportamiento y sus comprobantes no se reescriben.
- Las etapas se liberan al alcanzar el estado indicado. Para órdenes nuevas, soportes requeridos: producción, tránsito, aduana/nacionalización, bodega local y entrega.
- La migración `20261204_0053` agrega las tablas de hitos y soportes, deja opcional el vínculo de los comprobantes históricos y marca el flujo nuevo solo en las órdenes creadas desde su activación.
- **Factura para cerrar (decisión del dueño, 2026-12-08):** la operación no se cierra sin la factura electrónica de la empresa. Zarpi no la emite: solo exige el archivo y lo comparte con el comprador. Los demás documentos de declaración o certificación siguen pendientes de F y de la revisión legal.

## Endpoints

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| GET | `/ordenes/{id}/pagos` | Cliente, empresa (administrador, operaciones o lectura) y admin | Devuelve total, pagado, saldo, `hitos_pago[]`, `soportes[]`, permisos y si se puede avanzar. Al cliente le devuelve también `carpeta_id` |
| POST | `/ordenes/{id}/pagos` | Cliente | Body: `{archivo_id, hito_pago_id?, monto_cop?, nota?}`. El archivo debe ser suyo y una imagen o PDF. Para un hito, el monto debe coincidir exactamente con el acordado |
| POST | `/ordenes/{id}/pagos/{comprobante_id}/confirmar` | Administrador u operaciones | Confirma el pago |
| POST | `/ordenes/{id}/pagos/{comprobante_id}/rechazar` | Administrador u operaciones | Body: `{motivo}` (5 a 300 caracteres) |
| POST | `/ordenes/{id}/soportes` | Administrador u operaciones | Body: `{archivo_id, estado}`; adjunta un archivo propio para la siguiente etapa. |
| POST | `/ordenes/{id}/recibido` | Comprador de la operación | Confirma que recibió el pedido completo (solo en «Entregado») |
| POST | `/ordenes/{id}/factura` | Administrador | Body: `{archivo_id}`. Guarda o cambia la factura, sin cerrar. Devuelve la operación |
| DELETE | `/ordenes/{id}/factura` | Administrador | Quita la factura antes de cerrar |
| POST | `/ordenes/{id}/cerrar` | Administrador | Body: `{numero, valor_cop, fecha_emision}`. Valida y cierra; repetirlo no hace nada |
| POST | `/ordenes/{id}/novedad` | Comprador de la operación | Body: `{motivo}`. Reporta una novedad en la entrega y abre una disputa |

- **Tarjeta de la factura:** `GET /ordenes/{id}` trae `factura` (archivo, número, valor, fecha, `total_operacion_cop`, `fecha_minima`, `puede_cerrar`), `cerrada_en` y `cerrada_por`. El comprador recibe `factura` solo con la operación cerrada, sin nombres del equipo; el cotizador no la ve.
- **Descarga del comprobante:** el archivo se descarga por `/documentos/archivos/{id}/descargar`. Pueden bajarlo el cliente, la empresa de la orden y el admin.
- **Tablas:** `comprobantes_pago_orden` (`20261018_0044`), `hitos_pago_orden` y `soportes_etapa_orden` (`20261204_0053`).

## Comisión de Zarpi (solo importadora y administración)

La comisión se calcula sobre el subtotal acordado antes de IVA con tasas marginales por tramos. Por defecto rigen los del Anexo 1.3: 5 % sobre los primeros COP 20 millones, 3 % sobre la parte entre COP 20 y 100 millones y 2 % sobre el excedente. La comisión se registra con la Conexión aceptada, pero cada fracción se vuelve cobrable al confirmarse el recaudo asociado y vence a los dos días hábiles siguientes.

**Fracción por etapa con los pagos apagados (decisión del 8 dic 2026).** Para que la comisión no dependa de un comprobante opcional, al dejar una etapa (`PUT /ordenes/{id}/estado`) se causa la fracción de cada hito cuya condición ya se cumplió y que no tiene comprobante confirmado, por el valor acordado del hito y con vencimiento a 2 días hábiles por defecto (`dias_pagar_fraccion`, [[33-Parametros-de-Importacion]]; `comisiones.causar_fracciones_por_etapa`). Si después confirman su comprobante, no se causa otra vez. Sin calendario de hitos, la comisión completa se causa al dejar «Orden generada». La fracción gana `hito_pago_id` (único: un hito causa una sola fracción) y `etapa`, y `comprobante_id` pasa a ser opcional (`20261208_0059`). Cada fracción es la parte que corresponde al recaudo acumulado menos lo ya causado, así la suma cierra con la comisión total. En Comisiones aparece como «Pago acordado (sin comprobante)». El último hito (contra entrega) se causa al dejar «Entregado», es decir, al cerrar con la factura.

**Configuración editable (desde 2026-12-08).** El admin cambia a mano los tramos (tope en COP y porcentaje de cada uno; el último no lleva tope) y el IVA de referencia desde Admin › Comisiones › «Porcentaje de comisión». Los accesos rápidos solo llenan el formulario: Anexo 1.3, 3 % plano y 5 % plano. Nada se aplica hasta «Guardar». El simulador calcula una comisión de ejemplo con lo que hay en pantalla, sin guardar. Cada comisión guarda en `calculo_detalle` e `iva_porcentaje` los tramos e IVA con que se causó, así que un cambio solo afecta las operaciones que se confirmen después. Cada cambio queda en `cambios_config_comision` con autor, fecha, valor anterior y nota (`20261208_0058`). Los valores viven en `configuracion_plataforma` (`comisiones.tramos`, `comisiones.iva_pct`). El interruptor «Comisiones Zarpi gratis» de Módulos sigue mandando: encendido, no se causan comisiones nuevas.

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| GET | `/comisiones/admin/configuracion` | Admin | Tramos e IVA vigentes, valores por defecto, accesos rápidos, si la gratuidad está encendida e historial de cambios |
| PUT | `/comisiones/admin/configuracion` | Admin | Body: `{tramos: [{hasta_cop, tasa_pct}], iva_pct, nota?}`. Topes enteros y crecientes, último sin tope, tasas de 0 a 50 %, IVA de 0 a 30 %; si no, `400`/`422` |
| POST | `/comisiones/admin/simular` | Admin | Body: `{subtotal_cop, tramos?, iva_pct?}`. Devuelve base, detalle por tramo, IVA y total sin guardar nada |

| Método | Ruta | Quién | Qué hace |
|---|---|---|---|
| GET | `/comisiones/mi-cuenta` | Cuenta dueña de la importadora | Devuelve sus operaciones, cálculo por tramos, IVA de referencia, fracciones, vencimientos, objeciones y estado |
| POST | `/comisiones/fracciones/{fraccion_id}/objeciones` | Cuenta dueña de la importadora | Body: `{motivo, archivo_id}`; el soporte debe pertenecer a la cuenta |
| GET | `/comisiones/admin` | Admin | Consulta la misma información de todas las importadoras |
| POST | `/comisiones/admin/fracciones/{fraccion_id}/pago` | Admin | Registra el pago de una fracción y su referencia opcional |
| POST | `/comisiones/admin/objeciones/{objecion_id}/resolver` | Admin | Body: `{resolucion}`; deja constancia de la revisión |
| GET | `/comisiones/cuenta-pago` | Cuentas de una importadora y admin | `{cuenta}`: la cuenta de Zarpi para pagar la comisión (`null` sin configurar) |
| PUT | `/comisiones/admin/cuenta-pago` | Admin | Body: `{banco, tipo_cuenta, titular, numero_cuenta, nit?, instrucciones?, link_epayco?}` (el link, solo `https` y de ePayco). Se guarda en `configuracion_plataforma` (`comisiones.cuenta_pago`) |
| POST | `/comisiones/fracciones/{fraccion_id}/comprobante` | Cuenta dueña de la importadora | Body: `{archivo_id}`. Deja el evento `comprobante_enviado` y avisa al admin; devuelve la referencia |
| GET | `/comisiones/aviso` | Administrador de la importadora | `{aviso}`: comisión vencida o por vencer (`vencida`, `cantidad`, `total_cop`, `vence_en`), o `null`. Alimenta el aviso del Dashboard |

**Comisión vencida (2026-12-16).** Al confirmar una elección con una comisión vencida, el `409` trae en `detail` un objeto con `codigo`, `message`, `total_cop` y `vence_en`; la ventana «No podemos crear la operación todavía» lo muestra con «Ir a Mi cuenta con Zarpi» (`features/propuestas/useConfirmarPropuesta.ts`). «Registrar pago» en el admin pide confirmar con la referencia y el monto.

**Cómo pagarle a Zarpi (punto 28, 2026-12-10). «Mi cuenta con Zarpi» muestra «Cómo pagar tu comisión» con la cuenta de Zarpi y, en cada fracción pendiente, el valor, la referencia `COM-XXXXXXXX` (`comisiones.referencia_fraccion`) y «Enviar comprobante». Cada fracción del listado trae `referencia` y `comprobante_enviado` (el último, sacado de `eventos_comision`); el admin lo abre desde Comisiones antes de «Registrar pago». No hay tabla nueva.

- No se incluye comisión en pantallas ni respuestas del comprador. Las cuotas de vinculación o mensualidad no bloquean la Conexión; solo una fracción de comisión vencida e impaga puede bloquear nuevas Conexiones de la importadora.
- El 19 % se presenta como tarifa de referencia. La factura fiscal y el tratamiento final del IVA siguen condicionados a revisión jurídica; este flujo no emite facturas. Los documentos compartidos no publican información de la comisión al comprador.
- **Tablas:** `comisiones_ordenes`, `fracciones_comision`, `objeciones_comision` y `eventos_comision` (`20261205_0054`).

## Frontend

- `features/ordenes/PagoOrden.tsx` es la tarjeta «Pago de la orden» del detalle de la operación. Muestra:
  - el valor acordado;
  - el total aceptado, cuánto se ha pagado, el saldo y el estado de cada hito;
  - el formulario del cliente;
  - la lista de comprobantes, con «Confirmar pago recibido» y «No llegó / rechazar» para la empresa.
- los soportes asociados a las etapas y una única entrada al chat desde la cabecera de la operación.
- En las órdenes nuevas, el botón de avance queda deshabilitado hasta que se confirme el pago correspondiente y se adjunte el soporte requerido.
- Muestra la referencia (ORD u OP) y la etapa. El cierre va aparte. En el chat, el botón del cierre lleva a la página de la operación, y los adjuntos sueltos del chat quedan como «Documento» (tipo `otro`), no como factura.
- **Factura de la operación** (`ordenes/FacturaOperacion.tsx`): aparece con el recibido confirmado. Adjuntar, «Revisar y cerrar» y ventana «¿Cierras la operación?» («Volver» / «Sí, cerrar»). Cerrada, dice cuándo y, a la empresa, quién; el comprador ve además «Valora a la importadora». `ordenes/EstadoOperacion.tsx` pone el mismo nombre de etapa en la lista y el detalle.
- **Recepción** (`ordenes/RecepcionOperacion.tsx`): el comprador ve «Entregado · ¿lo recibiste bien?», la fecha límite y los botones «Sí, lo recibí completo» (con confirmación) y «Reportar una novedad»; la empresa ve si espera al comprador, si hay una novedad abierta o si ya está recibido.
- **Vista de la importadora** (`OrderDetailScreen` con `esCliente` falso; antes la empresa veía la pantalla del comprador): cabecera y columna con el **Cliente** (`OrdenResponse.cliente`: nombre, negocio, ciudad, correo, teléfono y WhatsApp, visibles desde la Conexión), «Pagos del cliente», su propia Cuenta Registrada en lugar del aviso «No pagues», el siguiente paso con «Marcar …» y, en el cierre, qué falta (`recepcion.falta_para_cerrar`). El «Resumen comercial» ya no muestra Incoterm ni puertos «N/D».
- La línea de tiempo (`ordenes/constants.tsx`) sigue las etapas del documento: Solicitud publicada, Propuestas recibidas, Elegida por confirmar, Conectada · anticipo, En producción, En tránsito, En aduana, En bodega / En ruta, Entregado · por facturar y Cerrada.
- **Servicio:** `services/pagosOrden.service.ts`.
- La cuenta de comisiones de la importadora está en `pages/importer/ComisionesImportadora.tsx`; la revisión administrativa, en `pages/admin/ComisionesAdminTab.tsx`.
