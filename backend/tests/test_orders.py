from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, OrderTicket
from test_audit_remediations import bearer, employee
from test_dining_visits import setup_table


def open_visit(client, headers, table_path):
    response = client.post(table_path + "/visits", headers=headers, json={"visit_id": str(uuid4()), "people": 2})
    assert response.status_code == 201
    return response.json()["id"]


def create_category(client, headers, name):
    result = client.post("/api/menu/categories", headers=headers, json={"name": name})
    assert result.status_code == 201
    return result.json()


def settle_visit(client, headers, visit):
    checkout = f"/api/checkout/visits/{visit}"
    bill = client.get(checkout + "/bill", headers=headers).json()
    response = client.post(checkout + "/payment", headers=headers, json={
        "request_id": str(uuid4()), "bill_version": bill["version"], "method": "tarjeta",
    })
    assert response.status_code == 200


def test_open_and_resume_ticket_for_the_same_visit(client, db):
    _, worker, table_path = setup_table(client, db)
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    operations, orders = bearer(worker), bearer(waiter)
    visit = open_visit(client, operations, table_path)
    assert client.get("/api/orders/visits", headers=operations).status_code == 403
    assert client.get("/api/orders/visits", headers=orders).json() == [
        {"id": visit, "table_name": "Mesa 01", "zone_name": "Interior", "people": 2, "is_paid": False},
    ]

    target = f"/api/orders/visits/{visit}"
    assert client.post(target + "/draft", headers=operations).status_code == 403
    assert client.get(target + "/tickets", headers=orders).json() == []
    simultaneous = Barrier(2, timeout=10)

    def start():
        simultaneous.wait()
        return client.post(target + "/draft", headers=orders)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.submit(start), executor.submit(start)
        opened, retried = first.result(timeout=15), second.result(timeout=15)
    assert opened.status_code == retried.status_code == 200
    ticket = opened.json()
    assert retried.json() == ticket
    assert ticket["visit_id"] == visit and ticket["created_by"] == waiter.name
    assert client.get(target + "/tickets", headers=orders).json() == [ticket]
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "orders.ticket_created")) == 1

    assert client.post(f"{table_path}/visits/{visit}/release", headers=operations).status_code == 200
    assert client.post(target + "/draft", headers=orders).status_code == 409
    next_visit = open_visit(client, operations, table_path)
    assert client.get(f"/api/orders/visits/{next_visit}/tickets", headers=orders).json() == []
    assert db.scalar(select(func.count(OrderTicket.id))) == 1


def test_catalog_validates_and_persists_product_settings(client, db):
    manager, _ = employee(db, permissions=["categorias_productos"])
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    catalog, orders = bearer(manager), bearer(waiter)
    path = "/api/menu/products"
    categories = "/api/menu/categories"
    tacos = create_category(client, catalog, " Tacos ")
    specials = create_category(client, catalog, "Especialidades")
    assert tacos["name"] == "Tacos"
    assert client.get(categories, headers=orders).status_code == 403
    assert client.post(categories, headers=orders, json={"name": "Bebidas"}).status_code == 403
    assert client.post(categories, headers=catalog, json={"name": " tacos "}).status_code == 409
    assert client.post(categories, headers=catalog, json={"name": "  "}).status_code == 422
    assert client.get(categories, headers=catalog).json() == [specials, tacos]

    payload = {"name": " Tacos de pastor ", "category_id": tacos["id"], "price_cents": 4250}
    assert client.get(path, headers=orders).status_code == 403
    assert client.post(path, headers=orders, json=payload).status_code == 403
    assert client.post(path, headers=catalog, json={**payload, "category_id": str(uuid4())}).status_code == 404
    for amount in (-1, 42.50, True, 100000000):
        assert client.post(path, headers=catalog, json={**payload, "price_cents": amount}).status_code == 422
    added = client.post(path, headers=catalog, json=payload)
    assert added.status_code == 201
    product = added.json()
    assert product == {"id": product["id"], "name": "Tacos de pastor", "category": "Tacos",
                       "category_id": tacos["id"], "price_cents": 4250, "is_available": True}
    assert client.post(path, headers=catalog, json={**payload, "name": "TACOS DE PASTOR"}).status_code == 409
    changed = client.patch(f'{path}/{product["id"]}', headers=catalog,
                           json={**payload, "category_id": specials["id"], "price_cents": 4500, "is_available": False})
    assert changed.status_code == 200
    assert changed.json() == {**product, "category_id": specials["id"], "category": specials["name"],
                              "price_cents": 4500, "is_available": False}
    assert client.get(path, headers=catalog).json() == [changed.json()]


