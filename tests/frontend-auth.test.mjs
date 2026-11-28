import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

// Carga el módulo real con la transformación import.meta.env de Vite.
const server = await createServer({ server: { middlewareMode: true }, appType: "custom" });
const { apiRequest, ApiError, onUnauthorized } = await server.ssrLoadModule("/src/services/api.ts");
after(() => server.close());

test("401 autenticado notifica inmediatamente incluso si el cuerpo no termina", async (t) => {
  const calls = [];
  const rejectedToken = "ephemeral-test-token";
  const unsubscribe = onUnauthorized((token) => calls.push(token));
  let finishBody;
  t.mock.method(globalThis, "fetch", async () => ({
    status: 401, ok: false, headers: new Headers(),
    json: () => new Promise((resolve) => { finishBody = resolve; }),
  }));
  const pending = apiRequest("/api/auth/me", {}, rejectedToken);
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(calls, [rejectedToken]);
  finishBody({ detail: "Sesión inválida" });
  await assert.rejects(pending, (error) => error instanceof ApiError && error.status === 401);
  unsubscribe();
});

test("PIN incorrecto sin token no cierra otra sesión", async (t) => {
  const calls = [];
  const unsubscribe = onUnauthorized((token) => calls.push(token));
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: "PIN incorrecto" }), { status: 401 }));
  await assert.rejects(apiRequest("/api/auth/login", { method: "POST" }), (error) => error.status === 401);
  assert.deepEqual(calls, []);
  unsubscribe();
});

test("429 conserva Retry-After y no cierra la sesión", async (t) => {
  const calls = [];
  const unsubscribe = onUnauthorized((token) => calls.push(token));
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: { message: "Bloqueado" } }), {
    status: 429, headers: { "Retry-After": "60" },
  }));
  await assert.rejects(apiRequest("/api/auth/login"), (error) => error.status === 429 && error.retryAfterSeconds === 60);
  assert.deepEqual(calls, []);
  unsubscribe();
});

test("el tiempo límite antes de recibir respuesta devuelve un error de conexión", async (t) => {
  const signal = AbortSignal.abort(new DOMException("Timeout", "TimeoutError"));
  t.mock.method(globalThis, "fetch", async (_url, options) => options.signal.throwIfAborted());
  await assert.rejects(apiRequest("/api/auth/login", { signal }), (error) =>
    error.status === 0 && /tardó demasiado/.test(error.message));
});

test("el tiempo límite al leer el cuerpo tampoco devuelve una sesión vacía", async (t) => {
  const controller = new AbortController();
  t.mock.method(globalThis, "fetch", async () => ({
    status: 200, ok: true,
    json: async () => {
      controller.abort(new DOMException("Timeout", "TimeoutError"));
      controller.signal.throwIfAborted();
    },
  }));
  await assert.rejects(apiRequest("/api/auth/login", { signal: controller.signal }), (error) =>
    error.status === 0 && /tardó demasiado/.test(error.message));
});

test("desuscribir un contexto anterior conserva el interceptor del contexto vigente", async (t) => {
  const calls = [];
  const oldUnsubscribe = onUnauthorized(() => calls.push("old"));
  const currentUnsubscribe = onUnauthorized(() => calls.push("current"));
  oldUnsubscribe();
  t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 401 }));
  await assert.rejects(apiRequest("/api/employees", {}, "ephemeral-test-token"));
  assert.deepEqual(calls, ["current"]);
  currentUnsubscribe();
});
