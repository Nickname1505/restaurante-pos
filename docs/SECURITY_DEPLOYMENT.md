# Actualización y despliegue seguro

## Actualizar una instalación existente

Para actualizar esta instalación local con la API y PostgreSQL ya iniciados, ejecutar desde la raíz:

```powershell
npm run backend:update
```

El comando usa el `.env` existente y comprueba que la contraseña PostgreSQL y las claves JWT/HMAC coincidan con las del servicio activo. Genera `SETUP_SECRET` en ese mismo archivo únicamente si falta. Guarda un respaldo PostgreSQL en formato custom y un resumen de verificación en `.backups/` (ignorado por Git), valida el catálogo del respaldo, reconstruye y recrea solo la API y espera a que su comprobación de salud pase. No recrea PostgreSQL.

Después compara los archivos de aplicación/migraciones con la imagen y verifica la última revisión Alembic, el conteo y la huella de los datos previos de empleados, el estado HTTP y la publicación exclusiva en localhost. Si detecta una discrepancia se detiene e informa la ubicación del respaldo; no ejecuta una restauración ni un downgrade automáticos. La rotación deliberada de claves requiere su propio procedimiento: el comando no sustituye claves existentes para evitar invalidar la búsqueda de PIN.

Los cambios en `backend/` no se copian automáticamente a una imagen Docker que ya está ejecutándose. Usar el comando de actualización después de cambiar ese código. No hay que eliminar archivos del proyecto ni del contenedor manualmente.

Para una actualización manual:

1. Respaldar PostgreSQL y conservar el respaldo según el procedimiento del restaurante.
2. En `.env`, definir `POSTGRES_PASSWORD`, `JWT_SECRET`, `PIN_LOOKUP_SECRET` y `SETUP_SECRET` con valores privados. Mantener las claves HMAC/JWT existentes al actualizar; cambiar `PIN_LOOKUP_SECRET` rompe la búsqueda de los PIN existentes. `SETUP_SECRET` es independiente y requiere al menos 32 caracteres, aunque la instalación ya esté completada. No copiarlo al bundle de React ni a variables `VITE_*`.
3. Revisar nombres duplicados antes de desplegar. La migración no elimina ni renombra empleados automáticamente:

```sql
SELECT lower(trim(name)) AS normalized_name, count(*)
FROM employees
GROUP BY lower(trim(name))
HAVING count(*) > 1;
```

4. Corregir los duplicados mediante la administración existente y ejecutar `docker compose up --build -d`. El contenedor ejecuta `alembic upgrade head`; `0003` realiza todos sus cambios en una transacción. Si detecta duplicados, aborta y conserva los datos anteriores.
5. Reiniciar la aplicación de escritorio. Los JWT anteriores carecen de `token_version` y serán rechazados; los usuarios deben iniciar sesión otra vez.

No ejecutar `docker compose down -v` en el proyecto del POS: eliminaría los datos persistentes. Un downgrade de `0003` elimina auditoría y bloqueos; restaurar una versión anterior requiere una decisión explícita y respaldo.

## Loopback y contenedores

Compose publica `127.0.0.1:8000:8000` para la API y `127.0.0.1:5433:5432` para PostgreSQL. Uvicorn escucha `0.0.0.0` **dentro del contenedor**, porque Docker reenvía tráfico a la interfaz de red del contenedor; escuchar `127.0.0.1` dentro de él impediría la conexión por el puerto publicado. La interfaz del host sigue restringida a loopback. Fuera de Docker se debe usar `uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`.

## LAN con Caddy y TLS

Ejecutar Caddy en el mismo host que Docker. Crear un nombre DNS interno que resuelva a la IP LAN del servidor y definir `POS_HOSTNAME` en el entorno del proceso Caddy. Usar `deploy/Caddyfile.example` como configuración:

```caddyfile
{$POS_HOSTNAME} {
    tls internal
    reverse_proxy 127.0.0.1:8000
}
```

