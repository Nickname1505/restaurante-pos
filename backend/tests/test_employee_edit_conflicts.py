import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from test_audit_remediations import bearer, employee


@pytest.fixture
def edit_session(client, db):
    first, _ = employee(db, role="administrador")
    second, _ = employee(db, role="administrador")
    target, _ = employee(db, permissions=["salon_mesas", "pedidos_comandas"])
    revision = next(
        item for item in client.get("/api/employees", headers=bearer(first)).json()
        if item["id"] == str(target.id)
    )
    return f"/api/employees/{target.id}", bearer(first), bearer(second), revision


@pytest.mark.parametrize("changes", [{"name": "Nuevo nombre"}, {"pin": "481315"}])
def test_independent_personal_edit_keeps_concurrent_revocation(client, edit_session, changes):
    path, first, second, original = edit_session
    revoke = client.patch(path, headers=first, json={
        "permissions": ["salon_mesas"], "expected": {"permissions": original["permissions"]},
    })
    assert revoke.status_code == 200
    assert revoke.json()["pin_revision"] == original["pin_revision"]

    field = "name" if "name" in changes else "pin_revision"
    saved = client.patch(path, headers=second, json={**changes, "expected": {field: original[field]}})
    assert saved.status_code == 200
    assert saved.json()["permissions"] == ["salon_mesas"]
    if field == "name":
        assert saved.json()["name"] == changes["name"]
    else:
        assert saved.json()["pin_revision"] == original["pin_revision"] + 1
        login = client.post("/api/auth/login", json={"pin": changes["pin"]})
        assert login.status_code == 200
        assert login.json()["employee"]["permissions"] == ["salon_mesas"]


def test_editing_stale_permissions_is_rejected_without_partial_changes(client, edit_session):
    path, first, second, original = edit_session
    revoke = client.patch(path, headers=first, json={
        "permissions": ["salon_mesas"], "expected": {"permissions": original["permissions"]},
    })
    assert revoke.status_code == 200
    rejected = client.patch(path, headers=second, json={
        "name": "Nombre que no se guardó", "permissions": ["salon_mesas", "kds_cocina_barra"],
        "expected": {"name": original["name"], "permissions": original["permissions"]},
    })
    assert rejected.status_code == 409
    assert "permisos" in rejected.json()["detail"]
    current = next(
        item for item in client.get("/api/employees", headers=second).json()
        if item["id"] == original["id"]
    )
    assert current["name"] == original["name"]
    assert current["permissions"] == ["salon_mesas"]


@pytest.mark.parametrize(("field", "values", "label"), [
    ("name", ("Primer nombre", "Segundo nombre"), "nombre"),
    ("pin", ("265181", "903674"), "PIN"),
    ("role", ("gerente", "cocina"), "rol"),
    ("status", ("suspendido", "baja"), "estado"),
])
def test_two_concurrent_edits_of_same_field_have_only_one_winner(
    client, edit_session, field, values, label,
):
    path, first, second, original = edit_session
    snapshot_field = "pin_revision" if field == "pin" else field
    barrier = threading.Barrier(2)

    def save(headers, value):
        barrier.wait(timeout=5)
        return client.patch(path, headers=headers, json={
            field: value, "expected": {snapshot_field: original[snapshot_field]},
        })

    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(save, headers, value) for headers, value in zip((first, second), values)]
        results = [request.result(timeout=10) for request in requests]

    assert sorted(response.status_code for response in results) == [200, 409]
    loser = next(response for response in results if response.status_code == 409)
    assert label in loser.json()["detail"]


def test_snapshot_requires_one_previous_value_for_each_edited_field(client, edit_session):
    path, first, _, original = edit_session
    response = client.patch(path, headers=first, json={
        "name": "Nombre nuevo", "permissions": [], "expected": {"name": original["name"]},
    })
    assert response.status_code == 422
