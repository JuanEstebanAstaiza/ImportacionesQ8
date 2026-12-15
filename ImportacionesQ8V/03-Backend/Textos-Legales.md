# Textos legales

Vigentes desde diciembre de 2026. El texto oficial está en Word, en `docs/`; la web lo muestra sin reescribirlo.

| Documento | Ruta | Fuente | Versión |
|---|---|---|---|
| Términos y Condiciones | `/terminos` | `Zarpi - Terminos y Condiciones.docx` | 2.0 (15 dic 2026) |
| Tratamiento de datos | `/politica-de-datos` | `Zarpi - Politica de Tratamiento de Datos y Privacidad.docx` | 1.0 (10 dic 2026) |
| Cookies | `/politica-de-cookies` | Capítulo 15 de `Zarpi - Manual de Tratamiento de Datos.docx` | 1.0 (10 dic 2026) |
| Pagos y reembolsos | `/politica-de-pagos` | Parte IV de los Términos, más alcance y reembolsos del documento de pagos | 2.0 (15 dic 2026) |
| Condiciones de los planes | `/condiciones-de-los-planes` | Borrador; solo se enlaza cuando hay venta de planes | – |

El resto del Manual es interno: trae notas para el equipo y no se publica.

## Cambiar un texto

1. Reemplaza el Word en `docs/` con el mismo nombre.
2. Sube la versión y la fecha en `backend/services/documentos_legales.py` y en `frontend/src/shared/legal/empresa.ts`.
3. Corre `python proyecto/frontend/scripts/textos_legales.py`. Genera los JSON de `shared/legal/textos/` y falla si las versiones no coinciden.
4. Revisa los resúmenes de `shared/legal/avisos.ts` («Lo que debes saber» de cada landing).

## Qué se guarda al aceptar

`consentimientos_registro` guarda una fila por casilla (términos, datos, promociones) con el texto, la versión con su fecha, la hora, la IP y el navegador. Lo hace `registrar_consentimientos`, en el registro de compradores, importadoras y maquilas.

## Quejas y reclamos

El formulario de Contacto (`/#contacto`) tiene la opción «Queja o reclamo»: `POST /landing/contacto` con `perfil: "pqr"` responde un `radicado` y envía la constancia. Todavía llega por correo: no hay un sistema donde consultar el estado, como piden los Términos en el numeral 44.

## Qué guarda Zarpi en el navegador

Todo es propio y necesario o de preferencias: sesión y rol, dispositivo de confianza, aviso de sesión, tema, borrador de solicitud, estado de listas y menús. No hay analítica ni publicidad, así que no hace falta aviso de cookies. Los videos de TikTok, YouTube, Instagram y Pinterest en la ficha de Tendencias se cargan solo cuando la persona pulsa «Ver en…».
