"""La migración conserva datos heredados y aborta limpiamente ante duplicados."""
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from test_audit_remediations import employee


def config_for(connection):
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    config.attributes["connection"] = connection
    return config


def test_upgrade_existing_employees_and_round_trip(db, engine):
    existing, _ = employee(db, role="administrador")
    existing_id = existing.id
    db.close()
    with engine.begin() as connection:
        config = config_for(connection)
        command.downgrade(config, "0002")
        command.upgrade(config, "head")
        row = connection.execute(text("SELECT id, token_version FROM employees WHERE id=:id"), {"id": existing_id}).one()
        assert row.id == existing_id and row.token_version == 0
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003"


def test_duplicate_legacy_names_abort_migration_without_deleting_accounts(engine):
    ids = [uuid.uuid4(), uuid.uuid4()]
    with engine.begin() as connection:
        command.downgrade(config_for(connection), "0002")
        for index, name in enumerate(("Nombre repetido", "NOMBRE REPETIDO")):
            connection.execute(text(
                "INSERT INTO employees(id,name,role,pin_hash,pin_lookup,status,permissions) "
                "VALUES(:id,:name,'mesero',:hash,:lookup,'activo','[]'::jsonb)"
            ), {"id": ids[index], "name": name, "hash": uuid.uuid4().hex, "lookup": uuid.uuid4().hex})
    try:
        with pytest.raises(RuntimeError, match="duplicados"):
            with engine.begin() as connection:
                command.upgrade(config_for(connection), "head")
        with engine.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM employees")).scalar_one() == 2
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0002"
            connection.execute(text("UPDATE employees SET name=:name WHERE id=:id"), {"name": "Nombre corregido", "id": ids[1]})
            command.upgrade(config_for(connection), "head")
            assert connection.execute(text("SELECT count(*) FROM employees")).scalar_one() == 2
    finally:
        # Restaurar head aun si falla una aserción, para no ocultar otras regresiones.
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM employees"))
            command.upgrade(config_for(connection), "head")
