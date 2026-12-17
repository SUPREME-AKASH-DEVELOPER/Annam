"""End to end tests over the HTTP surface."""
from __future__ import annotations

import datetime as dt

import pytest

TODAY = dt.date.today()


def _add_batch(client, headers, name="Bread loaves", quantity=50, days=1,
               category="bakery", price=60.0, cost=28.0):
    response = client.post("/api/v1/inventory/batches", headers=headers, json={
        "product": {"name": name, "category": category, "unit": "pcs",
                    "unit_weight_kg": 0.4, "unit_price": price, "unit_cost": cost},
        "quantity": quantity,
        "best_before": (TODAY + dt.timedelta(days=days)).isoformat(),
    })
    assert response.status_code == 201, response.text
    return response.json()


def _publish(client, headers, title="20 bread loaves", category="bakery",
             quantity=20, hours_ahead=1, days=1):
    start = dt.datetime.now().replace(microsecond=0) + dt.timedelta(hours=hours_ahead)
    response = client.post("/api/v1/surplus/listings", headers=headers, json={
        "title": title, "category": category, "quantity": quantity, "unit": "pcs",
        "weight_kg": 8.0,
        "best_before": (TODAY + dt.timedelta(days=days)).isoformat(),
        "pickup_start": start.isoformat(),
        "pickup_end": (start + dt.timedelta(hours=2)).isoformat(),
        "pickup_address": "MG Road, Pune",
        "latitude": 18.52, "longitude": 73.85,
    })
    assert response.status_code == 201, response.text
    return response.json()


# ------------------------------------------------------------------- basics

def test_health_is_public(client):
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["forecast_backends"]["ridge"] is True


def test_root_describes_the_service(client):
    assert client.get("/").json()["name"] == "Annam"


def test_openapi_document_builds(client):
    schema = client.get("/api/v1/openapi.json").json()
    assert schema["info"]["title"] == "Annam API"
    assert "/api/v1/surplus/listings" in schema["paths"]


# --------------------------------------------------------------------- auth

def test_register_then_sign_in(client, business):
    assert business["user"]["email"].endswith("@test.in")
    assert business["organization"]["kind"] == "business"
    response = client.post("/api/v1/auth/login", json={
        "email": business["user"]["email"], "password": "Str0ngPass123",
    })
    assert response.status_code == 200


def test_duplicate_email_is_rejected(client, business):
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Someone Else", "email": business["user"]["email"],
        "password": "Str0ngPass123",
        "organization": {"name": "Another", "kind": "business"},
    })
    assert response.status_code == 409


def test_weak_password_is_rejected(client):
    response = client.post("/api/v1/auth/register", json={
        "full_name": "Weak", "email": "weak@test.in", "password": "12345678",
        "organization": {"name": "Weak Co", "kind": "business"},
    })
    assert response.status_code == 422


def test_wrong_password_says_nothing_useful(client, business):
    response = client.post("/api/v1/auth/login", json={
        "email": business["user"]["email"], "password": "WrongPass123",
    })
    assert response.status_code == 401
    assert "do not match" in response.json()["detail"]


def test_unknown_email_gives_the_same_answer(client):
    response = client.post("/api/v1/auth/login", json={
        "email": "nobody@test.in", "password": "WrongPass123",
    })
    assert response.status_code == 401
    assert "do not match" in response.json()["detail"]


def test_protected_route_needs_a_token(client):
    assert client.get("/api/v1/inventory/batches").status_code == 401


def test_a_tampered_token_is_rejected(client, business):
    headers = {"Authorization": "Bearer " + business["access_token"][:-4] + "aaaa"}
    assert client.get("/api/v1/inventory/batches", headers=headers).status_code == 401


def test_refresh_token_cannot_be_used_as_an_access_token(client, business):
    headers = {"Authorization": f"Bearer {business['refresh_token']}"}
    assert client.get("/api/v1/inventory/batches", headers=headers).status_code == 401


