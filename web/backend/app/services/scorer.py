"""垂类匹配打分服务（PRD F2）。

每次抓取入库后对新增话题批量打分：调公司 OpenAI 兼容网关，
每话题产出 {推荐垂类, 匹配分 0-100, 推荐角度, 争议点} 存 topic_scores。
纪律：网关不可用/未配置 → 话题照常入库、界面显示「待打分」，支持手动重跑；
打分失败绝不编造，status=failed 如实记原因。
"""
import json
import os
import re
import threading
from datetime import datetime

import requests
from dotenv import load_dotenv

from app.config import ENV_FILE_PATH

# 8 大垂类（与 profiles/ 目录一一对应；描述用于打分提示词）
CATEGORIES = [
    {"code": "girlstalk", "name": "闺蜜闲聊", "desc": "情感/生活方式/人际关系，共情向"},
    {"code": "career", "name": "硬核职场", "desc": "职业发展/行业观察/职场现象"},
    {"code": "entertainment", "name": "娱乐八卦", "desc": "影视综艺/明星动态/吃瓜"},
    {"code": "finance", "name": "财经深度", "desc": "市场/公司/经济现象，客观中立"},
    {"code": "tech", "name": "科技前沿", "desc": "数码/AI/互联网产品，极客视角"},
    {"code": "sports", "name": "体育热血", "desc": "赛事/运动员故事，现场感"},
    {"code": "politics", "name": "政治深度", "desc": "国际关系/公共政策，中立时间线"},
    {"code": "mystery", "name": "悬疑案件", "desc": "真实罪案/未解之谜，氛围铺陈"},
]
CATEGORY_CODES = {c["code"] for c in CATEGORIES}

PROMPT_TEMPLATE = """你是一名播客选题编辑。以下是节目的 8 个垂类：
{categories}

给定一条来自{platform}平台的热搜话题："{title}"

请判断它最适合做哪一期节目，只选一个最佳垂类，输出严格 JSON（不要多余文字）：
{{"category": "垂类代号", "score": 0到100的匹配分整数, "angle": "一句话节目切入角度", "controversy": "一句话争议点或讨论点"}}
要求：score 反映话题与该垂类的匹配度与可做性；angle/controversy 用中文口语，各不超过40字。"""


def gateway_settings(cfg: dict) -> dict | None:
    """读网关配置；未配置返回 None（调用方降级为待打分）。"""
    load_dotenv(ENV_FILE_PATH)
    gw = cfg.get("gateway", {})
    base_url = (gw.get("base_url") or os.environ.get("PODCAST_GATEWAY_ENDPOINT") or "").strip()
    model = (gw.get("model") or os.environ.get("PODCAST_GATEWAY_MODEL") or "").strip()
    api_key = os.environ.get(gw.get("key_env", "PODCAST_GATEWAY_KEY"), "").strip()
    if not (base_url and model):
        return None
    return {
        "base_url": base_url.rstrip("/"),
        "model": model,
        "api_key": api_key,  # 允许为空：内网网关可能免鉴权
        "timeout": gw.get("timeout_seconds", 30),
    }


def _extract_json(text: str) -> dict:
    """从模型输出提取 JSON 对象（容忍 ```json 围栏与前后废话）。"""
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"输出中找不到 JSON：{text[:100]}")
    return json.loads(text[start:end + 1])


def _call_gateway(gw: dict, prompt: str) -> str:
    headers = {"Content-Type": "application/json"}
    if gw["api_key"]:
        headers["Authorization"] = f"Bearer {gw['api_key']}"
    resp = requests.post(
        f"{gw['base_url']}/chat/completions",
        headers=headers,
        json={
            "model": gw["model"],
            "messages": [
                {"role": "system", "content": "你是播客选题编辑，只输出严格 JSON。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        },
        timeout=gw["timeout"],
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def score_one(gw: dict, title: str, platform: str) -> dict:
    """打分单个话题（含 1 次重试）。失败抛异常，由调用方降级。"""
    cats = "\n".join(f"- {c['code']}（{c['name']}）：{c['desc']}" for c in CATEGORIES)
    prompt = PROMPT_TEMPLATE.format(categories=cats, platform=platform, title=title)
    last_exc = None
    for _ in range(2):
        try:
            data = _extract_json(_call_gateway(gw, prompt))
            category = str(data.get("category", "")).strip()
            if category not in CATEGORY_CODES:
                raise ValueError(f"未知垂类代号：{category}")
            score = int(data.get("score"))
            if not 0 <= score <= 100:
                raise ValueError(f"匹配分越界：{score}")
            return {
                "category": category,
                "score": score,
                "angle": str(data.get("angle", "")).strip()[:200],
                "controversy": str(data.get("controversy", "")).strip()[:200],
            }
        except Exception as exc:  # noqa: BLE001 — 网关异常一律降级重试
            last_exc = exc
    raise last_exc


def _save_score(db, topic_id: int, status: str, result: dict | None, message: str) -> None:
    db.execute(
        "INSERT INTO topic_scores (topic_id, category, score, angle, controversy, status, message, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(topic_id) DO UPDATE SET "
        "category=excluded.category, score=excluded.score, angle=excluded.angle, "
        "controversy=excluded.controversy, status=excluded.status, message=excluded.message, "
        "created_at=excluded.created_at",
        (
            topic_id,
            (result or {}).get("category", ""),
            (result or {}).get("score"),
            (result or {}).get("angle", ""),
            (result or {}).get("controversy", ""),
            status,
            message,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    db.commit()


def pending_topics(db, topic_ids: list[int] | None = None) -> list[dict]:
    """待打分话题：无记录或记录非 ok。无记录不算失败——界面统一显示待打分。"""
    if topic_ids:
        marks = ",".join("?" * len(topic_ids))
        return [dict(r) for r in db.execute(
            f"SELECT t.id, t.title, t.platform FROM topics t "
            f"LEFT JOIN topic_scores s ON s.topic_id = t.id "
            f"WHERE t.id IN ({marks}) AND (s.id IS NULL OR s.status != 'ok')",
            topic_ids)]
    return [dict(r) for r in db.execute(
        "SELECT t.id, t.title, t.platform FROM topics t "
        "LEFT JOIN topic_scores s ON s.topic_id = t.id "
        "WHERE s.id IS NULL OR s.status != 'ok'")]


def score_pending(db, cfg: dict, topic_ids: list[int] | None = None) -> dict:
    """批量打分入口（同步）。返回 {ok, failed, skipped}。"""
    gw = gateway_settings(cfg)
    if gw is None:
        return {"skipped": len(pending_topics(db, topic_ids)), "ok": 0, "failed": 0,
                "reason": "网关未配置（填 backend/.env 的 PODCAST_GATEWAY_* 后重跑）"}
    ok = failed = 0
    for topic in pending_topics(db, topic_ids):
        try:
            result = score_one(gw, topic["title"], topic["platform"])
        except Exception as exc:  # noqa: BLE001 — 单条失败不拖垮整批
            failed += 1
            _save_score(db, topic["id"], "failed", None, f"打分失败：{exc}")
            continue
        ok += 1
        _save_score(db, topic["id"], "ok", result, "")
    return {"ok": ok, "failed": failed, "skipped": 0}


def start_scoring_thread(db_path, cfg: dict, topic_ids: list[int] | None = None) -> None:
    """后台线程打分（SQLite 连接不跨线程，线程内新开）。"""
    from app.db import connect

    def _run():
        conn = connect(db_path)
        try:
            score_pending(conn, cfg, topic_ids)
        finally:
            conn.close()

    threading.Thread(target=_run, daemon=True, name="topic-scorer").start()
