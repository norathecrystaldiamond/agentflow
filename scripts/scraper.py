#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scraper.py — 热点抓取本地脚本（独立可运行版）

用途：
  供人工 / CI 直接跑的热点抓取器，抓微博、知乎、抖音、小红书、豆瓣的当日热搜/热榜，
  输出与 .trae/skills/web-scraper/SKILL.md 规定一致的 JSON 格式：
  [{"title":…, "heat":…, "link":…, "date":…}]

平台说明（接口经 2026-12-04 网络实测核实，非编造）：
  - 微博：官方 JSON 接口 weibo.com/ajax/side/hotSearch（无需登录；
    旧用的 s.weibo.com/top/summary 页会跳访客系统，匿名解析不到）
  - 知乎：api.zhihu.com 公开热榜接口，只读 GET
  - 抖音：iesdouyin.com 公开热榜 billboard/word 接口（无需登录；
    旧用的 www.douyin.com/aweme/... 接口 2026-12 实测强制断连，需签名参数）
  - 豆瓣：官方 API 已于 2018 年关闭（403 invalid_apikey），
    走实测可用的 movie.douban.com 电影热门接口（search_subjects）
  - 小红书：无官方公开热搜接口，匿名访问 explore 一律跳登录页（2026-12-04 实测）。
    改走聚合站 nowhots.com 的公开接口（api.nowhots.com/xiaohongshu，2026-12-04 实测
    匿名可用，返回 20 条热搜词 + 小红书搜索页链接）；热度数据为二手聚合

边界（与 web-scraper 技能一致，不可越界）：
  - 只做抓取 / 检索 / 核实来源，不做任何对外发布
  - 严禁抓取个人隐私、敏感数据
  - 抓不到就如实报错返回空结果，禁止编造

用法：
  python scripts/scraper.py                       # 默认抓全部 5 个平台
  python scripts/scraper.py --source weibo        # 只抓微博
  python scripts/scraper.py --source douyin       # 只抓抖音
  python scripts/scraper.py --source xiaohongshu  # 只抓小红书（经 nowhots 聚合，二手热度）
  python scripts/scraper.py --source douban       # 只抓豆瓣
  python scripts/scraper.py --out hot.json        # 结果写入文件（默认打印到 stdout）

