#!/usr/bin/env python3
"""Carga inicial de la documentación de ayuda.

    docker compose exec backend sh -c 'cd /app && PYTHONPATH=/app python scripts/seed_ayuda.py'

Contiene lo que antes vivía en `help-support-content.ts` más, sobre todo, las
situaciones que de verdad generan tickets: por qué una cotización no recibe
propuestas, por qué alguien del equipo no puede cerrar una operación, por qué un archivo pide
sesión al abrirlo. Son las dudas que aparecieron una y otra vez montando la
plataforma, escritas para que quien las sufra pueda resolverlas solo y para que
soporte tenga a qué remitir.

Es idempotente: se identifica cada artículo por su título, así que reejecutarlo
actualiza el texto en lugar de duplicarlo. Lo que el equipo haya escrito o
editado desde el panel no se toca, salvo que coincida el título.

Es solo para la carga inicial. Para corregir un artículo en una base que ya los
tiene, se cambia aquí y en una migración (ejemplo: `20261215_0071`), que corre
sola al arrancar.
"""
from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal  # noqa: E402
from models.ayuda import ArticuloAyuda  # noqa: E402

TODOS: list = []
CLIENTE = ["solicitante"]
EMPRESA = ["importadora"]
ASESOR = ["asesor"]
EMPRESA_Y_ASESOR = ["importadora", "asesor"]

