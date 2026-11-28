"""Regresiones H01-H14 contra PostgreSQL real, incluida concurrencia entre sesiones."""
import json
import secrets
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.employee_security import lock_employee_writes
from app.core.security import (
    DUMMY_PIN_HASH, JWT_ALGORITHM, create_access_token, create_pin_lookup, hash_pin, verify_pin,
)
from app.models import AuditLog, Employee, LoginAttempt


def new_pin():
    return f"{secrets.randbelow(1_000_000):06d}"


def employee(db, *, role="mesero", permissions=None, status="activo"):
    pin = new_pin()
    while db.scalar(select(Employee.id).where(Employee.pin_lookup == create_pin_lookup(pin))):
        pin = new_pin()
    account = Employee(name="Empleado " + uuid.uuid4().hex, role=role, status=status,
                       permissions=permissions or [], pin_hash=hash_pin(pin), pin_lookup=create_pin_lookup(pin))
    db.add(account)
    db.commit()
    return account, pin


def bearer(account):
    return {"Authorization": "Bearer " + create_access_token(account)}


def test_h01_employee_cannot_promote_self_or_others(client, db):
    employee(db, role="administrador")
    manager, _ = employee(db, permissions=["empleados"])
    other, _ = employee(db)
    for target in (manager, other):
        response = client.patch(f"/api/employees/{target.id}", headers=bearer(manager),
                                json={"role": "administrador"})
        assert response.status_code == 403
        db.refresh(target)
        assert target.role == "mesero"


@pytest.mark.parametrize("payload", [{"permissions": ["admin_bypass"]}, {"permissions": ["permisos"]}, {"role": "gerente"}])
def test_h01_privilege_fields_blocked(client, db, payload):
    manager, _ = employee(db, permissions=["empleados"])
    response = client.patch(f"/api/employees/{manager.id}", headers=bearer(manager), json=payload)
    # admin_bypass no forma parte de la lista permitida, ni siquiera para ADMIN.
    assert response.status_code == (422 if "admin_bypass" in payload.get("permissions", []) else 403)


def test_h01_non_admin_cannot_reset_admin_pin_or_create_admin(client, db):
    admin, _ = employee(db, role="administrador")
    manager, _ = employee(db, permissions=["empleados"])
    assert client.patch(f"/api/employees/{admin.id}", headers=bearer(manager), json={"pin": new_pin()}).status_code == 403
    assert client.post("/api/employees", headers=bearer(manager), json={
        "name": "Nuevo admin", "role": "administrador", "pin": new_pin(), "permissions": [],
    }).status_code == 403


def test_h01_personal_fields_keep_delegated_editing(client, db):
    manager, _ = employee(db, permissions=["empleados"])
    other, _ = employee(db)
    response = client.patch(f"/api/employees/{other.id}", headers=bearer(manager), json={
        "name": "Nombre editado", "role": other.role, "permissions": other.permissions,
    })
    assert response.status_code == 200
    assert response.json()["name"] == "Nombre editado"


@pytest.mark.parametrize("payload", [{"role": "mesero"}, {"status": "suspendido"}, {"status": "baja"}])
def test_h08_last_admin_cannot_be_demoted_or_disabled(client, db, payload):
    admin, _ = employee(db, role="administrador")
    employee(db, role="administrador", status="suspendido")
    response = client.patch(f"/api/employees/{admin.id}", headers=bearer(admin), json=payload)
    assert response.status_code == 400
    assert "último administrador" in response.json()["detail"]


def test_h08_last_admin_cannot_be_deleted_by_manager(client, db):
    admin, _ = employee(db, role="administrador")
    manager, _ = employee(db, permissions=["empleados"])
    response = client.delete(f"/api/employees/{admin.id}", headers=bearer(manager))
    assert response.status_code == 400
    assert "último administrador" in response.json()["detail"]


def test_h08_two_concurrent_demotions_preserve_one_admin(client, db):
    first, _ = employee(db, role="administrador")
    second, _ = employee(db, role="administrador")
    headers = [bearer(first), bearer(second)]
    barrier = threading.Barrier(2)
    def demote(index):
        barrier.wait(timeout=5)
        target = (first, second)[index]
        return client.patch(f"/api/employees/{target.id}", headers=headers[index], json={"role": "mesero"}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(demote, range(2)))
    assert sorted(results) == [200, 400]
    assert db.scalar(select(func.count()).select_from(Employee).where(Employee.role == "administrador", Employee.status == "activo")) == 1


def test_h02_h03_concurrent_bootstrap_creates_exactly_one_admin(client, db, setup_headers):
    barrier = threading.Barrier(2)
    def bootstrap(index):
        barrier.wait(timeout=5)
        return client.post("/api/setup/admin", headers=setup_headers,
                           json={"name": f"Instalador {index}", "pin": new_pin()}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(bootstrap, range(2)))
    assert sorted(results) == [201, 409]
    assert db.scalar(select(func.count()).select_from(Employee)) == 1
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "setup.completed")) == 1


