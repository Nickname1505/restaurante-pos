from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import func, select

from app.models import AuditLog
from test_audit_remediations import bearer, employee
from test_dining_visits import setup_table
from test_orders import create_category, open_visit


def test_checkout_preserves_prices_and_cashier_and_rejects_stale_or_duplicate_payments(client, db):
    admin, waiter, table_path = setup_table(client, db)
    cashier, _ = employee(db, permissions=["caja_cobro"])
    auditor, _ = employee(db, permissions=["historial_ventas"])
    salon, checkout, history = bearer(waiter), bearer(cashier), bearer(auditor)
    visit = open_visit(client, salon, table_path)
    draft = f"/api/orders/visits/{visit}/draft"
    bill_url = f"/api/checkout/visits/{visit}/bill"
    pay_url = f"/api/checkout/visits/{visit}/payment"
    close_url = f"{table_path}/visits/{visit}/release"
    sales_url = "/api/checkout/sales"

    assert client.get("/api/checkout/visits", headers=checkout).json()[0]["id"] == visit
    assert client.get(bill_url, headers=salon).status_code == 403
    assert client.get(sales_url, headers=checkout).status_code == 403
    assert client.get(sales_url, headers=history).json() == {"sales": [], "has_more": False}
    empty = client.get(bill_url, headers=checkout).json()
    assert empty["total_cents"] == 0 and empty["tickets"] == []
    assert client.post(pay_url, headers=checkout, json={
        "request_id": str(uuid4()), "bill_version": empty["version"], "method": "tarjeta",
    }).status_code == 409

    category = create_category(client, admin, "Comida")
    product = client.post("/api/menu/products", headers=admin, json={
        "name": "Tacos", "category_id": category["id"], "price_cents": 4950,
    }).json()

    def prepare(quantity):
        ticket = client.post(draft, headers=admin).json()
        path = f'/api/orders/tickets/{ticket["id"]}'
        saved = client.patch(path + "/lines", headers=admin, json={
            "revision": ticket["revision"], "lines": [{
                "id": str(uuid4()), "product_id": product["id"], "quantity": quantity, "note": "Sin cebolla",
            }],
        }).json()
        return path, saved["revision"]

    first, first_revision = prepare(2)
    assert client.post(first + "/send", headers=admin, json={"revision": first_revision}).status_code == 200
    preview = client.get(bill_url, headers=checkout).json()
    assert preview["total_cents"] == 9900 and preview["payment"] is None
    payload = {
        "request_id": str(uuid4()), "bill_version": preview["version"], "method": "efectivo", "received_cents": 20000,
    }
    second, second_revision = prepare(1)
    pending = client.get(bill_url, headers=checkout).json()
    assert pending["total_cents"] == 9900 and pending["has_draft_lines"] is True
    assert client.post(pay_url, headers=checkout, json=payload).status_code == 409
    assert client.post(second + "/send", headers=admin, json={"revision": second_revision}).status_code == 200
    assert client.post(pay_url, headers=checkout, json=payload).status_code == 409

    assert client.patch(f'/api/menu/products/{product["id"]}', headers=admin, json={
        **product, "name": "Nuevo taco", "price_cents": 8500,
    }).status_code == 200
    bill = client.get(bill_url, headers=checkout).json()
    assert bill["total_cents"] == 14850
    assert [ticket["total_cents"] for ticket in bill["tickets"]] == [9900, 4950]
    assert all(ticket["lines"][0]["product_name"] == "Tacos" for ticket in bill["tickets"])
    payload["bill_version"] = bill["version"]
    assert client.post(pay_url, headers=checkout, json={**payload, "received_cents": 14849}).status_code == 422
    assert client.post(pay_url, headers=checkout, json={**payload, "method": "tarjeta"}).status_code == 422
    assert client.post(pay_url, headers=salon, json=payload).status_code == 403

    together = Barrier(2, timeout=10)

    def pay(attempt):
        together.wait()
        return client.post(pay_url, headers=checkout, json=attempt)

    other_attempt = {**payload, "request_id": str(uuid4())}
    with ThreadPoolExecutor(max_workers=2) as executor:
        first_payment = executor.submit(pay, payload)
        second_payment = executor.submit(pay, other_attempt)
        one, two = first_payment.result(timeout=15), second_payment.result(timeout=15)
    assert sorted([one.status_code, two.status_code]) == [200, 409]
    payment = (one if one.status_code == 200 else two).json()
    accepted = payload if one.status_code == 200 else other_attempt
    assert payment["change_cents"] == 5150 and payment["paid_by"] == cashier.name
    assert client.post(draft, headers=admin).status_code == 409
    assert client.post(close_url, headers=checkout).status_code == 409
    assert client.get("/api/dining/salon", headers=salon).json()[0]["tables"][0]["has_payment"] is True

    for ticket in bill["tickets"]:
        ticket_id = ticket["id"]
        for state in ("en_preparacion", "lista"):
            assert client.patch(f"/api/orders/kitchen/{ticket_id}/status", headers=admin, json={"status": state}).status_code == 200
        assert client.post(f"/api/orders/tickets/{ticket_id}/deliver", headers=salon).status_code == 204
    assert client.post(close_url, headers=history).status_code == 403
    assert client.post(close_url, headers=checkout).json()["closed_by"] == cashier.name
    assert client.get("/api/checkout/visits", headers=checkout).json() == []
    assert client.post(pay_url, headers=checkout, json=accepted).json() == payment
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "checkout.payment_registered")) == 1

    assert client.patch(table_path, headers=admin, json={"name": "Otra mesa"}).status_code == 200
    assert client.delete(f"/api/employees/{cashier.id}", headers=admin).status_code == 204
    assert client.get(sales_url, headers=history).json() == {"sales": [payment], "has_more": False}
    sale = client.get(sales_url + f"/{visit}", headers=history).json()
    assert sale["payment"] == payment
    assert len(sale["tickets"]) == 2
    assert all(ticket["lines"][0]["note"] == "Sin cebolla" for ticket in sale["tickets"])
