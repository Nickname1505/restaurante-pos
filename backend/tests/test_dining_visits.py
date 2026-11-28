from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import func, select

from app.models import AuditLog, DiningTable, DiningVisit
from test_audit_remediations import bearer, employee


def setup_table(client, db):
    admin, _ = employee(db, role="administrador")
    waiter, _ = employee(db, permissions=["salon_mesas"])
    config = bearer(admin)
    zone = client.post("/api/dining/zones", headers=config, json={"name": "Interior"}).json()
    table = client.post("/api/dining/tables", headers=config, json={
        "zone_id": zone["id"], "name": "Mesa 01", "capacity": 4,
    }).json()
    return config, waiter, f'/api/dining/tables/{table["id"]}'


def test_open_and_release_preserve_actor_and_are_safe_to_retry(client, db):
    _, worker, table_path = setup_table(client, db)
    other, _ = employee(db, permissions=["salon_mesas"])
    opening = {"visit_id": str(uuid4()), "people": 4}
    url = table_path + "/visits"
    opened = client.post(url, headers=bearer(worker), json=opening)
    assert opened.status_code == 201
    first = opened.json()
    assert first["opened_by"] == worker.name and first["people"] == 4 and first["closed_at"] is None
    assert client.post(url, headers=bearer(worker), json=opening).json() == first
    assert client.post(url, headers=bearer(other), json={**opening, "visit_id": str(uuid4())}).status_code == 409
    salon = client.get("/api/dining/salon", headers=bearer(other)).json()
    assert salon[0]["tables"][0]["visit"] == first

    release = f'{url}/{first["id"]}/release'
    closed = client.post(release, headers=bearer(other))
    assert closed.status_code == 200
    assert closed.json()["closed_by"] == other.name and closed.json()["closed_at"] is not None
    second = client.post(url, headers=bearer(other), json={**opening, "visit_id": str(uuid4())}).json()
    assert client.post(release, headers=bearer(worker)).json() == closed.json()
    assert client.post(url, headers=bearer(worker), json=opening).json() == closed.json()
    assert client.get("/api/dining/salon", headers=bearer(worker)).json()[0]["tables"][0]["visit"] == second
    assert db.scalar(select(func.count(DiningVisit.id))) == 2
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "dining.table_released")) == 1


def test_open_requires_operational_permission_active_table_and_available_capacity(client, db):
    config, worker, table_path = setup_table(client, db)
    manager, _ = employee(db, permissions=["zonas_mesas"])
    worker_headers = bearer(worker)
    url = table_path + "/visits"
    opening = {"visit_id": str(uuid4()), "people": 4}
    assert client.post(url, headers=bearer(manager), json=opening).status_code == 403
    assert client.post(url, headers=worker_headers, json={**opening, "people": 5}).status_code == 422
    assert client.patch(table_path, headers=config, json={"is_active": False}).status_code == 200
    assert client.post(url, headers=worker_headers, json=opening).status_code == 409
    assert client.patch(table_path, headers=config, json={"is_active": True}).status_code == 200
    assert client.post(url, headers=worker_headers, json=opening).status_code == 201
    assert client.patch(table_path, headers=config, json={"is_active": False}).status_code == 409
    assert client.patch(table_path, headers=config, json={"capacity": 2}).status_code == 409
    assert client.post(f'{url}/{opening["visit_id"]}/release', headers=bearer(manager)).status_code == 403


def test_delete_requires_permission_and_preserves_closed_visits(client, db):
    config, worker, table_path = setup_table(client, db)
    operations = bearer(worker)
    assert client.delete(table_path).status_code == 401
    assert client.delete(table_path, headers=operations).status_code == 403

    zone = client.get("/api/dining/zones", headers=config).json()[0]
    table = zone["tables"][0]
    url = table_path + "/visits"
    visit_id = uuid4()
    opening = {"visit_id": str(visit_id), "people": 2}
    assert client.post(url, headers=operations, json=opening).status_code == 201
    occupied = client.delete(table_path, headers=config)
    assert occupied.status_code == 409
    assert occupied.json()["detail"] == "Libera la mesa en Salón antes de eliminarla"
    assert client.get("/api/dining/zones", headers=config).json() == [zone]

    release = f'{url}/{visit_id}/release'
    closed = client.post(release, headers=operations)
    assert closed.status_code == 200
    assert client.delete(table_path, headers=config).status_code == 204
    assert client.delete(table_path, headers=config).status_code == 204
    assert client.get("/api/dining/zones", headers=config).json() == [{**zone, "tables": []}]
    assert client.get("/api/dining/salon", headers=operations).json() == []
    assert client.patch(table_path, headers=config, json={"capacity": 6}).status_code == 404
    assert client.post(url, headers=operations, json={**opening, "visit_id": str(uuid4())}).status_code == 404
    assert client.post(url, headers=operations, json=opening).json() == closed.json()
    assert client.post(release, headers=operations).json() == closed.json()

    replacement = client.post("/api/dining/tables", headers=config, json={
        "zone_id": zone["id"], "name": " mesa 01 ", "capacity": 6,
    })
    assert replacement.status_code == 201 and replacement.json()["id"] != table["id"]
    visit = db.get(DiningVisit, visit_id)
    assert str(visit.table_id) == table["id"] and visit.closed_at is not None
    assert db.get(DiningTable, visit.table_id).deleted_at is not None
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "dining.table_deleted")) == 1


def test_concurrent_openings_share_one_active_visit(client, db):
    _, worker, table_path = setup_table(client, db)
    other, _ = employee(db, permissions=["salon_mesas"])
    headers = [bearer(worker), bearer(other)]
    simultaneous = Barrier(2, timeout=10)

    def try_open(token, people):
        simultaneous.wait()
        return client.post(
            table_path + "/visits", headers=token,
            json={"visit_id": str(uuid4()), "people": people},
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [executor.submit(try_open, header, index + 2) for index, header in enumerate(headers)]
        responses = [future.result(timeout=15) for future in results]

    assert sorted(response.status_code for response in responses) == [201, 409]
    winner = next(response.json() for response in responses if response.status_code == 201)
    for header in headers:
        assert client.get("/api/dining/salon", headers=header).json()[0]["tables"][0]["visit"] == winner
    assert db.scalar(select(func.count(DiningVisit.id))) == 1
