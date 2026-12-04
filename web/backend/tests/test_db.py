import sqlite3

import pytest

from app.db import connect, init_db


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


def test_tables_exist(db):
    names = {r["name"] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "topics", "inspirations", "crawl_logs"} <= names


def test_topic_unique_per_platform_title_date(db):
    row = ("标题A", "weibo", "热度1", "https://x.cn/1", "2026-12-04", "2026-12-04")
    sql = ("INSERT OR IGNORE INTO topics "
           "(title, platform, heat, link, pub_date, crawled_at) VALUES (?,?,?,?,?,?)")
    db.execute(sql, row)
    db.execute(sql, row)
    db.commit()
    assert db.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"] == 1


def test_foreign_keys_on(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO inspirations (topic_id, created_at) VALUES (999, '2026-12-04')")
        db.commit()