def test_rename_and_delete_category_preserve_products_and_enforce_permissions(client, db):
    manager, _ = employee(db, permissions=["categorias_productos"])
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    catalog, orders = bearer(manager), bearer(waiter)
    group = create_category(client, catalog, "Bebidas")
    other = create_category(client, catalog, "Especialidades")
    target = f'/api/menu/categories/{group["id"]}'
    products = "/api/menu/products"
    settings = {"category_id": group["id"], "name": "Agua", "price_cents": 1800}
    water = client.post(products, headers=catalog, json=settings).json()
    juice = client.post(products, headers=catalog, json={**settings, "name": "Jugo", "is_available": False}).json()

    assert client.patch(target, headers=orders, json={"name": "Bebidas frescas"}).status_code == 403
    assert client.delete(target, headers=orders).status_code == 403
    assert client.patch(target, headers=catalog, json={"name": " ESPECIALIDADES "}).status_code == 409
    renamed = client.patch(target, headers=catalog, json={"name": " Bebidas frescas "})
    assert renamed.status_code == 200 and renamed.json() == {**group, "name": "Bebidas frescas"}
    assert client.get(products, headers=catalog).json() == [
        {**water, "category": "Bebidas frescas"}, {**juice, "category": "Bebidas frescas"},
    ]
    assert client.get("/api/orders/products", headers=orders).json() == [{**water, "category": "Bebidas frescas"}]

    moved = client.patch(f'{products}/{water["id"]}', headers=catalog, json={**settings, "category_id": other["id"]})
    assert moved.status_code == 200
    assert client.delete(target, headers=catalog).status_code == 409
    assert client.delete(f'{products}/{juice["id"]}', headers=catalog).status_code == 204
    assert client.delete(target, headers=catalog).status_code == 204
    assert client.delete(target, headers=catalog).status_code == 204
    assert client.patch(target, headers=catalog, json={"name": "Otra categoría"}).status_code == 404
    assert client.post(products, headers=catalog, json=settings).status_code == 404
    assert client.patch(f'{products}/{water["id"]}', headers=catalog, json=settings).status_code == 404
    assert client.get("/api/menu/categories", headers=catalog).json() == [other]
    replacement = create_category(client, catalog, "Bebidas frescas")
    assert replacement["id"] != group["id"]
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "menu.category_deleted")) == 1


@pytest.mark.parametrize("move_existing", [False, True])
def test_retiring_category_cannot_race_with_assigning_a_product(client, db, move_existing):
    manager, _ = employee(db, permissions=["categorias_productos"])
    catalog = bearer(manager)
    category = create_category(client, catalog, "Destino")
    path = "/api/menu/products"
    settings = {"category_id": category["id"], "name": "Tacos", "price_cents": 4200}
    if move_existing:
        origin = create_category(client, catalog, "Origen")
        product = client.post(path, headers=catalog, json={**settings, "category_id": origin["id"]}).json()
        path = f'{path}/{product["id"]}'

    simultaneous = Barrier(2, timeout=10)

    def assign():
        simultaneous.wait()
        method = client.patch if move_existing else client.post
        return method(path, headers=catalog, json=settings).status_code

    def remove():
        simultaneous.wait()
        return client.delete(f'/api/menu/categories/{category["id"]}', headers=catalog).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        deletion, assignment = executor.submit(remove), executor.submit(assign)
        result = deletion.result(timeout=15), assignment.result(timeout=15)
    assert result in {(204, 404), (409, 200 if move_existing else 201)}


