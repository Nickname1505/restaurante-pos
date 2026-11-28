# Remediaciones de la auditoría del 18/10/2026

Los cambios están implementados en el repositorio. `ADMIN` corresponde al valor existente `administrador`; se mantiene ese contrato en PostgreSQL, API y React. `admin_bypass` no está permitido para ningún rol.

| Hallazgo | Estado y solución | Evidencia principal |
| --- | --- | --- |
| H01 | Resuelto: autorización por campos; solo administradores cambian roles/permisos o cuentas administrativas. Altas delegadas no conceden ADMIN ni permisos superiores a los del actor. | `app/api/employees.py`, pruebas H01 |
| H02 | Resuelto: bootstrap con `LOCK TABLE employees IN EXCLUSIVE MODE`, conteo e inserción en la misma transacción. | Carrera real: un 201 y un 409; prueba de rollback |
| H03 | Resuelto: transacción serializada y acreditación obligatoria `X-Setup-Secret`, sin secreto de respaldo. | Bootstrap concurrente y rechazo de instalación sin clave |
| H04 | Resuelto: puertos del host ligados a 127.0.0.1; acceso LAN documentado con TLS. | Compose y guía de Caddy; bind interno Docker explicado |
| H05 | Resuelto: `token_version` en empleados/JWT, validación por petición e incremento al cambiar PIN, rol, permisos o estado; también en reset CLI. | Pruebas de revocación por cada campo |
| H06 | Resuelto: contadores, progresión y bloqueos en PostgreSQL con UPSERT y bloqueo de fila. | Pruebas con nuevas conexiones y cuatro fallos paralelos |
| H07 | Resuelto: una verificación Argon2 por login, usando hash ficticio aleatorio para PIN inexistente o cuenta inactiva; mismo error público. | Pruebas de invocación para inexistente, suspendido, baja y activo |
| H08 | Resuelto: conteo de administradores activos bajo el mismo bloqueo que cualquier mutación de empleados; HTTP 400 al eliminar el último. | Pruebas de degradación, baja/suspensión, eliminación y dos degradaciones simultáneas |
| H09 | Resuelto: `UNIQUE(name)` e índice único normalizado; POST/PATCH capturan IntegrityError y retornan 400 limpio. | Restricción real PostgreSQL y pruebas forzando la ruta IntegrityError |
| H10 | Resuelto: nombres normalizados se validan después de strip; PATCH distingue campo omitido de null y rechaza null explícito. | Casos de espacios y null por campo |
| H11 | Resuelto: JWT solo en memoria, eliminación de restos de sessionStorage e interceptor global 401 que limpia la sesión vigente. | 4 pruebas HTTP y compilación React/TypeScript |
| H12 | Resuelto: PyJWT exige `exp`, `sub` y `token_version`; valida firma y expiración. | Tokens sin exp/token_version rechazados con 401 |
| H13 | Resuelto: errores 422 sin input/ctx/cuerpo ni mensajes reflectantes; logs sin datos recibidos. Redacción adicional en auditoría. | Validación de PIN y JSON malformado sin filtrar secretos |
| H14 | Resuelto: tabla audit_logs y servicio transaccional para eventos críticos, preservando eventos al borrar cuentas. | Prueba de persistencia, eventos y ausencia de credenciales |

Para el manejo de locks se siguió la [documentación de PostgreSQL](https://www.postgresql.org/docs/17/explicit-locking.html). Las claims obligatorias usan la opción [`require` de PyJWT](https://pyjwt.readthedocs.io/en/latest/usage.html). Los tests comprueban el comportamiento del código aplicado.

## Política por campos

Un operador con `empleados` puede editar nombre/PIN/estado de cuentas no administrativas. No puede editar una cuenta administrativa, ni sus credenciales. Rol y permisos de cuentas existentes solo pueden cambiarse por un administrador; se permite reenviar valores idénticos desde el formulario existente. En altas delegadas se pueden seleccionar roles operativos y únicamente permisos que ya posee el actor. La interfaz deshabilita los controles que el actor no puede modificar; el backend siempre verifica la autorización.

La protección del último administrador se aplica antes de modificar rol/estado o borrar. Todos los escritores de empleados de esta aplicación, incluido el reset CLI, adquieren primero el bloqueo de tabla y lo conservan hasta commit/rollback. El actor se consulta nuevamente tras esperar el bloqueo para rechazar cuentas revocadas o eliminadas durante la espera.

## Cambios de esquema

`backend/alembic/versions/0003_audit_remediations.py` agrega token_version (entero no negativo), unicidad de name, índice case insensitive `lower(trim(name))`, audit_logs y login_attempts. El contador inicial 0 es estado de revocación, no una credencial. Los JWT anteriores a la migración se invalidan por carecer de esa claim.

Si existen nombres duplicados, la migración aborta y requiere resolverlos conservando las cuentas. La [guía de despliegue](SECURITY_DEPLOYMENT.md) incluye la consulta y el procedimiento. La suite comprueba migración de datos existentes, downgrade/upgrade y rollback ante duplicados.

## Verificación y límites

Resultado de la ejecución del 18/10/2026 (America/Mexico_City): **44 pruebas pytest aprobadas** contra PostgreSQL 17.11/Python 3.12, **4 pruebas del cliente HTTP aprobadas** y **`npm run build` correcto**. Alembic emitió únicamente una advertencia de deprecación sobre `path_separator`, sin fallos. La suite final retiró sus contenedores y red temporales.

Ejecutar `./scripts/test-security.ps1`, `npm run test:auth` y `npm run build`. El backend se verifica con PostgreSQL 17 y Python 3.12; el código declara compatibilidad con Python 3.11+. No se ejecutó empaquetado nativo Rust/Tauri.

El código y las migraciones se entregan sin modificar el volumen de la instalación del usuario. Para desplegar, definir `SETUP_SECRET`, revisar duplicados y aplicar la actualización. El proxy TLS se entrega como configuración y documentación; certificados, DNS y firewall dependen de la red del restaurante. Argon2 iguala el trabajo criptográfico de las rutas de login, sin prometer tiempos de red idénticos. Sin confianza explícita en un proxy, las terminales detrás de él comparten contador por IP.

## Código completo por archivo

La [entrega de código](REMEDIATION_CODE.md) contiene las rutas absolutas y el contenido completo de cada archivo de implementación, configuración, migración y pruebas implicado, sin omitir funciones críticas. Se genera con `./scripts/export-security-delivery.ps1`. Los archivos del repositorio son la fuente editable; regenerar la entrega si se realizan cambios posteriores.
