"""Ayuda al día con los roles de equipo, el chat de la operación y el cierre con factura.

Reemplaza los artículos que cargó `scripts/seed_ayuda.py` y siguen como salieron de
ahí. Los que el equipo editó desde el panel no se tocan: se listan en el arranque.

Revision ID: 20261215_0072
Revises: 20261215_0071
"""
import hashlib

import sqlalchemy as sa
from alembic import op

revision = "20261215_0072"
down_revision = "20261215_0071"
branch_labels = None
depends_on = None

TABLA = "articulos_ayuda"

# (título anterior, huella del texto anterior, título, resumen, contenido, roles)
ARTICULOS = [
    (
        "Qué es cada perfil de la plataforma",
        "366a64b55d622fb19c95663efc7914062836fd371a6ebc289bd8bf75ad20a291",
        "Qué es cada perfil de la plataforma",
        "El comprador pide propuestas y la importadora las envía con su equipo. Cada persona del equipo tiene uno o más roles.",
        "Estos son los perfiles:\n\n"
        "• **Comprador**: quien necesita importar. Crea solicitudes y elige con qué empresa trabaja.\n"
        "• **Administrador de la importadora**: puede todo en su empresa. Confirma las elecciones de los compradores, cierra las operaciones y maneja Mi empresa, la Cuenta Registrada y el Equipo. Puede haber varios.\n"
        "• **Equipo de la importadora**: **Cotizador** (ve solicitudes y envía propuestas), **Operaciones** (sube etapas, fotos y documentos, y revisa los pagos) y **Solo lectura** (ve, pero no cambia nada). Una persona puede tener varios roles.\n"
        "• **Equipo de Zarpi**: administración y atención al cliente.\n\n"
        "Un correo sirve para un solo perfil. Si necesitas otro, crea la cuenta con otro correo.",
        [],
    ),
    (
        "Cómo tomo una cotización del pool",
        "21fb5424d97527fbf0594bcdd079607e4bc63e84ab687b3e6729f60b10927bd3",
        "Cómo respondo una solicitud que recibió mi empresa",
        "En «Solicitudes» la ve todo el equipo. La responde quien tenga el rol Cotizador o Administrador.",
        "En **Solicitudes** están todas las que recibió tu empresa, y las ve todo el equipo. Para responderlas hace falta el rol **Cotizador** o **Administrador**:\n\n"
        "• **Cotizar** abre la propuesta.\n"
        "• El icono del ojo abre el detalle, con lo que pidió el comprador y hasta cuándo puedes responder.\n"
        "• Si no la vas a cotizar, usa el botón **X** («No voy a cotizar»).\n\n"
        "Un administrador puede asignarla a alguien del equipo. Eso solo indica quién la lleva: los demás la siguen viendo.\n\n"
        "El chat con el comprador no se abre todavía. Se abre cuando él elige tu propuesta y un administrador la confirma.",
        ["importadora", "asesor"],
    ),
    (
        "Quién puede enviar una propuesta",
        "24a660eaa0f1754e64e115c73c638c287c4a535b145b3fcb85e172a2cdbde385",
        "Quién puede enviar una propuesta",
        "Un Cotizador o un Administrador. El comprador la recibe de inmediato: nadie más tiene que aprobarla.",
        "Envían propuestas las personas con el rol **Cotizador** y los **Administradores**. Al enviarla, el comprador la recibe de inmediato.\n\n"
        "Si la guardas como **borrador**, el comprador no la ve. Otra persona de tu empresa con permiso puede terminarla y enviarla.\n\n"
        "Con los roles **Operaciones** y **Solo lectura** se ven las solicitudes, pero no se envían propuestas.\n\n"
        "Si ves el aviso de que ya existe un borrador para esa solicitud, no crees otra propuesta: abre el borrador y envíalo.",
        ["importadora", "asesor"],
    ),
    (
        "Por qué mi propuesta necesita dos aceptaciones",
        "9d24b9c622008177b5fd025ae78af677c2a5508380c7f1de59901efa24d5fed8",
        "Por qué mi propuesta necesita dos aceptaciones",
        "El comprador la elige y un administrador de la importadora la confirma. Solo entonces se crea la operación.",
        "Una propuesta se cierra con **doble aceptación**:\n\n"
        "1. El comprador la elige. Antes puede hacer preguntas desde el detalle de la propuesta.\n"
        "2. Un **administrador** de la importadora la confirma, dentro del plazo que aparece en pantalla. Si no lo hace a tiempo, la elección se cancela sola y el comprador puede elegir otra.\n\n"
        "Al confirmarse se crea la operación, se abre el chat entre las dos partes, se descartan las demás propuestas de esa solicitud y se congela la marca de embarque.\n\n"
        "Mientras la importadora no haya confirmado, el comprador puede retirar su elección. Después queda bloqueada.",
        [],
    ),
    (
        "Soy asesor y no puedo cerrar la orden",
        "ff542284b8396371affb99e9798f7671c9f08f55cf2afa54be0207d207df244d",
        "No puedo confirmar una propuesta ni cerrar una operación",
        "Es correcto: las dos cosas las hace un administrador de tu empresa.",
        "No es un fallo. Hay dos pasos que comprometen a la empresa y solo los hace un **Administrador**:\n\n"
        "• **Confirmar la elección del comprador**, que crea la operación. Se hace en **Solicitudes → Esperan tu confirmación**.\n"
        "• **Subir la factura y cerrar la operación**, cuando el comprador ya confirmó que recibió la mercancía.\n\n"
        "Qué hacer: avísale a un administrador. Para confirmar la elección hay un plazo, que aparece en la solicitud.\n\n"
        "Si ese trabajo te corresponde, pídele que te cambie el rol en **Equipo**.",
        ["asesor"],
    ),
    (
        "Dónde confirmo las propuestas que esperan mi firma",
        "a9ebacf37451d52b003210abbd7ff2b9ae905c2ade5d8b4e7c57923f23ce6804",
        "Dónde confirmo las propuestas que esperan mi firma",
        "En Solicitudes, en el bloque «Esperan tu confirmación», arriba del listado.",
        "Cuando un comprador elige tu propuesta, la solicitud aparece en **Solicitudes → Esperan tu confirmación**, con la fecha límite. Si no confirmas antes, la elección se cancela sola.\n\n"
        "Desde ahí puedes:\n\n"
        "• **Ver propuesta y preguntas**: lo que ofreciste y lo que se respondió. Si no puedes cumplirla, ahí mismo lo indicas con el motivo.\n"
        "• **Confirmar y crear operación**: cierra el trato y abre el chat con el comprador.\n\n"
        "Revisa la propuesta antes de confirmar: el precio y los plazos que dice son los que tu empresa asume.",
        ["importadora"],
    ),
    (
        "Los estados de una orden y en qué orden van",
        "36db657e308e1b07dbc24f0e0aff32a0dc0f9efcb091794e26083d58c02ef347",
        "Los estados de una orden y en qué orden van",
        "Anticipo pendiente → En producción → En tránsito → En aduana → En bodega / En ruta → Entregado → Cerrada. Se avanza de uno en uno.",
        "La operación recorre estas etapas, siempre hacia adelante y sin saltos:\n\n"
        "1. **Anticipo pendiente**: se acaba de crear.\n"
        "2. **En producción**: el proveedor está fabricando.\n"
        "3. **En tránsito**: la mercancía salió.\n"
        "4. **En aduana**: en trámite de importación.\n"
        "5. **En bodega / En ruta**: llegó al país.\n"
        "6. **Entregado · por facturar**: el comprador confirma que la recibió completa o reporta una novedad. Si no responde en el plazo, se da por recibida.\n"
        "7. **Cerrada**: un administrador de la importadora subió la factura y cerró la operación. El comprador ve la factura desde ese momento.\n\n"
        "Cada cambio queda en el historial de la operación y se anota en el chat, así que el comprador lo ve sin preguntar.",
        [],
    ),
    (
        "Quién actualiza el estado de una orden",
        "35b6669e49038cedbf2e5bcb116fd484c13b6643c33d44c4a0f2d224fe742159",
        "Quién actualiza el estado de una orden",
        "Las personas con el rol Operaciones y los Administradores. Cerrarla con la factura, solo un Administrador.",
        "Pueden avanzar cualquier operación de la empresa:\n\n"
        "• Las personas con el rol **Operaciones**.\n"
        "• Los **Administradores**.\n\n"
        "Antes de avanzar hay que subir el soporte de la etapa y confirmar los pagos que toquen. Después se usa el botón «Marcar …», en el detalle de la operación o en el panel lateral del chat. Solo se ofrece la etapa siguiente.\n\n"
        "El último paso es distinto: cuando el comprador confirma que recibió, un **Administrador** sube la factura, revisa los datos y cierra la operación.",
        ["importadora", "asesor"],
    ),
    (
        "Cómo coordino a mis asesores sobre una orden",
        "0cf29f761738e2aca0616359b8c8663089c83c76449152c9f2991b86d81d9ce5",
        "Cómo coordino a mi equipo sobre una operación",
        "Con el canal interno: un chat privado con cada persona del equipo que el comprador no ve.",
        "Un administrador lo abre desde **Equipo**: en la persona, **Editar** y luego «Escribirle por el canal interno». A esa persona le aparece en **Chats**, en el filtro «Equipo».\n\n"
        "Sirve para avisar, por ejemplo, «ya salió de fábrica» o «llegó el aviso de aduana».\n\n"
        "El comprador no ve nada de ese canal. Hay uno por persona, no uno por operación, para que el historial de instrucciones quede junto.\n\n"
        "Quien solo tiene el rol **Solo lectura** no usa los chats.",
        ["importadora", "asesor"],
    ),
    (
        "No veo actualizado el seguimiento de mi orden",
        "d7892f54a5217966a05b248137b3f4712952fc985a27b6cac2fc6b5f5973587d",
        "No veo actualizado el seguimiento de mi orden",
        "Comprueba la etapa en el detalle de la operación; el historial y el chat registran cada cambio con su fecha.",
        "Cada cambio deja tres rastros: la etapa actual en el detalle de la operación, una entrada en el historial con su fecha y un mensaje en el chat.\n\n"
        "Si la etapa no avanza, es que la importadora aún no la ha movido. Pregúntale por el chat de la operación.\n\n"
        "Cuando la operación llegue a «Entregado» y algo venga mal o incompleto, usa **Reportar una novedad** en vez de confirmar el recibido: la revisa el equipo de Zarpi. Si el problema es anterior a la entrega, abre un ticket de soporte con el código de la operación.",
        ["solicitante"],
    ),
    (
        "Los tres tipos de chat y quién lee cada uno",
        "5e4bbb5b6a2f0d34d0289a86bcd2b5f7eb1d141a7c8275aa7178dbb64bc3a659",
        "Los tres tipos de chat y quién lee cada uno",
        "Operación (comprador ↔ importadora), interno (administradores ↔ una persona del equipo) y soporte (tú ↔ Zarpi).",
        "• **Operación**: entre el comprador y la importadora. Se abre cuando las dos partes confirman la propuesta. De la importadora lo leen los administradores y las personas con los roles Cotizador y Operaciones.\n"
        "• **Interno**: entre los administradores de la importadora y una persona de su equipo. El comprador no lo ve.\n"
        "• **Soporte**: entre un usuario y el equipo de Zarpi. Solo lo ven quien lo abrió y el equipo.\n\n"
        "En la lista de chats se distinguen por color e icono, y puedes filtrarlos por tipo.",
        [],
    ),
    (
        "Puedo retomar una negociación más tarde",
        "dc1be4102a726487c3d5f1b2cb0f531bbd7dae470cdd37fc14d67370ea609b82",
        "Cuándo se abre el chat y qué pasa con el historial",
        "Se abre cuando las dos partes confirman la propuesta, y la conversación se conserva completa.",
        "Antes de elegir, el comprador hace sus preguntas desde el detalle de cada propuesta. El chat se abre cuando elige una y la importadora la confirma, y acompaña la operación hasta el final.\n\n"
        "La conversación se conserva completa: puedes volver a ella cuando quieras desde **Chats**.\n\n"
        "Los adjuntos que se comparten quedan además en tu gestión documental, en la carpeta de esa conversación.",
        [],
    ),
    (
        "«No autorizado - rol insuficiente»: qué significa",
        "2489b99c2425c15c8dddb2d0e5032c7a2a476ea20559ee4074b4ec6fd5439f96",
        "«No autorizado - rol insuficiente»: qué significa",
        "Estás intentando una acción de otro perfil, o que tu rol en la empresa no permite.",
        "Hay dos avisos parecidos:\n\n"
        "• **«No autorizado - rol insuficiente»**: la acción es de otro perfil. El aviso dice cuál hace falta y cuál es el tuyo. Suele pasar si tienes varias cuentas y entraste con la que no era: cierra sesión y vuelve a entrar.\n"
        "• **«Tu rol no permite hacer esto»**: eres del equipo de una importadora y esa acción pide otro rol. Un administrador de tu empresa puede dártelo en **Equipo**.\n\n"
        "Si el aviso aparece al hacer algo que sí te corresponde, cópialo entero en un ticket: con eso se localiza de inmediato.",
        [],
    ),
    (
        "Cómo doy de alta a mis asesores",
        "ee4b6a8de456a617a9bda551e85be3c53ba5982b6d1897afb5eb6b1b60b4cc3c",
        "Cómo agrego personas a mi equipo",
        "En Equipo → Invitar a alguien. Escribes su nombre y su correo, y eliges sus roles.",
        "En **Equipo**, pulsa **Invitar a alguien**, escribe su nombre y su correo, y elige uno o varios roles:\n\n"
        "• **Cotizador**: ve solicitudes y envía propuestas.\n"
        "• **Operaciones**: sube etapas, fotos y documentos, y revisa los pagos.\n"
        "• **Solo lectura**: ve, pero no cambia nada.\n"
        "• **Administrador**: todo, incluidos la cuenta y el equipo.\n\n"
        "Le llega un correo para crear su propia contraseña. El enlace vence a las 72 horas; si se vence, usa **Reenviar**. El correo no puede ser el de una cuenta de comprador ni el de otra empresa.\n\n"
        "Desde ahí también puedes cambiar sus roles o **desactivarla**. Al desactivarla deja de entrar de inmediato, lo que hizo se conserva y sus pendientes pasan a un administrador. Siempre debe quedar al menos un administrador.",
        ["importadora"],
    ),
    (
        "Qué necesita mi empresa para estar verificada",
        "e453b111b95022b6f4c0e435037e4de0c3ccb6d79b8dead0b760560bf44b5fb9",
        "Qué necesita mi empresa para estar verificada",
        "Los documentos del Expediente aprobados por Zarpi, y el perfil de la empresa completo.",
        "El sello de verificación lo otorga el equipo de Zarpi y lo ve el comprador al elegir con quién contratar.\n\n"
        "**Cómo se pide:** en **Expediente** subes los documentos que aparecen en la lista y pulsas **Enviar expediente a revisión**. Si hay algo por corregir, te lo devolvemos con el motivo.\n\n"
        "**Además, completa en Mi empresa:**\n\n"
        "• Especialidad de producto (sin ella no entras en el reparto de solicitudes abiertas).\n"
        "• Países de origen.\n"
        "• Prefijo de marca de embarque.\n\n"
        "También revisamos que haya un administrador activo con su correo verificado y que no tengas operaciones en disputa.\n\n"
        "**Suman, pero no bloquean:** logo, descripción pública, material de presentación aprobado, personas activas en tu equipo, actividad real y reseñas de clientes.",
        ["importadora"],
    ),
    (
        "Cuándo puedo dejar una reseña",
        "c1effd2415301d13e5ee51fed9f330dcd3d86acfc6356fba98c6dcfa21f58780",
        "Cuándo puedo dejar una reseña",
        "Cuando confirmes que recibiste la mercancía. Una reseña por operación.",
        "Puedes valorar a la importadora desde que confirmas el recibido (o se confirma solo al vencer el plazo), y solo una vez por operación: así la nota refleja tratos reales y no opiniones repetidas.\n\n"
        "Puntúas de 1 a 5 y puedes desglosar puntualidad, calidad y comunicación. La empresa tiene derecho a réplica pública.\n\n"
        "El equipo de Zarpi puede ocultar una reseña que incumpla las normas, pero nunca la borra ni la edita.",
        ["solicitante"],
    ),
]


