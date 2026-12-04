import json

import pytest

from app.db import connect, init_db
from app.services import generator

CFG = {"gateway": {"key_env": "PODCAST_GATEWAY_KEY", "timeout_seconds": 5}}

SHORT = "短稿。"                    # 纯正文字数 3
LONG = "字" * 3600 + "。"          # 纯正文字数 3601，落在 girlstalk 3500-4000


@pytest.fixture()
def db(tmp_path):
    conn = connect(tmp_path / "app.db")
    init_db(conn)
    yield conn
    conn.close()


# ---------- validate_draft 纯测 ----------

def test_pure_char_count_strips_hints_anchors_hash_whitespace():
    mc = "## 开场\n\n【BGM起】先问你个问题。 [IMAGE@01:30] 咱们慢慢聊。"
    v = generator.validate_draft(mc)
    # 纯文本 = "开场先问你个问题。咱们慢慢聊。" = 15 字
    assert v["pure_char_count"] == 15
    assert v["anchors"] == ["01:30"]


def test_over_25_sentence_detection_with_examples():
    long_sentence = "字" * 26
    mc = f"短句一。{long_sentence}。短句二。"
    v = generator.validate_draft(mc)
    assert v["over_25_sentences"]["count"] == 1
    assert v["over_25_sentences"]["examples"] == [long_sentence]


def test_over_25_sentence_zero_when_all_short():
    v = generator.validate_draft("短句一。短句二。\n短句三。")
    assert v["over_25_sentences"]["count"] == 0
    assert v["over_25_sentences"]["examples"] == []


def test_anchor_match_false_when_mismatch():
    mc = "第一段 [IMAGE@03:15] 第二段 [IMAGE@05:00]"
    missing = generator.validate_draft(mc, media_assets=[{"timestamp": "03:15"}])
    assert missing["anchors"] == ["03:15", "05:00"]
    assert missing["media_timestamps"] == ["03:15"]
    assert missing["anchor_match"] is False
    matched = generator.validate_draft(
        mc, media_assets=[{"timestamp": "03:15"}, {"timestamp": "05:00"}])
    assert matched["anchor_match"] is True


def test_fullwidth_anchors_recognized_and_normalized():
    """模型偶发输出全角锚点【IMAGE@mm:ss】（2026-12-04 真机实测）：校验须识别，入库须归一。"""
    mc = "第一段【IMAGE@03:15】第二段【IMAGE@05:00】"
    v = generator.validate_draft(mc, media_assets=[
        {"timestamp": "03:15"}, {"timestamp": "05:00"}])
    assert v["anchors"] == ["03:15", "05:00"]
    assert v["anchor_match"] is True
    # 全角锚点不计入纯正文（同半角口径）
    assert generator.pure_char_count("前文【IMAGE@03:15】后文。") == 5
    # normalize_draft 入库归一为半角
    draft = generator.normalize_draft(
        {"main_content": mc, "sources": [], "todo_list": [], "media_assets": []})
    assert draft["main_content"] == "第一段[IMAGE@03:15]第二段[IMAGE@05:00]"


def test_sources_validation_counts_and_url_or_link():
    ok = generator.validate_draft("正文。", sources=[
        {"title": "a", "link": "https://x.cn/1", "date": "2026-12-04"},
        {"title": "b", "url": "https://x.cn/2", "date": "2026-12-03"},
    ])
    assert ok["sources_count"] == 2
    assert ok["sources_valid"] is True
    bad = generator.validate_draft("正文。", sources=[
        {"title": "a", "link": "https://x.cn/1", "date": "2026-12-04"},
        {"title": "缺链接", "link": "", "date": "2026-12-03"},
    ])
    assert bad["sources_count"] == 2
    assert bad["sources_valid"] is False


def test_in_range_needs_word_range():
    v = generator.validate_draft("十五个字的一句话这里。")  # 11 字
    assert v["in_range"] is None
    assert generator.validate_draft("十五个字的一句话这里。", word_range=(10, 20))["in_range"] is True
    assert generator.validate_draft("十五个字的一句话这里。", word_range=(12, 20))["in_range"] is False


# ---------- 垂类字数区间解析 ----------

def test_parse_word_range_from_real_profiles():
    for code, expected in [
        ("girlstalk", (3500, 4000)),      # 「3500–4000 字」平写
        ("tech", (4500, 5500)),           # 「5000 字左右（4500–5500）」括号区间
        ("career", (6000, 6500)),
    ]:
        text = generator.load_profile_text(code)
        assert text, f"profiles/profile-{code}.md 读不到"
        assert generator.parse_word_range(text) == expected


def test_parse_word_range_failure_returns_none():
    assert generator.parse_word_range("## 角色人设\n没有任何区间信息。") is None


# ---------- generate_episode（mock 网关） ----------

def _draft_payload(main_content):
    return {
        "title": "测试标题",
        "hook": "【BGM起】你听听这事儿。",
        "main_content": main_content,
        "sources": [{"title": "来源", "link": "https://x.cn/a", "date": "2026-12-04"}],
        "todo_list": [],
        "media_assets": [{"timestamp": "01:00", "type": "image",
                          "description": "配图", "source_hint": "图库搜索"}],
    }


