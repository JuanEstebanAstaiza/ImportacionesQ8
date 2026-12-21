import { apiRequest } from "@/services/api-client";
import { getDeviceToken } from "@/services/device-id";
import type { LoginResponse, RegisterResponse } from "@/types/auth";

/** Entrar con el correo, sin elegir rol. Ver backend/services/entrada.py. */

export type Perfil = "comprador" | "empresa";

export interface PerfilCuenta {
  perfil: Perfil;
  empresa: string | null;
  actual: boolean;
}

export interface DatosPersona {
  nombre: string;
  apellido: string;
  indicativo_pais_telefono: string;
  telefono: string;
  acepto_terminos: boolean;
  acepto_politica_datos: boolean;
}

export type RespuestaGoogle =
  | { nuevo: false; sesion: LoginResponse }
  | { nuevo: true; email: string; nombre: string; apellido: string };

export interface DatosNegocio {
  tipo_persona: "natural" | "juridica";
  nit?: string;
  numero_documento?: string;
  nombre_negocio?: string;
  ciudad: string;
}

const enviar = <T>(ruta: string, body: object) => apiRequest<T>(ruta, { method: "POST", body });

export const entradaService = {
  consultar: (email: string) => enviar<{ existe: boolean; nombre: string | null }>("/auth/entrar", { email }),
  pedirCodigo: (email: string) =>
    enviar<{ challenge_token: string; reenviar_en_segundos: number }>("/auth/entrar/codigo", { email, device_token: getDeviceToken() }),
  crearCuenta: (datos: DatosPersona & { email: string; password: string; codigo_referido?: string }) =>
    enviar<RegisterResponse>("/auth/crear-cuenta", datos),
  conGoogle: (credencial: string) => enviar<RespuestaGoogle>("/auth/google", { credencial, device_token: getDeviceToken() }),
  crearConGoogle: (credencial: string, datos: DatosPersona) =>
    enviar<LoginResponse>("/auth/google/crear-cuenta", { ...datos, credencial, device_token: getDeviceToken() }),
  /** `token`: la sesión recién abierta, si todavía no es la de la app. */
  elegirPerfil: (perfil: Perfil, recordar?: boolean, token?: string) =>
    apiRequest<LoginResponse>("/auth/perfil", { method: "POST", body: { perfil, recordar }, token }),
  agregarComprador: () =>
    enviar<{ perfiles: PerfilCuenta[] }>("/auth/perfil/comprador", { acepto_terminos: true, acepto_politica_datos: true }),
  guardarDatosNegocio: (datos: DatosNegocio) => apiRequest("/usuarios/me/negocio", { method: "PUT", body: datos }),
};
