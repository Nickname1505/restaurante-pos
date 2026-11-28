import type { AuthResponse, Employee } from "../types/auth";
import { apiRequest } from "./api";

const AUTH_TIMEOUT_MS = 12_000;

export const authService = {
  /** Consulta si la instalación necesita crear al primer administrador. */
  getSetupStatus: () => apiRequest<{ needs_setup: boolean }>("/api/setup/status", {
    cache: "no-store",
    signal: AbortSignal.timeout(AUTH_TIMEOUT_MS),
  }),

  /** Registra al administrador inicial y recibe su primera sesión. */
  createInitialAdmin: (name: string, pin: string, setupSecret: string) =>
    apiRequest<AuthResponse>("/api/setup/admin", {
      method: "POST",
      headers: { "X-Setup-Secret": setupSecret },
      body: JSON.stringify({ name, pin }),
    }),

  /** Intercambia un PIN válido por un JWT y el perfil del empleado. */
  login: (pin: string) =>
    apiRequest<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ pin }),
      signal: AbortSignal.timeout(AUTH_TIMEOUT_MS),
    }),

  /** Revalida la sesión que permanece en memoria. */
  getSession: (token: string) => apiRequest<Employee>("/api/auth/me", {
    signal: AbortSignal.timeout(AUTH_TIMEOUT_MS),
  }, token),
};
