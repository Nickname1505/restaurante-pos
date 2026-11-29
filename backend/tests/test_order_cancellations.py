from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import func, select

from app.models import AuditLog, OrderCancellation
from test_audit_remediations import bearer, employee
from test_dining_visits import setup_table
from test_orders import create_category, open_visit


def send_ticket(client, admin, visit):
    category = create_category(client, admin, f"Comida {uuid4().hex}")
    lines = []
    for name, price, quantity in (("Sopa", 3000, 2), ("Tacos", 4500, 1)):
        product = client.post("/api/menu/products", headers=admin, json={
            "category_id": category["id"], "name": name, "price_cents": price,
        }).json()
        lines.append({"id": str(uuid4()), "product_id": product["id"], "quantity": quantity, "note": ""})
    draft = client.post(f"/api/orders/visits/{visit}/draft", headers=admin).json()
    path = f'/api/orders/tickets/{draft["id"]}'
    saved = client.patch(path + "/lines", headers=admin, json={"revision": draft["revision"], "lines": lines})
    assert saved.status_code == 200
    sent = client.post(path + "/send", headers=admin, json={"revision": saved.json()["revision"]})
    assert sent.status_code == 200
    return sent.json()


def test_cancel_part_and_preserve_order_sale_and_authorization_history(client, db):
    admin, waiter, table = setup_table(client, db)
    server, invalid_pin = employee(db, permissions=["pedidos_comandas"])
    cashier, pin = employee(db, role="cajero", permissions=["caja_cobro"])
    audit, _ = employee(db, permissions=["cancelaciones_mermas"])
    visit = open_visit(client, bearer(waiter), table)
    ticket = send_ticket(client, admin, visit)
    ticket_path = f'/api/orders/tickets/{ticket["id"]}'
    checkout = f"/api/checkout/visits/{visit}"
    preview = client.get(checkout + "/bill", headers=admin).json()
    payload = {"request_id": str(uuid4()), "revision": ticket["revision"], "line_id": ticket["lines"][0]["id"],
               "pin": pin, "reason": "El cliente cambió de idea", "waste": True}
    assert client.post(ticket_path + "/cancel", headers=bearer(waiter), json=payload).status_code == 403
    assert client.post(ticket_path + "/cancel", headers=bearer(server), json={**payload, "pin": invalid_pin}).status_code == 403
    assert client.get(checkout + "/bill", headers=admin).json()["total_cents"] == 10500
    result = client.post(ticket_path + "/cancel", headers=bearer(server), json=payload)
    assert result.status_code == 200, result.text
    updated = result.json()
    assert updated["total_cents"] == 4500
    assert updated["cancelled_at"] is None
    assert updated["lines"][0]["cancelled"] is True
    assert updated["lines"][0]["price_cents"] == 3000
    assert updated["lines"][1]["cancelled"] is False
    assert client.post(ticket_path + "/cancel", headers=bearer(server), json=payload).json() == updated
    assert client.post(ticket_path + "/cancel", headers=bearer(server), json={
        **payload, "request_id": str(uuid4()),
    }).status_code == 409
    assert client.get("/api/orders/cancellations", headers=bearer(server)).status_code == 403
    event, = client.get("/api/orders/cancellations", headers=bearer(audit)).json()
    assert event["reason"] == payload["reason"] and event["waste"] and event["amount_cents"] == 6000
    assert event["requested_by"] == server.name and event["authorized_by"] == cashier.name
    assert [line["product_name"] for line in event["items"]] == ["Sopa"]
    assert "pin" not in event and "pin" not in updated
    saved = db.scalar(select(AuditLog).where(AuditLog.action == "orders.cancellation_confirmed"))
    assert saved.details_json == {"cancellation_id": payload["request_id"], "approved_by_id": str(cashier.id)}

    kitchen = client.get("/api/orders/kitchen", headers=admin).json()[0]
    assert kitchen["kitchen_status"] == "recibida" and kitchen["lines"][0]["cancelled"]
    for state in ("en_preparacion", "lista"):
        assert client.patch(f'/api/orders/kitchen/{ticket["id"]}/status', headers=admin, json={"status": state}).status_code == 200
    salon = client.get("/api/dining/salon", headers=bearer(waiter)).json()[0]["tables"][0]
    assert [line["product_name"] for line in salon["ready_tickets"][0]["lines"]] == ["Tacos"]
    pay = {"request_id": str(uuid4()), "bill_version": preview["version"], "method": "tarjeta"}
    assert client.post(checkout + "/payment", headers=admin, json=pay).status_code == 409
    bill = client.get(checkout + "/bill", headers=admin).json()
    assert bill["version"] != preview["version"] and bill["total_cents"] == 4500
    payment = client.post(checkout + "/payment", headers=admin, json={**pay, "bill_version": bill["version"]})
    assert payment.status_code == 200 and payment.json()["total_cents"] == 4500
    assert client.post(ticket_path + "/cancel", headers=bearer(server), json={
        **payload, "line_id": None, "request_id": str(uuid4()), "revision": updated["revision"],
    }).status_code == 409
    assert client.post(ticket_path + "/deliver", headers=bearer(waiter)).status_code == 204
    assert client.post(f"{table}/visits/{visit}/release", headers=bearer(waiter)).status_code == 200
    sale = client.get(f"/api/checkout/sales/{visit}", headers=admin).json()
    assert sale["tickets"][0]["lines"][0]["cancelled"] is True


