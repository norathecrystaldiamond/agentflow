"""话题库 API：列表/搜索/筛选/收藏（PRD F1）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.auth import require_user

router = APIRouter(prefix="/api/topics", tags=["topics"])


@router.get("")
def list_topics(
    request: Request,
    q: str | None = None,
    platform: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    favorite: int | None = Query(default=None, ge=0, le=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: str = Depends(require_user),
):
    db = request.app.state.db
    where, params = [], []
    if q:
        where.append("t.title LIKE ?"); params.append(f"%{q}%")
    if platform:
        where.append("t.platform = ?"); params.append(platform)
    if start_date:
        where.append("t.pub_date >= ?"); params.append(start_date)
    if end_date:
        where.append("t.pub_date <= ?"); params.append(end_date)
    join = ""
    if favorite == 1:
        join = "JOIN inspirations i ON i.topic_id = t.id"
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    total = db.execute(
        f"SELECT COUNT(*) c FROM topics t {join} {where_sql}", params).fetchone()["c"]
    # 匹配分排序（PRD F2）：已打分在前按分数降序，未打分在后按入库倒序
    rows = db.execute(
        f"""SELECT t.*, EXISTS(SELECT 1 FROM inspirations i WHERE i.topic_id = t.id) favorited,
                   s.category AS score_category, s.score, s.angle, s.controversy,
                   s.status AS score_status
            FROM topics t {join}
            LEFT JOIN topic_scores s ON s.topic_id = t.id
            {where_sql}
            ORDER BY (s.score IS NULL), s.score DESC, t.id DESC
            LIMIT ? OFFSET ?""",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/{topic_id}/favorite")
def toggle_favorite(topic_id: int, request: Request, user: str = Depends(require_user)):
    db = request.app.state.db
    if db.execute("SELECT 1 FROM topics WHERE id = ?", (topic_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="话题不存在")
    existing = db.execute(
        "SELECT id FROM inspirations WHERE topic_id = ?", (topic_id,)).fetchone()
    if existing:
        db.execute("DELETE FROM inspirations WHERE id = ?", (existing["id"],))
        favorited = False
    else:
        db.execute(
            "INSERT INTO inspirations (topic_id, created_at) VALUES (?, ?)",
            (topic_id, datetime.now().isoformat(timespec="seconds")))
        favorited = True
    db.commit()
    return {"favorited": favorited}
