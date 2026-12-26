# Perfil de confianza de la importadora y detalles de revisión

Puntos 10 y 11 del Bloque 1 (26 dic 2026).

## Punto 10 · Lo que verificó Zarpi y el video

Decisiones (Juan Pablo puede cambiarlas): tarifa de referencia por m³ opcional; fotos de bodega opcionales; la
calificación se muestra desde 3 valoraciones («Sin valoraciones aún» antes); video de máximo 90 s.
Pendiente con José: qué ítems muestra «Qué verificó Zarpi».

- `services/perfil_confianza.confianza_por_importador(db, importadores)` arma, por empresa: `verificada`,
  `verificada_en`, `verificaciones[{tipo, nombre, fecha}]` (documentos aprobados del expediente, solo si está
  verificada), `solicitudes_recibidas`, `tasa_respuesta_pct` (90 días, desde 3 solicitudes; una desasignada sin propuesta
  no cuenta), `operaciones_entregadas`, `n_calificaciones`, `calificacion_promedio` (desde 3), `video` (el último
  aprobado), `fotos_bodega`, `tarifa_m3_ref`, `miembro_desde`.
- Va en `ImportadorResponse.confianza` (directorio y perfil) y en `EmpresaPropuestaResumen.confianza` (cabecera de cada propuesta).
- Video: `EvidenciaImportador` tipo `video_presentacion` con `duracion_segundos` (migración `20261226_0083`). El
  navegador mide la duración antes de subir; el backend la exige y rechaza más de 90 s. Admin › Presentaciones lo aprueba.
- Fotos de bodega: tipo nuevo `foto_bodega`, también con revisión de Zarpi.
- `perfil_publico.tarifa_m3_ref` se normaliza en `ImportadorUpdate` («900.000» → 900000; vacío la quita).
- El perfil público (`_recorte`) deja ver ciudad, descripción, banner, certificaciones, sectores, año y tarifa; nunca contacto.
- Frontend: `ConfianzaImportadora.tsx` (`MetricasConfianza`, `QueVerificoZarpi`, `VideoEmpresa`, `BodegaYTarifa`,
  `CabeceraImportadora`). Lo usan `ImporterCard`, `ImporterProfileScreen` y `ResponseDetailScreen`.
- Pruebas: `tests/test_perfil_confianza.py`.

## Punto 11 · Detalles de las revisiones del 9 y 11 dic

- Panel de la importadora: cada fila de «Solicitudes recientes» abre su solicitud (`abrirSolicitud.ts`, sessionStorage).
  La ciudad del comprador cae a la ciudad de entrega. La lista de Operaciones muestra al cliente.
- Operación cerrada: la solicitud dice «Operación cerrada» (`estado_publico = operacion_cerrada`); la factura aparece
  en Documentos; el historial ya no repite «Desde …».
- «En producción» pide el anticipo confirmado (solo con el módulo de pagos encendido) con el texto
  `pagos_orden.MENSAJE_FALTA_ANTICIPO`. Los códigos siguen ORD-… → OP-… (decisión del dueño).
- Avisos: cada notificación guarda `data.enlace` y abre lo que menciona (operación, solicitud o enlace).
- Borrador de propuesta: se guarda sin la pregunta de registros/permisos (`requiere_permisos` puede ser `null`);
  enviar la sigue pidiendo. Texto «Guardamos tu borrador. El comprador todavía no lo ve.»
- Admin «Publicar» pide confirmación con el resumen.
- «Reportar una novedad»: fotos y un video (`NovedadRecepcionRequest.video`, archivo propio de tipo video; queda como
  evidencia de la disputa).
- «Valorar a la importadora» dentro de la operación cerrada.
- Maquilas apagado: la cuenta de maquila ve «Zarpi Maquilas abre pronto. Te avisamos por correo.» con Soporte y
  Cerrar sesión (`MaquilasCerrado.tsx`).
- Admin: el interruptor se llama «Vender planes»; Resumen cuenta «Abiertas recibiendo propuestas» (lo mismo que la lista,
  sin cuentas de prueba) y «En revisión» aparte; la tabla de Empresas junta el contacto y fija «Acciones».
- Sitio público: «Novedades y aliados» se oculta si no hay nada publicado; «Ver planes» y «Condiciones de los planes»
  dependen de «Vender planes».
- Textos: cursos con tildes y sin jerga técnica, chat «Pasar a otra persona del equipo» y sin la firma «AG», Reto en tú,
  sin el aviso jurídico interno en «Mi cuenta con Zarpi».
- Visual: nombre bajo cada icono del selector de apps; logos de empresa sobre gris suave (un logo blanco ya no se pierde).
- Pruebas: `tests/test_revision_detalles.py`.

Relacionado: [[40-Varias-Referencias]] · [[37-Videos-de-Zarpi]]
