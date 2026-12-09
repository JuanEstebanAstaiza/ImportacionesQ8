from sqlalchemy.orm import Session
from uuid import uuid4
from datetime import datetime, timedelta
from typing import Optional
import secrets
import string
import logging

import config
from models.usuario import ROLES_EQUIPO, Usuario
from models.password_reset import PasswordResetToken
from models.organizacion import OrganizacionSolicitante, MiembroOrganizacion, RolOrganizacion
from models.referido import CodigoReferido, ReferidoUso
from models.credito import MovimientoCredito, TipoMovimientoCredito
from schemas.auth import (
    RegistroRequest, LoginRequest, TokenResponse, LoginResponse,
    ForgotPasswordRequest, ForgotPasswordResponse, ResetPasswordRequest,
    RegistroPendienteResponse, VerificarEmailRequest, ReenviarOtpRequest,
    ReenviarOtpResponse, LoginOtpRequest,
)
from utils.security import (
    hash_password, verify_password, create_access_token_for_session, generar_otp,
    generar_token_seguro, hash_token, password_cumple_politica,
)
from utils.email import enviar_correo_recuperacion_password
from services.credito_wallet import obtener_wallet, acreditar
from services.otp_service import (
    emitir_otp, consumir_otp, requiere_login_tardio, marcar_login_exitoso,
    validar_limite_reenvio,
)
from services.dispositivo_service import (
    dispositivo_activo, hash_dispositivo, registrar_dispositivo,
)
from services.session_service import invalidar_sesiones_usuario
from models.otp import CodigoOtp, PropositoOtp
from models.registro import ConsentimientoRegistro
from utils.email import enviar_correo_acceso_nuevo
from fastapi import HTTPException, status

logger = logging.getLogger("importacionesq8")


def _respuesta_login(usuario: Usuario) -> LoginResponse:
    access_token = create_access_token_for_session(
        str(usuario.id),
        usuario.rol,
        importador_id=usuario.importador_id,
        session_version=usuario.session_version,
    )
    return LoginResponse(
        access_token=access_token,
        user_id=str(usuario.id),
        rol=usuario.rol,
        perfil_completo=usuario.perfil_completo,
        requiere_otp=False,
    )


def _generar_codigo_referido() -> str:
    alfabeto = string.ascii_uppercase + string.digits
    return "Q8" + "".join(secrets.choice(alfabeto) for _ in range(8))


def aplicar_referido_si_aplica(db: Session, nuevo_usuario: Usuario, codigo: Optional[str]) -> None:
    if not codigo:
        return
    codigo_row = db.query(CodigoReferido).filter(
        CodigoReferido.codigo == codigo.strip().upper(),
        CodigoReferido.activo == True,  # noqa: E712
    ).first()
    if not codigo_row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código de referido inválido")
    if codigo_row.usuario_id == nuevo_usuario.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No puedes usar tu propio código")

    referidor = db.query(Usuario).filter(Usuario.id == codigo_row.usuario_id).first()
    if not referidor or referidor.rol != "solicitante":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código de referido inválido")

    ya_usado = db.query(ReferidoUso).filter(ReferidoUso.usuario_referido_id == nuevo_usuario.id).first()
    if ya_usado:
        return

    # Bonos en créditos solo si el cobro a solicitantes está activo.
    bono_ref = float(config.CREDITO_BONO_REFERIDO) if config.COBRO_A_SOLICITANTES else 0.0
    bono_dor = float(config.CREDITO_BONO_REFERIDOR) if config.COBRO_A_SOLICITANTES else 0.0

    if config.COBRO_A_SOLICITANTES and bono_ref > 0:
        wallet_nuevo = obtener_wallet(db, nuevo_usuario)
        acreditar(
            db, wallet_nuevo, bono_ref,
            tipo=TipoMovimientoCredito.bono_referido.value,
            descripcion=f"Bono por registro con código {codigo_row.codigo}",
        )
    if config.COBRO_A_SOLICITANTES and bono_dor > 0:
        wallet_dor = obtener_wallet(db, referidor)
        acreditar(
            db, wallet_dor, bono_dor,
            tipo=TipoMovimientoCredito.bono_referidor.value,
            descripcion=f"Bono por referir a {nuevo_usuario.email}",
        )
    db.add(ReferidoUso(
        id=str(uuid4()),
        codigo_id=codigo_row.id,
        usuario_referido_id=nuevo_usuario.id,
        bono_referidor=bono_dor,
        bono_referido=bono_ref,
    ))


