VALID = {"name": "Satya", "email": "satya@example.com", "password": "secret123"}


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready(client):
    assert client.get("/ready").status_code == 200


def test_register_creates_user_and_hides_password(client):
    response = client.post("/api/register", json=VALID)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "satya@example.com"
    assert "password" not in body and "password_hash" not in body


def test_duplicate_email_is_rejected(client):
    client.post("/api/register", json=VALID)
    response = client.post("/api/register", json={**VALID, "email": "SATYA@example.com"})
    assert response.status_code == 409


def test_weak_password_is_rejected(client):
    response = client.post("/api/register", json={**VALID, "password": "onlyletters"})
    assert response.status_code == 422


def test_bad_email_is_rejected(client):
    response = client.post("/api/register", json={**VALID, "email": "not-an-email"})
    assert response.status_code == 422


def test_list_users(client):
    client.post("/api/register", json=VALID)
    client.post("/api/register", json={**VALID, "email": "two@example.com"})
    body = client.get("/api/users").json()
    assert body["total"] == 2
    assert body["users"][0]["email"] == "two@example.com"


def test_metrics_exposed(client):
    client.get("/health")
    assert "http_requests_total" in client.get("/metrics").text
