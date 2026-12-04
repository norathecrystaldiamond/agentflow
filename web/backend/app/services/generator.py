"""选题工作台生成服务（PRD F3）。

生成链路：profile 全文 + write-script 核心纪律 + 六字段输出要求 → 网关调用
（复用 scorer 的网关配置/JSON 提取；生成耗时长，超时 300 秒、max_tokens 8192）。
字数校验循环（PRD §7 纪律 1）：纯正文字数不在垂类区间 → 带前稿重写，最多 3 轮；
3 轮仍不达标 → 照常产出并把「字数 X 不在区间 [a,b]」写入 todo_list。
网关失败 → status=failed 如实记原因，绝不编造内容。
"""
import json
import re
import threading
from datetime import datetime
from pathlib import Path

import requests

from app.services.scorer import _extract_json, gateway_settings

REPO_ROOT = Path(__file__).resolve().parents[4]
PROFILES_DIR = REPO_ROOT / "profiles"

# 生成 3000+ 字耗时较长：不用 scorer 的 30 秒配置（PRD §8 长任务）
GENERATION_TIMEOUT_SECONDS = 300
GENERATION_MAX_TOKENS = 8192
MAX_ROUNDS = 3  # 字数校验循环总轮数（PRD F3：最多 3 轮）
# 区间解析失败的回退值（girlstalk 区间），非硬编码 8 个区间
DEFAULT_RANGE = (3500, 4000)

# ---------- 字数口径与校验（独立可测） ----------

_HINT_RE = re.compile(r"【[^】]*】")                      # 录制提示
_ANCHOR_RE = re.compile(r"\[IMAGE@([^\]]*)\]")            # 配图锚点（捕获 mm:ss）
_FULLWIDTH_ANCHOR_RE = re.compile(r"【IMAGE@([^\]】]*)】")  # 模型偶发全角写法
_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…]+")


def normalize_anchors(text: str) -> str:
    """全角锚点归一为半角（模型偶发输出【IMAGE@mm:ss】，2026-12-04 真机实测发现）。"""
    return _FULLWIDTH_ANCHOR_RE.sub(r"[IMAGE@\1]", text or "")


def _pure_text(main_content: str) -> str:
    """纯正文本：去【录制提示】、去 [IMAGE@mm:ss] 锚点、去 # 与空白（PRD §7 纪律 1）。"""
    text = normalize_anchors(main_content)
    text = _HINT_RE.sub("", text)
    text = _ANCHOR_RE.sub("", text)
    text = text.replace("#", "")
    return re.sub(r"\s+", "", text)


def pure_char_count(main_content: str) -> int:
    return len(_pure_text(main_content))


def _sentences(main_content: str) -> list[str]:
    """按行与句末标点切句（保留行结构，避免小标题粘连到相邻句）。"""
    text = normalize_anchors(main_content)
    text = _HINT_RE.sub("", text)
    text = _ANCHOR_RE.sub("", text)
    out = []
    for line in text.splitlines():
        line = re.sub(r"\s+", "", line.replace("#", ""))
        if line:
            out.extend(s for s in _SENTENCE_SPLIT_RE.split(line) if s)
    return out


def validate_draft(main_content: str, media_assets: list | None = None,
                   sources: list | None = None,
                   word_range: tuple[int, int] | None = None) -> dict:
    """校验面板数据（服务端现算，前端不重复实现口径）。

    - pure_char_count：纯正文字数（去提示/锚点/#/空白）
    - in_range：需传入 word_range=(lo, hi) 才判定，否则 None
    - over_25_sentences：超 25 字句数及例句前 3 条
    - anchors / media_timestamps / anchor_match：锚点与 media_assets 时间戳一一对应与否
    - sources_count / sources_valid：来源条数；每条须有 url（或 link）与 date
    """
    content = normalize_anchors(main_content)
    pure = pure_char_count(content)
    anchors = [a.strip() for a in _ANCHOR_RE.findall(content)]
    media_ts = [
        str(m.get("timestamp", "")).strip() if isinstance(m, dict) else ""
        for m in (media_assets or [])
    ]
    over = [s for s in _sentences(content) if len(s) > 25]
    srcs = [s for s in (sources or [])]
    in_range = None if word_range is None else bool(word_range[0] <= pure <= word_range[1])
    sources_valid = all(
        isinstance(s, dict) and ((s.get("url") or s.get("link")) and s.get("date"))
        for s in srcs
    )
    return {
        "pure_char_count": pure,
        "in_range": in_range,
        "over_25_sentences": {"count": len(over), "examples": over[:3]},
        "anchors": anchors,
        "media_timestamps": media_ts,
        "anchor_match": sorted(anchors) == sorted(media_ts),
        "sources_count": len(srcs),
        "sources_valid": sources_valid,
    }


# ---------- 垂类预设与字数区间 ----------

