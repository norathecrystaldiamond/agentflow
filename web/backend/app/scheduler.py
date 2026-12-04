"""调度：APScheduler 每日定时抓取 + 启动补跑判断（PRD F1 / 决策 2a）。
注意：APScheduler 在工作线程跑任务，SQLite 连接不能跨线程——
任务内用 db_path 新开连接。
"""
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler

from app.db import connect
from app.services import scorer
from app.services.crawler import run_crawl


def should_backfill_today(db) -> bool:
    row = db.execute(
        "SELECT COUNT(*) c FROM crawl_logs "
        "WHERE date(created_at) = date('now', 'localtime')").fetchone()
    return row["c"] == 0


def _job(db_path: Path, cfg: dict) -> None:
    conn = connect(db_path)
    try:
        run_crawl(conn)
    finally:
        conn.close()
    scorer.start_scoring_thread(db_path, cfg)  # 抓完对新话题打分（网关挂了也不阻塞抓取）


def start_scheduler(db_path: Path, cfg: dict) -> BackgroundScheduler:
    sched = BackgroundScheduler()
    sched.add_job(
        _job, "cron",
        hour=cfg["crawl"]["cron_hour"],
        minute=cfg["crawl"]["cron_minute"],
        args=[db_path, cfg],
    )
    sched.start()
    return sched
