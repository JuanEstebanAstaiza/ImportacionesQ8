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
	/** Su correo tiene dos perfiles y falta que diga con cuál entra. */
	elegir_perfil?: boolean;
	/** Se registró para publicar lotes: su inicio es «Mis lotes». */
	vende_lotes?: boolean;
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
	vende_lotes?: boolean;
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
	perfiles?: { perfil: "comprador" | "empresa"; empresa: string | null; actual: boolean }[];
	vende_lotes?: boolean;
	/** Persona natural o empresa, NIT y ciudad: se piden con la primera solicitud. */
	faltan_datos_negocio?: boolean;
}

export interface AuthErrorResponse {
	detail?: string;
}