def test_h02_bootstrap_explicit_lock_precedes_count_and_survives_rollback(client, db, engine, setup_headers):
    from sqlalchemy import event
    statements = []
    def capture(_, __, statement, *args):
        statements.append(statement.lower())
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with patch("app.api.auth.hash_pin", side_effect=RuntimeError("simulated failure")):
            with pytest.raises(RuntimeError, match="simulated failure"):
                client.post("/api/setup/admin", headers=setup_headers, json={"name": "Fallido", "pin": new_pin()})
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    lock_index = next(i for i, statement in enumerate(statements) if "lock table employees in exclusive mode" in statement)
    count_index = next(i for i, statement in enumerate(statements) if "count(" in statement)
    assert lock_index < count_index
    assert db.scalar(select(func.count()).select_from(Employee)) == 0
    assert client.post("/api/setup/admin", headers=setup_headers, json={"name": "Instalador", "pin": new_pin()}).status_code == 201


def test_setup_requires_installer_credential(client, db):
    assert client.post("/api/setup/admin", json={"name": "Intruso", "pin": new_pin()}).status_code == 403
    assert db.scalar(select(func.count()).select_from(Employee)) == 0


@pytest.mark.parametrize("claim", ["exp", "token_version"])
def test_h12_missing_required_claim_rejected(client, db, claim):
    account, _ = employee(db)
    claims = {"sub": str(account.id), "exp": datetime.now(UTC) + timedelta(minutes=5), "token_version": 0}
    del claims[claim]
    token = jwt.encode(claims, get_settings().jwt_secret, algorithm=JWT_ALGORITHM)
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401


@pytest.mark.parametrize("change", ["pin", "role", "permissions", "status"])
def test_h05_security_changes_revoke_old_tokens(client, db, change):
    admin, _ = employee(db, role="administrador")
    target, _ = employee(db)
    old = bearer(target)
    value = {"pin": new_pin(), "role": "gerente", "permissions": ["takeout"], "status": "suspendido"}[change]
    assert client.patch(f"/api/employees/{target.id}", headers=bearer(admin), json={change: value}).status_code == 200
    assert client.get("/api/auth/me", headers=old).status_code == 401
    db.refresh(target)
    assert target.token_version == 1
    if change != "status":
        assert client.get("/api/auth/me", headers=bearer(target)).status_code == 200


def test_h06_lockout_survives_new_session_and_connection_pool(client, db, engine):
    pin = new_pin()
    responses = [client.post("/api/auth/login", json={"pin": pin}) for _ in range(4)]
    assert [response.status_code for response in responses] == [401, 401, 401, 429]
    db.rollback()
    engine.dispose()
    with Session(engine) as fresh:
        state = fresh.scalars(select(LoginAttempt)).one()
        assert state.lockout_level == 1 and state.locked_until is not None
        assert fresh.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.login_failed")) == 4
    again = client.post("/api/auth/login", json={"pin": pin})
    assert again.status_code == 429
    assert 1 <= int(again.headers["Retry-After"]) <= 60


def test_h06_parallel_failures_do_not_lose_increments(client, db):
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: client.post("/api/auth/login", json={"pin": new_pin()}).status_code, range(4)))
    assert sorted(results) == [401, 401, 401, 429]
    state = db.scalars(select(LoginAttempt)).one()
    assert state.failures == 0 and state.lockout_level == 1


@pytest.mark.parametrize("status", ["inexistente", "suspendido", "baja", "activo"])
def test_h07_exactly_one_argon2_verification_for_every_login(client, db, status):
    pin = new_pin()
    account = None
    if status != "inexistente":
        account, pin = employee(db, status=status)
    with patch("app.api.auth.verify_pin", wraps=verify_pin) as verifier:
        response = client.post("/api/auth/login", json={"pin": pin})
    assert verifier.call_count == 1
    assert verifier.call_args.args[1] == (account.pin_hash if status == "activo" else DUMMY_PIN_HASH)
    assert response.status_code == (200 if status == "activo" else 401)


def test_h09_duplicate_names_return_clean_400_in_post_and_patch(client, db):
    admin, _ = employee(db, role="administrador")
    other, _ = employee(db)
    payload = {"name": admin.name.upper(), "pin": new_pin(), "role": "mesero", "permissions": []}
    response = client.post("/api/employees", headers=bearer(admin), json=payload)
    assert response.status_code == 400
    assert response.json()["detail"] == "El nombre de empleado ya existe"
    response = client.patch(f"/api/employees/{other.id}", headers=bearer(admin), json={"name": admin.name})
    assert response.status_code == 400


def test_h09_database_enforces_unique_name(db):
    account, _ = employee(db)
    clone = Employee(name=account.name.upper(), role="mesero", status="activo", permissions=[],
                     pin_hash=hash_pin(new_pin()), pin_lookup=create_pin_lookup(new_pin()))
    db.add(clone)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


