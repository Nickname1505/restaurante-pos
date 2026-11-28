const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

type UnauthorizedHandler = (rejectedToken: string) => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

/** Suscribe el contexto sin guardar el token ni acoplar Fetch a React. */
export function onUnauthorized(handler: UnauthorizedHandler): () => void {
  unauthorizedHandler = handler;
  return () => { if (unauthorizedHandler === handler) unauthorizedHandler = null; };
}

export class ApiError extends Error {
  status: number;
  retryAfterSeconds: number;

  /** Conserva código HTTP y tiempo de bloqueo además del mensaje legible. */
  constructor(message: string, status: number, retryAfterSeconds = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

/** Traduce errores de FastAPI a un mensaje breve para la interfaz. */
function getErrorMessage(body: unknown): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    // Los bloqueos incluyen un objeto con mensaje y duración para activar el countdown.
    if (typeof detail === "object" && detail !== null && "message" in detail) {
      const message = (detail as { message: unknown }).message;
      if (typeof message === "string") return message;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      return first.msg ?? "Los datos enviados no son válidos";
    }
  }
  return "No fue posible completar la operación";
}

/** Obtiene la duración del bloqueo desde el encabezado o desde el cuerpo de respaldo. */
function getRetryAfterSeconds(response: Response, body: unknown): number {
  const headerSeconds = Number.parseInt(response.headers.get("Retry-After") ?? "0", 10);
  if (Number.isFinite(headerSeconds) && headerSeconds > 0) return headerSeconds;

  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "object" && detail !== null && "retry_after_seconds" in detail) {
      const bodySeconds = Number((detail as { retry_after_seconds: unknown }).retry_after_seconds);
      if (Number.isFinite(bodySeconds) && bodySeconds > 0) return Math.ceil(bodySeconds);
    }
  }
  return 0;
}

/** Ejecuta solicitudes contra la API local y adjunta el JWT cuando es necesario. */
export async function apiRequest<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const connectionError = () => new ApiError(
    options.signal?.reason?.name === "TimeoutError"
      ? "El servidor local tardó demasiado en responder."
      : "No se pudo conectar con el servidor local.",
    0,
  );

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
  } catch {
    throw connectionError();
  }

  // Limpiar inmediatamente; un cuerpo lento o inválido no retrasa el cierre.
  if (response.status === 401 && token) unauthorizedHandler?.(token);
  const body = response.status === 204 ? null : await response.json().catch(() => {
    if (response.ok && options.signal?.aborted) throw connectionError();
    return null;
  });
  if (!response.ok) {
    // Conserva el tiempo del bloqueo para que la pantalla actualice el reloj cada segundo.
    const retryAfterSeconds = getRetryAfterSeconds(response, body);
    throw new ApiError(getErrorMessage(body), response.status, retryAfterSeconds);
  }
  return body as T;
}