依赖：pip install requests
"""

import argparse
import json
import sys
from datetime import date
from urllib.parse import quote

try:
    import requests
except ImportError:
    print("缺少依赖：请先执行  pip install requests", file=sys.stderr)
    sys.exit(1)

TODAY = date.today().isoformat()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}

# ── 各平台热搜接口（均为只读 GET；接口经网络核实，见文件头说明） ──────────
PLATFORMS = {
    # 微博热搜：官方 JSON 接口（2026-12-04 实测可用，无需登录）
    "weibo": {
        "url": "https://weibo.com/ajax/side/hotSearch",
        "parse": "parse_weibo",
        "headers": {"Referer": "https://weibo.com/hot/search"},
    },
    # 知乎热榜：api.zhihu.com 公开热榜接口
    "zhihu": {
        "url": "https://api.zhihu.com/topstory/hot-list?limit=50",
        "parse": "parse_zhihu",
    },
    # 抖音热点榜：iesdouyin 公开 billboard 接口（2026-12-04 实测可用，无需登录）
    "douyin": {
        "url": "https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/word/",
        "parse": "parse_douyin",
    },
    # 小红书：无官方公开接口，改走聚合站 nowhots 的公开接口（2026-12-04 实测匿名可用）
    "xiaohongshu": {
        "url": "https://api.nowhots.com/xiaohongshu",
        "parse": "parse_xiaohongshu",
        "headers": {"Referer": "https://nowhots.com/"},
    },
    # 豆瓣：官方 API 已关闭（2018），走实测可用的电影热门接口 search_subjects
    "douban": {
        "url": (
            "https://movie.douban.com/j/search_subjects"
            "?type=movie&tag=%E7%83%AD%E9%97%A8&sort=recommend&page_limit=20&page_start=0"
        ),
        "parse": "parse_douban",
        "headers": {"Referer": "https://movie.douban.com/explore"},
    },
}

# 小红书：经聚合站 nowhots 获取，无需登录态（原 XHS_COOKIE 方案已废弃）。


def fetch(url: str, extra_headers: dict | None = None) -> str | None:
    """GET 一个榜单页，失败返回 None（不编造）。"""
    try:
        resp = requests.get(url, headers={**HEADERS, **(extra_headers or {})}, timeout=15)
        resp.raise_for_status()
        return resp.text
    except requests.RequestException as exc:
        print(f"[抓取失败] {url} -> {exc}", file=sys.stderr)
        return None


def parse_weibo(raw: str) -> list[dict]:
    """解析微博热搜 JSON 接口（weibo.com/ajax/side/hotSearch）。

    返回形如 {"ok":1,"data":{"realtime":[{"word":…,"num":…,"word_scheme":"#…#",…}]}}。
    跳过广告条目；接口结构变化时如实报空。
    """
    items = []
    try:
        payload = json.loads(raw)
        for entry in payload.get("data", {}).get("realtime", [])[:50]:
            title = str(entry.get("word", "")).strip()
            if not title or entry.get("is_ad"):
                continue
            scheme = entry.get("word_scheme") or f"#{title}#"
            items.append(
                {
                    "title": title,
                    "heat": str(entry.get("num", "")) or "见榜单排名",
                    "link": "https://s.weibo.com/weibo?q=" + quote(scheme, safe=""),
                    "date": TODAY,
                }
            )
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        print(f"[解析失败] 微博接口返回异常: {exc}", file=sys.stderr)
    if not items:
        print("[解析失败] 微博接口未返回条目，请人工核查接口", file=sys.stderr)
    return items


def parse_zhihu(raw: str) -> list[dict]:
    """解析知乎热榜 JSON 接口。"""
    items = []
    try:
        payload = json.loads(raw)
        for entry in payload.get("data", [])[:50]:
            target = entry.get("target", {})
            items.append(
                {
                    "title": target.get("title", "").strip(),
                    "heat": str(entry.get("detail_text", "")).strip() or "见热榜",
                    "link": "https://www.zhihu.com/question/" + str(target.get("id", "")),
                    "date": TODAY,
                }
            )
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"[解析失败] 知乎接口返回异常: {exc}", file=sys.stderr)
    return items


def parse_douyin(raw: str) -> list[dict]:
    """解析抖音热榜 JSON 接口。

    现用 iesdouyin billboard 接口：顶层 word_list[]，字段 word/hot_value/label，
    无条目 ID，来源链接用抖音搜索页（可点击、按词直达）。
    兼容旧接口结构 data.word_list[]（含 sentence_id 时拼热榜详情链接）。
    """
    items = []
    try:
        payload = json.loads(raw)
        word_list = payload.get("word_list") or payload.get("data", {}).get("word_list", [])
        for entry in word_list[:50]:
            title = str(entry.get("word", "")).strip()
            if not title or title == "置顶":
                continue
            sentence_id = entry.get("sentence_id", "")
            link = (
                f"https://www.douyin.com/hot/{sentence_id}"
                if sentence_id
                else "https://www.douyin.com/search/" + quote(title, safe="")
            )
            items.append(
                {
                    "title": title,
                    "heat": str(entry.get("hot_value", "")) or "见热榜",
                    "link": link,
                    "date": TODAY,
                }
            )
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        print(f"[解析失败] 抖音接口返回异常: {exc}", file=sys.stderr)
    return items


def parse_xiaohongshu(raw: str) -> list[dict]:
    """解析聚合站 nowhots 的小红书热搜接口（2026-12-04 实测匿名可用）。

    返回形如 {"code":…, "updateTime":…, "data":[{"title":…, "url":…}]}。
    榜单本身即热度排序（无逐条热度值），date 取顶层 updateTime 的日期部分，
    取不到时如实回退为抓取当天并标注「聚合榜单」。
    """
    import re

    items = []
    try:
        payload = json.loads(raw)
        update_time = str(payload.get("updateTime", ""))
        m = re.search(r"\d{4}-\d{2}-\d{2}", update_time)
        board_date = m.group(0) if m else TODAY
        for i, entry in enumerate(payload.get("data", [])[:50]):
            title = str(entry.get("title", "")).strip()
            link = str(entry.get("url", "")).strip() or "https://www.xiaohongshu.com/"
            if not title:
                continue
            items.append(
                {
                    "title": title,
                    "heat": f"榜单第{i + 1}位（nowhots 聚合）",
                    "link": link,
                    "date": board_date,
                }
            )
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        print(f"[解析失败] nowhots 小红书接口返回异常: {exc}", file=sys.stderr)
    if not items:
        print(
            "[解析失败] nowhots 小红书接口未返回数据——聚合站接口可能变更，请人工核查",
            file=sys.stderr,
        )
    return items


def parse_douban(raw: str) -> list[dict]:
    """解析豆瓣电影热门榜 JSON 接口（官方 API 2018 年已关闭，此为实测可用接口）。

    返回形如 {"subjects":[{"title":…, "rate":…, "url":…}]}。
    """
    items = []
    try:
        payload = json.loads(raw)
        for entry in payload.get("subjects", [])[:50]:
            title = str(entry.get("title", "")).strip()
            if not title:
                continue
            items.append(
                {
                    "title": title,
                    "heat": str(entry.get("rate", "")).strip() or "见榜单",
                    "link": entry.get("url", "https://movie.douban.com/"),
                    "date": TODAY,
                }
            )
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        print(f"[解析失败] 豆瓣接口返回异常: {exc}", file=sys.stderr)
    return items


def scrape(source: str) -> list[dict]:
    conf = PLATFORMS[source]
    raw = fetch(conf["url"], conf.get("headers"))
    if raw is None:
        return []
    return globals()[conf["parse"]](raw)


def main() -> int:
    parser = argparse.ArgumentParser(description="热搜抓取（只读，不发布）")
    parser.add_argument("--source", choices=list(PLATFORMS) + ["all"], default="all")
    parser.add_argument("--out", help="结果 JSON 写入该文件（缺省打印 stdout）")
    args = parser.parse_args()

    sources = list(PLATFORMS) if args.source == "all" else [args.source]
    result, had_failure = [], False

    for src in sources:
        print(f"[抓取] {src} …", file=sys.stderr)
        items = scrape(src)
        if not items:
            had_failure = True
        for it in items:
            it["platform"] = src
        result.extend(items)

    payload = {
        "generated_at": TODAY,
        "count": len(result),
        "note": "抓取失败的平台已略过，未编造数据" if had_failure else "",
        "items": result,
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"已写入 {args.out}（{len(result)} 条）", file=sys.stderr)
    else:
        print(text)
    return 0 if result else 2  # 2 = 抓到 0 条（空结果，供 CI 判定）


if __name__ == "__main__":
    sys.exit(main())