def test_capture_keeps_prices_and_rejects_stale_changes(client, db):
    config, worker, table_path = setup_table(client, db)
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    operations, orders = bearer(worker), bearer(waiter)
    visit = open_visit(client, operations, table_path)
    ticket = client.post(f"/api/orders/visits/{visit}/draft", headers=orders).json()
    catalog = "/api/menu/products"
    food = create_category(client, config, "Comida")
    drinks = create_category(client, config, "Bebidas")
    product = client.post(catalog, headers=config, json={"name": "Tacos", "category_id": food["id"], "price_cents": 4950}).json()
    drink = client.post(catalog, headers=config, json={"name": "Agua", "category_id": drinks["id"], "price_cents": 1800}).json()
    assert {item["id"] for item in client.get("/api/orders/products", headers=orders).json()} == {product["id"], drink["id"]}
    path = f'/api/orders/tickets/{ticket["id"]}/lines'
    taco = {"id": str(uuid4()), "product_id": product["id"], "quantity": 2, "note": " Sin cebolla "}
    water = {"id": str(uuid4()), "product_id": drink["id"], "quantity": 1, "note": ""}
    payload = {"revision": ticket["revision"], "lines": [taco, water]}
    assert client.patch(path, headers=operations, json=payload).status_code == 403
    assert client.patch(path, headers=orders, json={**payload, "lines": [taco, taco]}).status_code == 422
    saved = client.patch(path, headers=orders, json=payload)
    assert saved.status_code == 200
    saved = saved.json()
    assert saved["total_cents"] == 11700 and saved["lines"][0]["note"] == "Sin cebolla"
    assert client.patch(path, headers=orders, json=payload).json() == saved
    assert client.patch(path, headers=orders, json={**payload, "lines": [water]}).status_code == 409

    client.patch(f'{catalog}/{product["id"]}', headers=config, json={**product, "name": "Tacos al pastor", "price_cents": 7000})
    client.patch(f'{catalog}/{drink["id"]}', headers=config, json={**drink, "is_available": False})
    assert [item["id"] for item in client.get("/api/orders/products", headers=orders).json()] == [product["id"]]
    current = {"revision": saved["revision"], "lines": [{**taco, "quantity": 3}]}
    unavailable = client.patch(path, headers=orders, json={**current, "lines": [*current["lines"], {**water, "quantity": 2}]})
    assert unavailable.status_code == 409
    changed = client.patch(path, headers=orders, json=current).json()
    assert changed["total_cents"] == 14850 and changed["lines"][0]["product_name"] == "Tacos"
    assert client.get(f"/api/orders/visits/{visit}/tickets", headers=orders).json() == [changed]
    assert client.post(f"{table_path}/visits/{visit}/release", headers=operations).status_code == 409


