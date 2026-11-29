from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, DiningTable, DiningZone
from test_audit_remediations import bearer, employee

ZONES = "/api/dining/zones"
TABLES = "/api/dining/tables"
SALON = "/api/dining/salon"


def test_configure_zones_and_tables(client, db):
    manager, _ = employee(db, role="gerente", permissions=["zonas_mesas"])
    headers = bearer(manager)
    created = client.post(ZONES, headers=headers, json={"name": " Interior "})
    assert created.status_code == 201
    zone = created.json()
    assert zone["name"] == "Interior"
    assert zone["tables"] == []

    created = client.post(TABLES, headers=headers, json={"zone_id": zone["id"], "name": "01", "capacity": 4})
    assert created.status_code == 201
    table = created.json()
    assert table["name"] == "01" and table["is_active"] is True
    target = f'{TABLES}/{table["id"]}'

    changed = client.patch(target, headers=headers, json={"name": "Mesa 01", "capacity": 6, "is_active": False})
    assert changed.status_code == 200
    assert changed.json() == {**table, "name": "Mesa 01", "capacity": 6, "is_active": False}
    assert client.get(ZONES, headers=headers).json() == [{**zone, "tables": [changed.json()]}]
    assert client.patch(target, headers=headers, json={"is_active": True}).json()["is_active"] is True


def test_names_are_unique_within_their_scope(client, db):
    admin, _ = employee(db, role="administrador")
    headers = bearer(admin)
    interior = client.post(ZONES, headers=headers, json={"name": "Interior"}).json()
    assert client.post(ZONES, headers=headers, json={"name": " INTERIOR "}).status_code == 409
    terrace = client.post(ZONES, headers=headers, json={"name": "Terraza"}).json()
    payload = {"name": "Mesa 01", "zone_id": interior["id"], "capacity": 4}
    table = client.post(TABLES, headers=headers, json=payload).json()
    assert client.post(TABLES, headers=headers, json={**payload, "name": " mesa 01 "}).status_code == 409
    assert client.post(TABLES, headers=headers, json={**payload, "zone_id": terrace["id"]}).status_code == 201
    moved = client.patch(f'{TABLES}/{table["id"]}', headers=headers, json={"zone_id": terrace["id"]})
    assert moved.status_code == 409
    assert client.get(ZONES, headers=headers).json()[0]["tables"] == [table]

    moved = client.patch(
        f'{TABLES}/{table["id"]}', headers=headers, json={"name": "Mesa 02", "zone_id": terrace["id"]},
    )
    assert moved.status_code == 200
    assert moved.json()["zone_id"] == terrace["id"]
    assert client.get(ZONES, headers=headers).json()[0]["tables"] == []


def test_rename_zone_keeps_tables_and_updates_salon(client, db):
    manager, _ = employee(db, permissions=["zonas_mesas"])
    waiter, _ = employee(db, permissions=["salon_mesas"])
    config, operations = bearer(manager), bearer(waiter)
    zone = client.post(ZONES, headers=config, json={"name": "Interior"}).json()
    client.post(ZONES, headers=config, json={"name": "Terraza"})
    table = client.post(TABLES, headers=config, json={"zone_id": zone["id"], "name": "Mesa 01", "capacity": 4}).json()
    target = f'{ZONES}/{zone["id"]}'

    assert client.patch(target, headers=operations, json={"name": "Patio"}).status_code == 403
    assert client.patch(target, headers=config, json={"name": " terraza "}).status_code == 409
    assert client.patch(target, headers=config, json={"name": "   "}).status_code == 422

    renamed = client.patch(target, headers=config, json={"name": " Patio "})
    assert renamed.status_code == 200
    assert renamed.json() == {"id": zone["id"], "name": "Patio"}
    assert client.get(ZONES, headers=config).json()[0] == {**renamed.json(), "tables": [table]}
    salon = client.get(SALON, headers=operations).json()[0]
    assert salon["id"] == zone["id"] and salon["name"] == "Patio" and salon["tables"][0]["id"] == table["id"]


def test_delete_only_empty_zones_and_keep_archived_tables(client, db):
    manager, _ = employee(db, permissions=["zonas_mesas"])
    waiter, _ = employee(db, permissions=["salon_mesas"])
    config, operations = bearer(manager), bearer(waiter)
    zone = client.post(ZONES, headers=config, json={"name": "Interior"}).json()
    zone_id = zone["id"]
    target = f"{ZONES}/{zone_id}"
    table_payload = {"zone_id": zone_id, "name": "Mesa 01", "capacity": 4}
    table = client.post(TABLES, headers=config, json=table_payload).json()
    table_target = f'{TABLES}/{table["id"]}'
    assert client.patch(table_target, headers=config, json={"is_active": False}).status_code == 200

    assert client.delete(target).status_code == 401
    assert client.delete(target, headers=operations).status_code == 403
    occupied = client.delete(target, headers=config)
    assert occupied.status_code == 409
    assert occupied.json()["detail"] == "Mueve o elimina las mesas de esta zona antes de eliminarla."
    assert client.delete(table_target, headers=config).status_code == 204
    assert client.delete(target, headers=config).status_code == 204
    assert client.delete(target, headers=config).status_code == 204
    assert client.get(ZONES, headers=config).json() == []
    assert client.patch(target, headers=config, json={"name": "Patio"}).status_code == 404
    assert client.post(TABLES, headers=config, json=table_payload).status_code == 404

    replacement = client.post(ZONES, headers=config, json={"name": " interior "})
    assert replacement.status_code == 201 and replacement.json()["id"] != zone_id
    current = client.post(TABLES, headers=config, json={**table_payload, "zone_id": replacement.json()["id"]}).json()
    assert client.patch(f'{TABLES}/{current["id"]}', headers=config, json={"zone_id": zone_id}).status_code == 404
    assert db.get(DiningZone, zone_id).deleted_at is not None
    assert str(db.get(DiningTable, table["id"]).zone_id) == zone_id
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "dining.zone_deleted")) == 1