def huella(resumen, contenido) -> str:
    """Del texto cargado por el script, con la marca anterior o con la actual."""
    texto = f"{resumen}\n{contenido}".replace("\r\n", "\n").replace("ImportacionesQ8", "Zarpi")
    return hashlib.sha256(texto.encode()).hexdigest()


def upgrade() -> None:
    bind = op.get_bind()
    if TABLA not in sa.inspect(bind).get_table_names():
        return
    t = sa.table(
        TABLA, sa.column("id", sa.String), sa.column("titulo", sa.String), sa.column("resumen", sa.String),
        sa.column("contenido", sa.Text), sa.column("roles", sa.JSON),
    )
    for anterior, huella_anterior, titulo, resumen, contenido, roles in ARTICULOS:
        for fila in bind.execute(sa.select(t.c.id, t.c.resumen, t.c.contenido).where(t.c.titulo == anterior)).fetchall():
            if huella(fila.resumen, fila.contenido) == huella_anterior:
                bind.execute(t.update().where(t.c.id == fila.id).values(
                    titulo=titulo, resumen=resumen, contenido=contenido, roles=roles,
                ))
            elif (fila.resumen, fila.contenido) != (resumen, contenido):
                print(f"Ayuda: «{anterior}» fue editado desde el panel y se deja como está.")


def downgrade() -> None:
    # Los textos anteriores describían pantallas que ya no existen: no se reponen.
    pass
