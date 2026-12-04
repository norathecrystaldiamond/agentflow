import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.auth import hash_password, router, verify_password
from app.db import connect, init_db


@pytest.fixture()
def client(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-secret")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        ("admin", hash_password("pw12345")),
    )
    conn.commit()
    app.state.db = conn
    app.include_router(router)
    return TestClient(app)


def test_password_hash_roundtrip():
    assert verify_password("pw12345", hash_password("pw12345"))
    assert not verify_password("wrong", hash_password("pw12345"))


def test_login_success_sets_session(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "pw12345"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").json() == {"username": "admin"}


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401


def test_me_unauthenticated(client):
    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_session(client):
    client.post("/api/auth/login", json={"username": "admin", "password": "pw12345"})
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
