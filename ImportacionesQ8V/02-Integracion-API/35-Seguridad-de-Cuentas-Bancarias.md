# Seguridad al cambiar una cuenta bancaria

Punto 2 del Bloque 1 (17 dic 2026). Ninguna cuenta adonde llega plata cambia con un solo clic.

## Cuenta de la importadora

1. Un **Administrador** de la empresa escribe los datos en Expediente › Cuentas inscritas
   (`/empresa/expediente/cuentas/nueva`): banco de la lista, número dos veces, titular con el mismo NIT del expediente y
   certificación en PDF de menos de 30 días.
2. Llega un código de 6 dígitos al correo y, si hay WhatsApp configurado, al celular. Vale 10 minutos y solo para esos
   datos. A los 5 intentos fallidos el cambio se frena 1 hora (HTTP 423) y se avisa a los administradores. Pedir otro
   código no devuelve intentos.
3. Queda **Por verificar**. El comprador sigue viendo la anterior.
4. Todos los administradores reciben el aviso con «No fui yo, detener el cambio» (`/cuenta/detener?token=…`, 7 días, sin
   iniciar sesión). Detenerlo congela la cuenta nueva, recupera la anterior si ya se había aprobado y avisa a Zarpi.
5. Zarpi la compara en Admin › Gestión › Cuentas por verificar (`/admin/empresas/cuentas`) y aprueba o rechaza con motivo.

Estados: `por_verificar`, `verificada`, `rechazada`, `reemplazada`, `detenida`. Puede haber varias verificadas; una es la
principal. Al crear la operación se elige cuál usar (si hay más de una) y la operación la conserva hasta el final en
`ordenes.cuenta_id`. El comprador solo ve cuentas verificadas: sin una, no puede subir comprobantes.
Si una operación en curso no tiene cuenta, o la suya no se aprobó, al cambiar la principal queda fija la que el comprador
ya estaba viendo (`_fijar_operaciones`).

| Ruta | Quién |
|---|---|
| `GET /importadores/cuentas` | Administrador: cuentas, historial y bancos. Solo los últimos 4 dígitos |
| `POST /importadores/cuentas/codigo`, `POST /importadores/cuentas` | Administrador: pedir el código e inscribir |
| `PUT /importadores/cuentas/{id}/principal` | Administrador |
| `POST /importadores/cuentas/detener/consultar`, `POST /importadores/cuentas/detener` | Pública, con el token del correo |
| `GET /admin/cuentas-bancarias?estado=`, `POST …/{id}/aprobar`, `POST …/{id}/rechazar` | Admin |
| `GET /admin/importadores/{id}/historial-cuentas` | Admin |

`PUT /importadores/cuenta-registrada` ya no existe. Aprobar el alta de la empresa aprueba también la cuenta que tenía por
verificar.

## Cuenta de Zarpi para comisiones

Admin › Cobros y planes › Comisiones. Pide contraseña, código y nota, y empieza a regir **24 horas** después. Cualquier
administrador la puede cancelar antes. Rutas: `GET|PUT /comisiones/admin/cuenta-pago`, `POST …/codigo`,
`DELETE …/pendiente`. Vive en `configuracion_plataforma` con el número cifrado (`services/cuenta_zarpi.py`).

## Historial y chat

- `historial_cuentas` guarda quién, cuándo, IP y navegador, cuenta anterior y nueva enmascaradas y la nota. El modelo
  rechaza editar o borrar filas.
- Los mensajes no tienen rutas de edición ni de borrado. Tampoco se borran los adjuntos del chat ni las certificaciones
  (`documental_service.exigir_borrable`).
- Un mensaje con un número de 9 a 20 dígitos muestra el aviso con el enlace a la cuenta verificada
  (`utils/contacto_prohibido.py`). No cuentan los precios ni las cantidades con unidad.

Código: `services/cuenta_registrada.py`, `services/cuenta_zarpi.py`, `services/codigo_seguridad.py`,
`services/historial_cuentas.py`. Migración `20261220_0076`: las cuentas que ya estaban verificadas siguen igual; las que no,
quedan por verificar y dejan de verse hasta aprobarlas.

Pruebas: `tests/test_cuenta_registrada.py`, `tests/test_comisiones.py`.