def test_send_keeps_one_kitchen_ticket_and_original_details(client, db):
    config, worker, table_path = setup_table(client, db)
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    cook, _ = employee(db, role="cocina", permissions=["kds_cocina_barra"])
    operations, orders, kitchen = bearer(worker), bearer(waiter), bearer(cook)
    visit = open_visit(client, operations, table_path)
    draft_path = f"/api/orders/visits/{visit}/draft"
    ticket = client.post(draft_path, headers=orders).json()
    path = f'/api/orders/tickets/{ticket["id"]}'
    feed = "/api/orders/kitchen"
    assert client.get(feed, headers=orders).status_code == 403
    assert client.post(path + "/send", headers=kitchen, json={"revision": 1}).status_code == 403
    assert client.post(path + "/send", headers=orders, json={"revision": 1}).status_code == 409
    assert client.get(feed, headers=kitchen).json() == []

    catalog = "/api/menu/products"
    food = create_category(client, config, "Comida")
    product = client.post(catalog, headers=config, json={"name": "Tacos", "category_id": food["id"], "price_cents": 4950}).json()
    line = {"id": str(uuid4()), "product_id": product["id"], "quantity": 2, "note": "Sin cebolla"}
    ticket = client.patch(path + "/lines", headers=orders, json={"revision": 1, "lines": [line]}).json()
    assert client.post(path + "/send", headers=orders, json={"revision": 1}).status_code == 409
    product_path = f'{catalog}/{product["id"]}'
    client.patch(product_path, headers=config, json={**product, "is_available": False})
    payload = {"revision": ticket["revision"]}
    assert client.post(path + "/send", headers=orders, json=payload).status_code == 409
    client.patch(product_path, headers=config, json=product)

    simultaneous = Barrier(2, timeout=10)

    def send():
        simultaneous.wait()
        return client.post(path + "/send", headers=orders, json=payload)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.submit(send), executor.submit(send)
        sent, retried = first.result(timeout=15), second.result(timeout=15)
    assert sent.status_code == retried.status_code == 200
    sent = sent.json()
    assert retried.json() == sent and sent["sent_by"] == waiter.name
    assert client.patch(path + "/lines", headers=orders, json={**payload, "lines": []}).status_code == 409
    assert client.post(draft_path, headers=orders).json()["id"] != sent["id"]
    for state in ("en_preparacion", "lista"):
        assert client.patch(f'{feed}/{sent["id"]}/status', headers=kitchen, json={"status": state}).status_code == 200
    assert client.post(path + "/deliver", headers=operations).status_code == 204
    unpaid = client.post(f"{table_path}/visits/{visit}/release", headers=operations)
    assert unpaid.status_code == 409
    assert unpaid.json()["detail"] == "Liquida la cuenta en Caja antes de liberar la mesa"
    settle_visit(client, config, visit)
    assert client.post(f"{table_path}/visits/{visit}/release", headers=operations).status_code == 200
    assert client.patch(table_path, headers=config, json={"name": "Mesa 02"}).status_code == 200
    archived, = client.get(feed, headers=kitchen).json()
    assert archived["id"] == sent["id"] and archived["sent_at"] == sent["sent_at"]
    assert archived["sent_by"] == waiter.name
    assert archived["sent_table_name"] == "Mesa 01" and archived["sent_zone_name"] == "Interior"
    assert archived["kitchen_status"] == "entregada" and archived["visit_closed"] is True
    assert archived["lines"] == [
        {"id": line["id"], "product_name": "Tacos", "quantity": 2, "note": "Sin cebolla", "cancelled": False},
    ]
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "orders.ticket_sent")) == 1


def test_kitchen_advances_each_ticket_in_order_and_prioritizes_pending(client, db):
    config, worker, table_path = setup_table(client, db)
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    cook, _ = employee(db, role="cocina", permissions=["kds_cocina_barra"])
    second_cook, _ = employee(db, role="cocina", permissions=["kds_cocina_barra"])
    operations, orders, kitchen = bearer(worker), bearer(waiter), bearer(cook)
    visit = open_visit(client, operations, table_path)
    draft_path = f"/api/orders/visits/{visit}/draft"
    feed = "/api/orders/kitchen"
    category = create_category(client, config, "Comida")
    product = client.post("/api/menu/products", headers=config,
                          json={"name": "Tacos", "category_id": category["id"], "price_cents": 4950}).json()
    started = {"status": "en_preparacion"}
    ready = {"status": "lista"}

    def send(quantity):
        ticket = client.post(draft_path, headers=orders).json()
        order_path = f'/api/orders/tickets/{ticket["id"]}'
        assert client.patch(f'{feed}/{ticket["id"]}/status', headers=kitchen, json=started).status_code == 409
        line = {"id": str(uuid4()), "product_id": product["id"], "quantity": quantity, "note": ""}
        saved = client.patch(order_path + "/lines", headers=orders, json={"revision": 1, "lines": [line]}).json()
        sent = client.post(order_path + "/send", headers=orders, json={"revision": saved["revision"]})
        assert sent.status_code == 200
        return ticket["id"]

    oldest, newer = send(1), send(2)
    assert [item["id"] for item in client.get(feed, headers=kitchen).json()] == [oldest, newer]
    oldest_path = f"{feed}/{oldest}/status"
    assert client.patch(oldest_path, headers=orders, json=started).status_code == 403
    assert client.patch(oldest_path, headers=kitchen, json=ready).status_code == 409
    first = client.patch(oldest_path, headers=kitchen, json=started)
    assert first.status_code == 200
    assert first.json()["preparation_started_by"] == cook.name
    assert first.json()["preparation_started_at"] is not None
    assert client.patch(oldest_path, headers=bearer(second_cook), json=started).json() == first.json()

    finished = client.patch(oldest_path, headers=bearer(second_cook), json=ready)
    assert finished.status_code == 200
    assert finished.json()["ready_by"] == second_cook.name and finished.json()["ready_at"] is not None
    assert client.patch(oldest_path, headers=kitchen, json=ready).json() == finished.json()
    assert client.patch(oldest_path, headers=kitchen, json=started).status_code == 409
    assert [(item["id"], item["kitchen_status"]) for item in client.get(feed, headers=kitchen).json()] == [
        (newer, "recibida"), (oldest, "lista"),
    ]
    assert client.post(f"{table_path}/visits/{visit}/release", headers=operations).status_code == 409
    assert not any(item["visit_closed"] for item in client.get(feed, headers=kitchen).json())
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "orders.kitchen_preparation_started")) == 1
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "orders.kitchen_ready")) == 1


