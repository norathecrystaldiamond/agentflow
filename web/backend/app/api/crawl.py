"""抓取 API：手动触发 + 日志查询（PRD F1 手动触发）。"""
from fastapi import APIRouter, Depends, Request

from app.auth import require_user
from app.services import crawler, scorer

router = APIRouter(prefix="/api/crawl", tags=["crawl"])


@router.post("/run")
def run_now(request: Request, user: str = Depends(require_user)):
    summary = crawler.run_crawl(request.app.state.db)
    # 入库后对新话题打分（后台线程，网关不可用也不阻塞抓取结果返回）
    scorer.start_scoring_thread(request.app.state.db_path, request.app.state.cfg)
    return {"summary": summary}


@router.get("/logs")
def logs(request: Request, user: str = Depends(require_user)):
    rows = request.app.state.db.execute(
        "SELECT * FROM crawl_logs ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]