def test_otp_request_never_reveals_whether_an_account_exists(client, business):
    known = client.post("/api/v1/auth/otp/request",
                        json={"email": business["user"]["email"]})
    unknown = client.post("/api/v1/auth/otp/request",
                          json={"email": "ghost@test.in"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()


# --------------------------------------------------------- tenant isolation

def test_a_business_cannot_read_another_tenants_batch(client, business,
                                                      other_business):
    mine = _add_batch(client, business["headers"])
    response = client.get(f"/api/v1/inventory/batches/{mine['id']}",
                          headers=other_business["headers"])
    assert response.status_code == 404


def test_a_business_cannot_modify_another_tenants_batch(client, business,
                                                        other_business):
    mine = _add_batch(client, business["headers"])
    response = client.patch(f"/api/v1/inventory/batches/{mine['id']}",
                            headers=other_business["headers"], json={"quantity": 0})
    assert response.status_code == 404
    still = client.get(f"/api/v1/inventory/batches/{mine['id']}",
                       headers=business["headers"]).json()
    assert still["quantity"] == 50


def test_a_business_cannot_delete_another_tenants_batch(client, business,
                                                        other_business):
    mine = _add_batch(client, business["headers"])
    assert client.delete(f"/api/v1/inventory/batches/{mine['id']}",
                         headers=other_business["headers"]).status_code == 404


def test_batch_lists_only_contain_your_own_rows(client, business, other_business):
    _add_batch(client, business["headers"], name="Mine")
    _add_batch(client, other_business["headers"], name="Theirs")
    mine = client.get("/api/v1/inventory/batches",
                      headers=business["headers"]).json()
    assert {row["product_name"] for row in mine} == {"Mine"}


def test_an_ngo_cannot_reach_business_endpoints(client, ngo):
    response = client.get("/api/v1/inventory/batches", headers=ngo["headers"])
    assert response.status_code == 403
    assert "business" in response.json()["detail"]


def test_a_business_cannot_reach_the_ngo_feed(client, business):
    assert client.get("/api/v1/surplus/feed",
                      headers=business["headers"]).status_code == 403


# ---------------------------------------------------------------- inventory

def test_adding_a_batch_scores_it_immediately(client, business):
    batch = _add_batch(client, business["headers"], quantity=200, days=1)
    assert batch["risk"] is not None
    assert batch["risk"]["score"] > 0
    assert batch["risk"]["explanation"]
    assert batch["days_to_expiry"] == 1


def test_category_is_inferred_from_the_product_name(client, business):
    response = client.post("/api/v1/inventory/products", headers=business["headers"],
                           json={"name": "Amul Taaza Milk 1 L"})
    assert response.json()["category"] == "dairy"


def test_batch_cannot_be_created_for_someone_elses_product(client, business,
                                                           other_business):
    product = client.post("/api/v1/inventory/products",
                          headers=other_business["headers"],
                          json={"name": "Their Bread"}).json()
    response = client.post("/api/v1/inventory/batches", headers=business["headers"],
                           json={"product_id": product["id"], "quantity": 5,
                                 "best_before": (TODAY + dt.timedelta(days=2)).isoformat()})
    assert response.status_code == 404


def test_expiry_before_received_is_rejected(client, business):
    response = client.post("/api/v1/inventory/batches", headers=business["headers"],
                           json={"product": {"name": "Odd"}, "quantity": 5,
                                 "best_before": TODAY.isoformat(),
                                 "received_on": (TODAY + dt.timedelta(days=5)).isoformat()})
    assert response.status_code == 422


def test_negative_quantity_is_rejected(client, business):
    response = client.post("/api/v1/inventory/batches", headers=business["headers"],
                           json={"product": {"name": "Odd"}, "quantity": -5,
                                 "best_before": (TODAY + dt.timedelta(days=2)).isoformat()})
    assert response.status_code == 422


def test_csv_import_creates_products_and_batches(client, business):
    content = (
        "name,quantity,unit,best_before,category,unit_price\n"
        f"CSV Bread,40,pcs,{(TODAY + dt.timedelta(days=2)).isoformat()},bakery,50\n"
        f"CSV Milk,25,L,{(TODAY + dt.timedelta(days=3)).isoformat()},dairy,70\n"
        "Broken,abc,pcs,not-a-date,bakery,10\n"
    ).encode()
    response = client.post(
        "/api/v1/inventory/csv/import", headers=business["headers"],
        files={"file": ("stock.csv", content, "text/csv")},
    )
    assert response.status_code == 201, response.text
    report = response.json()
    assert report["imported_batches"] == 2
    assert report["rejected_rows"] == 1


def test_csv_preview_changes_nothing(client, business):
    before = len(client.get("/api/v1/inventory/batches",
                            headers=business["headers"]).json())
    content = (f"name,quantity,best_before\nPreview Only,10,"
               f"{(TODAY + dt.timedelta(days=4)).isoformat()}\n").encode()
    client.post("/api/v1/inventory/csv/preview", headers=business["headers"],
                files={"file": ("p.csv", content, "text/csv")})
    after = len(client.get("/api/v1/inventory/batches",
                           headers=business["headers"]).json())
    assert before == after


def test_scanning_a_known_barcode_returns_a_product(client, business):
    response = client.post("/api/v1/inventory/scan", headers=business["headers"],
                           json={"barcode": "8901262010016"})
    body = response.json()
    assert body["found"] is True
    assert body["category"] == "dairy"
    assert body["valid_checksum"] is True
    assert body["suggested_best_before"]


def test_scanning_an_unknown_barcode_is_not_an_error(client, business):
    body = client.post("/api/v1/inventory/scan", headers=business["headers"],
                       json={"barcode": "1234567890123"}).json()
    assert body["found"] is False


def test_forecast_endpoint_returns_history_and_error_bars(client, business):
    batch = _add_batch(client, business["headers"])
    rows = [{"product_id": batch["product_id"],
             "record_date": (TODAY - dt.timedelta(days=i)).isoformat(),
             "quantity_sold": 20 + (6 if (TODAY - dt.timedelta(days=i)).weekday() >= 5 else 0)}
            for i in range(60, 0, -1)]
    assert client.post("/api/v1/inventory/sales", headers=business["headers"],
                       json=rows).json()["written"] == 60

    body = client.get(f"/api/v1/inventory/products/{batch['product_id']}/forecast",
                      headers=business["headers"]).json()
    # The backend is chosen by backtest, so any of the known models is valid.
    assert body["forecast"]["backend"] in {
        "ridge", "mean_28", "seasonal_naive", "naive", "prophet", "lstm"
    }
    assert len(body["forecast"]["points"]) == 7
    assert body["forecast"]["mape"] is not None
    assert len(body["history"]) == 60


def test_reorder_plan_explains_itself(client, business):
    _add_batch(client, business["headers"])
    plan = client.get("/api/v1/inventory/reorder",
                      headers=business["headers"]).json()["recommendations"]
    assert plan and plan[0]["rationale"]


# ----------------------------------------------------------------- surplus

def test_publishing_a_listing_returns_ranked_matches(client, business, ngo):
    listing = _publish(client, business["headers"])
    assert listing["status"] == "published"
    assert listing["matches"], "the NGO in range should be shortlisted"
    assert listing["matches"][0]["score"] > 0
    assert listing["matches"][0]["explanation"]


def test_listing_more_than_the_batch_holds_is_refused(client, business):
    batch = _add_batch(client, business["headers"], quantity=10)
    start = dt.datetime.now().replace(microsecond=0) + dt.timedelta(hours=1)
    response = client.post("/api/v1/surplus/listings", headers=business["headers"],
                           json={"title": "Too much", "batch_id": batch["id"],
                                 "quantity": 999, "unit": "pcs",
                                 "best_before": (TODAY + dt.timedelta(days=1)).isoformat(),
                                 "pickup_start": start.isoformat(),
                                 "pickup_end": (start + dt.timedelta(hours=2)).isoformat(),
                                 "pickup_address": "MG Road"})
    assert response.status_code == 422
    assert "cannot be listed" in response.json()["detail"]


def test_listing_from_a_batch_reduces_stock(client, business):
    batch = _add_batch(client, business["headers"], quantity=50)
    start = dt.datetime.now().replace(microsecond=0) + dt.timedelta(hours=1)
    client.post("/api/v1/surplus/listings", headers=business["headers"],
                json={"title": "20 loaves", "batch_id": batch["id"], "quantity": 20,
                      "unit": "pcs",
                      "best_before": (TODAY + dt.timedelta(days=1)).isoformat(),
                      "pickup_start": start.isoformat(),
                      "pickup_end": (start + dt.timedelta(hours=2)).isoformat(),
                      "pickup_address": "MG Road"})
    after = client.get(f"/api/v1/inventory/batches/{batch['id']}",
                       headers=business["headers"]).json()
    assert after["quantity"] == 30


def test_an_inverted_pickup_window_is_rejected(client, business):
    start = dt.datetime.now().replace(microsecond=0)
    response = client.post("/api/v1/surplus/listings", headers=business["headers"],
                           json={"title": "Backwards", "quantity": 5, "unit": "pcs",
                                 "category": "bakery",
                                 "best_before": TODAY.isoformat(),
                                 "pickup_start": start.isoformat(),
                                 "pickup_end": (start - dt.timedelta(hours=1)).isoformat(),
                                 "pickup_address": "MG Road"})
    assert response.status_code == 422


def test_the_feed_shows_nearby_listings_with_distance(client, business, ngo):
    _publish(client, business["headers"])
    feed = client.get("/api/v1/surplus/feed", headers=ngo["headers"]).json()
    assert feed
    assert feed[0]["distance_km"] is not None
    assert feed[0]["donor_name"]
    assert feed[0]["meals"] > 0


def test_cold_chain_listings_do_not_match_a_kitchen_without_a_fridge(client,
                                                                     business, ngo):
    listing = _publish(client, business["headers"], title="30 L milk",
                       category="dairy")
    matched = [m["recipient_org_id"] for m in listing["matches"]]
    assert ngo["organization"]["id"] not in matched


# ----------------------------------------------------------------- pickups

def test_booking_a_pickup_reserves_the_listing(client, business, ngo):
    listing = _publish(client, business["headers"])
    response = client.post("/api/v1/pickups", headers=ngo["headers"],
                           json={"listing_id": listing["id"]})
    assert response.status_code == 201, response.text
    pickup = response.json()
    assert pickup["status"] == "scheduled"
    assert pickup["distance_km"] is not None

    after = client.get(f"/api/v1/surplus/listings/{listing['id']}",
                       headers=ngo["headers"]).json()
    assert after["status"] == "reserved"


def test_booking_confirms_to_both_donor_and_recipient(client, business, ngo):
    """Milestone 3 asks for confirmation notifications on both sides."""
    listing = _publish(client, business["headers"])
    response = client.post("/api/v1/pickups", headers=ngo["headers"],
                           json={"listing_id": listing["id"]})
    assert response.status_code == 201, response.text
    pickup_id = response.json()["id"]

    def pickup_alerts(headers):
        items = client.get("/api/v1/alerts", headers=headers).json()["items"]
        return [a for a in items
                if a["kind"] == "pickup_confirmed" and a["entity_id"] == pickup_id]

    donor_side = pickup_alerts(business["headers"])
    recipient_side = pickup_alerts(ngo["headers"])
    assert len(donor_side) == 1
    assert len(recipient_side) == 1
    assert listing["title"] in recipient_side[0]["title"]
    assert "MG Road" in recipient_side[0]["body"]


def test_the_same_listing_cannot_be_booked_twice(client, business, ngo, cold_ngo):
    listing = _publish(client, business["headers"])
    first = client.post("/api/v1/pickups", headers=ngo["headers"],
                        json={"listing_id": listing["id"]})
    assert first.status_code == 201
    second = client.post("/api/v1/pickups", headers=cold_ngo["headers"],
                         json={"listing_id": listing["id"]})
    assert second.status_code == 409
    assert "already booked" in second.json()["detail"]


def test_a_pickup_outside_the_donors_window_is_refused(client, business, ngo):
    listing = _publish(client, business["headers"])
    far = dt.datetime.fromisoformat(listing["pickup_end"]) + dt.timedelta(hours=5)
    response = client.post("/api/v1/pickups", headers=ngo["headers"], json={
        "listing_id": listing["id"], "scheduled_start": far.isoformat(),
        "scheduled_end": (far + dt.timedelta(hours=1)).isoformat(),
    })
    assert response.status_code == 422


def test_a_business_cannot_book_a_pickup(client, business):
    listing = _publish(client, business["headers"])
    assert client.post("/api/v1/pickups", headers=business["headers"],
                       json={"listing_id": listing["id"]}).status_code == 403


def test_completing_a_pickup_records_impact_for_both_sides(client, business, ngo):
    listing = _publish(client, business["headers"])
    pickup = client.post("/api/v1/pickups", headers=ngo["headers"],
                         json={"listing_id": listing["id"]}).json()

    done = client.post(f"/api/v1/pickups/{pickup['id']}/status",
                       params={"new_status": "completed"}, headers=ngo["headers"],
                       json={"collected_weight_kg": 8.0})
    assert done.status_code == 200
    assert done.json()["status"] == "completed"

    donor_impact = client.get("/api/v1/analytics/impact",
                              headers=business["headers"]).json()
    ngo_impact = client.get("/api/v1/analytics/impact", headers=ngo["headers"]).json()
    assert donor_impact["totals"]["weight_kg"] >= 8.0
    assert ngo_impact["totals"]["meals"] > 0


def test_cancelling_a_pickup_puts_the_food_back_on_the_feed(client, business, ngo):
    listing = _publish(client, business["headers"], hours_ahead=2)
    pickup = client.post("/api/v1/pickups", headers=ngo["headers"],
                         json={"listing_id": listing["id"]}).json()
    client.post(f"/api/v1/pickups/{pickup['id']}/status",
                params={"new_status": "cancelled", "reason": "van broke down"},
                headers=ngo["headers"])
    after = client.get(f"/api/v1/surplus/listings/{listing['id']}",
                       headers=ngo["headers"]).json()
    assert after["status"] == "published"


def test_a_completed_pickup_cannot_be_changed_again(client, business, ngo):
    listing = _publish(client, business["headers"])
    pickup = client.post("/api/v1/pickups", headers=ngo["headers"],
                         json={"listing_id": listing["id"]}).json()
    client.post(f"/api/v1/pickups/{pickup['id']}/status",
                params={"new_status": "completed"}, headers=ngo["headers"], json={})
    again = client.post(f"/api/v1/pickups/{pickup['id']}/status",
                        params={"new_status": "cancelled"}, headers=ngo["headers"],
                        json={})
    assert again.status_code == 409


def test_route_planning_orders_the_stops(client, business, other_business, ngo):
    pickups = []
    for headers in (business["headers"], other_business["headers"]):
        listing = _publish(client, headers)
        pickups.append(client.post("/api/v1/pickups", headers=ngo["headers"],
                                   json={"listing_id": listing["id"]}).json()["id"])
    plan = client.post("/api/v1/pickups/route", headers=ngo["headers"],
                       json={"pickup_ids": pickups}).json()
    assert plan["total_distance_km"] <= plan["naive_distance_km"] + 1e-6
    assert len(plan["stops"]) == 3


def test_route_planning_refuses_someone_elses_pickups(client, business, ngo,
                                                      cold_ngo):
    listing = _publish(client, business["headers"])
    pickup = client.post("/api/v1/pickups", headers=ngo["headers"],
                         json={"listing_id": listing["id"]}).json()
    response = client.post("/api/v1/pickups/route", headers=cold_ngo["headers"],
                           json={"pickup_ids": [pickup["id"]]})
    assert response.status_code == 404


# ---------------------------------------------------------------- recovery

def test_cascade_reference_is_public_to_signed_in_users(client, business):
    body = client.get("/api/v1/recovery/cascade",
                      headers=business["headers"]).json()
    assert [t["tier"] for t in body["tiers"]] == [
        "human", "animal", "compost", "biogas", "landfill"
    ]


def test_assessing_mouldy_food_never_suggests_animals(client, business):
    batch = _add_batch(client, business["headers"], quantity=10, days=-1)
    body = client.post("/api/v1/recovery/assess", headers=business["headers"], json={
        "batch_id": batch["id"], "condition": "stale", "quantity": 10,
        "days_past_expiry": 2, "safety_checks": {"mould_visible": True},
    }).json()
    assert body["decision"]["tier"] != "animal"


def test_committing_a_recovery_reduces_stock_and_logs_impact(client, business):
    batch = _add_batch(client, business["headers"], quantity=10, days=-1)
    body = client.post("/api/v1/recovery/assess", headers=business["headers"], json={
        "batch_id": batch["id"], "condition": "past_best_before", "quantity": 10,
        "days_past_expiry": 1, "commit": True,
    }).json()
    assert body["committed"] is True
    assert body["decision"]["tier"] == "animal"

    after = client.get(f"/api/v1/inventory/batches/{batch['id']}",
                       headers=business["headers"]).json()
    assert after["quantity"] == 0
    assert after["status"] == "recovered"

    records = client.get("/api/v1/recovery/records",
                         headers=business["headers"]).json()["records"]
    assert any(r["tier"] == "animal" for r in records)


def test_recovery_cannot_reach_another_tenants_batch(client, business,
                                                     other_business):
    batch = _add_batch(client, business["headers"])
    response = client.post("/api/v1/recovery/assess",
                           headers=other_business["headers"],
                           json={"batch_id": batch["id"], "condition": "spoiled"})
    assert response.status_code == 404


# --------------------------------------------------------------- analytics

def test_business_dashboard_has_everything_the_screen_needs(client, business):
    _add_batch(client, business["headers"], quantity=200, days=1)
    body = client.get("/api/v1/analytics/business",
                      headers=business["headers"]).json()
    for key in ("at_high_risk", "expiring_today", "donated_kg", "meals",
                "co2e_avoided_kg", "money_saved_inr"):
        assert key in body["kpis"]
    assert len(body["weekly"]) == 8
    assert body["risk_table"]


def test_impact_dashboard_states_its_assumptions(client, business):
    body = client.get("/api/v1/analytics/impact",
                      headers=business["headers"]).json()
    assert body["assumptions"]["kg_per_meal"] == 0.5
    assert "badges" in body
    assert "equivalents" in body


def test_certificate_reads_as_a_sentence(client, business, ngo):
    listing = _publish(client, business["headers"])
    pickup = client.post("/api/v1/pickups", headers=ngo["headers"],
                         json={"listing_id": listing["id"]}).json()
    client.post(f"/api/v1/pickups/{pickup['id']}/status",
                params={"new_status": "completed"}, headers=ngo["headers"], json={})
    body = client.get("/api/v1/analytics/certificate",
                      headers=business["headers"]).json()
    assert "rescued" in body["statement"]
    assert body["weight_kg"] > 0


# ------------------------------------------------------------------ alerts

def test_the_nightly_batch_raises_alerts(client, business):
    _add_batch(client, business["headers"], quantity=300, days=0)
    report = client.post("/api/v1/jobs/nightly", headers=business["headers"]).json()
    assert report["batches_scored"] >= 1
    assert not report["errors"]

    alerts = client.get("/api/v1/alerts", headers=business["headers"]).json()
    assert alerts["total"] >= 1
    assert alerts["unread"] >= 1


def test_the_same_alert_is_not_raised_twice(client, business):
    _add_batch(client, business["headers"], quantity=300, days=0)
    client.post("/api/v1/jobs/nightly", headers=business["headers"])
    first = client.get("/api/v1/alerts", headers=business["headers"]).json()["total"]
    client.post("/api/v1/jobs/nightly", headers=business["headers"])
    second = client.get("/api/v1/alerts", headers=business["headers"]).json()["total"]
    assert second == first


def test_alerts_can_be_marked_read(client, business):
    _add_batch(client, business["headers"], quantity=300, days=0)
    client.post("/api/v1/jobs/nightly", headers=business["headers"])
    client.post("/api/v1/alerts/read-all", headers=business["headers"])
    assert client.get("/api/v1/alerts",
                      headers=business["headers"]).json()["unread"] == 0


def test_alerts_from_another_tenant_are_invisible(client, business, other_business):
    _add_batch(client, business["headers"], quantity=300, days=0)
    client.post("/api/v1/jobs/nightly", headers=business["headers"])
    theirs = client.get("/api/v1/alerts",
                        headers=other_business["headers"]).json()
    assert theirs["total"] == 0


def test_annam_never_offers_sms(client, business):
    body = client.put("/api/v1/alerts/preferences", headers=business["headers"],
                      json={"email": True, "telegram": True}).json()
    assert "does not send SMS" in body["note"]


# ----------------------------------------------------------------- the feed

def test_the_live_socket_accepts_a_connection(client):
    with client.websocket_connect("/api/v1/ws/feed") as socket:
        hello = socket.receive_json()
        assert hello["type"] == "connected"
        socket.send_text("ping")
        assert socket.receive_json()["type"] == "pong"


def test_ngo_dashboard_counts_only_listings_in_its_own_radius(client, business, ngo):
    """The sidebar must agree with the feed: a kitchen in Mumbai is not offered Pune bread."""
    import uuid
    from tests.conftest import _register
    _publish(client, business["headers"])

    near = client.get("/api/v1/analytics/ngo", headers=ngo["headers"]).json()
    assert near["kpis"]["listings_available_now"] >= 1

    far = _register(client, f"far-{uuid.uuid4().hex[:8]}@test.in", "ngo",
                    "Mumbai Kitchen", latitude=19.076, longitude=72.8777,
                    service_radius_km=10)
    headers = {"Authorization": f"Bearer {far['access_token']}"}
    feed = client.get("/api/v1/surplus/feed", headers=headers).json()
    kpis = client.get("/api/v1/analytics/ngo", headers=headers).json()["kpis"]
    assert feed == []
    assert kpis["listings_available_now"] == 0


def _zoned_window(hours_ahead: int = 2):
    """A pickup window written the way a browser sends it: UTC, with a Z."""
    start = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + dt.timedelta(hours=hours_ahead)
    end = start + dt.timedelta(hours=2)
    zulu = lambda value: value.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    local = lambda value: value.astimezone().replace(tzinfo=None)
    return zulu(start), zulu(end), local(start), local(end)


def test_match_preview_accepts_a_zoned_pickup_window(client, business, ngo):
    """Regression: a Z suffixed time crashed the matcher with a 500."""
    start, end, _, _ = _zoned_window()
    response = client.post("/api/v1/surplus/listings/preview-matches",
                           headers=business["headers"],
                           json={"title": "Veg sandwiches", "quantity": 24,
                                 "category": "cooked_meals",
                                 "best_before": dt.date.today().isoformat(),
                                 "pickup_start": start, "pickup_end": end,
                                 "pickup_address": "MG Road, Pune"})
    assert response.status_code == 200, response.text
    assert "matches" in response.json()


def test_publishing_with_a_zoned_window_stores_local_time(client, business, ngo):
    """Regression: publishing from the browser crashed, and would have shifted the window."""
    start, end, local_start, local_end = _zoned_window()
    response = client.post("/api/v1/surplus/listings", headers=business["headers"],
                           json={"title": "Bread loaves", "quantity": 10,
                                 "category": "bakery",
                                 "best_before": dt.date.today().isoformat(),
                                 "pickup_start": start, "pickup_end": end,
                                 "pickup_address": "MG Road, Pune"})
    assert response.status_code == 201, response.text
    listing = response.json()
    assert dt.datetime.fromisoformat(listing["pickup_start"]) == local_start
    assert dt.datetime.fromisoformat(listing["pickup_end"]) == local_end

    booked = client.post("/api/v1/pickups", headers=ngo["headers"],
                         json={"listing_id": listing["id"], "scheduled_start": start,
                               "scheduled_end": end})
    assert booked.status_code == 201, booked.text


def test_food_past_its_date_cannot_be_listed_for_people(client, business):
    start = dt.datetime.now().replace(microsecond=0) + dt.timedelta(hours=1)
    body = {"title": "old loaves", "category": "bakery", "quantity": 5, "unit": "pcs",
            "best_before": (TODAY - dt.timedelta(days=2)).isoformat(),
            "pickup_start": start.isoformat(),
            "pickup_end": (start + dt.timedelta(hours=2)).isoformat(),
            "pickup_address": "MG Road"}
    for path in ("/api/v1/surplus/listings", "/api/v1/surplus/listings/preview-matches"):
        response = client.post(path, headers=business["headers"], json=body)
        assert response.status_code == 422
        assert "recovery cascade" in response.json()["detail"]


def test_a_person_can_pick_and_clear_a_cartoon_avatar(client, business):
    me = "/api/v1/auth/me"
    picked = client.patch(me, headers=business["headers"], json={"avatar": "chef"})
    assert picked.status_code == 200, picked.text
    assert picked.json()["user"]["avatar"] == "chef"
    assert client.patch(me, headers=business["headers"],
                        json={"avatar": "not-a-character"}).status_code == 422
    cleared = client.patch(me, headers=business["headers"], json={"avatar": ""})
    assert cleared.json()["user"]["avatar"] is None


def _listing_body(**overrides):
    start = dt.datetime.now().replace(microsecond=0) + dt.timedelta(hours=1)
    body = {"title": "Paneer 200gm", "category": "dairy", "quantity": 5, "unit": "gm",
            "best_before": (TODAY + dt.timedelta(days=2)).isoformat(),
            "pickup_start": start.isoformat(),
            "pickup_end": (start + dt.timedelta(hours=2)).isoformat()}
    body.update(overrides)
    return body


def test_grams_are_weighed_as_grams_not_kilograms(client, business, ngo):
    response = client.post("/api/v1/surplus/listings", headers=business["headers"],
                           json=_listing_body())
    assert response.status_code == 201, response.text
    assert response.json()["weight_kg"] == pytest.approx(0.005)
    litres = client.post("/api/v1/surplus/listings", headers=business["headers"],
                         json=_listing_body(quantity=500, unit="ml"))
    assert litres.json()["weight_kg"] == pytest.approx(0.5)


def test_a_blank_pickup_address_uses_the_shop_address(client, business):
    response = client.post("/api/v1/surplus/listings", headers=business["headers"],
                           json=_listing_body(unit="kg"))
    assert response.status_code == 201, response.text
    assert response.json()["pickup_address"] not in ("", "Shop address")


def test_pickup_rules_explain_themselves(client, business):
    past = dt.datetime.now().replace(microsecond=0) - dt.timedelta(hours=3)
    ended = client.post("/api/v1/surplus/listings", headers=business["headers"],
                        json=_listing_body(pickup_start=past.isoformat(),
                                           pickup_end=(past + dt.timedelta(hours=1)).isoformat()))
    assert ended.status_code == 422
    assert "already ended" in ended.json()["detail"]
    late = dt.datetime.combine(TODAY + dt.timedelta(days=3), dt.time(10))
    too_late = client.post("/api/v1/surplus/listings", headers=business["headers"],
                           json=_listing_body(pickup_start=late.isoformat(),
                                              pickup_end=(late + dt.timedelta(hours=1)).isoformat()))
    assert too_late.status_code == 422
    assert "best before" in too_late.json()["detail"]
    no_unit = client.post("/api/v1/surplus/listings", headers=business["headers"],
                          json=_listing_body(unit=""))
    assert no_unit.status_code == 422