# Agrupados por categoría: repetirla en cada fila era pedir que se olvidara.
# Cada artículo es (título, resumen, contenido, roles, orden).
ARTICULOS_POR_CATEGORIA = {
    "Primeros pasos": [
    (
        "Qué es cada perfil de la plataforma",
        "El comprador pide propuestas y la importadora las envía con su equipo. Cada persona del equipo tiene uno o más roles.",
        "Estos son los perfiles:\n\n"
        "• **Comprador**: quien necesita importar. Crea solicitudes y elige con qué empresa trabaja.\n"
        "• **Administrador de la importadora**: puede todo en su empresa. Confirma las elecciones de los compradores, cierra las operaciones y maneja Mi empresa, la Cuenta Registrada y el Equipo. Puede haber varios.\n"
        "• **Equipo de la importadora**: **Cotizador** (ve solicitudes y envía propuestas), **Operaciones** (sube etapas, fotos y documentos, y revisa los pagos) y **Solo lectura** (ve, pero no cambia nada). Una persona puede tener varios roles.\n"
        "• **Equipo de Zarpi**: administración y atención al cliente.\n\n"
        "Un correo sirve para un solo perfil. Si necesitas otro, crea la cuenta con otro correo.",
        TODOS,
        1,
    ),
    (
        "Cómo pido ayuda si algo no funciona",
        "Botón «Pedir soporte técnico» en esta misma pantalla o al final del menú lateral. Se atiende por urgencia.",
        "Abre un ticket desde el botón de arriba o desde «Soporte técnico», al final del menú lateral.\n\n"
        "Al abrirlo eliges una urgencia. Márcala con criterio, porque de ella depende quién lo atiende y en qué orden:\n\n"
        "• **Crítica**: no puedes operar. Un embarque parado, no puedes entrar a la cuenta.\n"
        "• **Alta**: algo importante falla pero tienes cómo seguir.\n"
        "• **Media**: una duda o un error que molesta sin bloquear.\n"
        "• **Baja**: una consulta general.\n\n"
        "Cuenta qué intentabas hacer, qué viste y desde qué pantalla. Con eso se resuelve mucho más rápido que con «no funciona».\n\n"
        "El ticket es una conversación: te responden ahí mismo y queda el historial. Al cerrarse puedes puntuar la atención.",
        TODOS,
        2,
    ),
    ],
    "Cotizaciones": [
    (
        "Cotización abierta o dirigida: cuál usar",
        "Abierta para comparar varias ofertas; dirigida cuando ya sabes con qué empresa quieres trabajar.",
        "**Abierta**: se difunde a las empresas cuya especialidad coincide con tu línea de producto. Recibes varias propuestas y comparas.\n\n"
        "**Dirigida**: va a una empresa concreta. Úsala cuando ya tienes relación con ella o te la recomendaron.\n\n"
        "Una cotización dirigida a una empresa cuya especialidad no cubre tu línea de producto se rechaza al crearla, y el mensaje te dice qué categorías atiende esa empresa.",
        CLIENTE,
        1,
    ),
    (
        "Qué es el shipping mark y por qué me lo piden",
        "Es la marca que va rotulada en tus cajas: el prefijo de la empresa más el sufijo que tú eliges.",
        "La empresa importadora tiene un prefijo fijo (por ejemplo `ctl`) y tú añades un sufijo que identifique tu carga (por ejemplo «prendas control»). El resultado es `ctl-prendascontrol`.\n\n"
        "Sirve para que en bodega distingan tu mercancía de la de otros clientes de la misma empresa.\n\n"
        "Se normaliza automáticamente: se quitan tildes, espacios y mayúsculas. Al crearse la orden **queda congelado**: si la empresa cambia su prefijo después, tus cajas ya rotuladas y tus documentos siguen cuadrando.",
        CLIENTE,
        2,
    ),
    (
        "No recibo propuestas a mi cotización",
        "La causa más común es que ninguna empresa tenga declarada tu línea de producto como especialidad.",
        "Revisa en este orden:\n\n"
        "1. **Línea de producto**: es lo que decide a qué empresas les llega. Si elegiste una categoría que ninguna empresa atiende, la cotización no le aparece a nadie.\n"
        "2. **Descripción**: necesita al menos 10 caracteres y conviene que diga volumen, calidad y plazo. Una ficha vaga se responde tarde o no se responde.\n"
        "3. **Cantidad y ciudad de entrega**: sin ellas la empresa no puede calcular el precio y suele dejarla pasar.\n"
        "4. **Modalidad**: si la creaste dirigida, solo la ve esa empresa.\n\n"
        "Si todo está completo y sigue sin respuesta, duplícala ajustando la línea de producto, o abre un ticket de soporte con el código de la cotización.",
        CLIENTE,
        3,
    ),
    (
        "Cómo respondo una solicitud que recibió mi empresa",
        "En «Solicitudes» la ve todo el equipo. La responde quien tenga el rol Cotizador o Administrador.",
        "En **Solicitudes** están todas las que recibió tu empresa, y las ve todo el equipo. Para responderlas hace falta el rol **Cotizador** o **Administrador**:\n\n"
        "• **Cotizar** abre la propuesta.\n"
        "• El icono del ojo abre el detalle, con lo que pidió el comprador y hasta cuándo puedes responder.\n"
        "• Si no la vas a cotizar, usa el botón **X** («No voy a cotizar»).\n\n"
        "Un administrador puede asignarla a alguien del equipo. Eso solo indica quién la lleva: los demás la siguen viendo.\n\n"
        "El chat con el comprador no se abre todavía. Se abre cuando él elige tu propuesta y un administrador la confirma.",
        EMPRESA_Y_ASESOR,
        1,
    ),
    ],
    "Propuestas y negociación": [
    (
        "Cómo hacer una propuesta que gana",
        "Las cinco líneas del precio, fotos reales y decir la verdad si el producto no es idéntico.",
        "El comprador compara las propuestas lado a lado por el **precio puesto en su bodega**, los días y las fotos. Todas las importadoras llenan lo mismo.\n\n"
        "**El precio, en cinco líneas por unidad y en pesos**\n\n"
        "1. Producto en China.\n2. Flete internacional.\n3. Aranceles y nacionalización.\n4. Transporte a la bodega del comprador.\n5. Servicio de la importadora.\n\n"
        "El IVA y el total se calculan solos, y el comprador ve cómo se arma el precio. Si no entregas en su bodega, desmarca esa casilla: el precio sale como «puesto en» tu ciudad.\n\n"
        "**Las fotos**\n\n"
        "• Mínimo 3, del proveedor o de una muestra. No uses imágenes de internet.\n• Buena luz y fondo limpio.\n• Una foto que muestre el tamaño.\n• El video es opcional, pero ayuda.\n\n"
        "**Si no es idéntico, dilo**\n\n"
        "Mira la referencia del comprador y lo que no puede cambiar. Si lo tuyo es parecido, elige «Alternativa similar» y explica qué cambia y por qué.\n\n"
        "**Después de que te elijan**\n\n"
        "Antes del despacho subes fotos del lote. El comprador tiene unos días para decir si algo no se ve igual. Al recibir, compara el producto con las fotos de tu propuesta: si no coincide, cuenta en la valoración de tu empresa.",
        EMPRESA_Y_ASESOR,
        0,
    ),
    (
        "Quién puede enviar una propuesta",
        "Un Cotizador o un Administrador. El comprador la recibe de inmediato: nadie más tiene que aprobarla.",
        "Envían propuestas las personas con el rol **Cotizador** y los **Administradores**. Al enviarla, el comprador la recibe de inmediato.\n\n"
        "Si la guardas como **borrador**, el comprador no la ve. Otra persona de tu empresa con permiso puede terminarla y enviarla.\n\n"
        "Con los roles **Operaciones** y **Solo lectura** se ven las solicitudes, pero no se envían propuestas.\n\n"
        "Si ves el aviso de que ya existe un borrador para esa solicitud, no crees otra propuesta: abre el borrador y envíalo.",
        EMPRESA_Y_ASESOR,
        1,
    ),
    (
        "Por qué mi propuesta necesita dos aceptaciones",
        "El comprador la elige y un administrador de la importadora la confirma. Solo entonces se crea la operación.",
        "Una propuesta se cierra con **doble aceptación**:\n\n"
        "1. El comprador la elige. Antes puede hacer preguntas desde el detalle de la propuesta.\n"
        "2. Un **administrador** de la importadora la confirma, dentro del plazo que aparece en pantalla. Si no lo hace a tiempo, la elección se cancela sola y el comprador puede elegir otra.\n\n"
        "Al confirmarse se crea la operación, se abre el chat entre las dos partes, se descartan las demás propuestas de esa solicitud y se congela la marca de embarque.\n\n"
        "Mientras la importadora no haya confirmado, el comprador puede retirar su elección. Después queda bloqueada.",
        TODOS,
        2,
    ),
    (
        "No puedo confirmar una propuesta ni cerrar una operación",
        "Es correcto: las dos cosas las hace un administrador de tu empresa.",
        "No es un fallo. Hay dos pasos que comprometen a la empresa y solo los hace un **Administrador**:\n\n"
        "• **Confirmar la elección del comprador**, que crea la operación. Se hace en **Solicitudes → Esperan tu confirmación**.\n"
        "• **Subir la factura y cerrar la operación**, cuando el comprador ya confirmó que recibió la mercancía.\n\n"
        "Qué hacer: avísale a un administrador. Para confirmar la elección hay un plazo, que aparece en la solicitud.\n\n"
        "Si ese trabajo te corresponde, pídele que te cambie el rol en **Equipo**.",
        ASESOR,
        3,
    ),
    (
        "Dónde confirmo las propuestas que esperan mi firma",
        "En Solicitudes, en el bloque «Esperan tu confirmación», arriba del listado.",
        "Cuando un comprador elige tu propuesta, la solicitud aparece en **Solicitudes → Esperan tu confirmación**, con la fecha límite. Si no confirmas antes, la elección se cancela sola.\n\n"
        "Desde ahí puedes:\n\n"
        "• **Ver propuesta y preguntas**: lo que ofreciste y lo que se respondió. Si no puedes cumplirla, ahí mismo lo indicas con el motivo.\n"
        "• **Confirmar y crear operación**: cierra el trato y abre el chat con el comprador.\n\n"
        "Revisa la propuesta antes de confirmar: el precio y los plazos que dice son los que tu empresa asume.",
        EMPRESA,
        4,
    ),
    ],
    "Órdenes y seguimiento": [
    (
        "Los estados de una orden y en qué orden van",
        "Anticipo pendiente → En producción → En tránsito → En aduana → En bodega / En ruta → Entregado → Cerrada. Se avanza de uno en uno.",
        "La operación recorre estas etapas, siempre hacia adelante y sin saltos:\n\n"
        "1. **Anticipo pendiente**: se acaba de crear.\n"
        "2. **En producción**: el proveedor está fabricando. Antes del despacho, la importadora sube fotos del lote y el comprador tiene unos días para decir si algo no se ve como la propuesta.\n"
        "3. **En tránsito**: la mercancía salió.\n"
        "4. **En aduana**: en trámite de importación.\n"
        "5. **En bodega / En ruta**: llegó al país.\n"
        "6. **Entregado · por facturar**: el comprador confirma que la recibió completa o reporta una novedad. Si no responde en el plazo, se da por recibida.\n"
        "7. **Cerrada**: un administrador de la importadora subió la factura y cerró la operación. El comprador ve la factura desde ese momento.\n\n"
        "Cada cambio queda en el historial de la operación y se anota en el chat, así que el comprador lo ve sin preguntar.",
        TODOS,
        1,
    ),
    (
        "Quién actualiza el estado de una orden",
        "Las personas con el rol Operaciones y los Administradores. Cerrarla con la factura, solo un Administrador.",
        "Pueden avanzar cualquier operación de la empresa:\n\n"
        "• Las personas con el rol **Operaciones**.\n"
        "• Los **Administradores**.\n\n"
        "Antes de avanzar hay que subir el soporte de la etapa y confirmar los pagos que toquen. Después se usa el botón «Marcar …», en el detalle de la operación o en el panel lateral del chat. Solo se ofrece la etapa siguiente.\n\n"
        "El último paso es distinto: cuando el comprador confirma que recibió, un **Administrador** sube la factura, revisa los datos y cierra la operación.",
        EMPRESA_Y_ASESOR,
        2,
    ),
    (
        "Cómo coordino a mi equipo sobre una operación",
        "Con el canal interno: un chat privado con cada persona del equipo que el comprador no ve.",
        "Un administrador lo abre desde **Equipo**: en la persona, **Editar** y luego «Escribirle por el canal interno». A esa persona le aparece en **Chats**, en el filtro «Equipo».\n\n"
        "Sirve para avisar, por ejemplo, «ya salió de fábrica» o «llegó el aviso de aduana».\n\n"
        "El comprador no ve nada de ese canal. Hay uno por persona, no uno por operación, para que el historial de instrucciones quede junto.\n\n"
        "Quien solo tiene el rol **Solo lectura** no usa los chats.",
        EMPRESA_Y_ASESOR,
        3,
    ),
    (
        "No veo actualizado el seguimiento de mi orden",
        "Comprueba la etapa en el detalle de la operación; el historial y el chat registran cada cambio con su fecha.",
        "Cada cambio deja tres rastros: la etapa actual en el detalle de la operación, una entrada en el historial con su fecha y un mensaje en el chat.\n\n"
        "Si la etapa no avanza, es que la importadora aún no la ha movido. Pregúntale por el chat de la operación.\n\n"
        "Cuando la operación llegue a «Entregado» y algo venga mal o incompleto, usa **Reportar una novedad** en vez de confirmar el recibido: la revisa el equipo de Zarpi. Si el problema es anterior a la entrega, abre un ticket de soporte con el código de la operación.",
        CLIENTE,
        4,
    ),
    ],
    "Chats": [
    (
        "Los tres tipos de chat y quién lee cada uno",
        "Operación (comprador ↔ importadora), interno (administradores ↔ una persona del equipo) y soporte (tú ↔ Zarpi).",
        "• **Operación**: entre el comprador y la importadora. Se abre cuando las dos partes confirman la propuesta. De la importadora lo leen los administradores y las personas con los roles Cotizador y Operaciones.\n"
        "• **Interno**: entre los administradores de la importadora y una persona de su equipo. El comprador no lo ve.\n"
        "• **Soporte**: entre un usuario y el equipo de Zarpi. Solo lo ven quien lo abrió y el equipo.\n\n"
        "En la lista de chats se distinguen por color e icono, y puedes filtrarlos por tipo.",
        TODOS,
        1,
    ),
    (
        "Cuándo se abre el chat y qué pasa con el historial",
        "Se abre cuando las dos partes confirman la propuesta, y la conversación se conserva completa.",
        "Antes de elegir, el comprador hace sus preguntas desde el detalle de cada propuesta. El chat se abre cuando elige una y la importadora la confirma, y acompaña la operación hasta el final.\n\n"
        "La conversación se conserva completa: puedes volver a ella cuando quieras desde **Chats**.\n\n"
        "Los adjuntos que se comparten quedan además en tu gestión documental, en la carpeta de esa conversación.",
        TODOS,
        2,
    ),
    ],
    "Documentos y archivos": [
    (
        "Al abrir un archivo me pide iniciar sesión",
        "Copiar la URL de un archivo y abrirla directamente no funciona: descárgalo desde la plataforma.",
        "Los archivos privados exigen tu sesión para servirse. El navegador no envía las credenciales cuando pegas una dirección en la barra, así que verás «Se requiere iniciar sesión para acceder a este archivo» aunque estés dentro.\n\n"
        "Ábrelos siempre desde los botones de la plataforma (Ver / Descargar). Esos sí envían tu sesión.\n\n"
        "Si te pasa desde un botón de la aplicación y no desde una URL pegada, ahí sí hay un problema: abre un ticket indicando en qué pantalla estabas.",
        TODOS,
        1,
    ),
    (
        "Límites al subir archivos y videos",
        "Los archivos de curso admiten hasta 300 MB; el resto de peticiones tiene un tope mucho menor.",
        "La subida de archivos acepta ficheros grandes (videos de curso incluidos) hasta el tope que muestra la propia pantalla de subida.\n\n"
        "Si al subir un video ves un error de red o de CORS, casi siempre es que superó el tamaño permitido: el servidor corta la petición antes de responder. Comprime el video o divídelo.\n\n"
        "Los archivos subidos se conservan aunque se reinicie la plataforma.",
        TODOS,
        2,
    ),
    ],
    "Cuenta y accesos": [
    (
        "«No autorizado - rol insuficiente»: qué significa",
        "Estás intentando una acción de otro perfil, o que tu rol en la empresa no permite.",
        "Hay dos avisos parecidos:\n\n"
        "• **«No autorizado - rol insuficiente»**: la acción es de otro perfil. El aviso dice cuál hace falta y cuál es el tuyo. Suele pasar si tienes varias cuentas y entraste con la que no era: cierra sesión y vuelve a entrar.\n"
        "• **«Tu rol no permite hacer esto»**: eres del equipo de una importadora y esa acción pide otro rol. Un administrador de tu empresa puede dártelo en **Equipo**.\n\n"
        "Si el aviso aparece al hacer algo que sí te corresponde, cópialo entero en un ticket: con eso se localiza de inmediato.",
        TODOS,
        1,
    ),
    (
        "Cómo agrego personas a mi equipo",
        "En Equipo → Invitar a alguien. Escribes su nombre y su correo, y eliges sus roles.",
        "En **Equipo**, pulsa **Invitar a alguien**, escribe su nombre y su correo, y elige uno o varios roles:\n\n"
        "• **Cotizador**: ve solicitudes y envía propuestas.\n"
        "• **Operaciones**: sube etapas, fotos y documentos, y revisa los pagos.\n"
        "• **Solo lectura**: ve, pero no cambia nada.\n"
        "• **Administrador**: todo, incluidos la cuenta y el equipo.\n\n"
        "Le llega un correo para crear su propia contraseña. El enlace vence a las 72 horas; si se vence, usa **Reenviar**. El correo no puede ser el de una cuenta de comprador ni el de otra empresa.\n\n"
        "Desde ahí también puedes cambiar sus roles o **desactivarla**. Al desactivarla deja de entrar de inmediato, lo que hizo se conserva y sus pendientes pasan a un administrador. Siempre debe quedar al menos un administrador.",
        EMPRESA,
        2,
    ),
    (
        "Qué necesita mi empresa para estar verificada",
        "El NIT, los documentos y la Cuenta Registrada en el Expediente, y el perfil de la empresa completo.",
        "El sello de verificación lo otorga el equipo de Zarpi y lo ve el comprador al elegir con quién contratar.\n\n"
        "**Cómo se pide:** en **Expediente** escribes el NIT, el teléfono y la dirección de la empresa, subes los documentos que aparecen en la lista, guardas la **Cuenta Registrada** (la cuenta donde te pagan los compradores) y pulsas **Enviar expediente a revisión**. Sin NIT o sin Cuenta Registrada no se aprueba. Si hay algo por corregir, te lo devolvemos con el motivo.\n\n"
        "**Además, completa en Mi empresa:**\n\n"
        "• Especialidad de producto (sin ella no entras en el reparto de solicitudes abiertas).\n"
        "• Países de origen.\n"
        "• Prefijo de marca de embarque.\n\n"
        "También revisamos que haya un administrador activo con su correo verificado y que no tengas operaciones en disputa.\n\n"
        "**Suman, pero no bloquean:** logo, descripción pública, material de presentación aprobado, personas activas en tu equipo, actividad real y reseñas de clientes.",
        EMPRESA,
        3,
    ),
    ],
    "Problemas frecuentes": [
    (
        "No veo el banner ni el video de una empresa",
        "Solo se muestran si la empresa los cargó y el equipo aprobó el material.",
        "En la ficha pública de una empresa aparecen su banner, su logo y su material de presentación (video y fotos).\n\n"
        "Si no ves nada es porque esa empresa aún no lo ha cargado, o porque el material está pendiente de revisión: solo se muestra públicamente lo aprobado.\n\n"
        "Si eres la empresa y lo cargaste pero no aparece, comprueba que guardaste los cambios del perfil; hay un aviso en pantalla cuando queda algo sin guardar.",
        TODOS,
        1,
    ),
    (
        "Cuándo puedo dejar una reseña",
        "Cuando confirmes que recibiste la mercancía. Una reseña por operación.",
        "Puedes valorar a la importadora desde que confirmas el recibido (o se confirma solo al vencer el plazo), y solo una vez por operación: así la nota refleja tratos reales y no opiniones repetidas.\n\n"
        "Puntúas de 1 a 5 y puedes desglosar puntualidad, calidad y comunicación. La empresa tiene derecho a réplica pública.\n\n"
        "El equipo de Zarpi puede ocultar una reseña que incumpla las normas, pero nunca la borra ni la edita.",
        CLIENTE,
        2,
    ),
    (
        "Qué información dar al abrir un ticket",
        "Qué intentabas hacer, qué viste exactamente y desde qué pantalla. Si hay un código, inclúyelo.",
        "Cuanto más concreto, más rápido se resuelve. Lo que de verdad ayuda:\n\n"
        "• **Qué intentabas hacer**: «confirmar la propuesta de la cotización COT-1A2B».\n"
        "• **Qué viste**: el mensaje de error **completo**, copiado tal cual. Muchos mensajes ya dicen la causa.\n"
        "• **Dónde**: la pantalla o la dirección del navegador.\n"
        "• **Códigos**: de cotización (COT-…), de orden (ORD-…, desde que las dos partes aceptan) o de operación (OP-…, desde que se confirma el anticipo; el número no cambia).\n"
        "• **Desde cuándo** y si te pasa siempre o una vez.\n\n"
        "Con eso, soporte reproduce el caso sin tener que preguntarte tres veces.",
        TODOS,
        3,
    ),
    ],
}


def main() -> None:
    db = SessionLocal()
    creados = 0
    actualizados = 0
    try:
        for categoria, articulos in ARTICULOS_POR_CATEGORIA.items():
            for titulo, resumen, contenido, roles, orden in articulos:
                existente = db.query(ArticuloAyuda).filter(ArticuloAyuda.titulo == titulo).first()
                if existente:
                    existente.resumen = resumen
                    existente.contenido = contenido
                    existente.categoria = categoria
                    existente.roles = list(roles)
                    existente.orden = orden
                    actualizados += 1
                    continue

                db.add(ArticuloAyuda(
                    id=str(uuid4()),
                    titulo=titulo,
                    resumen=resumen,
                    contenido=contenido,
                    categoria=categoria,
                    roles=list(roles),
                    orden=orden,
                    publicado=True,
                ))
                creados += 1

        db.commit()
        total = db.query(ArticuloAyuda).count()
        print(f"artículos creados: {creados} · actualizados: {actualizados} · total en la base: {total}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
