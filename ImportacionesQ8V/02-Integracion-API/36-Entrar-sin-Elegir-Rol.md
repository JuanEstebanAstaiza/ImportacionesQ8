# Entrar sin elegir rol

Punto 3 del Bloque 1 (17 dic 2026). Una sola puerta con el correo: el rol sale de la cuenta.

## Pantallas

| Ruta | Pantalla |
|---|---|
| `/entrar` | Correo, «Continuar con Google» y los dos botones de empresa. `/login` y `/registro` abren esta misma |
| `/entrar/codigo` | Código de 6 números: entrar sin contraseña, equipo nuevo o activar la cuenta |
| `/crear-cuenta` | Nombre, apellido, celular y contraseña; con Google, sin contraseña |
| `/elegir-perfil` | Solo si el correo tiene dos perfiles y no se recordó la elección |
| `/empresas` | Soy importadora · Tengo inventario (Maquila, solo con su módulo visible). `/empresas/<id>` sigue siendo el perfil de una importadora |
| `/empresas/registro`, `/empresas/vender-lotes` | Registro de empresa ya elegido |

Al entrar: comprador a Solicitudes, importadora al Dashboard, quien se registró para vender lotes (`vende_lotes`) a Mis
lotes, el equipo a su panel. `?volver=` gana: lo ponen los enlaces a algo concreto, Tendencias, el reto, Liquidaciones y Maquilas (cada rol cae en su inicio de ese módulo), y
solo se aceptan direcciones de la propia app.

## Dos perfiles en un correo

Son **dos filas de `usuarios`** con el mismo correo y la misma contraseña, una por `perfil` (`comprador` o `empresa`, sale
del rol). El índice único es `(email, perfil)`. Así cada perfil conserva sus solicitudes, permisos y avisos.

- Se crean al registrar una empresa con un correo que ya compra (pide su contraseña de siempre) o desde Mi perfil ›
  «¿También compras?».
- Cambiar la contraseña la cambia en los dos. Se pasa de uno a otro desde la foto.
- Nunca busques un usuario solo por `email`: usa `services/perfiles.py`.

## API

| Ruta | Qué hace |
|---|---|
| `POST /auth/entrar` | `{existe, nombre}`. Límite por IP (`RATE_LIMIT_ENTRAR`) y 10 cada 10 minutos por correo |
| `POST /auth/entrar/codigo` | Envía el código; se confirma en `/auth/login/verificar-otp`. Reenvío a los 30 s |
| `POST /auth/crear-cuenta` | Comprador con cuatro datos; se activa con `/auth/verificar-email`, que ya devuelve la sesión |
| `POST /auth/google`, `POST /auth/google/crear-cuenta` | Valida la credencial de Google; si el correo existe, se une a esa cuenta |
| `POST /auth/perfil`, `POST /auth/perfil/comprador` | Cambiar de perfil; abrir el de comprador |
| `PUT /usuarios/me/negocio` | Persona o empresa, NIT y ciudad |

La primera solicitud exige los datos del negocio: `POST /cotizaciones` responde 409 si faltan y el formulario los pide ahí.
El equipo de Zarpi no entra con código ni con Google: siempre contraseña.

## Interruptores (Admin › Módulos)

La migración 0077 abre el registro, apaga «Solo publican con plan» y libera la lista de espera. Volver a cerrar el registro
deja a los compradores nuevos en lista de espera, pero entran.

## Google
**Apagado por decisión del 20 dic 2026.** Se enciende al definir `GOOGLE_CLIENT_ID` en el servidor.


`GOOGLE_CLIENT_ID` en el servidor (id OAuth de tipo «Aplicación web» con `https://zarpi.co` en los orígenes de JavaScript).
Vacío, el botón no aparece.
