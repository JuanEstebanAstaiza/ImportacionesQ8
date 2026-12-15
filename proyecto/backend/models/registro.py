from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text, UniqueConstraint

from database import Base


class ConsentimientoRegistro(Base):
    __tablename__ = "consentimientos_registro"
    __table_args__ = (
        UniqueConstraint("usuario_id", "tipo", "version", name="uq_consentimiento_usuario_tipo_version"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=False, index=True)
    tipo = Column(String(40), nullable=False)
    aceptado = Column(Boolean, nullable=False)
    version = Column(String(50), nullable=False)
    texto_aceptado = Column(Text, nullable=False)
    fecha_hora = Column(DateTime, nullable=False, default=datetime.utcnow)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(500), nullable=True)


class DocumentoExpedienteImportador(Base):
    __tablename__ = "documentos_expediente_importador"
    __table_args__ = (
        UniqueConstraint("importador_id", "tipo", name="uq_expediente_importador_tipo"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=False, index=True)
    tipo = Column(String(40), nullable=False)
    archivo_id = Column(String(36), ForeignKey("archivos.id"), nullable=False)
    fecha_emision = Column(DateTime, nullable=True)
    estado = Column(String(20), nullable=False, default="cargado")
    nota_revision = Column(Text, nullable=True)
    subido_por_usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)
    fecha_actualizacion = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class RevisionAltaImportador(Base):
    __tablename__ = "revisiones_altas_importadores"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=False, index=True)
    usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    accion = Column(String(30), nullable=False)
    motivo = Column(Text, nullable=True)
    fecha_hora = Column(DateTime, nullable=False, default=datetime.utcnow)


class InvitacionEquipoImportador(Base):
    __tablename__ = "invitaciones_equipo_importador"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid4()))
    importador_id = Column(String(36), ForeignKey("importadores.id"), nullable=False, index=True)
    email = Column(String(255), nullable=False, index=True)
    nombre = Column(String(255), nullable=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    # «cotizador,operaciones»; puede incluir «administrador».
    roles = Column(String(80), nullable=True)
    estado = Column(String(20), nullable=False, default="pendiente")
    creada_por_usuario_id = Column(String(36), ForeignKey("usuarios.id"), nullable=False)
    usuario_aceptacion_id = Column(String(36), ForeignKey("usuarios.id"), nullable=True)
    fecha_creacion = Column(DateTime, nullable=False, default=datetime.utcnow)
    expira_en = Column(DateTime, nullable=False)
    aceptada_en = Column(DateTime, nullable=True)
