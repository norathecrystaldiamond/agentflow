# -*- coding: utf-8 -*-
"""组装 output/podcast_draft_bobai_gold_robbery.json（六字段 + generated_at）。
临时脚本：读取已定稿逐字稿，拼接 hook/sources/todo_list/media_assets 后导出。"""
import io
import json
import re

SRC = "/Users/biancahartleyyael/Documents/Trae-CN/agentflow-backup-20261204/output/podcast_script-bobai_gold_robbery-mystery-20261203.md"
OUT = "/Users/biancahartleyyael/Documents/Trae-CN/agentflow-backup-20261204/output/podcast_draft_bobai_gold_robbery.json"

text = io.open(SRC, encoding="utf-8").read()
main_content = text[text.index("## 开场"):].strip()

hook = (
    "【BGM起】【语速放慢】咱们先不急着进正题。我先给你一个画面。【停顿2秒】"
    "十二月的南方小镇，天黑得早。傍晚六点多，天色压成了墨蓝色。"
    "国道边，一家珠宝店，还亮着灯。【停顿1秒】"
    "然后，门开了。进来两个身影。四分钟后，他们离开。陈列柜里的首饰，被劫掠了。【停顿2秒】"
    "注意，我要说本案最反常的地方了。【语速放慢】全程——无一人受伤。"
    "警方通报里，白纸黑字：无人员伤亡。四分钟，一个人都没伤着。【停顿3秒】"
    "你细品，这是什么路数？"
)

sources = [
    {
        "title": "广西博白警方通报“一珠宝店发生抢劫案”：已抓获一名犯罪嫌疑人（央视网/光明网）",
        "link": "http://legal.gmw.cn/2026-12/03/content_39137434.htm",
        "date": "2026-12-03",
    },
    {
        "title": "广西警方通报“一人持长棍，一人戴头盔抢劫金店”（红星新闻/澎湃新闻）",
        "link": "https://m.thepaper.cn/newsDetail_forward_34608845",
        "date": "2026-12-02",
    },
    {
        "title": "广西博白县通报珠宝店抢劫案：已抓获一名嫌犯（都市现场/澎湃新闻）",
        "link": "https://m.thepaper.cn/newsDetail_forward_34607400",
        "date": "2026-12-02",
    },
    {
        "title": "两男子四分钟抢走柜台金饰，警方通报博白龙潭珠宝店劫案（映象网/大象新闻）",
        "link": "http://news.hnr.cn/djn/article/1/2128031710344847362",
        "date": "2026-12-02",
    },
]

todo_list = [
    "网传「被抢黄金两千多克」未获警方证实——发布前请再核对最新通报口径",
    "第二名嫌疑人是否到案需录制前核查最新进展（截至 2026-12-03 央视网口径仍为一人到案）",
    "案发时间口径落差（通报「18时20分许」vs 网传画面 18:22 进店）性质待核实——若警方后续有说明，请更新对应讲法",
    "配图素材使用前确认来源与版权：网传监控截图一律改用 AI 抽象示意图，不使用真实监控画面",
    "发布前请再做一轮平台敏感词扫描 + 人工终审（mystery 垂类强制项）",
]

media_assets = [
    {
        "timestamp": "00:40",
        "type": "image",
        "description": "阴暗系氛围图：南方小镇冬夜，国道边珠宝店暖光与墨蓝夜色冷暖对比，路灯一盏一盏",
        "source_hint": "AI 生成氛围图，不使用真实店面照片",
    },
    {
        "timestamp": "03:43",
        "type": "image",
        "description": "监控画面示意：抽象化黑白监控风格，白色连帽人形与头盔红衣人形剪影先后入店，时间码角标",
        "source_hint": "AI 生成抽象示意，不使用网传真实监控截图",
    },
    {
        "timestamp": "06:41",
        "type": "image",
        "description": "案发现场示意图：店铺平面线稿，标注首饰柜台位置与两个入店动线，非血腥",
        "source_hint": "自绘示意图（设计线稿）",
    },
    {
        "timestamp": "09:29",
        "type": "image",
        "description": "监控画面示意：头盔+红衣抽象剪影近景，高辨识度造型示意，无面部细节",
        "source_hint": "AI 生成抽象示意",
    },
    {
        "timestamp": "10:57",
        "type": "image",
        "description": "案发现场示意图：国道与沿街店铺位置关系线稿，标注人流方向与「最亮的店」",
        "source_hint": "自绘示意图（设计线稿）",
    },
    {
        "timestamp": "13:02",
        "type": "image",
        "description": "阴暗系氛围图：射灯下的空首饰柜台特写，陈列位空置，无血腥元素",
        "source_hint": "AI 生成氛围图",
    },
    {
        "timestamp": "15:18",
        "type": "image",
        "description": "阴暗系氛围图：夜色桌面卷宗与警灯微光意象，呼应官方通报",
        "source_hint": "AI 生成氛围图",
    },
    {
        "timestamp": "20:07",
        "type": "image",
        "description": "阴暗系氛围图：国道夜色收尾，路灯延伸向远方，留白收束",
        "source_hint": "AI 生成氛围图",
    },
]

draft = {
    "title": "四分钟劫案——广西博白金店被抢始末",
    "hook": hook,
    "main_content": main_content,
    "sources": sources,
    "todo_list": todo_list,
    "media_assets": media_assets,
    "generated_at": "2026-12-03 14:28:52 (Asia/Shanghai)",
}

with io.open(OUT, "w", encoding="utf-8") as f:
    json.dump(draft, f, ensure_ascii=False, indent=2)
    f.write("\n")

# --- 自检 ---
anchors = re.findall(r"\[IMAGE@(\d{2}:\d{2})\]", main_content)
assets = [m["timestamp"] for m in media_assets]
print("anchors :", anchors)
print("assets  :", assets)
print("match   :", anchors == assets)
pure = re.sub(r"【[^】]*】|\[IMAGE@\d{2}:\d{2}\]", "", main_content)
pure = re.sub(r"^[#>\-\s]*$", "", pure, flags=re.M)  # 去掉标题/引用/列表符号行
pure = re.sub(r"\s", "", pure)
print("pure chars (approx):", len(pure))
print("written:", OUT)