def test_delete_product_preserves_sent_lines_and_blocks_pending_use(client, db):
    config, worker, table_path = setup_table(client, db)
    waiter, _ = employee(db, permissions=["pedidos_comandas"])
    orders = bearer(waiter)
    visit = open_visit(client, bearer(worker), table_path)
    draft_path = f"/api/orders/visits/{visit}/draft"
    ticket = client.post(draft_path, headers=orders).json()
    drinks = create_category(client, config, "Bebidas")
    product_payload = {"name": "Agua", "category_id": drinks["id"], "price_cents": 1800}
    catalog = "/api/menu/products"
    product = client.post(catalog, headers=config, json=product_payload).json()
    product_path = f'{catalog}/{product["id"]}'
    assert client.delete(product_path, headers=orders).status_code == 403

    line = {"id": str(uuid4()), "product_id": product["id"], "quantity": 2, "note": "Sin hielo"}
    path = f'/api/orders/tickets/{ticket["id"]}'
    saved = client.patch(path + "/lines", headers=orders, json={"revision": ticket["revision"], "lines": [line]})
    assert saved.status_code == 200
    assert client.delete(product_path, headers=config).status_code == 409
    assert client.get(catalog, headers=config).json() == [product]
    sent = client.post(path + "/send", headers=orders, json={"revision": saved.json()["revision"]})
    assert sent.status_code == 200

    assert client.delete(product_path, headers=config).status_code == 204
    assert client.delete(product_path, headers=config).status_code == 204
    assert client.patch(product_path, headers=config, json=product_payload).status_code == 404
    assert client.get(catalog, headers=config).json() == []
    assert client.get("/api/orders/products", headers=orders).json() == []
    assert client.get(f"/api/orders/visits/{visit}/tickets", headers=orders).json() == [sent.json()]
    assert client.get("/api/orders/kitchen", headers=config).json()[0]["lines"][0]["note"] == "Sin hielo"

    new_draft = client.post(draft_path, headers=orders).json()
    stale = client.patch(f'/api/orders/tickets/{new_draft["id"]}/lines', headers=orders,
                         json={"revision": new_draft["revision"], "lines": [line]})
    assert stale.status_code == 404
    replacement = client.post(catalog, headers=config, json=product_payload)
    assert replacement.status_code == 201 and replacement.json()["id"] != product["id"]
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "menu.product_deleted")) == 1


