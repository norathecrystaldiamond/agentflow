import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api.scores import router
from app.auth import hash_password
from app.auth import router as auth_router
from app.db import connect, init_db
from app.services import scorer


@pytest.fixture()
def client(tmp_path, monkeypatch):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                 ("admin", hash_password("pw")))
    conn.execute(
        "INSERT INTO topics (title, platform, heat, link, pub_date, crawled_at) "
        "VALUES ('话题A', 'weibo', '', 'https://x.cn/1', '2026-12-04', '2026-12-04')")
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


def test_rerun_returns_pending_count(client):
    r = client.post("/api/scores/rerun", json={})
    assert r.status_code == 200
    assert r.json() == {"started": True, "pending": 1}


def test_rerun_requires_login(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "a.db")
    init_db(conn)
    app.state.db = conn
    app.state.db_path = tmp_path / "a.db"
    app.state.cfg = {}
    app.include_router(router)
    assert TestClient(app).post("/api/scores/rerun", json={}).status_code == 401
