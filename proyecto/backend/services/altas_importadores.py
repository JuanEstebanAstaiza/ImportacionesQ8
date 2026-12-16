from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from models.documental import Archivo
from models.importador import Importador
from models.registro import DocumentoExpedienteImportador, RevisionAltaImportador
from models.usuario import Usuario
from services import parametros_importacion
from services.permisos_empresa import administradores_de, cuenta_duena
from utils.dias_habiles import fin_dias_habiles


DOCUMENTOS_ALTA = {
    "camara_comercio": ("Cámara de comercio", True),
    "rut": ("RUT", False),
    "cedula_representante": ("Cédula del representante", False),
    "certificacion_bancaria": ("Certificación bancaria", True),
    "declaraciones_importacion": ("Declaraciones de importación", False),
    "constancia_dian": ("Constancia DIAN", False),
    "referencias_comerciales": ("Referencias comerciales", False),
    "seguro_transporte": ("Seguro de transporte", False),
    "clientes_propios": ("Clientes propios", False),
    "contactos_operativos": ("Contactos operativos", False),
    "autorizacion_consultas": ("Autorización de consultas", False),
}
DOCUMENTOS_DEL_EXPEDIENTE = tuple(DOCUMENTOS_ALTA)
DOCUMENTOS_REQUERIDOS = (
    "camara_comercio",
    "rut",
    "cedula_representante",
    "certificacion_bancaria",
)
DOCUMENTOS_POR_CONFIRMAR = {
    "declaraciones_importacion",
    "constancia_dian",
    "autorizacion_consultas",
}
DOCUMENTOS_VIGENCIA_DIAS = 30
DIAS_REVERIFICACION = 365
DIAS_AVISO_REVERIFICACION = 0
ESTADOS_EDITABLES = {"por_completar", "devuelto", "verificada"}


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def estado_visible(importador: Importador) -> str:
    """El estado de verificación que ven la empresa y el admin: uno solo (revisión 9 dic, 27).

    Manda la decisión del admin (`verificado`, el sello). Las empresas anteriores al
    expediente nacieron con `estado_expediente = "verificada"` sin que nadie revisara sus
    documentos; sin sello, se muestran «sin_verificar» y pueden enviar su expediente.
    """
    if importador.verificado:
        return "verificada"
    if importador.estado_expediente == "verificada":
        return "sin_verificar"
    return importador.estado_expediente


def filtro_verificacion_vigente():
    return and_(
        Importador.estado_expediente == "verificada",
        or_(
            Importador.proxima_verificacion_en.is_(None),
            Importador.proxima_verificacion_en > _ahora_utc(),
        ),
    )


def _importe(db: Session, importador_id: str) -> Importador:
    importador = db.query(Importador).filter(Importador.id == importador_id).first()
    if not importador:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa importadora no encontrada")
    return importador


def _fecha_vencimiento(tipo: str, fecha_emision: Optional[datetime]) -> Optional[datetime]:
    if tipo not in ("camara_comercio", "certificacion_bancaria") or not fecha_emision:
        return None
    return fecha_emision + timedelta(days=DOCUMENTOS_VIGENCIA_DIAS)


def _documento_dict(
    documento: Optional[DocumentoExpedienteImportador],
    tipo: str,
    archivo_disponible: bool = True,
) -> dict:
    titulo, requiere_vigencia = DOCUMENTOS_ALTA[tipo]
    if documento is None:
        return {
            "tipo": tipo,
            "titulo": titulo,
            "estado": "faltante",
            "obligatorio": tipo in DOCUMENTOS_REQUERIDOS,
            "por_confirmar": tipo in DOCUMENTOS_POR_CONFIRMAR,
            "archivo_id": None,
            "fecha_emision": None,
            "vence_en": None,
            "nota_revision": None,
        }

    estado = documento.estado if archivo_disponible else "faltante"
    vence_en = _fecha_vencimiento(tipo, documento.fecha_emision)
    if requiere_vigencia and documento.fecha_emision is None:
        estado = "vencido"
    elif vence_en and vence_en < _ahora_utc():
        estado = "vencido"
    return {
        "tipo": tipo,
        "titulo": titulo,
        "estado": estado,
        "obligatorio": tipo in DOCUMENTOS_REQUERIDOS,
        "por_confirmar": tipo in DOCUMENTOS_POR_CONFIRMAR,
        "archivo_id": documento.archivo_id if archivo_disponible else None,
        "fecha_emision": documento.fecha_emision,
        "vence_en": vence_en,
        "nota_revision": documento.nota_revision,
    }


