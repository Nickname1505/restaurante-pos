"""Integración PostgreSQL: cada ejecución usa un esquema aislado y migraciones reales."""
import os
import secrets
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("Define TEST_DATABASE_URL; las pruebas no usan la base del POS por defecto")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
for key in ("JWT_SECRET", "PIN_LOOKUP_SECRET", "SETUP_SECRET"):
    os.environ[key] = secrets.token_urlsafe(48)
os.environ["CORS_ORIGINS"] = "tauri://localhost,http://tauri.localhost"

from app.core.config import get_settings  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    schema = "audit_test_" + uuid.uuid4().hex
    admin_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    with admin_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    isolated_engine = create_engine(
        TEST_DATABASE_URL, connect_args={"options": f"-csearch_path={schema},public -cstatement_timeout=15000"},
        pool_size=10, max_overflow=5,
    )
    try:
        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
        with isolated_engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield isolated_engine
    finally:
        isolated_engine.dispose()
        # schema procede únicamente de uuid4, nunca de configuración del usuario.
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin_engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(engine):
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE menu_categories, menu_products, dining_visits, dining_tables, dining_zones, audit_logs, login_attempts, employees CASCADE"))
    yield


@pytest.fixture
def db(engine):
    with Session(engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture
def client(engine):
    def override_db():
        with Session(engine, expire_on_commit=False, autoflush=False) as session:
            yield session
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def setup_headers():
    return {"X-Setup-Secret": get_settings().setup_secret}
