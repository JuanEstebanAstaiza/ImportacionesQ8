export type BackendAuthRole = "solicitante" | "importador" | "admin" | "asesor" | "maquiladora";

export interface LoginRequest {
	email: string;
	password: string;
	device_token?: string;
	/** Rol elegido en el selector de login; el backend lo valida contra el real. */
	rol?: BackendAuthRole;
}

export interface LoginResponse {
	requiere_otp?: boolean;
	motivo_otp?: string | null;
	challenge_token?: string | null;
	mensaje?: string | null;
	access_token?: string | null;
	token_type: "bearer";
	user_id?: string | null;
	rol?: BackendAuthRole | null;
	perfil_completo?: boolean | null;
}

export interface RegisterRequest {
	email: string;
	password: string;
	rol: "solicitante" | "importador" | "admin";
	tipo_persona: "natural" | "juridica";
	nit?: string;
	razon_social?: string;
	tipo_documento?: string;
	numero_documento?: string;
	nombre?: string;
	apellido?: string;
	indicativo_pais_telefono: string;
	telefono: string;
	nombre_negocio?: string;
	tipo_negocio?: string;
	ciudad?: string;
	acepto_terminos: boolean;
	acepto_politica_datos: boolean;
	acepto_promociones?: boolean;
	codigo_referido?: string;
}

export interface RegisterImporterRequest {
	email: string;
	password: string;
	nombre_empresa: string;
	nit: string;
	nombre_representante: string;
	indicativo_pais_telefono: string;
	telefono: string;
	acepto_terminos: boolean;
	acepto_politica_datos: boolean;
	acepto_promociones?: boolean;
}

export interface RegisterResponse {
	user_id: string;
	email: string;
	requiere_verificacion: boolean;
	/** false: la cuenta quedó creada pero el correo con el código no salió. */
	correo_enviado?: boolean;
	en_lista_espera?: boolean;
	mensaje: string;
}

export interface AcceptInvitationRequest {
	token: string;
	password: string;
	nombre?: string;
	acepta_terminos: boolean;
}

export interface VerifyEmailRequest {
	email: string;
	otp: string;
	device_token?: string;
}

export interface LoginOtpRequest {
	challenge_token: string;
	otp: string;
}

export interface ResendOtpRequest {
	email: string;
	proposito: "verificacion_email" | "login_tardio";
	challenge_token?: string;
}

export interface ResendOtpResponse {
	mensaje: string;
	challenge_token?: string | null;
}

export interface ForgotPasswordRequest {
	email: string;
}

export interface ForgotPasswordResponse {
	mensaje: string;
}

export interface ResetPasswordRequest {
	token: string;
	otp: string;
	nueva_password: string;
}

export interface CurrentUserResponse {
	id: string;
	email: string;
	rol: BackendAuthRole;
	importador_id: string | null;
	nombre: string | null;
	telefono: string | null;
	foto_url: string | null;
	activo: boolean;
	perfil_completo: boolean;
	fecha_creacion: string;
	tier?: string;
	puntos_cotizacion?: number;
	/** Cuenta de prueba: franja fija que lo recuerda. */
	cuenta_prueba?: boolean;
	/** Equipo de una importadora: qué puede hacer (shared/permisos). */
	roles_equipo?: string[];
	permisos?: string[];
}

export interface AuthErrorResponse {
	detail?: string;
}
