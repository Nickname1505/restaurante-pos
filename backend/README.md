# Backend local

API FastAPI conectada a PostgreSQL para autenticación por PIN y administración de empleados.

## Inicio local

1. Configurar el `.env` de la raíz según la sección de [primera ejecución](../README.md#primera-ejecución).
2. Ejecutar `docker compose up --build -d` desde la raíz del proyecto.
3. Comprobar `http://127.0.0.1:8000/health` y la documentación en `http://127.0.0.1:8000/docs`.

La primera apertura del frontend solicitará la clave `SETUP_SECRET` y los datos del administrador inicial. Los datos de PostgreSQL se conservan en el volumen `restaurant_data`. Los puertos publicados escuchan solamente en loopback. Para LAN, utiliza la [guía de TLS y actualización](../docs/SECURITY_DEPLOYMENT.md).

El contenedor ejecuta Alembic antes de Uvicorn y utiliza un usuario sin privilegios de root. Fuera de Docker, desde este directorio, establece `DATABASE_URL` y los secretos en el entorno y ejecuta:

```powershell
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Para ejecutar pytest directamente, usa Python 3.11+, instala `pip install -r requirements.txt` y `pip install -e '.[dev]'`, y define `TEST_DATABASE_URL` apuntando a PostgreSQL de pruebas. La suite crea un esquema con nombre aleatorio y aplica Alembic; nunca toma la URL de producción como respaldo. Alternativamente, desde la raíz del repositorio ejecuta `./scripts/test-security.ps1`.

## Actualizar un PIN anterior

Si la base contiene un empleado creado cuando los PIN tenían cuatro dígitos, actualízalo sin borrar datos:

```powershell
docker compose exec api python -m app.scripts.reset_employee_pin
```

La utilidad solicita el nombre y el nuevo PIN de seis dígitos de forma interactiva. El cambio incrementa `token_version`, revoca las sesiones anteriores y registra auditoría con origen `local_cli`.

Para detener el sistema usa `docker compose down`. No agregues `-v`, porque esa opción elimina el volumen de datos.
