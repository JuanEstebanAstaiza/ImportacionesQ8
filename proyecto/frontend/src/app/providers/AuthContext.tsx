import {
  createContext,
  useEffect,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  CurrentUserResponse,
  LoginOtpRequest,
  LoginRequest,
  LoginResponse,
} from "@/types/auth";
import { authService } from "@/services/auth.service";
import {
  AVISO_SESION_KEY,
  SESSION_EXPIRED_EVENT,
  clearStoredToken,
  getStoredToken,
  setStoredRole,
  setStoredToken,
} from "@/services/api-client";
import { mapBackendRoleToAppRole, type AppUserRole } from "@/utils/auth-roles";

interface AuthContextValue {
  isAuthenticated: boolean;
  isInitializing: boolean;
  token: string | null;
  user: CurrentUserResponse | null;
  creditos: number;
  appRole: AppUserRole | null;
  signIn: (payload: LoginRequest) => Promise<LoginResponse>;
  verifyLoginOtp: (payload: LoginOtpRequest, email: string) => Promise<LoginResponse>;
  /** Abre la sesión con una respuesta que ya trae el acceso (cuenta activada, Google, otro perfil). */
  iniciarSesionCon: (sesion: LoginResponse, email: string) => Promise<void>;
  signOut: () => Promise<void>;
  signOutEverywhere: () => Promise<void>;
  /** Vuelve a pedir `/usuarios/me`: saldo de puntos y tier cambian en el servidor. */
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string | null>(() => getStoredToken());

  const clearSession = useCallback(async () => {
    clearStoredToken();
    setToken(null);
    queryClient.removeQueries({ queryKey: ["auth", "me"] });
  }, [queryClient]);

  const meQuery = useQuery({
    queryKey: ["auth", "me", token],
    queryFn: () => authService.getCurrentUser(token ?? undefined),
    enabled: Boolean(token),
    retry: false,
    refetchOnWindowFocus: false,
    staleTime: 60_000,
  });

  const completeAuthenticatedSession = useCallback(
    async (loginResponse: LoginResponse, email: string) => {
      if (!loginResponse.access_token || !loginResponse.rol) {
        throw new Error(loginResponse.mensaje || "El login no devolvió access_token y rol");
      }

      const newToken = loginResponse.access_token;

      // 1) Guarda token y rol sincrónicamente antes de cualquier render/react-query.
      setStoredToken(newToken);
      setStoredRole(loginResponse.rol);

      // 2) Puebla la caché de /me para el nuevo token antes de actualizar el estado de React.
      let currentUser: CurrentUserResponse;
      try {
        currentUser = await authService.getCurrentUser(newToken);
      } catch {
        currentUser = {
          id: loginResponse.user_id ?? "pending",
          email,
          rol: loginResponse.rol,
          importador_id: null,
          nombre: null,
          telefono: null,
          foto_url: null,
          activo: true,
          perfil_completo: Boolean(loginResponse.perfil_completo),
          fecha_creacion: new Date().toISOString(),
        };
      }
      queryClient.setQueryData(["auth", "me", newToken], currentUser);

      // 3) Por último actualiza el estado de React para disparar el re-render.
      try {
        sessionStorage.removeItem(AVISO_SESION_KEY);
      } catch {
        // El aviso de sesión vencida solo vive en esta pestaña.
      }
      setToken(newToken);
    },
    [queryClient],
  );

  const signIn = useCallback(
    async (payload: LoginRequest) => {
      const normalizedPayload: LoginRequest = {
        email: String(payload.email ?? "").trim(),
        password: String(payload.password ?? ""),
        rol: payload.rol,
      };

      if (!normalizedPayload.email || !normalizedPayload.password) {
        throw new Error("Email y contraseña son obligatorios");
      }

      const loginResponse = await authService.login(normalizedPayload);
      const otpGate = loginResponse as LoginResponse & {
        require_otp?: boolean;
        status?: string;
      };
      if (loginResponse.requiere_otp || otpGate.require_otp === true || otpGate.status === "otp_required") {
        return loginResponse;
      }

      await completeAuthenticatedSession(loginResponse, normalizedPayload.email);
      return loginResponse;
    },
    [completeAuthenticatedSession],
  );

  const verifyLoginOtp = useCallback(
    async (payload: LoginOtpRequest, email: string) => {
      const normalizedOtp = String(payload.otp ?? "").trim();
      if (!payload.challenge_token || normalizedOtp.length !== 6) {
        throw new Error("Debes ingresar un código OTP válido de 6 dígitos");
      }

      const loginResponse = await authService.verifyLoginOtp({
        challenge_token: payload.challenge_token,
        otp: normalizedOtp,
      });
      await completeAuthenticatedSession(loginResponse, String(email ?? "").trim());
      return loginResponse;
    },
    [completeAuthenticatedSession],
  );

  const signOut = useCallback(async () => {
    const activeToken = getStoredToken();
    if (activeToken) {
      await authService.logout(activeToken).catch(() => undefined);
    }
    await clearSession();
  }, [clearSession]);

  const signOutEverywhere = useCallback(async () => {
    const activeToken = getStoredToken();
    try {
      if (activeToken) {
        await authService.logoutAll(activeToken);
      }
    } finally {
      await clearSession();
    }
  }, [clearSession]);

  useEffect(() => {
    function handleSessionExpired() {
      void clearSession();
    }

    window.addEventListener(SESSION_EXPIRED_EVENT, handleSessionExpired);
    return () => {
      window.removeEventListener(SESSION_EXPIRED_EVENT, handleSessionExpired);
    };
  }, [clearSession]);

  const refreshUser = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
  }, [queryClient]);

  const user = meQuery.data ?? null;
  const normalizedUserRole = String(user?.rol ?? "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
  const mappedRole = user ? mapBackendRoleToAppRole(user.rol) : null;
  const appRole = mappedRole ?? (normalizedUserRole.includes("admin") ? "admin" : null);

  const value = useMemo<AuthContextValue>(
    () => ({
      isAuthenticated: Boolean(token && user),
      isInitializing: Boolean(token) && meQuery.isLoading,
      token,
      user,
      creditos: Number(user?.puntos_cotizacion ?? 0),
      appRole,
      signIn,
      verifyLoginOtp,
      iniciarSesionCon: completeAuthenticatedSession,
      signOut,
      signOutEverywhere,
      refreshUser,
    }),
    [token, user, appRole, signIn, verifyLoginOtp, completeAuthenticatedSession, signOut, signOutEverywhere, refreshUser, meQuery.isLoading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuthContext() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuthContext debe usarse dentro de AuthProvider");
  }
  return context;
}