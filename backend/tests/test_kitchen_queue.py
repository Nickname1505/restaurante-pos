from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update

from app.models import OrderLine, OrderTicket
from test_audit_remediations import bearer, employee
from test_dining_visits import setup_table
from test_order_cancellations import send_ticket
from test_orders import open_visit


def test_kitchen_queue_can_reach_every_ticket_and_clamps_a_stale_page(client, db):
    admin, waiter, table = setup_table(client, db)
    cook, _ = employee(db, role="cocina", permissions=["kds_cocina_barra"])
    _, approval_pin = employee(db, role="administrador")
    queue = "/api/orders/kitchen/queue"
    kitchen = bearer(cook)
    assert client.get(queue, headers=bearer(waiter)).status_code == 403
    assert client.get(queue, headers=kitchen, params={"page": 0}).status_code == 422
    assert client.get(queue, headers=kitchen, params={"page": 1000}).json() == {
        "tickets": [], "total": 0, "page": 1, "page_count": 1, "page_size": 24,
    }

    visit = open_visit(client, bearer(waiter), table)
    cancelled = send_ticket(client, admin, visit)
    result = client.post(f'/api/orders/tickets/{cancelled["id"]}/cancel', headers=admin, json={
        "request_id": str(uuid4()), "revision": cancelled["revision"], "pin": approval_pin,
        "reason": "Prueba de paginación", "waste": False,
    })
    assert result.status_code == 200

    product = cancelled["lines"][0]
    oldest = datetime.now(UTC) - timedelta(minutes=10)
    pending = []
    for index in range(137):
        timestamp = oldest + timedelta(seconds=index // 2)
        ticket = OrderTicket(
            id=uuid4(), visit_id=UUID(visit), created_at=timestamp, created_by=waiter.name, sent_at=timestamp,
            sent_by=waiter.name, sent_table_name="Mesa 01", sent_zone_name="Interior",
            lines=[OrderLine(id=uuid4(), product_id=UUID(product["product_id"]), product_name=product["product_name"],
                             price_cents=product["price_cents"], quantity=1, note=str(position), position=position)
                   for position in range(2 if index == 0 else 1)],
        )
        db.add(ticket)
        pending.append(ticket)
    db.commit()
    ready = send_ticket(client, admin, visit)
    delivered = send_ticket(client, admin, visit)
    for ticket in (ready, delivered):
        for state in ("en_preparacion", "lista"):
            assert client.patch(f'/api/orders/kitchen/{ticket["id"]}/status', headers=kitchen,
                                json={"status": state}).status_code == 200
    assert client.post(f'/api/orders/tickets/{delivered["id"]}/deliver', headers=bearer(waiter)).status_code == 204

    expected_pending = [str(ticket.id) for ticket in sorted(pending, key=lambda ticket: (ticket.sent_at, ticket.id))]
    ids = []
    for page in range(1, 7):
        response = client.get(queue, headers=kitchen, params={"page": page})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["page"] == page and data["page_count"] == 6 and data["total"] == 139
        assert len(data["tickets"]) == (24 if page < 6 else 19)
        ids.extend(ticket["id"] for ticket in data["tickets"])
        for ticket in data["tickets"]:
            if ticket["id"] == str(pending[0].id):
                assert [line["note"] for line in ticket["lines"]] == ["0", "1"]
    assert ids == [cancelled["id"], *expected_pending, ready["id"]]

    now = datetime.now(UTC)
    db.execute(update(OrderTicket).where(OrderTicket.id.in_([ticket.id for ticket in pending])).values(
        preparation_started_at=now, preparation_started_by=cook.name,
        ready_at=now, ready_by=cook.name, delivered_at=now, delivered_by=waiter.name,
    ))
    db.commit()
    recovered = client.get(queue, headers=kitchen, params={"page": 6}).json()
    assert recovered["page"] == recovered["page_count"] == 1
    assert recovered["total"] == 2
    assert [ticket["id"] for ticket in recovered["tickets"]] == [cancelled["id"], ready["id"]]
