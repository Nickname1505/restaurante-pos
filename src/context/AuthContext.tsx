import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authService } from "../services/authService";
import { onUnauthorized } from "../services/api";
import type { Employee, Permission } from "../types/auth";

const TOKEN_KEY = "restaurant_pos_session";

type AuthContextValue = {
  employee: Employee | null;
  token: string | null;
  isLoading: boolean;
  needsSetup: boolean;
  connectionError: string | null;
  sessionEnded: boolean;
  login: (pin: string) => Promise<void>;
  createInitialAdmin: (name: string, pin: string, setupSecret: string) => Promise<void>;
  logout: () => void;
  retryConnection: () => Promise<void>;
  canAccess: (permission: Permission) => boolean;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  // Centraliza la sesión para que todas las vistas compartan el mismo empleado y JWT.
  const [employee, setEmployee] = useState<Employee | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const activeToken = useRef<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [sessionEnded, setSessionEnded] = useState(false);

  const initialize = async () => {
    // Comprueba el servidor y, si existe, la sesión que permanece en memoria.
    setIsLoading(true);
    setConnectionError(null);
    try {
      const setup = await authService.getSetupStatus();
      setNeedsSetup(setup.needs_setup);
      if (setup.needs_setup) {
        activeToken.current = null;
        setToken(null);
        setEmployee(null);
      } else if (token) {
        try {
          setEmployee(await authService.getSession(token));
        } catch {
          activeToken.current = null;
          setToken(null);
          setEmployee(null);
        }
      }
    } catch (error) {
      setConnectionError(error instanceof Error ? error.message : "Servidor local no disponible");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    // Borrar restos de versiones antiguas sin leer ni restaurar sus credenciales.
    try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* El almacenamiento puede estar deshabilitado. */ }
    return onUnauthorized((rejectedToken) => {
      // Un 401 tardío de una sesión anterior no cierra un login más reciente.
      if (activeToken.current === rejectedToken) {
        activeToken.current = null;
        setToken(null);
        setEmployee(null);
        setSessionEnded(true);
      }
    });
  }, []);

  useEffect(() => {
    void initialize();
    // La sesión se valida una sola vez al iniciar la aplicación.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveSession = (accessToken: string, authenticatedEmployee: Employee) => {
    // El JWT vive exclusivamente en memoria y se pierde al cerrar/recargar.
    activeToken.current = accessToken;
    setToken(accessToken);
    setEmployee(authenticatedEmployee);
    setNeedsSetup(false);
    setSessionEnded(false);
  };

  const login = async (pin: string) => {
    // Solicita un JWT usando el PIN y guarda el perfil autenticado.
    const response = await authService.login(pin);
    saveSession(response.access_token, response.employee);
  };

  const createInitialAdmin = async (name: string, pin: string, setupSecret: string) => {
    // Completa el primer inicio y entra directamente como administrador.
    const response = await authService.createInitialAdmin(name, pin, setupSecret);
    saveSession(response.access_token, response.employee);
  };

  const logout = () => {
    // Elimina el JWT local para regresar inmediatamente al login.
    activeToken.current = null;
    setToken(null);
    setEmployee(null);
    setSessionEnded(false);
  };

  const value = useMemo<AuthContextValue>(() => ({
    employee,
    token,
    isLoading,
    needsSetup,
    connectionError,
    sessionEnded,
    login,
    createInitialAdmin,
    logout,
    retryConnection: initialize,
    // El administrador tiene acceso global; los demás dependen de su lista exacta.
    canAccess: (permission) => employee?.role === "administrador" || employee?.permissions.includes(permission) || false,
  // Las funciones usan el estado vigente del proveedor.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [employee, token, isLoading, needsSetup, connectionError, sessionEnded]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  // Evita consumir autenticación fuera del proveedor global.
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth debe utilizarse dentro de AuthProvider");
  return context;
}
