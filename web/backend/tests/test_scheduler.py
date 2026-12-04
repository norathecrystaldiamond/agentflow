import pytest

from app.db import connect, init_db
from app.scheduler import should_backfill_today


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


def test_backfill_when_no_log_today(db):
    assert should_backfill_today(db) is True


def test_no_backfill_when_crawled_today(db):
    db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES ('weibo', 'ok', 5, '', datetime('now', 'localtime'))")
    db.commit()
    assert should_backfill_today(db) is False


def test_backfill_when_only_old_logs(db):
    db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES ('weibo', 'ok', 5, '', '2026-12-01T08:00:00')")
    db.commit()
    assert should_backfill_today(db) is True
