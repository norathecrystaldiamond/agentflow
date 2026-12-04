"""抓取服务：复用仓库根 scripts/scraper.py（PRD F1）。
纪律：缺链接/缺日期的条目不入库；失败如实记 crawl_logs，不编造。
"""
import sys
from datetime import date, datetime
from pathlib import Path

# 仓库根 scripts/ 注入 sys.path：
# crawler.py -> services -> app -> backend -> web -> 仓库根
SCRIPTS_DIR = Path(__file__).resolve().parents[4] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scraper  # noqa: E402


def filter_valid(items: list[dict]) -> list[dict]:
    """纪律过滤：标题/来源链接/发布日期缺一不可。"""
    return [it for it in items if it.get("title") and it.get("link") and it.get("date")]


def log_crawl(db, platform: str, status: str, count: int, message: str) -> None:
    db.execute(
        "INSERT INTO crawl_logs (platform, status, count, message, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (platform, status, count, message,
         datetime.now().isoformat(timespec="seconds")),
    )
    db.commit()


def run_crawl(db, platforms: list[str] | None = None) -> dict:
    """逐平台抓取入库。返回 {platform: {status, count}}；status ∈ ok/empty/failed。"""
    platforms = platforms or list(scraper.PLATFORMS)
    today = date.today().isoformat()
    summary = {}
    for src in platforms:
        conf = scraper.PLATFORMS[src]
        raw = scraper.fetch(conf["url"], conf.get("headers"))
        if raw is None:
            log_crawl(db, src, "failed", 0, "抓取失败（详见服务日志）")
            summary[src] = {"status": "failed", "count": 0}
            continue
        items = filter_valid(getattr(scraper, conf["parse"])(raw))
        saved = 0
        for it in items:
            cur = db.execute(
                "INSERT OR IGNORE INTO topics "
                "(title, platform, heat, link, pub_date, crawled_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (it["title"], src, it.get("heat", ""), it["link"], it["date"], today),
            )
            saved += cur.rowcount
        db.commit()
        if items:
            # 抓到了数据：count 报当日库内总数，重复入库不算「暂无数据」
            total_today = db.execute(
                "SELECT COUNT(*) AS c FROM topics WHERE platform = ? AND crawled_at = ?",
                (src, today),
            ).fetchone()["c"]
            message = "" if saved == len(items) else (
                f"新增 {saved} 条，当日库内共 {total_today} 条（其余为当日已有）"
            )
            log_crawl(db, src, "ok", total_today, message)
            summary[src] = {"status": "ok", "count": total_today}
        else:
            log_crawl(db, src, "empty", 0, "暂无数据")
            summary[src] = {"status": "empty", "count": 0}
    return summary