def _draft_json(main_content):
    return json.dumps(_draft_payload(main_content), ensure_ascii=False)


def _episode(db, slug):
    return db.execute("SELECT * FROM episodes WHERE slug = ?", (slug,)).fetchone()


def _mock_gateway(monkeypatch, responses):
    """responses: 每轮返回值（str=模型 JSON 输出；Exception=抛出）。记录每次调用。"""
    calls = []

    def fake(gw, system, user):
        calls.append({"system": system, "user": user})
        item = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(generator, "_call_gateway", fake)
    monkeypatch.setenv("PODCAST_GATEWAY_ENDPOINT", "https://gw.example.com/v1")
    monkeypatch.setenv("PODCAST_GATEWAY_MODEL", "test-model")
    return calls


def test_generate_episode_first_round_short_second_round_ok(db, monkeypatch):
    calls = _mock_gateway(monkeypatch, [_draft_json(SHORT), _draft_json(LONG)])
    generator.generate_episode(db, CFG, "slug-1", "girlstalk", "素材文本", "标题一")
    row = _episode(db, "slug-1")
    assert row["status"] == "ok"
    assert len(calls) == 2
    assert "上一轮" in calls[1]["user"]          # 第二轮带前稿重写指令
    draft = json.loads(row["draft_json"])
    assert draft["main_content"] == LONG
    assert draft["todo_list"] == []              # 达标，无需记 todo
    assert "不在区间" in row["message"]            # 重写轮次说明落 message


def test_generate_episode_three_rounds_not_in_range_writes_todo(db, monkeypatch):
    calls = _mock_gateway(monkeypatch, [_draft_json(SHORT)])
    generator.generate_episode(db, CFG, "slug-2", "girlstalk", "素材", "标题二")
    row = _episode(db, "slug-2")
    assert len(calls) == 3                        # 最多 3 轮
    assert row["status"] == "ok"                  # 照常产出
    draft = json.loads(row["draft_json"])
    assert draft["todo_list"] == ["字数 3 不在区间 [3500,4000]"]
    assert row["message"].count("不在区间") == 3   # 3 轮说明全记


def test_generate_episode_gateway_failure_records_reason(db, monkeypatch):
    _mock_gateway(monkeypatch, [RuntimeError("网关 502")])
    generator.generate_episode(db, CFG, "slug-3", "girlstalk", "素材", "标题三")
    row = _episode(db, "slug-3")
    assert row["status"] == "failed"
    assert "网关 502" in row["message"]
    assert row["draft_json"] == ""                # 绝不编造内容


def test_generate_episode_profile_missing(db, monkeypatch):
    generator.generate_episode(db, CFG, "slug-4", "nosuch", "素材", "标题四")
    row = _episode(db, "slug-4")
    assert row["status"] == "failed"
    assert "垂类预设不存在" in row["message"]


def test_generate_episode_gateway_not_configured(db, monkeypatch):
    # 置空而非 delenv：backend/.env 若配了真实网关，load_dotenv 会把删掉的变量装回来
    monkeypatch.setenv("PODCAST_GATEWAY_ENDPOINT", "")
    monkeypatch.setenv("PODCAST_GATEWAY_MODEL", "")
    generator.generate_episode(db, CFG, "slug-5", "girlstalk", "素材", "标题五")
    row = _episode(db, "slug-5")
    assert row["status"] == "failed"
    assert "网关未配置" in row["message"]


def test_generate_episode_range_parse_fallback(db, monkeypatch, tmp_path):
    # profile 无区间 → 回退 3500-4000 并在 message 注明（不硬编码 8 个区间）
    (tmp_path / "profile-girlstalk.md").write_text("## 角色人设\n没有区间信息。\n", encoding="utf-8")
    monkeypatch.setattr(generator, "PROFILES_DIR", tmp_path)
    calls = _mock_gateway(monkeypatch, [_draft_json(LONG)])
    generator.generate_episode(db, CFG, "slug-6", "girlstalk", "素材", "标题六")
    row = _episode(db, "slug-6")
    assert row["status"] == "ok"
    assert len(calls) == 1
    assert "未解析到字数区间" in row["message"]
    assert "回退 3500-4000" in row["message"]


def test_generate_episode_overwrites_same_slug(db, monkeypatch):
    _mock_gateway(monkeypatch, [_draft_json(LONG)])
    generator.generate_episode(db, CFG, "same", "girlstalk", "素材", "旧标题")
    generator.generate_episode(db, CFG, "same", "girlstalk", "素材", "新标题")
    rows = db.execute("SELECT * FROM episodes").fetchall()
    assert len(rows) == 1                        # 覆盖更新，不 409
    assert rows[0]["title"] == "新标题"
    assert rows[0]["status"] == "ok"


def test_generate_episode_system_prompt_contains_profile_and_disciplines(db, monkeypatch):
    calls = _mock_gateway(monkeypatch, [_draft_json(LONG)])
    generator.generate_episode(db, CFG, "slug-7", "girlstalk", "话题素材内容", "标题七")
    system = calls[0]["system"]
    assert "闺中密友" in system                    # profile 全文进了 system prompt
    assert "单句不超过 25 个字" in system          # write-script 核心纪律
    assert "main_content" in system               # 六字段输出要求
    assert "话题素材内容" in calls[0]["user"]