_PROFILE_CODE_RE = re.compile(r"[a-z0-9_-]+")


def load_profile_text(profile_code: str) -> str | None:
    """整篇读入垂类预设（生成时全文作为 system prompt 的一部分）。不存在返回 None。"""
    if not _PROFILE_CODE_RE.fullmatch(profile_code or ""):
        return None
    path = PROFILES_DIR / f"profile-{profile_code}.md"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


# 区间写法两版：「3500–4000 字」与「5000 字左右（4500–5500）」（括号区间优先）
_PAREN_RANGE_RE = re.compile(r"[（(]\s*(\d{3,5})\s*[–—\-~]\s*(\d{3,5})\s*[)）]")
_FLAT_RANGE_RE = re.compile(r"(\d{3,5})\s*[–—\-~]\s*(\d{3,5})\s*字")


def parse_word_range(profile_text: str) -> tuple[int, int] | None:
    """从 profile 文本的「字数」行解析区间；解析失败返回 None（由调用方回退）。"""
    for line in (profile_text or "").splitlines():
        if "字数" not in line:
            continue
        m = _PAREN_RANGE_RE.search(line) or _FLAT_RANGE_RE.search(line)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo <= hi:
                return lo, hi
    return None


# ---------- 提示词 ----------

_SYSTEM_HEAD = "你是播客金牌撰稿人。本次写作必须严格遵守下方的垂类预设全文与写稿纪律。\n\n"

WRITE_DISCIPLINES = """
## 写稿核心纪律（必须遵守）
- 全文口语化，适合朗读：写完自检「念出来顺不顺口」；避免书面长句与术语堆砌。
- 单句不超过 25 个字，短句优先。
- 在合适位置标注录制提示：【BGM起】【BGM渐弱】【停顿1秒】【停顿2秒】【语速放慢】【语速加快】等。
- 配图：在正文合适位置埋 [IMAGE@mm:ss] 锚点（时间按 240–270 字/分钟折算），
  并在 media_assets 写出对应素材（timestamp/type/description/source_hint），与锚点一一对应。
- 事实纪律：绝不编造新闻、引用或数据；拿不准的写「待核实」；来源必须带可点击链接与发布日期。
- 红线：不碰政治敏感、色情暴力等平台高危词；吐槽事件与现象，不进行人身攻击。
"""

OUTPUT_REQUIREMENTS = """
## 输出格式（只输出严格 JSON，六个字段缺一不可，不要输出 JSON 以外的任何文字）
{
  "title": "本期标题",
  "hook": "开场白（黄金15秒，100字以内，必须出现「你」或「我们」等人称代词）",
  "main_content": "逐字稿正文（Markdown，含【录制提示】标注与 [IMAGE@mm:ss] 配图锚点）",
  "sources": [{"title": "来源标题", "link": "https://…", "date": "YYYY-MM-DD"}],
  "todo_list": ["待人工确认的问题"],
  "media_assets": [{"timestamp": "mm:ss", "type": "image", "description": "图片内容描述", "source_hint": "找图建议"}]
}
"""

_USER_PROMPT_TEMPLATE = """本期限定选题：
- 选题标题：{topic_title}
- 话题素材/背景：
{topic_text}

请按上方垂类预设与写稿纪律，写这一期完整的播客逐字稿。
正文字数硬指标：{lo}–{hi} 字（口径：去掉【录制提示】、[IMAGE@mm:ss] 锚点、# 与空白后的纯正文字数）。
只输出六字段严格 JSON。"""

_REWRITE_PROMPT_TEMPLATE = """上一轮稿件正文字数不达标：纯正文 {pure} 字，目标区间 [{lo},{hi}] 字。

上一轮 main_content：
{prev}

请基于上一轮稿件全量重写：按结构深化论点段落（不足则深化、超出则砍重复内容），
不注水，不要重复已有内容，保持口语化与全部写稿纪律。只输出六字段严格 JSON（完整重写稿，不是补丁）。"""


# ---------- 网关调用 ----------

