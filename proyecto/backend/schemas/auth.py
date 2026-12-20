from pydantic import BaseModel, EmailStr, Field, model_validator, field_validator
from typing import Optional
from utils.password_policy import password_cumple_politica


class ConsentimientosRegistro(BaseModel):
    acepto_terminos: bool
    acepto_politica_datos: bool
    acepto_promociones: bool = False

    @model_validator(mode="after")
    def validar_aceptaciones(self):
        if not self.acepto_terminos:
            raise ValueError("Debes aceptar los Términos de uso para registrarte")
        if not self.acepto_politica_datos:
            raise ValueError("Debes autorizar el tratamiento de datos para registrarte")
        return self


class RegistroRequest(BaseModel):
    """
    Registro público de solicitante (persona natural o jurídica).

    Solo el rol "solicitante" puede auto-registrarse (ver `services/auth_service.py`).
    Los campos obligatorios difieren según `tipo_persona`:
    - "juridica": `nit`, `razon_social`, `telefono` + `indicativo_pais_telefono`
    - "natural": `numero_documento`, `tipo_documento`, `nombre`, `apellido`,
      `telefono` + `indicativo_pais_telefono`

    En ambos casos, `acepto_politica_datos` debe ser `true`.
    """
    email: EmailStr
    password: str = Field(..., min_length=8, description="La contraseña debe tener al menos 8 caracteres")
    rol: str = Field(..., description="Rol del usuario. El auto-registro público solo permite 'solicitante'")
    tipo_persona: str = Field(..., description="'natural' o 'juridica'")

    # Persona jurídica
    nit: Optional[str] = Field(None, description="NIT de la empresa (obligatorio si tipo_persona='juridica')")
    razon_social: Optional[str] = Field(None, description="Nombre de la empresa (obligatorio si tipo_persona='juridica')")

    # Persona natural
    tipo_documento: Optional[str] = Field(None, description="Cédula, pasaporte, cédula de extranjería, etc. (obligatorio si tipo_persona='natural')")
    numero_documento: Optional[str] = Field(None, description="Número de documento (obligatorio si tipo_persona='natural')")
    nombre: Optional[str] = Field(None, description="Nombre (obligatorio si tipo_persona='natural')")
    apellido: Optional[str] = Field(None, description="Apellido (obligatorio si tipo_persona='natural')")

    # Comunes a ambos tipos
    indicativo_pais_telefono: str = Field(..., description="Indicativo de país del teléfono, ej. '+57'")
    telefono: str = Field(..., description="Número de teléfono sin el indicativo de país")
    nombre_negocio: Optional[str] = Field(None, max_length=255)
    tipo_negocio: Optional[str] = Field(None, max_length=120)
    ciudad: Optional[str] = Field(None, max_length=120)
    acepto_terminos: bool = False
    acepto_politica_datos: bool = Field(..., description="Debe ser true: aceptación de la política de tratamiento de datos")
    acepto_promociones: bool = False
    codigo_referido: Optional[str] = Field(None, description="Código de referido opcional al registrarse")

    @field_validator("password")
    @classmethod
    def validar_password(cls, v: str) -> str:
        if not password_cumple_politica(v):
            raise ValueError("La contraseña debe tener al menos 8 caracteres, una letra y un dígito")
        return v

    @model_validator(mode="after")
    def validar_campos_condicionales(self):
        if self.tipo_persona not in ("natural", "juridica"):
            raise ValueError("tipo_persona debe ser 'natural' o 'juridica'")

        if not self.acepto_terminos:
            raise ValueError("Debes aceptar los Términos de uso para registrarte")
        if not self.acepto_politica_datos:
            raise ValueError("Debes autorizar el tratamiento de datos para registrarte")

        if self.tipo_persona == "juridica":
            faltantes = [campo for campo in ("nit", "razon_social") if not getattr(self, campo)]
            if faltantes:
                raise ValueError(f"Para persona jurídica son obligatorios: {', '.join(faltantes)}")
        else:  # natural
            faltantes = [campo for campo in ("nombre",) if not getattr(self, campo)]
            if faltantes:
                raise ValueError(f"Para persona natural son obligatorios: {', '.join(faltantes)}")

        return self


