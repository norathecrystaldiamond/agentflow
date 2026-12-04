"""打分 API：手动重跑（PRD F2 网关不可用降级后的手动重试）。"""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.auth import require_user
from app.services import scorer

router = APIRouter(prefix="/api/scores", tags=["scores"])


class RerunBody(BaseModel):
    topic_ids: list[int] | None = None


@router.post("/rerun")
def rerun(request: Request, body: RerunBody | None = None, user: str = Depends(require_user)):
    ids = body.topic_ids if body and body.topic_ids else None
    pending = scorer.pending_topics(request.app.state.db, ids)
    scorer.start_scoring_thread(request.app.state.db_path, request.app.state.cfg, ids)
    return {"started": True, "pending": len(pending)}