def _registrar_consentimientos(
    db: Session,
    usuario: Usuario,
    datos,
    *,
    ip_address: Optional[str],
    user_agent: Optional[str],
) -> None:
    legal_version = "1.0"
    registros = (
        ("terminos_uso", bool(getattr(datos, "acepto_terminos", False)),
         f"Acepto los Términos de uso (versión {legal_version})"),
        ("tratamiento_datos", bool(getattr(datos, "acepto_politica_datos", False)),
         "Autorizo el tratamiento de mis datos personales"),
        ("promociones", bool(getattr(datos, "acepto_promociones", False)),
         "Quiero recibir novedades y promociones (opcional)"),
    )
    ahora = datetime.utcnow()
    for tipo, aceptado, texto in registros:
        db.add(ConsentimientoRegistro(
            id=str(uuid4()),
            usuario_id=str(usuario.id),
            tipo=tipo,
            aceptado=aceptado,
            version=legal_version,
            texto_aceptado=texto,
            fecha_hora=ahora,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:500] or None,
        ))


def crear_cuenta_solicitante(
    db: Session,
    datos,
    *,
    email_verificado: bool,
    acepto_politica: bool,
    en_lista_espera: bool = False,
    registrar_consentimientos: bool = False,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> Usuario:
    """Crea la cuenta de un cotizante (natural o jurídica) con su organización y
    wallet. La usan el registro público (sin verificar: falta el OTP) y el admin
    (verificada: la crea el equipo). `datos` trae los campos de `RegistroRequest`."""
    password_hash = hash_password(datos.password)
    nombre_registro = datos.nombre if datos.tipo_persona == "natural" else datos.razon_social
    # Sin cobro a solicitantes no hay bono de créditos de bienvenida.
    bono = float(config.CREDITO_BONO_REGISTRO) if config.COBRO_A_SOLICITANTES else 0.0

    # Jurídica: bono (si aplica) va al wallet de la org; natural: al personal.
    saldo_personal_inicial = 0.0 if datos.tipo_persona == "juridica" else bono

    nuevo_usuario = Usuario(
        id=str(uuid4()),
        email=datos.email,
        password_hash=password_hash,
        rol="solicitante",
        tipo_persona=datos.tipo_persona,
        tipo_documento=datos.tipo_documento,
        numero_documento=datos.numero_documento,
        nit=datos.nit,
        razon_social=datos.razon_social,
        nombre=nombre_registro,
        apellido=datos.apellido,
        nombre_negocio=getattr(datos, "nombre_negocio", None),
        tipo_negocio=getattr(datos, "tipo_negocio", None),
        ciudad=getattr(datos, "ciudad", None),
        indicativo_pais_telefono=datos.indicativo_pais_telefono,
        telefono=datos.telefono,
        en_lista_espera=en_lista_espera,
        acepto_politica_datos=acepto_politica,
        fecha_aceptacion_politica=datetime.utcnow() if acepto_politica else None,
        creditos_balance=saldo_personal_inicial,
        perfil_completo=True,
        email_verificado=email_verificado,
    )
    db.add(nuevo_usuario)
    db.flush()

    if registrar_consentimientos:
        _registrar_consentimientos(
            db,
            nuevo_usuario,
            datos,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    if datos.tipo_persona == "juridica":
        org = OrganizacionSolicitante(
            id=str(uuid4()),
            razon_social=datos.razon_social,
            nit=datos.nit,
            creditos_balance=bono,
            owner_usuario_id=nuevo_usuario.id,
            activo=True,
        )
        db.add(org)
        db.flush()
        nuevo_usuario.organizacion_id = org.id
        db.add(MiembroOrganizacion(
            id=str(uuid4()),
            organizacion_id=org.id,
            usuario_id=nuevo_usuario.id,
            rol_org=RolOrganizacion.owner.value,
            activo=True,
        ))
        if bono > 0:
            db.add(MovimientoCredito(
                id=str(uuid4()),
                usuario_id=nuevo_usuario.id,
                organizacion_id=org.id,
                tipo=TipoMovimientoCredito.bono_datos.value,
                monto=bono,
                descripcion="Bono de registro (organización)",
            ))
    else:
        if bono > 0:
            db.add(MovimientoCredito(
                id=str(uuid4()),
                usuario_id=nuevo_usuario.id,
                tipo=TipoMovimientoCredito.bono_datos.value,
                monto=bono,
                descripcion="Bono de registro",
            ))

    if getattr(datos, "codigo_referido", None):
        aplicar_referido_si_aplica(db, nuevo_usuario, datos.codigo_referido)

    db.commit()
    db.refresh(nuevo_usuario)
    return nuevo_usuario


def register_user(
    registro: RegistroRequest,
    db: Session,
    *,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> RegistroPendienteResponse:
    """
    Registra un nuevo solicitante. Persona jurídica crea OrganizaciónSolicitante
    con wallet corporativo. Persona natural usa wallet personal.

    No emite JWT: el usuario debe verificar el email con OTP
    (`POST /auth/verificar-email`) antes de iniciar sesión.
    """
    from services import modulos

    en_lista_espera = not modulos.activo(db, "registro")

    if registro.rol != "solicitante":
        detalle = "Rol inválido. El auto-registro público solo permite el rol 'solicitante'"
        if registro.rol == "importador":
            detalle = "Contáctese con el equipo administrativo para registrar tu empresa importadora"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detalle
        )

    if not password_cumple_politica(registro.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña debe tener al menos 9 caracteres, una letra y un dígito",
        )

    usuario_existente = db.query(Usuario).filter(Usuario.email == registro.email).first()
    if usuario_existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo completar el registro con los datos proporcionados",
        )

    # LOAD_TEST_AUTO_VERIFY: campañas de carga en development/test (nunca prod).
    nuevo_usuario = crear_cuenta_solicitante(
        db, registro, email_verificado=bool(config.LOAD_TEST_AUTO_VERIFY),
        acepto_politica=registro.acepto_politica_datos,
        en_lista_espera=en_lista_espera,
        registrar_consentimientos=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    correo_enviado = True
    if not config.LOAD_TEST_AUTO_VERIFY:
        correo_enviado = emitir_otp(db, nuevo_usuario, PropositoOtp.verificacion_email.value).enviado
    # Con LOAD_TEST_AUTO_VERIFY el usuario ya queda email_verificado=True y puede
    # hacer POST /auth/login sin OTP (solo development/test; bloqueado en production).

    if not correo_enviado:
        # La cuenta queda creada: el código se pide de nuevo con «Reenviar».
        return RegistroPendienteResponse(
            user_id=str(nuevo_usuario.id),
            email=nuevo_usuario.email,
            correo_enviado=False,
            en_lista_espera=en_lista_espera,
            mensaje=(
                "Creamos tu cuenta, pero no pudimos enviarte el código. Pide uno nuevo en unos minutos."
                + (" Tu cuenta quedó en la lista de espera de apertura." if en_lista_espera else "")
            ),
        )
    return RegistroPendienteResponse(
        user_id=str(nuevo_usuario.id),
        email=nuevo_usuario.email,
        en_lista_espera=en_lista_espera,
        mensaje=(
            "Te enviamos un código de 6 dígitos para activar tu cuenta. Quedaste en la lista de espera de apertura."
            if en_lista_espera
            else "Te enviamos un código de 6 dígitos a tu correo para activar la cuenta"
        ),
    )


def register_importador(
    registro,
    db: Session,
    *,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> RegistroPendienteResponse:
    from models.importador import Importador

    if db.query(Usuario).filter(Usuario.email == registro.email).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo completar el registro con los datos proporcionados",
        )
    if db.query(Importador.id).filter(Importador.nit == registro.nit).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pudo completar el registro con los datos proporcionados",
        )

    ahora = datetime.utcnow()
    importador = Importador(
        id=str(uuid4()),
        nombre_empresa=registro.nombre_empresa,
        nit=registro.nit,
        especialidad_producto=[],
        paises_origen=[],
        tiempo_respuesta_promedio="~48h",
        estado="inactivo",
        verificado=False,
        estado_expediente="por_completar",
    )
    db.add(importador)
    db.flush()

    usuario = Usuario(
        id=str(uuid4()),
        email=registro.email,
        password_hash=hash_password(registro.password),
        rol="importador",
        importador_id=importador.id,
        tipo_persona="juridica",
        nit=registro.nit,
        razon_social=registro.nombre_empresa,
        nombre=registro.nombre_representante,
        indicativo_pais_telefono=registro.indicativo_pais_telefono,
        telefono=registro.telefono,
        acepto_politica_datos=True,
        fecha_aceptacion_politica=ahora,
        activo=True,
        email_verificado=False,
        perfil_completo=False,
    )
    db.add(usuario)
    db.flush()
    _registrar_consentimientos(
        db,
        usuario,
        registro,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.commit()
    db.refresh(usuario)

    correo_enviado = emitir_otp(db, usuario, PropositoOtp.verificacion_email.value).enviado
    return RegistroPendienteResponse(
        user_id=str(usuario.id),
        email=usuario.email,
        correo_enviado=correo_enviado,
        mensaje=(
            "Te enviamos un código para verificar el correo y completar el expediente de tu empresa."
            if correo_enviado
            else "Creamos la cuenta, pero no pudimos enviar el código. Pide uno nuevo en unos minutos."
        ),
    )


def verificar_email(solicitud: VerificarEmailRequest, db: Session) -> LoginResponse:
    usuario = db.query(Usuario).filter(Usuario.email == solicitud.email).first()
    if not usuario or not usuario.activo:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP inválido o expirado")

    # Si ya está verificado, NO emitir JWT (evita account takeover sin password).
    if usuario.email_verificado:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP inválido o expirado",
        )

    consumido = consumir_otp(
        db,
        proposito=PropositoOtp.verificacion_email.value,
        otp=solicitud.otp,
        usuario=usuario,
    )
    usuario = consumido.usuario
    usuario.email_verificado = True
    registrar_dispositivo(db, usuario.id, hash_dispositivo(solicitud.device_token))
    marcar_login_exitoso(db, usuario)
    return _respuesta_login(usuario)


def reenviar_otp(solicitud: ReenviarOtpRequest, db: Session) -> ReenviarOtpResponse:
    if solicitud.proposito not in (
        PropositoOtp.verificacion_email.value,
        PropositoOtp.login_tardio.value,
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Propósito OTP inválido")

    challenge = None
    usuario = db.query(Usuario).filter(Usuario.email == solicitud.email).first()
    if usuario and usuario.activo:
        if solicitud.proposito == PropositoOtp.verificacion_email.value and not usuario.email_verificado:
            validar_limite_reenvio(
                db, usuario.id, PropositoOtp.verificacion_email.value
            )
            emitir_otp(db, usuario, PropositoOtp.verificacion_email.value)
        elif solicitud.proposito == PropositoOtp.login_tardio.value and usuario.email_verificado:
            if not solicitud.challenge_token:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="La solicitud de reenvío no es válida",
                )
            otp_anterior = db.query(CodigoOtp).filter(
                CodigoOtp.usuario_id == usuario.id,
                CodigoOtp.proposito == PropositoOtp.login_tardio.value,
                CodigoOtp.challenge_token_hash == hash_token(solicitud.challenge_token),
                CodigoOtp.usado == False,  # noqa: E712
            ).first()
            if not otp_anterior:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="La solicitud de reenvío no es válida",
                )
            validar_limite_reenvio(db, usuario.id, PropositoOtp.login_tardio.value)
            challenge = emitir_otp(
                db,
                usuario,
                PropositoOtp.login_tardio.value,
                con_challenge=True,
                device_hash=otp_anterior.device_hash,
            ).challenge

    return ReenviarOtpResponse(challenge_token=challenge)