class RegistroImportadorRequest(ConsentimientosRegistro):
    email: EmailStr
    password: str = Field(..., min_length=8)
    nombre_empresa: str = Field(..., min_length=2, max_length=255)
    nit: str = Field(..., min_length=5, max_length=50)
    nombre_representante: str = Field(..., min_length=2, max_length=255)
    # Se registra desde Liquidaciones para publicar lotes.
    vende_lotes: bool = False
    indicativo_pais_telefono: str = Field(..., pattern=r"^\+\d{1,4}$")
    telefono: str = Field(..., min_length=7, max_length=30)

    @field_validator("password")
    @classmethod
    def validar_password(cls, v: str) -> str:
        if not password_cumple_politica(v):
            raise ValueError("La contraseña debe tener al menos 8 caracteres, una letra y un dígito")
        return v

    @field_validator("nit", "nombre_empresa", "nombre_representante", "telefono")
    @classmethod
    def normalizar_texto(cls, v: str) -> str:
        return v.strip()


class AceptarInvitacionRequest(BaseModel):
    token: str = Field(..., min_length=32, max_length=128)
    password: str = Field(..., min_length=8)
    # Solo hace falta si la invitación no lo traía.
    nombre: Optional[str] = Field(None, max_length=80)
    acepta_terminos: bool = False

    @field_validator("password")
    @classmethod
    def validar_password(cls, v: str) -> str:
        if not password_cumple_politica(v):
            raise ValueError("La contraseña debe tener al menos 8 caracteres, una letra y un dígito")
        return v


class ConsultarInvitacionRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=128)


class InvitacionPublicaResponse(BaseModel):
    """Lo que ve quien abre el enlace de su invitación."""
    empresa: str
    invitador: str
    nombre: Optional[str] = None
    email: str
    roles: list[str]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    # Rol elegido en el selector de la pantalla de login. Opcional para no
    # romper integraciones antiguas, pero si viene se valida contra el rol
    # real del usuario (ver `login_user`): el selector deja de ser decorativo.
    rol: Optional[str] = None
    device_token: Optional[str] = Field(
        None, min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$"
    )


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    # Mensaje genérico siempre igual, exista o no el email, para evitar
    # enumeración de usuarios registrados.
    mensaje: str = "Si el correo está registrado, recibirás un enlace y un código para restablecer tu contraseña"


class ResetPasswordRequest(BaseModel):
    token: str
    otp: str = Field(..., min_length=6, max_length=6)
    nueva_password: str = Field(..., min_length=8, description="La contraseña debe tener al menos 8 caracteres")

    @field_validator("nueva_password")
    @classmethod
    def validar_nueva_password(cls, v: str) -> str:
        if not password_cumple_politica(v):
            raise ValueError("La contraseña debe tener al menos 8 caracteres, una letra y un dígito")
        return v


class RegistroPendienteResponse(BaseModel):
    """Registro creado; falta verificar email con OTP antes de obtener JWT."""
    user_id: str
    email: str
    requiere_verificacion: bool = True
    # False: la cuenta se creó pero el correo con el código no salió.
    correo_enviado: bool = True
    en_lista_espera: bool = False
    mensaje: str = "Te enviamos un código de 6 dígitos a tu correo para activar la cuenta"


class VerificarEmailRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=6, max_length=6)
    device_token: Optional[str] = Field(
        None, min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$"
    )


class ReenviarOtpRequest(BaseModel):
    email: EmailStr
    proposito: str = Field(..., description="'verificacion_email' o 'login_tardio'")
    challenge_token: Optional[str] = None


class ReenviarOtpResponse(BaseModel):
    mensaje: str = "Si el correo aplica, recibirás un nuevo código de verificación"
    challenge_token: Optional[str] = None


class LoginOtpRequest(BaseModel):
    challenge_token: str
    otp: str = Field(..., min_length=6, max_length=6)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    rol: str


class LoginResponse(BaseModel):
    """
    Login normal: access_token + datos de usuario.
    Login tardío (>72h): requiere_otp=True + challenge_token (sin JWT hasta OTP).
    """
    requiere_otp: bool = False
    motivo_otp: Optional[str] = None
    challenge_token: Optional[str] = None
    mensaje: Optional[str] = None
    access_token: Optional[str] = None
    token_type: str = "bearer"
    user_id: Optional[str] = None
    rol: Optional[str] = None
    perfil_completo: Optional[bool] = None
    # Su correo tiene dos perfiles y no ha dicho con cuál entrar siempre (`POST /auth/perfil`).
    elegir_perfil: bool = False
