import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api.topics import router
from app.auth import hash_password
from app.auth import router as auth_router
from app.db import connect, init_db


@pytest.fixture()
def client(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-secret")
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                 ("admin", hash_password("pw")))
    for i, (title, platform, pub) in enumerate([
        ("年轻人租房", "weibo", "2026-12-04"),
        ("异地恋话题", "zhihu", "2026-12-04"),
        ("旧闻一条", "weibo", "2026-11-01"),
    ]):
        conn.execute(
            "INSERT INTO topics (title, platform, heat, link, pub_date, crawled_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (title, platform, "", f"https://x.cn/{i}", pub, "2026-12-04"))
    conn.commit()
    app.state.db = conn
    app.include_router(auth_router)
    app.include_router(router)
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "admin", "password": "pw"})
    return c


def test_list_requires_login(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "a.db"); init_db(conn)
    app.state.db = conn
    app.include_router(router)
    assert TestClient(app).get("/api/topics").status_code == 401


def test_list_and_search(client):
    r = client.get("/api/topics")
    assert r.json()["total"] == 3
    r = client.get("/api/topics", params={"q": "异地恋"})
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["title"] == "异地恋话题"


def test_filter_by_platform_and_date(client):
    r = client.get("/api/topics", params={"platform": "weibo", "start_date": "2026-12-01"})
    titles = [it["title"] for it in r.json()["items"]]
    assert titles == ["年轻人租房"]


def test_favorite_toggle(client):
    topic_id = client.get("/api/topics").json()["items"][0]["id"]
    assert client.post(f"/api/topics/{topic_id}/favorite").json()["favorited"] is True
    assert client.get("/api/topics", params={"favorite": 1}).json()["total"] == 1
    assert client.post(f"/api/topics/{topic_id}/favorite").json()["favorited"] is False
    assert client.get("/api/topics", params={"favorite": 1}).json()["total"] == 0


def test_list_orders_by_score_and_exposes_fields(client):
    db = client.app.state.db
    # 给「异地恋话题」(girlstalk, 88) 和「旧闻一条」(entertainment, 30) 打分
    for title, cat, score in [("异地恋话题", "girlstalk", 88), ("旧闻一条", "entertainment", 30)]:
        db.execute(
            "INSERT INTO topic_scores (topic_id, category, score, angle, controversy, status, created_at) "
            "SELECT id, ?, ?, '角度', '争议点', 'ok', '2026-12-04T08:00:00' FROM topics WHERE title = ?",
            (cat, score, title))
    db.commit()
    items = client.get("/api/topics").json()["items"]
    titles = [it["title"] for it in items]
    # 高分在前、未打分的「年轻人租房」排最后
    assert titles == ["异地恋话题", "旧闻一条", "年轻人租房"]
    top = items[0]
    assert top["score"] == 88 and top["score_category"] == "girlstalk"
    assert top["angle"] == "角度" and top["controversy"] == "争议点"
    assert items[2]["score"] is None and items[2]["score_status"] is None
