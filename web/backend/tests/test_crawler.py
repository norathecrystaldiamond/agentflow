import json

import pytest

from app.db import connect, init_db
from app.services import crawler  # noqa: E402  先导入，注入 sys.path
import scraper  # noqa: E402


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


ZHIHU_RAW = json.dumps({"data": [
    {"target": {"title": "测试话题1", "id": 123}, "detail_text": "10万热度"},
]})


def test_filter_valid_drops_missing_link_or_date():
    items = [
        {"title": "好", "link": "https://x.cn", "date": "2026-12-04"},
        {"title": "缺链接", "link": "", "date": "2026-12-04"},
        {"title": "缺日期", "link": "https://x.cn", "date": ""},
    ]
    assert crawler.filter_valid(items) == [items[0]]


def test_run_crawl_saves_zhihu(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: ZHIHU_RAW)
    summary = crawler.run_crawl(db, platforms=["zhihu"])
    assert summary["zhihu"]["status"] == "ok"
    row = db.execute("SELECT * FROM topics").fetchone()
    assert row["title"] == "测试话题1"
    assert row["link"] == "https://www.zhihu.com/question/123"
    log = db.execute("SELECT * FROM crawl_logs").fetchone()
    assert log["status"] == "ok" and log["count"] == 1


def test_run_crawl_fetch_failure_logs_failed(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: None)
    summary = crawler.run_crawl(db, platforms=["weibo"])
    assert summary["weibo"]["status"] == "failed"
    log = db.execute("SELECT * FROM crawl_logs").fetchone()
    assert log["status"] == "failed"
    assert db.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"] == 0


def test_run_crawl_empty_result_logs_empty(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: json.dumps({"data": []}))
    summary = crawler.run_crawl(db, platforms=["zhihu"])
    assert summary["zhihu"]["status"] == "empty"


def test_run_crawl_dedup(db, monkeypatch):
    monkeypatch.setattr(scraper, "fetch", lambda url, extra_headers=None: ZHIHU_RAW)
    crawler.run_crawl(db, platforms=["zhihu"])
    crawler.run_crawl(db, platforms=["zhihu"])
    assert db.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"] == 1
