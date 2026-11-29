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
        row = connection.execute(text(
            "SELECT id, token_version, pin_revision FROM employees WHERE id=:id"
        ), {"id": existing_id}).one()
        assert row.id == existing_id and row.token_version == 0 and row.pin_revision == 0
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0019"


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


def test_upgrade_groups_legacy_product_categories_and_keeps_product_ids(engine):
    water, juice, archived = [uuid.uuid4() for _ in range(3)]
    with engine.begin() as connection:
        config = config_for(connection)
        command.downgrade(config, "0012")
        connection.execute(text("""INSERT INTO menu_products (id, name, category, price_cents, deleted_at)
            VALUES (:water, 'Agua', 'Bebidas', 1800, NULL), (:juice, 'Jugo', 'bebidas', 3000, NULL),
                   (:archived, 'Agua', 'BEBIDAS', 1400, now())"""), {"water": water, "juice": juice, "archived": archived})
        command.upgrade(config, "head")
        category = connection.execute(text("SELECT id, name FROM menu_categories")).one()
        assert category.name.lower() == "bebidas"
        products = connection.execute(text("SELECT id, category_id, price_cents, deleted_at FROM menu_products")).all()
        assert {row.id for row in products} == {water, juice, archived}
        assert {row.category_id for row in products} == {category.id}
        assert {row.id: row.price_cents for row in products} == {water: 1800, juice: 3000, archived: 1400}
        assert [row.id for row in products if row.deleted_at is not None] == [archived]
