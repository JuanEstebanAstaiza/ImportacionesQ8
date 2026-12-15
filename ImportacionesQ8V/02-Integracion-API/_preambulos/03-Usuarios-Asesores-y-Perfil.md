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