def _faltantes(documentos: list[dict]) -> list[str]:
    por_tipo = {doc["tipo"]: doc for doc in documentos}
    return [
        DOCUMENTOS_ALTA[tipo][0]
        for tipo in DOCUMENTOS_REQUERIDOS
        if por_tipo[tipo]["estado"] in ("faltante", "vencido")
    ]


def _datos_faltantes(db: Session, importador: Importador) -> list[str]:
    """Lo que no es un documento y sin lo cual no se aprueba (16 dic 2026)."""
    from services import cuenta_registrada

    faltan = []
    if not (importador.nit or "").strip():
        faltan.append("NIT de la empresa")
    if cuenta_registrada.de_empresa(db, importador.id) is None:
        faltan.append("Cuenta Registrada")
    return faltan


def construir_expediente(db: Session, importador: Importador) -> dict:
    filas = db.query(DocumentoExpedienteImportador, Archivo.id).outerjoin(
        Archivo,
        and_(
            Archivo.id == DocumentoExpedienteImportador.archivo_id,
            Archivo.deleted_at.is_(None),
        ),
    ).filter(DocumentoExpedienteImportador.importador_id == importador.id).all()
    por_tipo = {fila.tipo: fila for fila, _ in filas}
    disponibles = {fila.tipo: archivo_id is not None for fila, archivo_id in filas}
    documentos = [
        _documento_dict(por_tipo.get(tipo), tipo, disponibles.get(tipo, False))
        for tipo in DOCUMENTOS_DEL_EXPEDIENTE
    ]
    plazo = (
        fin_dias_habiles(importador.enviado_a_revision_en, parametros_importacion.numero(db, "dias_revision_expediente"))
        if importador.enviado_a_revision_en
        else None
    )
    return {
        "importador_id": str(importador.id),
        "nombre_empresa": importador.nombre_empresa,
        "estado": estado_visible(importador),
        "verificado": bool(importador.verificado),
        "enviado_a_revision_en": importador.enviado_a_revision_en,
        "plazo_revision_hasta": plazo,
        "proxima_verificacion_en": importador.proxima_verificacion_en,
        "motivo_devolucion": importador.perfil_publico.get("motivo_devolucion")
        if isinstance(importador.perfil_publico, dict)
        else None,
        "nit": importador.nit,
        "faltantes": _faltantes(documentos) + _datos_faltantes(db, importador),
        "documentos": documentos,
    }


def guardar_documento(
    db: Session,
    *,
    importador: Importador,
    usuario_id: str,
    tipo: str,
    archivo_id: str,
    fecha_emision: Optional[datetime],
) -> DocumentoExpedienteImportador:
    if importador.estado_expediente not in ESTADOS_EDITABLES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El expediente no admite cambios mientras está en revisión o fue rechazado.",
        )
    if tipo not in DOCUMENTOS_ALTA:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Tipo de documento inválido")
    if tipo in ("camara_comercio", "certificacion_bancaria") and fecha_emision is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Indica la fecha de emisión para validar la vigencia del documento.",
        )
    if fecha_emision and fecha_emision > _ahora_utc():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="La fecha de emisión no puede ser futura")
    if (
        importador.estado_expediente == "verificada"
        and importador.proxima_verificacion_en
        and importador.proxima_verificacion_en > _ahora_utc()
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La empresa ya está verificada y todavía no vence su revisión anual.",
        )

    archivo = db.query(Archivo).filter(
        Archivo.id == archivo_id,
        Archivo.owner_user_id == usuario_id,
        Archivo.deleted_at.is_(None),
    ).first()
    if not archivo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Archivo privado no encontrado")

    if importador.estado_expediente == "verificada":
        importador.estado = "inactivo"
        importador.verificado = False
        importador.estado_expediente = "por_completar"

    documento = db.query(DocumentoExpedienteImportador).filter(
        DocumentoExpedienteImportador.importador_id == importador.id,
        DocumentoExpedienteImportador.tipo == tipo,
    ).first()
    if documento is None:
        documento = DocumentoExpedienteImportador(
            id=str(uuid4()),
            importador_id=importador.id,
            tipo=tipo,
            archivo_id=archivo.id,
            fecha_emision=fecha_emision,
            estado="cargado",
            subido_por_usuario_id=usuario_id,
        )
        db.add(documento)
    else:
        documento.archivo_id = archivo.id
        documento.fecha_emision = fecha_emision
        documento.estado = "cargado"
        documento.nota_revision = None
        documento.subido_por_usuario_id = usuario_id
        documento.fecha_actualizacion = _ahora_utc()

    db.commit()
    db.refresh(documento)
    return documento


