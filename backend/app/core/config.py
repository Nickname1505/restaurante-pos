from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Restaurante POS API"
    database_url: str
    jwt_secret: str = Field(min_length=32)
    pin_lookup_secret: str = Field(min_length=32)
    access_token_minutes: int = Field(default=480, ge=5, le=1440)
    setup_secret: str = Field(min_length=32)
    cors_origins: str = "tauri://localhost,http://tauri.localhost"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        """Convierte la variable separada por comas en orígenes CORS válidos."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Carga y reutiliza la configuración para no leer el entorno en cada petición."""
    return Settings()  # type: ignore[call-arg]
