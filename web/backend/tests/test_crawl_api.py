import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api.crawl import router
from app.auth import hash_password
from app.auth import router as auth_router
from app.db import connect, init_db
from app.services import crawler, scorer


@pytest.fixture()
def client(tmp_path, monkeypatch):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                 ("admin", hash_password("pw")))
    conn.commit()
    app.state.db = conn
    app.state.db_path = tmp_path / "app.db"
    app.state.cfg = {}
    monkeypatch.setattr(scorer, "start_scoring_thread", lambda *a, **k: None)
    app.include_router(auth_router)
    app.include_router(router)
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "admin", "password": "pw"})
    return c


def test_run_crawl_endpoint(client, monkeypatch):
    monkeypatch.setattr(crawler, "run_crawl",
                        lambda db, platforms=None: {"weibo": {"status": "ok", "count": 3}})
    r = client.post("/api/crawl/run")
    assert r.status_code == 200
    assert r.json()["summary"]["weibo"]["count"] == 3


def test_crawl_logs_endpoint(client):
    client.app.state.db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES ('weibo', 'failed', 0, '抓取失败', '2026-12-04T08:00:00')")
    client.app.state.db.commit()
    r = client.get("/api/crawl/logs")
    assert r.json()[0]["platform"] == "weibo"
    assert r.json()[0]["status"] == "failed"
