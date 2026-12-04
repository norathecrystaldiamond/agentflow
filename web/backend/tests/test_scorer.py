import json

import pytest

from app.db import connect, init_db
from app.services import scorer

CFG = {"gateway": {"key_env": "PODCAST_GATEWAY_KEY", "timeout_seconds": 5}}

GOOD = json.dumps({"category": "girlstalk", "score": 85,
                  "angle": "从闺蜜视角聊聊旅行拍照焦虑", "controversy": "出片重要还是体验重要"})


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


def _add_topic(db, title="旅行拍照", platform="xiaohongshu"):
    cur = db.execute(
        "INSERT INTO topics (title, platform, heat, link, pub_date, crawled_at) "
        "VALUES (?, ?, '', ?, '2026-12-04', '2026-12-04')",
        (title, platform, "https://x.cn"))
    db.commit()
    return cur.lastrowid


def test_gateway_not_configured_skips(db, monkeypatch):
    # 置空而非 delenv：backend/.env 若配了真实网关，load_dotenv 会把删掉的变量装回来
    monkeypatch.setenv("PODCAST_GATEWAY_ENDPOINT", "")
    monkeypatch.setenv("PODCAST_GATEWAY_MODEL", "")
    topic_id = _add_topic(db)
    result = scorer.score_pending(db, CFG)
    assert result["skipped"] == 1 and result["ok"] == 0
    assert db.execute("SELECT COUNT(*) c FROM topic_scores").fetchone()["c"] == 0


def test_score_one_parses_model_json(db, monkeypatch):
    monkeypatch.setattr(scorer, "_call_gateway", lambda gw, prompt: GOOD)
    result = scorer.score_one({"timeout": 1}, "旅行拍照", "xiaohongshu")
    assert result["category"] == "girlstalk"
    assert result["score"] == 85


def test_score_one_rejects_unknown_category(monkeypatch):
    bad = json.dumps({"category": "nosuch", "score": 50, "angle": "x", "controversy": "y"})
    monkeypatch.setattr(scorer, "_call_gateway", lambda gw, prompt: bad)
    with pytest.raises(ValueError):
        scorer.score_one({"timeout": 1}, "t", "weibo")


def test_score_pending_writes_ok_rows(db, monkeypatch):
    monkeypatch.setenv("PODCAST_GATEWAY_ENDPOINT", "https://gw.example.com/v1")
    monkeypatch.setenv("PODCAST_GATEWAY_MODEL", "test-model")
    monkeypatch.setattr(scorer, "_call_gateway", lambda gw, prompt: GOOD)
    ids = [_add_topic(db, f"话题{i}") for i in range(3)]
    result = scorer.score_pending(db, CFG)
    assert result == {"ok": 3, "failed": 0, "skipped": 0}
    rows = db.execute("SELECT * FROM topic_scores WHERE status='ok'").fetchall()
    assert len(rows) == 3
    assert all(r["category"] == "girlstalk" for r in rows)


def test_score_pending_failure_writes_failed_row(db, monkeypatch):
    monkeypatch.setenv("PODCAST_GATEWAY_ENDPOINT", "https://gw.example.com/v1")
    monkeypatch.setenv("PODCAST_GATEWAY_MODEL", "test-model")

    def boom(gw, prompt):
        raise RuntimeError("网关 502")

    monkeypatch.setattr(scorer, "_call_gateway", boom)
    topic_id = _add_topic(db)
    result = scorer.score_pending(db, CFG)
    assert result["failed"] == 1
    row = db.execute("SELECT * FROM topic_scores").fetchone()
    assert row["status"] == "failed"
    assert "网关 502" in row["message"]


def test_pending_topics_excludes_ok(db, monkeypatch):
    monkeypatch.setenv("PODCAST_GATEWAY_ENDPOINT", "https://gw.example.com/v1")
    monkeypatch.setenv("PODCAST_GATEWAY_MODEL", "test-model")
    monkeypatch.setattr(scorer, "_call_gateway", lambda gw, prompt: GOOD)
    id_ok = _add_topic(db, "已打分")
    scorer.score_pending(db, CFG)
    id_new = _add_topic(db, "新话题")
    pending = scorer.pending_topics(db)
    assert [t["id"] for t in pending] == [id_new]
    # 指定 id 重跑也只补未打分的
    assert scorer.pending_topics(db, [id_ok, id_new]) == [
        {"id": id_new, "title": "新话题", "platform": "xiaohongshu"}]