def test_salon_delivery_requires_ready_ticket_and_records_once(client, db):
    config, worker, table_path = setup_table(client, db)
    second_worker, _ = employee(db, permissions=["salon_mesas"])
    cook, _ = employee(db, permissions=["kds_cocina_barra"])
    service, kitchen = bearer(worker), bearer(cook)
    visit = open_visit(client, service, table_path)
    draft = f"/api/orders/visits/{visit}/draft"
    category = create_category(client, config, "Comida")
    product = client.post("/api/menu/products", headers=config,
                          json={"name": "Tacos", "category_id": category["id"], "price_cents": 4950}).json()

    def send(note):
        ticket = client.post(draft, headers=config).json()
        path = f'/api/orders/tickets/{ticket["id"]}'
        line = {"id": str(uuid4()), "product_id": product["id"], "quantity": 2, "note": note}
        saved = client.patch(path + "/lines", headers=config, json={"revision": ticket["revision"], "lines": [line]}).json()
        assert client.post(path + "/send", headers=config, json={"revision": saved["revision"]}).status_code == 200
        return ticket["id"], line["id"]

    def salon_table():
        salon = client.get("/api/dining/salon", headers=service)
        assert salon.status_code == 200
        return salon.json()[0]["tables"][0]

    first, line_id = send("Sin cebolla")
    second, _ = send("Extra queso")
    delivery = f"/api/orders/tickets/{first}/deliver"
    release = f"{table_path}/visits/{visit}/release"
    table = salon_table()
    assert table["ready_tickets"] == []
    assert [(item["id"], item["kitchen_status"]) for item in table["sent_tickets"]] == [
        (first, "recibida"), (second, "recibida"),
    ]
    assert client.post(delivery, headers=service).status_code == 409
    assert client.post(delivery, headers=kitchen).status_code == 403
    blocked = client.post(release, headers=service)
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Confirma todas las entregas antes de liberar la mesa"

    ready_times = {}
    for ticket_id in (first, second):
        status = f"/api/orders/kitchen/{ticket_id}/status"
        for state in ("en_preparacion", "lista"):
            response = client.patch(status, headers=kitchen, json={"status": state})
            assert response.status_code == 200
            status_at = response.json()["preparation_started_at" if state == "en_preparacion" else "ready_at"]
            item = next(item for item in salon_table()["sent_tickets"] if item["id"] == ticket_id)
            assert item["kitchen_status"] == state and item["status_at"] == status_at
        ready_times[ticket_id] = response.json()["ready_at"]

    ready = salon_table()["ready_tickets"]
    assert [item["id"] for item in ready] == [first, second]
    assert ready[0] == {"id": first, "ready_at": ready_times[first], "lines": [
        {"id": line_id, "product_name": "Tacos", "quantity": 2, "note": "Sin cebolla", "cancelled": False},
    ]}
    simultaneous = Barrier(2, timeout=10)

    def post_together(path, headers):
        simultaneous.wait()
        return client.post(path, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        one = executor.submit(post_together, delivery, service)
        two = executor.submit(post_together, delivery, bearer(second_worker))
        assert one.result(timeout=15).status_code == two.result(timeout=15).status_code == 204
    table = salon_table()
    assert [item["id"] for item in table["ready_tickets"]] == [second]
    feed = client.get("/api/orders/kitchen", headers=kitchen).json()
    assert [(item["id"], item["kitchen_status"]) for item in feed] == [(second, "lista"), (first, "entregada")]
    assert feed[1]["delivered_by"] in (worker.name, second_worker.name)
    assert feed[1]["delivered_at"] is not None
    assert [(item["id"], item["kitchen_status"], item["status_at"]) for item in table["sent_tickets"]] == [
        (first, "entregada", feed[1]["delivered_at"]), (second, "lista", ready_times[second]),
    ]
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "orders.ticket_delivered")) == 1

    settle_visit(client, config, visit)
    assert client.post(release, headers=service).status_code == 409
    assert salon_table()["visit"]["id"] == visit
    second_delivery = f"/api/orders/tickets/{second}/deliver"
    with ThreadPoolExecutor(max_workers=2) as executor:
        deliver = executor.submit(post_together, second_delivery, service)
        close = executor.submit(post_together, release, bearer(second_worker))
        assert deliver.result(timeout=15).status_code == 204
        closed = close.result(timeout=15)
        assert closed.status_code in (200, 409)
    if closed.status_code == 409:
        closed = client.post(release, headers=service)
    assert closed.status_code == 200 and closed.json()["closed_at"] is not None
    assert client.post(release, headers=service).json() == closed.json()
    table = salon_table()
    assert table["visit"] is None
    assert table["ready_tickets"] == table["sent_tickets"] == []
    assert client.post(second_delivery, headers=service).status_code == 204
    assert client.post(delivery, headers=service).status_code == 204
    assert db.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == "dining.table_released")) == 1