def enviar_a_revision(db: Session, importador: Importador, usuario_id: str) -> dict:
    if importador.estado_expediente not in ("por_completar", "devuelto", "verificada"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El expediente ya está en revisión o fue rechazado.")
    expediente = construir_expediente(db, importador)
    if expediente["faltantes"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Para enviar el expediente falta: {', '.join(expediente['faltantes'])}.",
        )

    importador.estado = "inactivo"
    importador.verificado = False
    importador.estado_expediente = "en_revision"
    importador.enviado_a_revision_en = _ahora_utc()
    perfil = dict(importador.perfil_publico or {})
    perfil.pop("motivo_devolucion", None)
    importador.perfil_publico = perfil
    for documento in db.query(DocumentoExpedienteImportador).filter(
        DocumentoExpedienteImportador.importador_id == importador.id
    ).all():
        if documento.estado != "vencido":
            documento.estado = "en_revision"
    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=importador.id,
        usuario_id=usuario_id,
        accion="enviado",
        fecha_hora=_ahora_utc(),
    ))
    from services.notificacion_service import notificar

    admins = db.query(Usuario).filter(Usuario.rol == "admin", Usuario.activo.is_(True)).all()
    for admin in admins:
        notificar(
            db,
            usuario_id=str(admin.id),
            tipo="alta_importador",
            titulo="Expediente de empresa por revisar",
            mensaje=f"{importador.nombre_empresa} envió su expediente.",
            data={"importador_id": str(importador.id)},
            enlace_relativo="/admin/altas",
            whatsapp=False,
            email=False,
        )
    db.commit()
    db.refresh(importador)
    return construir_expediente(db, importador)


def listar_altas_admin(db: Session, estado: Optional[str] = None) -> list[dict]:
    from services import cuenta_registrada

    # Sin join: una empresa con dos administradores saldría dos veces.
    con_cuenta = db.query(Usuario.importador_id).filter(
        Usuario.rol == "importador", Usuario.importador_id.isnot(None),
    )
    consulta = db.query(Importador).filter(
        Importador.id.in_(con_cuenta), Importador.estado_expediente != "verificada",
    )
    if estado:
        consulta = consulta.filter(Importador.estado_expediente == estado)
    empresas = consulta.order_by(Importador.enviado_a_revision_en.asc(), Importador.fecha_registro.asc()).limit(300).all()
    resultados = []
    for empresa in empresas:
        dueño = cuenta_duena(db, empresa.id)
        expediente = construir_expediente(db, empresa)
        resultados.append({
            "importador_id": str(empresa.id),
            "nombre_empresa": empresa.nombre_empresa,
            "nit": empresa.nit,
            "email_representante": dueño.email if dueño else None,
            "estado": estado_visible(empresa),
            "enviado_a_revision_en": empresa.enviado_a_revision_en,
            "plazo_revision_hasta": expediente["plazo_revision_hasta"],
            "faltantes": expediente["faltantes"],
            "documentos": expediente["documentos"],
            "cuenta_registrada": cuenta_registrada.a_dict(cuenta_registrada.de_empresa(db, empresa.id), completa=True),
        })
    return resultados