def test_cancel_whole_once_and_release_only_after_other_tickets_resolve(client, db):
    admin, waiter, table = setup_table(client, db)
    approver, pin = employee(db, role="administrador")
    visit = open_visit(client, bearer(waiter), table)
    first = send_ticket(client, admin, visit)
    second = send_ticket(client, admin, visit)
    close = f"{table}/visits/{visit}/release"
    cancel = f'/api/orders/tickets/{first["id"]}/cancel'
    payload = {"request_id": str(uuid4()), "revision": first["revision"], "pin": pin, "reason": "Pedido duplicado", "waste": False}
    together = Barrier(2, timeout=10)

    def submit(attempt):
        together.wait()
        return client.post(cancel, headers=bearer(approver), json=attempt)

    with ThreadPoolExecutor(max_workers=2) as executor:
        one = executor.submit(submit, payload)
        two = executor.submit(submit, {**payload, "request_id": str(uuid4())})
        results = [one.result(timeout=15), two.result(timeout=15)]
    assert sorted(result.status_code for result in results) == [200, 409]
    cancelled = next(result.json() for result in results if result.status_code == 200)
    assert cancelled["total_cents"] == 0 and cancelled["cancelled_at"] is not None
    assert client.post(close, headers=bearer(waiter)).status_code == 409
    assert client.post(f'/api/orders/tickets/{first["id"]}/deliver', headers=bearer(waiter)).status_code == 409
    assert client.patch(f'/api/orders/kitchen/{first["id"]}/status', headers=admin,
                        json={"status": "en_preparacion"}).status_code == 409
    assert client.get("/api/orders/kitchen", headers=admin).json()[0]["kitchen_status"] == "cancelada"
    second_cancel = client.post(f'/api/orders/tickets/{second["id"]}/cancel', headers=admin, json={
        **payload, "request_id": str(uuid4()), "revision": second["revision"],
    })
    assert second_cancel.status_code == 200
    checkout = f"/api/checkout/visits/{visit}"
    bill = client.get(checkout + "/bill", headers=admin).json()
    assert bill["total_cents"] == 0
    assert client.post(checkout + "/payment", headers=admin, json={
        "request_id": str(uuid4()), "bill_version": bill["version"], "method": "efectivo", "received_cents": 0,
    }).status_code == 409
    assert client.post(close, headers=bearer(waiter)).status_code == 200
    assert db.scalar(select(func.count()).select_from(OrderCancellation)) == 2


def test_cancellation_pin_lockout_is_persistent_and_local_to_authorization(client, db):
    admin, waiter, table = setup_table(client, db)
    _, valid_pin = employee(db, role="cajero", permissions=["caja_cobro"])
    _, ineligible_pin = employee(db, role="cajero")
    visit = open_visit(client, bearer(waiter), table)
    ticket = send_ticket(client, admin, visit)
    cancel = f'/api/orders/tickets/{ticket["id"]}/cancel'
    payload = {"request_id": str(uuid4()), "revision": ticket["revision"], "pin": ineligible_pin,
               "reason": "Prueba de autorización", "waste": False}
    for _ in range(3):
        assert client.post(cancel, headers=admin, json=payload).status_code == 403
    denied = client.post(cancel, headers=admin, json=payload)
    assert denied.status_code == 429 and int(denied.headers["Retry-After"]) > 0
    assert client.post(cancel, headers=admin, json={**payload, "pin": valid_pin}).status_code == 429
    assert client.post("/api/auth/login", json={"pin": valid_pin}).status_code == 200
    assert db.scalar(select(func.count()).select_from(OrderCancellation)) == 0


def test_simultaneous_payment_and_cancellation_cannot_change_a_paid_total(client, db):
    admin, waiter, table = setup_table(client, db)
    _, pin = employee(db, role="administrador")
    visit = open_visit(client, bearer(waiter), table)
    ticket = send_ticket(client, admin, visit)
    checkout = f"/api/checkout/visits/{visit}"
    quote = client.get(checkout + "/bill", headers=admin).json()
    payment = {"request_id": str(uuid4()), "bill_version": quote["version"], "method": "tarjeta"}
    cancellation = {
        "request_id": str(uuid4()), "revision": ticket["revision"], "line_id": ticket["lines"][0]["id"],
        "pin": pin, "reason": "Retirar la sopa", "waste": False,
    }
    together = Barrier(2, timeout=10)

    def post(path, payload):
        together.wait()
        return client.post(path, headers=admin, json=payload)

    with ThreadPoolExecutor(max_workers=2) as executor:
        pay = executor.submit(post, checkout + "/payment", payment)
        cancel = executor.submit(post, f'/api/orders/tickets/{ticket["id"]}/cancel', cancellation)
        paid, cancelled = pay.result(timeout=15), cancel.result(timeout=15)
    assert sorted([paid.status_code, cancelled.status_code]) == [200, 409]
    bill = client.get(checkout + "/bill", headers=admin).json()
    if paid.status_code == 200:
        assert bill["payment"]["total_cents"] == bill["total_cents"] == 10500
    else:
        assert bill["payment"] is None and bill["total_cents"] == 4500