def _normalizar_rol_login(valor: str) -> str:
    normalizado = valor.strip().lower()
    # El equipo de la importadora (rol `asesor`) entra por la pestaña «Importadora»;
    # la pestaña «Asesor» ya no existe, pero un cliente viejo puede seguir mandándola.
    if normalizado in ("importador", "importadora", "asesor"):
        return "importador"
    return normalizado


def login_user(login: LoginRequest, db: Session) -> LoginResponse:
    usuario = db.query(Usuario).filter(Usuario.email == login.email).first()

    if not usuario or not verify_password(login.password, usuario.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta desactivada. Contacta al administrador de tu cuenta",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # El selector de rol del login es un paso de seguridad, no un adorno: si la
    # cuenta no es del equipo de la plataforma, el rol elegido en la pantalla
    # tiene que coincidir con el que de verdad tiene el usuario, o se rechaza el
    # acceso.
    #
    # La excepción cubre a todo el equipo interno, no solo a administración: el
    # selector ofrece los roles de fuera (comprador, importadora con su equipo, maquila)
    # y ninguno es el de un agente de soporte, así que exigirle coincidencia lo
    # dejaba sin ninguna forma de entrar por la web —se podían dar de alta
    # agentes desde el panel que después no podían iniciar sesión—.
    if (
        login.rol
        and usuario.rol not in ROLES_EQUIPO
        and _normalizar_rol_login(login.rol) != _normalizar_rol_login(usuario.rol)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Esta cuenta no tiene el rol seleccionado ('{login.rol}'). "
                "Elige el rol correcto para iniciar sesión."
            ),
        )

    if not usuario.email_verificado:
        emitir_otp(db, usuario, PropositoOtp.verificacion_email.value)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debes verificar tu correo con el código OTP enviado antes de iniciar sesión",
        )

    device_hash = hash_dispositivo(login.device_token)
    dispositivo_conocido = dispositivo_activo(db, usuario.id, device_hash)
    login_tardio = requiere_login_tardio(usuario)
    requiere_otp = (
        usuario.rol in ROLES_EQUIPO
        or not dispositivo_conocido
        or login_tardio
    )
    if requiere_otp:
        challenge = emitir_otp(
            db,
            usuario,
            PropositoOtp.login_tardio.value,
            con_challenge=True,
            device_hash=device_hash,
        ).challenge
        if usuario.rol in ROLES_EQUIPO:
            motivo = "El equipo de Zarpi confirma cada inicio de sesión"
        elif not dispositivo_conocido:
            motivo = "Detectamos un dispositivo nuevo"
        else:
            motivo = "El inicio ocurrió tras un periodo de inactividad"
        return LoginResponse(
            requiere_otp=True,
            motivo_otp=PropositoOtp.login_tardio.value,
            challenge_token=challenge,
            mensaje=f"{motivo}. Ingresa el código de 6 dígitos enviado a tu correo.",
        )

    registrar_dispositivo(db, usuario.id, device_hash)
    marcar_login_exitoso(db, usuario)
    return _respuesta_login(usuario)


