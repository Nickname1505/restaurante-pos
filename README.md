# Restaurante POS

Versión preliminar local de un punto de venta para restaurante. La interfaz utiliza React y Tauri; la API local utiliza FastAPI y PostgreSQL dentro de Docker.

Las skills de Codex, Astryx y las herramientas de verificación del frontend se describen en la [guía de herramientas frontend](docs/FRONTEND_SKILLS.md).

## Requisitos

- Node.js y npm.
- Rust y los requisitos de Tauri para generar la aplicación de escritorio.
- Docker Desktop con Docker Compose para ejecutar la API y PostgreSQL.

## Primera ejecución

1. Copia `.env.example` como `.env`.
2. Define `POSTGRES_PASSWORD`, `JWT_SECRET`, `PIN_LOOKUP_SECRET` y `SETUP_SECRET` con valores privados, independientes y aleatorios (al menos 32 caracteres para los tres secretos de la API). El ejemplo deja las credenciales vacías intencionalmente. Para `tauri dev`, agrega explícitamente `http://localhost:1420,http://127.0.0.1:1420` a `CORS_ORIGINS`; conserva los orígenes Tauri.
3. Inicia el servidor local:

   ```powershell
   docker compose up --build -d
   ```

4. Comprueba que la API responda en `http://127.0.0.1:8000/health`.
5. Inicia la aplicación:

   ```powershell
   npm run tauri dev
   ```

6. En la primera apertura, introduce la clave de instalación `SETUP_SECRET` y registra al administrador inicial. Después podrás crear empleados desde **Administración → Empleados**. Nunca definas secretos del servidor en variables `VITE_*`.

Los empleados utilizan un PIN personal de seis dígitos. Después de cuatro intentos fallidos, la terminal aplica bloqueos progresivos de 1, 5, 15 y 30 minutos.

## Uso desde otras terminales

El backend y PostgreSQL se publican exclusivamente en `127.0.0.1:8000` y `127.0.0.1:5433`. Para tablets y otras terminales, configura un proxy inverso con TLS en el servidor y cambia en `.env`:

```env
VITE_API_URL=https://pos.restaurante.internal
```

Reemplaza ese nombre por el DNS real de tu instalación, instala el certificado de confianza en cada terminal y reconstruye el frontend. La [guía de despliegue seguro](docs/SECURITY_DEPLOYMENT.md) incluye una configuración Caddy. Si sirves el frontend web a tablets, añade su origen HTTPS exacto a `CORS_ORIGINS`.

## Detener el servidor

```powershell
docker compose down
```

No uses `docker compose down -v`: la opción `-v` elimina el volumen que contiene los datos de PostgreSQL.

## Seguridad inicial

- Los PIN se almacenan con Argon2, nunca como texto plano.
- La búsqueda del empleado utiliza una referencia HMAC independiente del hash.
- Las sesiones se transmiten mediante JWT Bearer.
- El JWT permanece solo en memoria; cerrar o recargar la aplicación exige iniciar sesión.
- El backend exige expiración, valida el estado, los permisos y la versión de sesión en cada petición. Un cambio de PIN, rol, permisos o estado revoca las sesiones anteriores.
- Los bloqueos de login y los eventos de auditoría persisten en PostgreSQL.
- Solo administradores modifican roles/permisos o cuentas administrativas; nunca se admite `admin_bypass`.
- El bootstrap y la protección del último administrador se serializan dentro de transacciones PostgreSQL.

## Verificación de seguridad

```powershell
./scripts/test-security.ps1
npm run test:auth
npm run build
```

Las pruebas utilizan PostgreSQL temporal en un proyecto Compose independiente, sin publicar puertos ni montar el volumen del POS. La [matriz H01–H14](docs/AUDIT_REMEDIATIONS.md) detalla los cambios y las instrucciones de actualización.
