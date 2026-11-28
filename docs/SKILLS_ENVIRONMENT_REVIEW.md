# Revisión de las guías y del entorno

Revisión del 17 de noviembre de 2026, sobre la rama `codex/integracion-skills`.

## Resultado

La instalación de las seis skills de Codex es válida. Astryx es la biblioteca adicional y ya está instalada. No hace falta reinstalar ni ejecutar los dos scripts nuevos.

Los archivos recibidos, `instalar-7-skills.md` y `revisar-entorno.md`, se presentan explícitamente como versiones para **Claude Code**. Ambos advierten que un usuario de Codex debe utilizar sus versiones adaptadas. Se revisaron como documentación; sus bloques Bash no se ejecutaron.

## Correcciones y diferencias entre las guías

| Punto | Comprobación | Estado en este proyecto |
| --- | --- | --- |
| Playwright | Su README actual documenta `playwright-cli install --skills`; el anterior `npx playwright init-skills --loop=codex` no es el método utilizado aquí. | Ya resuelto: la skill procede del repositorio oficial y la CLI está instalada localmente. No hay que duplicar la instalación. |
| Unslop | `claude plugin install ...` corresponde a Claude Code; el propio autor ofrece Skill Installer o `.agents/skills/` para Codex. | Instalada en `.agents/skills/unslop`; su invocación en Codex es `$unslop`. |
| Bash del documento anterior para Codex | Con `set -u`, los `echo` que contienen `$unslop` entre comillas dobles intentan expandir una variable y pueden detener el script. | El instalador PowerShell del proyecto no tiene esa expansión y pasó la verificación. |
| Comprobación del navegador | El script nuevo solo busca nombres de ejecutables habituales de Linux en PATH. Puede indicar que no hay navegador en Windows aunque Edge esté instalado. | Edge y Chromium se verificaron iniciándolos; las capturas de Taste y Unslop funcionaron. |
| Comprobación de React | Extraer números del rango declarado de `package.json` no demuestra qué versión está instalada ni comprueba React DOM. | `npm ls --depth=0` confirmó React y React DOM 19.3.0, sin dependencias incompatibles. |
| Astryx | Requiere React 19+; instalarla no sustituye automáticamente componentes ni configura estilos en las pantallas. | Core/CLI/tema neutral 0.7.16 y StyleX 0.19.2 instalados. Adopción visual pendiente de una pantalla piloto. |
| Agente | El comprobador nuevo busca `claude`; eso no es un requisito para usar las skills en Codex. | Las seis skills están disponibles para este proyecto en Codex. |