@pytest.mark.parametrize("move_existing", [False, True])
def test_zone_deletion_cannot_race_with_adding_a_table(client, db, move_existing):
    manager, _ = employee(db, permissions=["zonas_mesas"])
    config = bearer(manager)
    zone = client.post(ZONES, headers=config, json={"name": "Destino"}).json()
    table_target = TABLES
    payload = {"zone_id": zone["id"], "name": "Mesa 01", "capacity": 4}
    if move_existing:
        origin = client.post(ZONES, headers=config, json={"name": "Origen"}).json()
        table = client.post(TABLES, headers=config, json={**payload, "zone_id": origin["id"]}).json()
        table_target = f'{TABLES}/{table["id"]}'

    simultaneous = Barrier(2, timeout=10)

    def remove_zone():
        simultaneous.wait()
        return client.delete(f'{ZONES}/{zone["id"]}', headers=config).status_code

    def add_table():
        simultaneous.wait()
        if move_existing:
            return client.patch(table_target, headers=config, json={"zone_id": zone["id"]}).status_code
        return client.post(table_target, headers=config, json=payload).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        deletion, addition = executor.submit(remove_zone), executor.submit(add_table)
        result = deletion.result(timeout=15), addition.result(timeout=15)

    assert result in {(204, 404), (409, 200 if move_existing else 201)}


def test_configuration_rejects_invalid_tables(client, db):
    admin, _ = employee(db, role="administrador")
    headers = bearer(admin)
    zone = client.post(ZONES, headers=headers, json={"name": "Interior"}).json()
    payload = {"name": "Mesa 01", "zone_id": zone["id"], "capacity": 4}
    for invalid in ({"capacity": 0}, {"capacity": 100}, {"capacity": True}, {"name": "   "}):
        assert client.post(TABLES, headers=headers, json={**payload, **invalid}).status_code == 422
    assert client.post(TABLES, headers=headers, json={**payload, "zone_id": str(uuid4())}).status_code == 404
    table = client.post(TABLES, headers=headers, json=payload).json()
    assert client.patch(f'{TABLES}/{table["id"]}', headers=headers, json={"capacity": None}).status_code == 422
    assert client.patch(f"{TABLES}/{uuid4()}", headers=headers, json={"is_active": False}).status_code == 404


def test_configuration_requires_the_existing_permission(client, db):
    waiter, _ = employee(db, permissions=["salon_mesas"])
    assert client.get(ZONES).status_code == 401
    headers = bearer(waiter)
    assert client.get(ZONES, headers=headers).status_code == 403
    assert client.post(ZONES, headers=headers, json={"name": "Interior"}).status_code == 403
    assert client.post(
        TABLES, headers=headers, json={"name": "01", "zone_id": str(uuid4()), "capacity": 4},
    ).status_code == 403
    assert client.patch(f"{TABLES}/{uuid4()}", headers=headers, json={"is_active": False}).status_code == 403


def test_salon_reads_active_tables_with_operational_permission(client, db):
    manager, _ = employee(db, permissions=["zonas_mesas"])
    waiter, _ = employee(db, permissions=["salon_mesas"])
    config = bearer(manager)
    operations = bearer(waiter)
    assert client.get(SALON, headers=config).status_code == 403
    assert client.get(SALON, headers=operations).json() == []

    zone = client.post(ZONES, headers=config, json={"name": "Terraza"}).json()
    active = client.post(TABLES, headers=config, json={"zone_id": zone["id"], "name": "Mesa 02", "capacity": 4}).json()
    inactive = client.post(TABLES, headers=config, json={"zone_id": zone["id"], "name": "Mesa 03", "capacity": 2}).json()
    client.patch(f'{TABLES}/{inactive["id"]}', headers=config, json={"is_active": False})
    response = client.get(SALON, headers=operations)
    assert response.status_code == 200
    assert response.json() == [{
        "id": zone["id"], "name": "Terraza",
        "tables": [{**{key: active[key] for key in ("id", "name", "capacity")}, "visit": None, "has_payment": False,
                    "ready_tickets": [], "sent_tickets": []}],
    }]
