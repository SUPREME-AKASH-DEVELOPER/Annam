"""POS integration over REST, and the scheduler that automates expiry alerts."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from app.models.inventory import InventoryBatch
from app.services import scheduler

API = "/api/v1"


def _new_key(client, business, name="Front till"):
    response = client.post(f"{API}/pos/keys", json={"name": name},
                           headers=business["headers"])
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["api_key"].startswith("annam_pos_")
    return body


def _stock(client, key, lines, receipt_id=None):
    return client.post(f"{API}/pos/stock", headers={"X-API-Key": key},
                       json={"receipt_id": receipt_id, "lines": lines})


def _sell(client, key, lines, receipt_id=None):
    return client.post(f"{API}/pos/sales", headers={"X-API-Key": key},
                       json={"receipt_id": receipt_id, "lines": lines})


def test_pos_key_is_shown_once_and_only_its_hash_is_listed(client, business):
    created = _new_key(client, business)
    listed = client.get(f"{API}/pos/keys", headers=business["headers"]).json()
    assert [k["id"] for k in listed] == [created["id"]]
    assert "api_key" not in listed[0]
    assert created["api_key"] not in str(listed)


def test_pos_endpoints_reject_missing_wrong_and_revoked_keys(client, business):
    line = [{"sku": "BRD-1", "name": "Bread", "quantity": 5,
             "best_before": (date.today() + timedelta(days=3)).isoformat()}]
    assert _stock(client, "", line).status_code == 401
    assert _stock(client, "annam_pos_deadbeefnotarealkey", line).status_code == 401

    created = _new_key(client, business)
    forged = created["api_key"][:-4] + "xxxx"
    assert _stock(client, forged, line).status_code == 401
    assert _stock(client, created["api_key"], line).status_code == 201

    client.delete(f"{API}/pos/keys/{created['id']}", headers=business["headers"])
    assert _stock(client, created["api_key"], line).status_code == 401


def test_pos_cannot_reach_another_tenant(client, business, other_business):
    mine = _new_key(client, business)["api_key"]
    theirs = _new_key(client, other_business)["api_key"]
    best_before = (date.today() + timedelta(days=4)).isoformat()
    _stock(client, theirs, [{"sku": "SHARED-1", "name": "Rusk", "quantity": 10,
                             "best_before": best_before}])

    sold = _sell(client, mine, [{"sku": "SHARED-1", "quantity": 2}]).json()
    assert sold["lines"][0]["status"] == "unknown_item"

    other_key_id = client.get(f"{API}/pos/keys",
                              headers=other_business["headers"]).json()[0]["id"]
    response = client.delete(f"{API}/pos/keys/{other_key_id}", headers=business["headers"])
    assert response.status_code == 404


def test_pos_stock_creates_products_batches_and_expiry_alerts(client, business):
    key = _new_key(client, business)["api_key"]
    response = _stock(client, key, [
        {"sku": "MLK-1", "barcode": "8901262150019", "name": "Toned milk 500 ml",
         "category": "dairy", "quantity": 24,
         "best_before": (date.today() + timedelta(days=1)).isoformat()},
    ], receipt_id="GRN-001")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["batches"][0]["quantity"] == 24
    assert body["expiry_alerts"] >= 1

    batches = client.get(f"{API}/inventory/batches", headers=business["headers"]).json()
    items = batches["items"] if isinstance(batches, dict) else batches
    assert any(b.get("source") == "pos" for b in items)


def test_pos_sales_draw_down_oldest_stock_first(client, business, db):
    key = _new_key(client, business)["api_key"]
    soon = (date.today() + timedelta(days=2)).isoformat()
    later = (date.today() + timedelta(days=6)).isoformat()
    _stock(client, key, [{"sku": "BUN-1", "name": "Pav buns", "quantity": 10,
                          "best_before": later}])
    _stock(client, key, [{"sku": "BUN-1", "quantity": 10, "best_before": soon}])

    sold = _sell(client, key, [{"sku": "BUN-1", "quantity": 13, "revenue": 130}]).json()
    line = sold["lines"][0]
    assert line["status"] == "recorded"
    assert line["stock_left"] == 7
    assert line["unmatched_quantity"] == 0

    product_id = line["product_id"]
    db.expire_all()
    rows = {b.best_before.isoformat(): b for b in db.query(InventoryBatch)
            .filter(InventoryBatch.product_id == product_id)}
    assert rows[soon].quantity == 0 and rows[soon].status == "sold"
    assert rows[later].quantity == 7 and rows[later].status == "active"


def test_a_retried_receipt_is_never_counted_twice(client, business):
    key = _new_key(client, business)["api_key"]
    _stock(client, key, [{"sku": "CK-1", "name": "Plum cake", "quantity": 20,
                          "best_before": (date.today() + timedelta(days=5)).isoformat()}])
    first = _sell(client, key, [{"sku": "CK-1", "quantity": 4}], receipt_id="BILL-77").json()
    again = _sell(client, key, [{"sku": "CK-1", "quantity": 4}], receipt_id="BILL-77").json()
    assert first["duplicate"] is False
    assert again["duplicate"] is True
    after = _sell(client, key, [{"sku": "CK-1", "quantity": 1}]).json()
    assert after["lines"][0]["stock_left"] == 15


def test_pos_rejects_lines_without_any_reference(client, business):
    key = _new_key(client, business)["api_key"]
    response = _sell(client, key, [{"quantity": 1}])
    assert response.status_code == 422


def test_the_nightly_run_is_scheduled_for_the_next_due_hour():
    assert scheduler.next_nightly_at(datetime(2026, 11, 18, 1, 30), 2) == \
        datetime(2026, 11, 18, 2, 0)
    assert scheduler.next_nightly_at(datetime(2026, 11, 18, 2, 0), 2) == \
        datetime(2026, 11, 19, 2, 0)
    assert scheduler.next_nightly_at(datetime(2026, 11, 18, 23, 59), 2) == \
        datetime(2026, 11, 19, 2, 0)


def test_the_expiry_sweep_alerts_without_anyone_asking_and_only_once(client, business):
    client.post(f"{API}/inventory/batches", headers=business["headers"], json={
        "product": {"name": "Paneer 200 g", "category": "dairy"},
        "quantity": 12, "best_before": (date.today() + timedelta(days=1)).isoformat(),
    })
    first = scheduler.run_expiry_sweep()
    second = scheduler.run_expiry_sweep()
    assert first >= 1, "the sweep should raise the alert by itself"
    assert second == 0, "the same batch and threshold must never alert twice"


def test_the_scheduler_stays_off_in_the_test_suite(client):
    health = client.get(f"{API}/health").json()
    assert health["scheduler"]["enabled"] is False
