import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, checkout, dining, employees, menu, orders
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")

# Permite que React/Tauri consuma la API únicamente desde los orígenes configurados.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Setup-Secret"],
    # Permite que React lea la duración enviada cuando el login queda bloqueado.
    expose_headers=["Retry-After"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(employees.router, prefix="/api")
app.include_router(dining.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(checkout.router, prefix="/api")
app.include_router(menu.router, prefix="/api")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Pydantic incluye input y ctx (incluso el PIN o el cuerpo JSON completo).
    # No registrar exc, exc.body, input ni mensajes que reflejen datos recibidos.
    errors = [{"loc": list(error["loc"]), "type": error["type"], "msg": "Datos inválidos"}
              for error in exc.errors()]
    logging.getLogger("app.validation").warning("Solicitud rechazada: %d errores de validación", len(errors))
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health", tags=["sistema"])
def health_check() -> dict[str, str]:
    """Confirma que el proceso de la API está disponible para las terminales."""
    return {"status": "ok"}