def _call_gateway(gw: dict, system: str, user: str) -> str:
    """生成专用网关调用（复用 scorer 的网关配置；超时 300 秒、max_tokens 8192）。"""
    headers = {"Content-Type": "application/json"}
    if gw["api_key"]:
        headers["Authorization"] = f"Bearer {gw['api_key']}"
    resp = requests.post(
        f"{gw['base_url']}/chat/completions",
        headers=headers,
        json={
            "model": gw["model"],
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.7,
            "max_tokens": GENERATION_MAX_TOKENS,
        },
        timeout=GENERATION_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def normalize_draft(data: dict) -> dict:
    """六字段归一：缺失字段补默认值；main_content 为空视为无效产出。"""
    if not isinstance(data, dict):
        raise ValueError("模型输出不是 JSON 对象")
    draft = {
        "title": str(data.get("title") or ""),
        "hook": str(data.get("hook") or ""),
        "main_content": normalize_anchors(str(data.get("main_content") or "")),
        "sources": list(data.get("sources") or []),
        "todo_list": list(data.get("todo_list") or []),
        "media_assets": list(data.get("media_assets") or []),
    }
    if not draft["main_content"].strip():
        raise ValueError("main_content 为空")
    return draft


# ---------- 生成主流程 ----------

def _upsert_episode(db, slug: str, title: str, profile: str, topic_text: str,
                    status: str, draft_json: str, message: str,
                    created_at: str, updated_at: str) -> None:
    db.execute(
        "INSERT INTO episodes (slug, title, profile, topic_text, status, draft_json, message, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(slug) DO UPDATE SET title=excluded.title, profile=excluded.profile, "
        "topic_text=excluded.topic_text, status=excluded.status, draft_json=excluded.draft_json, "
        "message=excluded.message, updated_at=excluded.updated_at",
        (slug, title, profile, topic_text, status, draft_json, message, created_at, updated_at),
    )
    db.commit()


def mark_generating(db, slug: str, title: str, profile: str, topic_text: str) -> None:
    """生成前排个 generating 行（重复 slug 覆盖更新），供前端立即轮询。"""
    now = datetime.now().isoformat(timespec="seconds")
    _upsert_episode(db, slug, title, profile, topic_text, "generating", "", "", now, now)


def _set_episode_result(db, slug: str, status: str, draft_json: str, message: str) -> None:
    db.execute(
        "UPDATE episodes SET status=?, draft_json=?, message=?, updated_at=? WHERE slug=?",
        (status, draft_json, message, datetime.now().isoformat(timespec="seconds"), slug),
    )
    db.commit()


def _run_generation(cfg: dict, profile_code: str, topic_text: str,
                    topic_title: str) -> tuple[dict, list[str]]:
    """跑生成 + 字数校验循环。返回 (六字段 draft, message 备注列表)。异常上抛。"""
    notes: list[str] = []
    profile_text = load_profile_text(profile_code)
    if profile_text is None:
        raise RuntimeError(f"垂类预设不存在：profiles/profile-{profile_code}.md")
    word_range = parse_word_range(profile_text)
    if word_range is None:
        word_range = DEFAULT_RANGE
        notes.append(f"未解析到字数区间，回退 {DEFAULT_RANGE[0]}-{DEFAULT_RANGE[1]}")
    gw = gateway_settings(cfg)
    if gw is None:
        raise RuntimeError("网关未配置（填 backend/.env 的 PODCAST_GATEWAY_* 后重试）")

    lo, hi = word_range
    system = _SYSTEM_HEAD + profile_text + WRITE_DISCIPLINES + OUTPUT_REQUIREMENTS
    user = _USER_PROMPT_TEMPLATE.format(
        topic_title=topic_title, topic_text=topic_text or "（无补充素材）", lo=lo, hi=hi)

    draft, pure = None, 0
    for round_no in range(1, MAX_ROUNDS + 1):
        draft = normalize_draft(_extract_json(_call_gateway(gw, system, user)))
        pure = pure_char_count(draft["main_content"])
        if lo <= pure <= hi:
            break
        notes.append(f"第{round_no}轮字数{pure}不在区间[{lo},{hi}]")
        user = _REWRITE_PROMPT_TEMPLATE.format(
            pure=pure, lo=lo, hi=hi, prev=draft["main_content"])
    else:
        # 3 轮仍不达标：照常产出，写入 todo_list 供人工介入
        draft["todo_list"].append(f"字数 {pure} 不在区间 [{lo},{hi}]")
    return draft, notes


def generate_episode(db, cfg: dict, slug: str, profile_code: str,
                      topic_text: str, topic_title: str) -> None:
    """同步生成入口：upsert generating 行 → 生成循环 → 落库 ok/failed。"""
    mark_generating(db, slug, topic_title or "", profile_code, topic_text or "")
    try:
        draft, notes = _run_generation(cfg, profile_code, topic_text, topic_title)
    except Exception as exc:  # noqa: BLE001 — 失败如实记录，绝不编造内容
        _set_episode_result(db, slug, "failed", "", f"生成失败：{exc}")
        return
    _set_episode_result(db, slug, "ok", json.dumps(draft, ensure_ascii=False), "；".join(notes))


def start_generation_thread(db_path, cfg: dict, slug: str, profile_code: str,
                            topic_text: str, topic_title: str) -> None:
    """后台线程生成（SQLite 连接不跨线程，线程内用 db_path 新开）。"""
    from app.db import connect

    def _run():
        conn = connect(db_path)
        try:
            generate_episode(conn, cfg, slug, profile_code, topic_text, topic_title)
        finally:
            conn.close()

    threading.Thread(
        target=_run, daemon=True, name="episode-generator").start()
