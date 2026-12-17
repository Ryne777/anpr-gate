from datetime import datetime


def test_events_list_filters_and_order(client):
    events = client.app.state.events
    first = events.create(decision="denied", reason="not_found",
                          plate_raw="А123ВС77", plate_normalized="A123BC77", confidence=0.9)
    second = events.create(decision="manual_open")
    data = client.get("/api/events").json()
    assert [e["id"] for e in data] == [second.id, first.id]
    assert data[1]["reason"] == "not_found"
    assert data[1]["direction"] == "entry"
    assert client.get("/api/events", params={"plate": "а 123 вс 77"}).json()[0]["id"] == first.id


def test_events_require_auth(client_anon):
    assert client_anon.get("/api/events").status_code == 401


def test_event_defaults_and_response_fields(client):
    events = client.app.state.events
    event = events.create(decision="manual_open")
    assert event.direction == "entry"
    data = client.get("/api/events").json()[0]
    assert data["id"] == event.id
    assert data["decision"] == "manual_open"
    assert data["direction"] == "entry"
    assert datetime.fromisoformat(data["created_at"]) == event.created_at
    for field in (
        "plate_raw",
        "plate_normalized",
        "confidence",
        "reason",
        "permit_id",
        "photo_path",
        "gate_ok",
        "gate_detail",
    ):
        assert field in data
        assert data[field] is None


def test_events_date_filter_inclusive_boundaries(client):
    events = client.app.state.events
    before = events.create(
        decision="denied", created_at=datetime(2026, 3, 9, 23, 59, 59)
    )
    start = events.create(
        decision="denied", created_at=datetime(2026, 3, 10, 0, 0, 0)
    )
    middle = events.create(
        decision="denied", created_at=datetime(2026, 3, 11, 12, 0, 0)
    )
    end = events.create(
        decision="denied", created_at=datetime(2026, 3, 12, 23, 59, 59)
    )
    after = events.create(
        decision="denied", created_at=datetime(2026, 3, 13, 0, 0, 0)
    )
    data = client.get(
        "/api/events",
        params={"date_from": "2026-03-10", "date_to": "2026-03-12"},
    ).json()
    assert [e["id"] for e in data] == [end.id, middle.id, start.id]
    assert before.id not in [e["id"] for e in data]
    assert after.id not in [e["id"] for e in data]
    single_day = client.get(
        "/api/events",
        params={"date_from": "2026-03-10", "date_to": "2026-03-10"},
    ).json()
    assert [e["id"] for e in single_day] == [start.id]


def test_events_limit(client):
    events = client.app.state.events
    created = [events.create(decision="denied") for _ in range(3)]
    data = client.get("/api/events", params={"limit": 2}).json()
    assert [e["id"] for e in data] == [created[2].id, created[1].id]
    assert client.get("/api/events", params={"limit": 0}).status_code == 422
    assert client.get("/api/events", params={"limit": 501}).status_code == 422
