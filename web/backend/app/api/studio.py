"""选题工作台 API（PRD F3）：生成 / 列表 / 详情+校验面板 / 在线改稿 / 导出。

导出仅落本地文件（output/podcast_draft_<slug>.json，文件头带 _meta 生成时间戳与来源），
全站无任何对外发布动作。所有端点 require_user 鉴权。
"""
import json
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from app.auth import require_user
from app.services import generator
from app.services.generator import validate_draft
from app.services.scorer import CATEGORY_CODES

router = APIRouter(prefix="/api/studio", tags=["studio"])

# 模块级常量：导出测试用 tmp 路径 monkeypatch
OUTPUT_DIR = generator.REPO_ROOT / "output"

# Windows 文件名危险字符
_FILENAME_BAD_RE = re.compile(r'[/\\:*?"<>|\r\n\t]')
_ASCII_SAFE_RE = re.compile(r"[^a-zA-Z0-9_-]")


def _sanitize_slug(slug: str) -> str:
    """slug 文件名净化：纯 ASCII 只留 [a-zA-Z0-9_-]；含中文则保留中文、只滤危险字符。"""
    if re.search(r"[\u4e00-\u9fff]", slug):
        cleaned = _FILENAME_BAD_RE.sub("", slug)
    else:
        cleaned = _ASCII_SAFE_RE.sub("", slug)
    return cleaned


def _episode_payload(db, row) -> dict:
    """详情载荷：解析 draft_json 并用 validate_draft 现算校验面板。"""
    draft = json.loads(row["draft_json"]) if row["draft_json"] else None
    validation = None
    if draft is not None:
        profile_text = generator.load_profile_text(row["profile"])
        word_range = generator.parse_word_range(profile_text) if profile_text else None
        validation = validate_draft(
            draft.get("main_content", ""), draft.get("media_assets"),
            draft.get("sources"), word_range)
        validation["word_range"] = list(word_range) if word_range else None
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "profile": row["profile"],
        "status": row["status"],
        "message": row["message"],
        "draft": draft,
        "validation": validation,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _get_episode(db, slug: str):
    return db.execute("SELECT * FROM episodes WHERE slug = ?", (slug,)).fetchone()


class GenerateBody(BaseModel):
    slug: str
    profile: str
    topic_title: str = ""
    topic_text: str = ""


@router.post("/generate")
def generate(body: GenerateBody, request: Request, user: str = Depends(require_user)):
    slug = (body.slug or "").strip()
    profile = (body.profile or "").strip()
    topic_title = (body.topic_title or "").strip()
    if not slug:
        raise HTTPException(status_code=400, detail="slug 不能为空")
    if profile not in CATEGORY_CODES:
        raise HTTPException(status_code=400, detail=f"未知垂类：{profile}")
    if not topic_title:
        raise HTTPException(status_code=400, detail="话题标题不能为空")
    topic_text = body.topic_text or ""
    # 重复 slug 覆盖更新（简化），先标 generating 供前端立即轮询
    generator.mark_generating(request.app.state.db, slug, topic_title, profile, topic_text)
    generator.start_generation_thread(
        request.app.state.db_path, request.app.state.cfg,
        slug, profile, topic_text, topic_title)
    return {"slug": slug}


@router.get("/episodes")
def list_episodes(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: str = Depends(require_user),
):
    db = request.app.state.db
    total = db.execute("SELECT COUNT(*) c FROM episodes").fetchone()["c"]
    rows = db.execute(
        "SELECT id, slug, title, profile, status, message, created_at, updated_at "
        "FROM episodes ORDER BY id DESC LIMIT ? OFFSET ?",
        (page_size, (page - 1) * page_size),
    ).fetchall()
    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/episodes/{slug}")
def episode_detail(slug: str, request: Request, user: str = Depends(require_user)):
    row = _get_episode(request.app.state.db, slug)
    if row is None:
        raise HTTPException(status_code=404, detail="节目不存在")
    return _episode_payload(request.app.state.db, row)


class UpdateBody(BaseModel):
    draft: dict


@router.put("/episodes/{slug}")
def update_draft(slug: str, body: UpdateBody, request: Request,
                 user: str = Depends(require_user)):
    """在线改稿：保存六字段完整 JSON 后返回最新校验面板。"""
    db = request.app.state.db
    row = _get_episode(db, slug)
    if row is None:
        raise HTTPException(status_code=404, detail="节目不存在")
    try:
        draft = generator.normalize_draft(body.draft)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"稿件无效：{exc}")
    db.execute(
        "UPDATE episodes SET draft_json=?, title=?, status='ok', updated_at=? WHERE slug=?",
        (
            json.dumps(draft, ensure_ascii=False),
            draft["title"] or row["title"],
            datetime.now().isoformat(timespec="seconds"),
            slug,
        ),
    )
    db.commit()
    return _episode_payload(db, _get_episode(db, slug))


@router.post("/episodes/{slug}/export")
def export_draft(slug: str, request: Request, user: str = Depends(require_user)):
    """导出成稿到仓库根 output/podcast_draft_<slug>.json（只落本地，不对外发布）。"""
    db = request.app.state.db
    row = _get_episode(db, slug)
    if row is None:
        raise HTTPException(status_code=404, detail="节目不存在")
    if not row["draft_json"]:
        raise HTTPException(status_code=400, detail="暂无成稿可导出")
    draft = json.loads(row["draft_json"])
    safe = _sanitize_slug(slug)
    if not safe:
        raise HTTPException(status_code=400, detail="slug 无有效文件名字符")
    # 文件头带 _meta：生成时间戳与数据来源
    payload = {
        "_meta": {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "sources": draft.get("sources", []),
        },
        "title": draft.get("title", ""),
        "hook": draft.get("hook", ""),
        "main_content": draft.get("main_content", ""),
        "sources": draft.get("sources", []),
        "todo_list": draft.get("todo_list", []),
        "media_assets": draft.get("media_assets", []),
    }
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
    path = Path(OUTPUT_DIR) / f"podcast_draft_{safe}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(path)}
