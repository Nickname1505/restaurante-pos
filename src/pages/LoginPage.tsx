import { useEffect, useRef, useState } from "react";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/api";
import "../styles/Auth.css";
import "../styles/Login.css";

// Orden visual del teclado numérico utilizado en terminales táctiles.
const keypad = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "delete", "0", "clear"];
const PIN_LENGTH = 6;
const branchName = import.meta.env.VITE_BRANCH_NAME?.trim() || "Sucursal Centro";

/** Convierte los segundos restantes a un reloj mm:ss. */
function formatCountdown(totalSeconds: number) {
  const minutes = Math.floor(totalSeconds / 60).toString().padStart(2, "0");
  const seconds = (totalSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${seconds}`;
}

/** Pantalla de acceso por PIN con teclado y bloqueo temporal visible. */
export function LoginPage() {
  const { login, retryConnection, sessionEnded } = useAuth();
  const pinInput = useRef<HTMLInputElement>(null);
  const retryButton = useRef<HTMLButtonElement>(null);
  const currentPin = useRef("");
  const requestPending = useRef(false);
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isServerOnline, setIsServerOnline] = useState(true);
  const [lockout, setLockout] = useState<{ expiresAt: number; remaining: number } | null>(null);
  const lockoutDeadline = lockout?.expiresAt;
  const isLocked = lockout !== null;

  useEffect(() => {
    if (lockoutDeadline === undefined) return;

    const refreshLockout = () => {
      const remaining = Math.ceil((lockoutDeadline - Date.now()) / 1_000);
      if (remaining <= 0) {
        setLockout(null);
        setError(null);
        pinInput.current?.focus();
        return;
      }
      setLockout({ expiresAt: lockoutDeadline, remaining });
    };

    const timer = window.setInterval(refreshLockout, 1_000);
    window.addEventListener("focus", refreshLockout);
    document.addEventListener("visibilitychange", refreshLockout);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshLockout);
      document.removeEventListener("visibilitychange", refreshLockout);
    };
  }, [lockoutDeadline]);

  useEffect(() => {
    if (error && !isLocked) (isServerOnline ? pinInput : retryButton).current?.focus();
  }, [error, isLocked, isServerOnline]);

  const submitPin = async (completePin: string) => {
    requestPending.current = true;
    setIsSubmitting(true);
    try {
      await login(completePin);
    } catch (submitError) {
      const unavailable = submitError instanceof ApiError && (submitError.status === 0 || submitError.status >= 500);
      setIsServerOnline(!unavailable);
      if (submitError instanceof ApiError && submitError.retryAfterSeconds > 0) {
        const remaining = submitError.retryAfterSeconds;
        setLockout({ expiresAt: Date.now() + remaining * 1_000, remaining });
      }
      setError(submitError instanceof Error ? submitError.message : "No fue posible iniciar sesión");
      currentPin.current = "";
      setPin("");
    } finally {
      requestPending.current = false;
      setIsSubmitting(false);
    }
  };

  const updatePin = (value: string) => {
    if (isLocked || requestPending.current) return;
    if (value.length > PIN_LENGTH) {
      setError("El PIN debe contener exactamente 6 dígitos.");
      return;
    }

    const nextPin = value.replace(/\D/g, "");
    currentPin.current = nextPin;
    setPin(nextPin);
    setError(null);
    if (nextPin.length === PIN_LENGTH) void submitPin(nextPin);
  };

  const pressKey = (key: string) => {
    if (key === "clear") updatePin("");
    else if (key === "delete") updatePin(currentPin.current.slice(0, -1));
    else updatePin(currentPin.current + key);
  };

  return (
    <main className="login-screen">
      <div className="login-layout">
        <header className="login-brand">
          <BrandLogo twoTone />
          <div><strong>Restaurante</strong><small>MANAGER POS</small></div>
        </header>
        <section className="pin-card" aria-labelledby="login-title">
          <h1 id="login-title">Iniciar sesión</h1>
          <p id="pin-instructions">Ingresa tu PIN de 6 dígitos</p>
          {sessionEnded && <p className="session-notice" id="session-notice" role="status">Tu sesión terminó. Ingresa tu PIN para volver a entrar.</p>}
          <div className="pin-entry">
            <div className="pin-dots" aria-hidden="true">
              {Array.from({ length: PIN_LENGTH }, (_, index) => <span className={index < pin.length ? "is-filled" : ""} key={index} />)}
            </div>
            <input
              ref={pinInput}
              type="password"
              inputMode="none"
              autoComplete="off"
              autoFocus
              aria-label="PIN de 6 dígitos"
              aria-describedby={error ? "pin-error" : sessionEnded ? "session-notice" : undefined}
              aria-invalid={Boolean(error) && !isLocked && isServerOnline}
              value={pin}
              onChange={(event) => updatePin(event.target.value)}
              readOnly={isSubmitting || isLocked}
            />
          </div>
          <div className="pin-keypad" role="group" aria-label="Teclado numérico">
            {keypad.map((key) => {
              const isAction = key === "delete" || key === "clear";
              return (
                <button
                  type="button"
                  key={key}
                  className={isAction ? "pin-key-action" : "pin-digit"}
                  aria-label={key === "delete" ? "Borrar último dígito" : undefined}
                  onClick={() => pressKey(key)}
                  disabled={isSubmitting || isLocked}
                >
                  {key === "delete" ? "←" : key === "clear" ? "Limpiar" : key}
                </button>
              );
            })}
          </div>
          <p className="pin-status" role="status">{isSubmitting ? "Validando…" : ""}</p>
          <p className="form-error pin-error" id="pin-error" role="alert">{error}</p>
          {lockout && <p className="pin-status">Intenta nuevamente en {formatCountdown(lockout.remaining)}</p>}
          <small className="auth-help">Tu PIN es personal. No lo compartas con otros empleados.</small>
        </section>
        <footer className="login-footer">
          <p className="login-server" data-online={isServerOnline}>
            <span aria-hidden="true" />
            {isServerOnline ? "Servidor local (activo)" : "Servidor local no disponible"}
          </p>
          <small>{branchName}</small>
          {!isServerOnline && (
            <button ref={retryButton} className="login-retry" type="button" disabled={isSubmitting} onClick={() => void retryConnection()}>
              Reintentar conexión
            </button>
          )}
        </footer>
      </div>
    </main>
  );
}
