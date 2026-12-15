import type {
  CurrentUserResponse,
  ForgotPasswordRequest,
  ForgotPasswordResponse,
  LoginOtpRequest,
  LoginRequest,
  LoginResponse,
  ResendOtpRequest,
  ResendOtpResponse,
  ResetPasswordRequest,
  RegisterImporterRequest,
  RegisterRequest,
  RegisterResponse,
  AcceptInvitationRequest,
  VerifyEmailRequest,
} from "@/types/auth";
import { apiRequest } from "@/services/api-client";
import { getDeviceToken } from "@/services/device-id";

/** Lo que ve quien abre el enlace de su invitación. */
export interface InvitacionEquipo {
  empresa: string;
  invitador: string;
  nombre: string | null;
  email: string;
  roles: string[];
}

export const authService = {
  register(payload: RegisterRequest): Promise<RegisterResponse> {
    return apiRequest<RegisterResponse>("/auth/register", {
      method: "POST",
      body: payload,
    });
  },

  registerImporter(payload: RegisterImporterRequest): Promise<RegisterResponse> {
    return apiRequest<RegisterResponse>("/auth/register-importador", {
      method: "POST",
      body: payload,
    });
  },

  getInvitation(token: string): Promise<InvitacionEquipo> {
    return apiRequest<InvitacionEquipo>("/auth/invitacion", { method: "POST", body: { token } });
  },

  acceptInvitation(payload: AcceptInvitationRequest): Promise<{ mensaje: string; email: string }> {
    return apiRequest<{ mensaje: string; email: string }>("/auth/aceptar-invitacion", {
      method: "POST",
      body: payload,
    });
  },

  logoutAll(token?: string): Promise<void> {
    return apiRequest<void>("/auth/logout-all", {
      method: "POST",
      token,
    });
  },

  login(payload: LoginRequest): Promise<LoginResponse> {
    return apiRequest<LoginResponse>("/auth/login", {
      method: "POST",
      body: { ...payload, device_token: getDeviceToken() },
    });
  },

  verifyLoginOtp(payload: LoginOtpRequest): Promise<LoginResponse> {
    return apiRequest<LoginResponse>("/auth/login/verificar-otp", {
      method: "POST",
      body: payload,
    });
  },

  resendOtp(payload: ResendOtpRequest): Promise<ResendOtpResponse> {
    return apiRequest<ResendOtpResponse>("/auth/reenviar-otp", {
      method: "POST",
      body: payload,
    });
  },

  getCurrentUser(token?: string): Promise<CurrentUserResponse> {
    return apiRequest<CurrentUserResponse>("/usuarios/me", {
      method: "GET",
      token,
    });
  },

  forgotPassword(payload: ForgotPasswordRequest): Promise<ForgotPasswordResponse> {
    return apiRequest<ForgotPasswordResponse>("/auth/forgot-password", {
      method: "POST",
      body: payload,
    });
  },

  verifyEmail(payload: VerifyEmailRequest): Promise<LoginResponse> {
    return apiRequest<LoginResponse>("/auth/verificar-email", {
      method: "POST",
      body: { ...payload, device_token: getDeviceToken() },
    });
  },

  resetPassword(payload: ResetPasswordRequest): Promise<void> {
    return apiRequest<void>("/auth/reset-password", {
      method: "POST",
      body: payload,
    });
  },

  logout(token?: string): Promise<void> {
    return apiRequest<void>("/auth/logout", {
      method: "POST",
      token,
    });
  },
};
