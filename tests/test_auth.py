def test_login_and_logout(client_anon):
    client = client_anon
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/login", json={"password": "secret"}).status_code == 200
    assert client.get("/api/me").json() == {"operator": True}
    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/me").status_code == 401