def decidir_alta(
    db: Session,
    *,
    importador_id: str,
    admin_id: str,
    decision: str,
    motivo: Optional[str],
) -> dict:
    importador = _importe(db, importador_id)
    if importador.estado_expediente != "en_revision":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El expediente no está pendiente de revisión.")
    motivo = (motivo or "").strip() or None
    if decision in ("devolver", "rechazar") and not motivo:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Escribe el motivo que recibirá la empresa.",
        )

    expediente = construir_expediente(db, importador)
    if decision == "aprobar" and expediente["faltantes"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"No se puede aprobar: falta o venció {', '.join(expediente['faltantes'])}.",
        )

    if decision == "aprobar":
        from services import cuenta_registrada

        # Aprobar el expediente es comparar la cuenta con la certificación bancaria.
        cuenta = cuenta_registrada.de_empresa(db, importador.id)
        if cuenta is not None and cuenta.verificada_en is None:
            cuenta_registrada.verificar(db, importador.id, {"user_id": admin_id, "rol": "admin"})
        importador.estado = "activo"
        importador.verificado = True
        importador.estado_expediente = "verificada"
        importador.fecha_verificacion = _ahora_utc()
        importador.proxima_verificacion_en = importador.fecha_verificacion + timedelta(days=DIAS_REVERIFICACION)
        importador.aviso_reverificacion_en = None
        for documento in db.query(DocumentoExpedienteImportador).filter(
            DocumentoExpedienteImportador.importador_id == importador.id
        ).all():
            documento.estado = "aprobado"
            documento.nota_revision = None
    elif decision == "devolver":
        importador.estado = "inactivo"
        importador.verificado = False
        importador.estado_expediente = "devuelto"
        for documento in db.query(DocumentoExpedienteImportador).filter(
            DocumentoExpedienteImportador.importador_id == importador.id
        ).all():
            if documento.estado != "vencido":
                documento.estado = "devuelto"
                documento.nota_revision = motivo
        perfil = dict(importador.perfil_publico or {})
        perfil["motivo_devolucion"] = motivo
        importador.perfil_publico = perfil
    else:
        importador.estado = "inactivo"
        importador.verificado = False
        importador.estado_expediente = "rechazada"

    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=importador.id,
        usuario_id=admin_id,
        accion=decision,
        motivo=motivo,
        fecha_hora=_ahora_utc(),
    ))
    from services.notificacion_service import notificar

    for dueno in administradores_de(db, importador.id):
        if decision == "aprobar":
            titulo = "Tu empresa fue verificada"
            mensaje = f"{importador.nombre_empresa} ya puede recibir solicitudes en Zarpi."
        elif decision == "devolver":
            titulo = "Tu expediente necesita ajustes"
            mensaje = motivo or ""
        else:
            titulo = "La solicitud de alta no fue aprobada"
            mensaje = motivo or ""
        notificar(
            db,
            usuario_id=str(dueno.id),
            tipo="alta_importador",
            titulo=titulo,
            mensaje=mensaje,
            data={"importador_id": str(importador.id), "estado": importador.estado_expediente},
            enlace_relativo="/empresa/expediente",
            whatsapp=False,
        )

    db.commit()
    db.refresh(importador)
    db.add(RevisionAltaImportador(
        id=str(uuid4()),
        importador_id=importador.id,
        usuario_id=admin_id,
        accion="notificacion",
        motivo=motivo,
        fecha_hora=_ahora_utc(),
    ))
    db.commit()
    return construir_expediente(db, importador)


def notificar_reverificacion_si_corresponde(db: Session, importador: Importador) -> None:
    proxima = importador.proxima_verificacion_en
    if (
        importador.estado_expediente != "verificada"
        or proxima is None
        or proxima > _ahora_utc() + timedelta(days=DIAS_AVISO_REVERIFICACION)
        or importador.aviso_reverificacion_en is not None
    ):
        return
    dueños = administradores_de(db, importador.id)
    from services.notificacion_service import notificar

    for dueño in dueños:
        notificar(
            db,
            usuario_id=str(dueño.id),
            tipo="alta_importador",
            titulo="Próxima revisión anual de tu empresa",
            mensaje="Actualiza tu expediente para mantener la verificación de tu empresa.",
            data={"importador_id": str(importador.id)},
            enlace_relativo="/empresa/expediente",
            whatsapp=False,
        )
    importador.aviso_reverificacion_en = _ahora_utc()
    db.commit()