def verificar_login_otp(solicitud: LoginOtpRequest, db: Session) -> LoginResponse:
    consumido = consumir_otp(
        db,
        proposito=PropositoOtp.login_tardio.value,
        otp=solicitud.otp,
        challenge_token=solicitud.challenge_token,
    )
    usuario = consumido.usuario
    if not usuario.email_verificado:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Correo no verificado")
    es_dispositivo_nuevo = (
        consumido.device_hash is not None
        and not dispositivo_activo(db, usuario.id, consumido.device_hash)
    )
    registrar_dispositivo(db, usuario.id, consumido.device_hash)
    marcar_login_exitoso(db, usuario)
    if es_dispositivo_nuevo and not enviar_correo_acceso_nuevo(usuario.email):
        logger.warning("No se pudo enviar aviso de nuevo acceso usuario_id=%s", usuario.id)
    return _respuesta_login(usuario)


def refresh_token(token: str, db: Session) -> TokenResponse:
    """Renueva un token JWT si el usuario sigue activo."""
    from utils.security import decode_access_token

    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        rol = payload.get("rol")

        if user_id is None or rol is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token inválido o expirado: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    usuario = db.query(Usuario).filter(Usuario.id == str(user_id)).first()
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta desactivada",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token_for_session(
        str(usuario.id),
        usuario.rol,
        importador_id=usuario.importador_id,
        session_version=usuario.session_version,
        session_started_at=payload.get("auth_time") or payload.get("iat"),
    )

    return TokenResponse(
        access_token=access_token,
        user_id=str(usuario.id),
        rol=usuario.rol
    )