Fuentes oficiales consultadas: [Playwright CLI](https://github.com/microsoft/playwright-cli#installing-skills), [Unslop](https://github.com/heydamir/unslop#install) y [Taste Skill](https://github.com/Leonxlnx/taste-skill#install).

## Pruebas realizadas

| Comprobación | Resultado |
| --- | --- |
| Node / npm | 24.21.0 / 11.19.0 |
| `npm run skills:verify` | Seis instalaciones y sus hashes verificados |
| `npm ls --depth=0` | Árbol directo instalado sin errores |
| `npm run build` | Compilación correcta con Vite 8.3.8 |
| `npm run test:auth` | 4 pruebas aprobadas |
| `scripts/test-security.ps1` | 44 pruebas aprobadas con PostgreSQL temporal y migraciones reales |
| Docker Engine | 29.9.2, accesible |
| API activa `/health` | HTTP 200, estado `ok` |
| API activa `/api/setup/status` | HTTP 200, `needs_setup: false` |
| Navegador conectado a la API | Pantalla de acceso visible, 0 errores y 0 advertencias de consola |
| Teclado del acceso | Agregar dos dígitos, borrar uno y limpiar: estados 2 → 1 → 0; envío deshabilitado |
| Captura con Playwright CLI | Correcta |
| `unslop/scripts/snapshot.mjs` | HTML y captura generados correctamente |
| `design-taste-frontend/scripts/shoot.mjs` | Captura de 1440 × 900 generada correctamente |
| `npm audit --omit=dev` | 0 vulnerabilidades reportadas |
| `npm audit` completo | 7 avisos altos en herramientas de desarrollo, derivados de `picomatch` |

Las pruebas del backend usaron un proyecto Compose separado, una base temporal sin el volumen del POS y un esquema aislado. Sus contenedores y red se retiraron al terminar. Las 7 advertencias de pytest son avisos de deprecación de Alembic sobre `path_separator`; las 44 pruebas pasaron.

En la API de uso actual solo se consultaron endpoints de lectura. No se enviaron PIN, no se probaron credenciales ni se modificaron cuentas. Las pruebas de autenticación, permisos, bloqueos y migraciones se hicieron en el entorno temporal. No se verificó el binario Tauri en esta revisión.

## Pendientes del backend activo

**Resueltos en la actualización posterior del 17 de noviembre de 2026.** Se conserva el hallazgo original a continuación como registro de la revisión; el estado actualizado está al final de esta sección.

La revisión encontró una diferencia real entre los archivos actuales del proyecto y el servicio que Docker ya estaba ejecutando:

1. `.env` no define un valor para `SETUP_SECRET`. El Compose actual lo exige; `docker compose ps` falla al evaluar la configuración antes de consultar los servicios. La API existente sigue respondiendo porque ya estaba creada con otra configuración.
2. Los SHA-256 de `app/core/config.py`, `app/core/security.py` y `app/api/auth.py` dentro de `restaurante-pos-api-1` **no coinciden** con los archivos actuales de `backend/`. Por tanto, las pruebas del código actual no demuestran que ese contenedor esté ejecutándolo.
3. El contenedor activo publica el puerto 8000 en `0.0.0.0` y `::`. El `docker-compose.yml` actual declara `127.0.0.1:8000:8000`.

Estos pendientes corresponden a configuración y actualización del backend, no a una instalación defectuosa de skills. Antes de recrear el servicio hay que completar la configuración privada, respaldar la base y seguir la [guía de despliegue y actualización](SECURITY_DEPLOYMENT.md). No se modificó `.env`, no se reconstruyó el servicio en uso ni se cambiaron sus datos durante esta revisión.

### Actualización completada

Con autorización posterior del usuario se actualizó la instalación real usando su `.env` existente:

- Se añadió únicamente el `SETUP_SECRET` faltante. Se conservaron la contraseña PostgreSQL y las claves JWT/HMAC; se comprobó que los secretos de `.env` coinciden con los cargados por la API, sin mostrarlos.
- Se guardó y validó el catálogo del respaldo `.backups/backend-20261118T035950455Z/database.dump` antes de aplicar cambios.
- Se reconstruyó y recreó únicamente `api`; el contenedor de PostgreSQL se mantuvo.
- Se aplicó la migración `0002` → `0003`. Los dos empleados conservaron sus datos previos, incluidos hashes de PIN, referencias HMAC, roles y permisos; las huellas SHA-256 antes/después coincidieron.
- Los 31 archivos comprobados de aplicación, migraciones y configuración coinciden entre el proyecto y la imagen activa.
- API y PostgreSQL están saludables. API: `127.0.0.1:8000`; PostgreSQL: `127.0.0.1:5433`.
- `/health` y `/api/setup/status` devolvieron HTTP 200; el endpoint protegido sin sesión devolvió HTTP 401. Los orígenes locales de Vite pasaron la comprobación CORS.
- La pantalla de acceso cargó con la API actualizada y sin errores ni advertencias de consola. Evidencias: `.playwright-cli/backend-sync.yml` y `.playwright-cli/backend-sync.png`.

El comando reproducible es `npm run backend:update`; su procedimiento está descrito en [SECURITY_DEPLOYMENT.md](SECURITY_DEPLOYMENT.md). Los archivos distintos eran las copias de una imagen anterior, no tres implementaciones que debieran conservarse divergentes.

## Evidencias locales

Los artefactos están ignorados por Git:

- `.playwright-cli/environment-review.png`: pantalla de acceso con la API disponible.
- `.playwright-cli/environment-review-two-digits.yml`, `environment-review-delete.yml` y `environment-review-cleared.yml`: estados del teclado.
- `.playwright-cli/unslop-environment-review.html` y `unslop-environment-review.live.png`: captura de Unslop.
- `.playwright-cli/taste-environment-review.png`: captura de Taste.

El flujo y los comandos válidos para reinstalar o usar las herramientas siguen en [FRONTEND_SKILLS.md](FRONTEND_SKILLS.md).