@pytest.mark.parametrize("method", ["post", "patch"])
def test_h09_integrity_error_is_caught_even_without_precheck(client, db, method):
    admin, _ = employee(db, role="administrador")
    other, _ = employee(db)
    with patch("app.api.employees._ensure_unique_name"):
        if method == "post":
            response = client.post("/api/employees", headers=bearer(admin), json={
                "name": admin.name, "pin": new_pin(), "role": "mesero", "permissions": [],
            })
        else:
            response = client.patch(f"/api/employees/{other.id}", headers=bearer(admin), json={"name": admin.name})
    assert response.status_code == 400
    assert response.json()["detail"] == "El nombre de empleado ya existe"
    assert "INSERT" not in response.text and "UPDATE" not in response.text


def test_actor_deleted_after_authentication_is_rejected_cleanly(db, engine):
    from fastapi import HTTPException
    actor, _ = employee(db, role="administrador")
    with Session(engine) as other_transaction:
        other_transaction.execute(text("DELETE FROM employees WHERE id = :id"), {"id": actor.id})
        other_transaction.commit()
    with pytest.raises(HTTPException) as rejected:
        lock_employee_writes(db, actor)
    assert rejected.value.status_code == 401
    db.rollback()


@pytest.mark.parametrize("field", ["name", "pin", "role", "permissions", "status"])
def test_h10_patch_rejects_explicit_null(client, db, field):
    admin, _ = employee(db, role="administrador")
    assert client.patch(f"/api/employees/{admin.id}", headers=bearer(admin), json={field: None}).status_code == 422


@pytest.mark.parametrize("method", ["post", "patch"])
def test_h10_blank_names_rejected(client, db, method):
    admin, _ = employee(db, role="administrador")
    if method == "patch":
        response = client.patch(f"/api/employees/{admin.id}", headers=bearer(admin), json={"name": "    "})
    else:
        response = client.post("/api/employees", headers=bearer(admin), json={"name": "    ", "role": "mesero", "pin": new_pin()})
    assert response.status_code == 422


def test_h13_validation_never_reflects_secrets_in_response_or_logs(client, caplog):
    sensitive = secrets.token_urlsafe(24)
    response = client.post("/api/auth/login", json={"pin": sensitive, "password": sensitive, "secret": sensitive})
    assert response.status_code == 422
    assert sensitive not in response.text
    assert sensitive not in caplog.text
    assert "input" not in response.json()["detail"][0]
    malformed = client.post("/api/auth/login", content='{"pin": "' + sensitive, headers={"Content-Type": "application/json"})
    assert malformed.status_code == 422 and sensitive not in malformed.text


def test_h14_events_persist_without_credentials_and_survive_employee_deletion(client, db, setup_headers):
    pin = new_pin()
    bootstrap = client.post("/api/setup/admin", headers=setup_headers, json={"name": "Administrador", "pin": pin})
    assert bootstrap.status_code == 201
    headers = {"Authorization": "Bearer " + bootstrap.json()["access_token"]}
    assert client.post("/api/auth/login", json={"pin": pin}).status_code == 200
    assert client.post("/api/auth/login", json={"pin": "invalid"}).status_code == 422
    staff_pin = new_pin()
    created = client.post("/api/employees", headers=headers, json={"name": "Colaborador", "pin": staff_pin, "role": "mesero", "permissions": []})
    assert created.status_code == 201
    target = created.json()["id"]
    assert client.patch(f"/api/employees/{target}", headers=headers, json={"pin": new_pin(), "permissions": ["takeout"], "status": "suspendido"}).status_code == 200
    assert client.delete(f"/api/employees/{target}", headers=headers).status_code == 204
    logs = list(db.scalars(select(AuditLog)))
    actions = {log.action for log in logs}
    assert {"setup.completed", "auth.login_succeeded", "employee.created", "employee.pin_changed",
            "employee.permissions_changed", "employee.status_changed", "employee.deleted"} <= actions
    serialized = json.dumps([log.details_json for log in logs])
    assert pin not in serialized and staff_pin not in serialized and "argon2" not in serialized
    assert all(log.timestamp is not None and log.ip_address for log in logs)
    # Conserva la evidencia aun cuando se elimina al actor de un evento anterior.
    with db.begin_nested():
        actor = db.scalar(select(Employee).where(Employee.role == "administrador"))
        db.delete(actor)
        db.flush()
        assert db.scalar(select(func.count()).select_from(AuditLog)) == len(logs)
    db.rollback()


def test_cors_restricted_and_retry_after_exposed(client):
    for origin in ("tauri://localhost", "http://tauri.localhost"):
        response = client.get("/health", headers={"Origin": origin})
        assert response.headers["access-control-allow-origin"] == origin
        assert "Retry-After" in response.headers["access-control-expose-headers"]
    response = client.get("/health", headers={"Origin": "https://untrusted.invalid"})
    assert "access-control-allow-origin" not in response.headers


def test_migration_has_required_constraints_and_tables(db):
    assert db.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003"
    assert db.execute(text("SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() AND indexname = 'uq_employees_name_ci'")).scalar_one() == 1