def forgot_password(solicitud: ForgotPasswordRequest, db: Session) -> ForgotPasswordResponse:
    """
    Inicia la recuperación de contraseña: genera un OTP + token de un solo uso,
    los guarda hasheados, y envía por correo el enlace + el OTP.

    Siempre responde el mismo mensaje genérico exista o no el email, para no
    permitir enumeración de cuentas registradas.
    """
    usuario = db.query(Usuario).filter(Usuario.email == solicitud.email).first()

    if usuario and usuario.activo:
        otp = generar_otp()
        token = generar_token_seguro()

        db.query(PasswordResetToken).filter(
            PasswordResetToken.usuario_id == usuario.id,
            PasswordResetToken.usado == False  # noqa: E712
        ).update({"usado": True})

        nuevo_token = PasswordResetToken(
            id=str(uuid4()),
            usuario_id=str(usuario.id),
            token_hash=hash_token(token),
            otp_hash=hash_token(otp),
            expira_en=datetime.utcnow() + timedelta(minutes=config.PASSWORD_RESET_EXPIRE_MINUTES),
            usado=False
        )
        db.add(nuevo_token)
        db.commit()

        enviar_correo_recuperacion_password(usuario.email, otp, token)

    return ForgotPasswordResponse()


def reset_password(solicitud: ResetPasswordRequest, db: Session) -> None:
    """
    Completa la recuperación de contraseña validando el token + OTP.
    """
    token_hash = hash_token(solicitud.token)
    otp_hash = hash_token(solicitud.otp)

    registro_token = db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == token_hash,
        PasswordResetToken.usado == False  # noqa: E712
    ).first()

    if (
        not registro_token
        or registro_token.otp_hash != otp_hash
        or registro_token.expira_en < datetime.utcnow()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token u OTP inválido o expirado"
        )

    usuario = db.query(Usuario).filter(Usuario.id == registro_token.usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token u OTP inválido o expirado")

    usuario.password_hash = hash_password(solicitud.nueva_password)
    invalidar_sesiones_usuario(db, usuario)
    registro_token.usado = True
    db.commit()
