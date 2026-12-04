import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.api.studio import router
from app.api import studio as studio_api
from app.auth import hash_password
from app.auth import router as auth_router
from app.db import connect, init_db
from app.services import generator

MAIN = "## 开场\n\n【BGM起】先问你个问题。\n\n[IMAGE@01:30]\n\n咱们慢慢聊。"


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
    monkeypatch.setattr(generator, "start_generation_thread", lambda *a, **k: None)
    app.include_router(auth_router)
    app.include_router(router)
    c = TestClient(app)
    c.post("/api/auth/login", json={"username": "admin", "password": "pw"})
    return c


def _draft(main_content=MAIN):
    return {
        "title": "测试标题",
        "hook": "【BGM起】你听听这事儿。",
        "main_content": main_content,
        "sources": [{"title": "来源", "link": "https://x.cn/a", "date": "2026-12-04"}],
        "todo_list": [],
        "media_assets": [{"timestamp": "01:30", "type": "image",
                          "description": "配图", "source_hint": "图库搜索"}],
    }


def _insert_episode(db, slug, title="标题", profile="girlstalk", status="ok",
                    draft_json="", message=""):
    now = "2026-12-04T10:00:00"
    db.execute(
        "INSERT INTO episodes (slug, title, profile, topic_text, status, draft_json, message, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (slug, title, profile, "", status, draft_json, message, now, now))
    db.commit()


# ---------- POST /generate ----------

def test_generate_creates_generating_row(client):
    r = client.post("/api/studio/generate", json={
        "slug": "s1", "profile": "girlstalk",
        "topic_title": "旅行拍照焦虑", "topic_text": "话题素材",
    })
    assert r.status_code == 200
    assert r.json() == {"slug": "s1"}
    items = client.get("/api/studio/episodes").json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "generating"
    assert items[0]["title"] == "旅行拍照焦虑"
    assert items[0]["profile"] == "girlstalk"


def test_generate_validates_body(client):
    body = {"slug": "s", "profile": "nope", "topic_title": "t", "topic_text": ""}
    assert client.post("/api/studio/generate", json=body).status_code == 400
    assert client.post("/api/studio/generate", json={
        "slug": "", "profile": "girlstalk", "topic_title": "t"}).status_code == 400
    assert client.post("/api/studio/generate", json={
        "slug": "s", "profile": "girlstalk", "topic_title": ""}).status_code == 400


def test_generate_overwrites_same_slug(client):
    for title in ("旧标题", "新标题"):
        client.post("/api/studio/generate", json={
            "slug": "dup", "profile": "girlstalk", "topic_title": title})
    data = client.get("/api/studio/episodes").json()
    assert data["total"] == 1
    assert data["items"][0]["title"] == "新标题"


def test_generate_requires_login(tmp_path):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    conn = connect(tmp_path / "a.db")
    init_db(conn)
    app.state.db = conn
    app.state.db_path = tmp_path / "a.db"
    app.state.cfg = {}
    app.include_router(router)
    body = {"slug": "s", "profile": "girlstalk", "topic_title": "t"}
    assert TestClient(app).post("/api/studio/generate", json=body).status_code == 401


# ---------- GET 列表/详情 ----------

def test_list_episodes_desc_and_pagination(client):
    db = client.app.state.db
    for slug in ("e1", "e2", "e3"):
        _insert_episode(db, slug, title=f"节目{slug}")
    data = client.get("/api/studio/episodes").json()
    assert data["total"] == 3
    assert [it["slug"] for it in data["items"]] == ["e3", "e2", "e1"]   # 倒序
    page2 = client.get("/api/studio/episodes", params={"page": 2, "page_size": 2}).json()
    assert [it["slug"] for it in page2["items"]] == ["e1"]
    item = data["items"][0]
    assert {"id", "slug", "title", "profile", "status", "updated_at"} <= set(item)


def test_episode_detail_with_validation_panel(client):
    db = client.app.state.db
    _insert_episode(db, "s1", draft_json=json.dumps(_draft(), ensure_ascii=False))
    r = client.get("/api/studio/episodes/s1")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["draft"]["main_content"] == MAIN
    v = data["validation"]
    assert v["pure_char_count"] == 15           # 去提示/锚点/#/空白后的口径
    assert v["in_range"] is False              # 15 不在 3500-4000
    assert v["word_range"] == [3500, 4000]     # 从 profile 解析
    assert v["anchors"] == ["01:30"]
    assert v["media_timestamps"] == ["01:30"]
    assert v["anchor_match"] is True
    assert v["over_25_sentences"]["count"] == 0
    assert v["sources_count"] == 1
    assert v["sources_valid"] is True


def test_episode_detail_not_found(client):
    assert client.get("/api/studio/episodes/nosuch").status_code == 404


def test_episode_detail_generating_has_no_validation(client):
    db = client.app.state.db
    _insert_episode(db, "gen1", status="generating")
    data = client.get("/api/studio/episodes/gen1").json()
    assert data["status"] == "generating"
    assert data["draft"] is None
    assert data["validation"] is None


# ---------- PUT 在线改稿 ----------

def test_update_draft_returns_fresh_validation(client):
    db = client.app.state.db
    _insert_episode(db, "s1", draft_json=json.dumps(_draft("旧稿。"), ensure_ascii=False))
    new_draft = _draft("新稿正文。")
    r = client.put("/api/studio/episodes/s1", json={"draft": new_draft})
    assert r.status_code == 200
    data = r.json()
    assert data["draft"]["main_content"] == "新稿正文。"
    assert data["validation"]["pure_char_count"] == 5      # 服务端现算校验面板
    assert data["title"] == "测试标题"                        # 标题随稿同步
    row = db.execute("SELECT draft_json, status, title FROM episodes WHERE slug='s1'").fetchone()
    assert json.loads(row["draft_json"])["main_content"] == "新稿正文。"
    assert row["status"] == "ok"


def test_update_draft_invalid_or_missing(client):
    db = client.app.state.db
    _insert_episode(db, "s1", draft_json=json.dumps(_draft(), ensure_ascii=False))
    bad = _draft("")
    assert client.put("/api/studio/episodes/s1", json={"draft": bad}).status_code == 400
    assert client.put("/api/studio/episodes/nosuch",
                      json={"draft": _draft()}).status_code == 404


# ---------- POST 导出 ----------

def test_export_writes_local_json(client, tmp_path, monkeypatch):
    monkeypatch.setattr(studio_api, "OUTPUT_DIR", tmp_path / "out")
    db = client.app.state.db
    draft = _draft()
    _insert_episode(db, "paigu", draft_json=json.dumps(draft, ensure_ascii=False))
    r = client.post("/api/studio/episodes/paigu/export")
    assert r.status_code == 200
    path = r.json()["path"]
    assert path.endswith("podcast_draft_paigu.json")
    saved = json.loads(open(path, encoding="utf-8").read())
    assert saved["_meta"]["generated_at"]                     # 文件头生成时间戳
    assert saved["_meta"]["sources"] == draft["sources"]      # 数据来源
    for field in ("title", "hook", "main_content", "sources", "todo_list", "media_assets"):
        assert saved[field] == draft[field]


def test_export_slug_sanitization(client, tmp_path, monkeypatch):
    out = tmp_path / "out"
    monkeypatch.setattr(studio_api, "OUTPUT_DIR", out)
    db = client.app.state.db
    for slug in ("中文选题", "a b!c"):
        _insert_episode(db, slug, draft_json=json.dumps(_draft(), ensure_ascii=False))
    for slug, fname in [("中文选题", "podcast_draft_中文选题.json"),   # 中文保留，滤危险字符
                        ("a b!c", "podcast_draft_abc.json")]:         # ASCII 只留 [a-zA-Z0-9_-]
        r = client.post(f"/api/studio/episodes/{slug}/export")
        assert r.status_code == 200
        assert r.json()["path"].endswith(fname)
        assert (out / fname).exists()


def test_export_requires_draft_or_existence(client):
    db = client.app.state.db
    _insert_episode(db, "gen1", status="generating")
    assert client.post("/api/studio/episodes/gen1/export").status_code == 400
    assert client.post("/api/studio/episodes/nosuch/export").status_code == 404
