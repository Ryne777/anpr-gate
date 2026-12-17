from datetime import date, timedelta


def test_create_permit_normalizes_cyrillic(client):
    r = client.post("/api/permits", json={"plate": "а 123 вс 77"})
    assert r.status_code == 201
    assert r.json()["plate_normalized"] == "A123BC77"


def test_duplicate_permit_conflict(client):
    client.post("/api/permits", json={"plate": "А123ВС77"})
    r = client.post("/api/permits", json={"plate": "A123BC77"})
    assert r.status_code == 409


def test_update_and_delete_permit(client):
    pid = client.post("/api/permits", json={"plate": "A123BC77"}).json()["id"]
    r = client.patch(f"/api/permits/{pid}", json={"valid_until": "2030-12-31"})
    assert r.status_code == 200
    assert r.json()["valid_until"] == "2030-12-31"
    assert client.delete(f"/api/permits/{pid}").status_code == 204
    assert client.get("/api/permits").json() == []


def test_permit_validity_boundaries(client):
    service = client.app.state.permits
    today = date.today()
    active = service.create("A123BC77", valid_until=today)
    expired = service.create("B456CD77", valid_until=today - timedelta(days=1))
    assert service.is_active(active, today) is True
    assert service.is_active(expired, today) is False


def test_permits_require_auth(client_anon):
    assert client_anon.get("/api/permits").status_code == 401


def test_invalid_date_range_returns_400(client):
    r = client.post(
        "/api/permits",
        json={
            "plate": "A123BC77",
            "valid_from": "2030-01-02",
            "valid_until": "2030-01-01",
        },
    )
    assert r.status_code == 400


def test_missing_permit_returns_404(client):
    assert client.patch("/api/permits/999", json={"note": "x"}).status_code == 404
    assert client.delete("/api/permits/999").status_code == 404
