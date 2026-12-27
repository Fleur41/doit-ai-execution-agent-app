from fastapi.testclient import TestClient

from app.main import app
from app.models import User
from app.tests.conftest import PASSWORD

ANON = {"Authorization": ""}


def test_register_normalises_email_and_hashes_password(client, db):
    user = db.query(User).one()
    assert user.email == "asha@example.com"
    assert user.password_hash.startswith("$argon2")
    assert "password" not in client.get("/api/v1/users/me").text


def test_duplicate_email_is_case_insensitive(client):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "ASHA@example.com", "password": PASSWORD, "full_name": "Other"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "email_taken"


def test_login_failure_is_identical_for_unknown_and_wrong(client):
    def attempt(email):
        res = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
        return res.status_code, res.json()["error"]["code"]

    assert attempt("asha@example.com") == attempt("nobody@example.com") == (401, "invalid_credentials")


def test_refresh_then_logout_revokes_both_tokens(client):
    assert client.post("/api/v1/auth/refresh").status_code == 200
    stolen = client.cookies["doit_refresh"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/users/me").status_code == 401
    replay = TestClient(app, cookies={"doit_refresh": stolen})
    assert replay.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_token_is_not_an_access_token(client):
    token = client.cookies["doit_refresh"]
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_validation_errors_never_echo_the_password(client):
    res = client.post(
        "/api/v1/auth/register", json={"email": "x@example.com", "password": "short", "full_name": "X"}
    )
    assert res.status_code == 422
    assert "short" not in str(res.json()["error"]["details"]).replace("shorter", "")
    assert res.json()["error"]["request_id"] == res.headers["x-request-id"]


def test_preferences_validation(client):
    url = "/api/v1/users/me/preferences"
    ok = client.patch(url, json={"focus_minutes": 50, "language": "hi-IN", "timezone": "Asia/Kolkata"})
    assert ok.json()["preferences"]["focus_minutes"] == 50
    assert client.patch(url, json={"timezone": "Mars/Base"}).status_code == 422
    assert client.patch(url, json={"work_start": "20:00", "work_end": "08:00"}).status_code == 400
    assert client.patch(url, json={"is_admin": True}).status_code == 422


def test_login_is_rate_limited(client, still_clock):
    body = {"email": "asha@example.com", "password": "nope"}
    codes = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(10)]
    assert codes[0] == 401 and codes[-1] == 429