`tls internal` usa una CA local; instalar su certificado raíz de confianza en cada tablet y equipo Tauri. Caddy documenta esta modalidad y su instalación de confianza en [TLS](https://caddyserver.com/docs/caddyfile/directives/tls). También puede utilizarse un dominio propio y un certificado de una CA de confianza. El reenvío se configura con [`reverse_proxy`](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Configurar `VITE_API_URL` con la URL HTTPS correspondiente y reconstruir el frontend. El firewall debe permitir el puerto TLS del proxy solo a las redes autorizadas. Mantener 8000 y 5433 en loopback. No deshabilitar la validación TLS en clientes.

Los esquemas permitidos por defecto son `tauri://localhost` y `http://tauri.localhost`; `Retry-After` está expuesto. Si se sirve React a navegadores de tablets, servir los archivos `dist` por HTTPS y agregar a `CORS_ORIGINS` el origen exacto del frontend. Para desarrollo Tauri agregar explícitamente `http://localhost:1420,http://127.0.0.1:1420` además de los dos orígenes Tauri. No usar `*`.

## Identidad del cliente detrás de un proxy

La imagen usa `--no-proxy-headers`: no confía en `X-Forwarded-For` suministrado por un cliente. Esto evita eludir los bloqueos falsificando cabeceras. Tras un proxy, las terminales pueden compartir la IP del proxy y el mismo contador de bloqueo; la auditoría también verá esa IP.

Si se necesita diferenciación por terminal, configurar Uvicorn con `--proxy-headers --forwarded-allow-ips` y **solo la IP concreta del proxy observada desde el contenedor**. En Docker Desktop puede diferir de la IP LAN. El proxy debe sobrescribir `X-Forwarded-For` con la IP de la conexión (`header_up X-Forwarded-For {remote_host}` en Caddy), y el backend debe permanecer inaccesible directamente desde la LAN. Nunca establecer `--forwarded-allow-ips '*'`. [Uvicorn documenta el control de confianza del proxy](https://uvicorn.dev/settings/).

## Auditoría y recuperación

`audit_logs` conserva timestamp UTC, actor (nullable si se elimina su cuenta), acción, recurso, detalles e IP. Registra bootstrap, accesos correctos/fallidos, altas, cambios de PIN, roles/permisos, estado y eliminaciones. Los cambios de empleado y su evento se confirman en la misma transacción. Las credenciales, hashes y referencias HMAC no se incluyen en los detalles.

Las validaciones 422 no incluyen cuerpos de solicitud, `input`, `ctx` ni mensajes que reflejen secretos; el log de aplicación registra solo el número de errores. Evitar que proxies, herramientas APM o middleware adicionales registren cuerpos o cabeceras `Authorization`/`X-Setup-Secret`.

La cuenta de la API necesita escribir en las tablas funcionales y la auditoría; este registro no pretende resistir a un administrador de PostgreSQL. Aplicar las políticas de respaldo y retención del restaurante. No borrar `login_attempts` al reiniciar Uvicorn: PostgreSQL conserva los bloqueos. Los niveles son 60, 300, 900 y 1800 segundos tras cada grupo de cuatro fallos; un acceso correcto reinicia la progresión.

## Ejecutar la suite aislada

Desde la raíz, ejecutar `./scripts/test-security.ps1`. El script genera una contraseña efímera aleatoria, usa un proyecto Compose con nombre único, no publica puertos, guarda PostgreSQL en tmpfs y retira los contenedores al terminar. No monta `restaurant_data`.

La suite aplica migraciones reales, usa sesiones y conexiones independientes para las carreras, comprueba rollback del bootstrap y verifica la actualización desde `0002` con empleados existentes y duplicados. Para el cliente HTTP ejecutar `npm run test:auth`; para comprobar TypeScript y el bundle ejecutar `npm run build`.
