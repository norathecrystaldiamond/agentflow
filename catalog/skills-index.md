# 技能总目录（Skills Index）

全仓技能、垂类预设、命令与脚本的索引。调用格式见各文件头部。

## 垂类预设包（profiles/）

8 大垂类，`/write-script <代号>` 时装载，规定人设 / 语气 / 强制时长字数 / 配图规则 / 红线区。

| 代号 | 文件 | 一句话用途 | 风险级别 |
|------|------|-----------|---------|
| girlstalk | [profile-girlstalk.md](../profiles/profile-girlstalk.md) | 闺蜜闲聊：共情拉满，15min / 3500-4000字 | 中 |
| career | [profile-career.md](../profiles/profile-career.md) | 硬核职场：逻辑+数据，25min / 6000-6500字 | 中 |
| entertainment | [profile-entertainment.md](../profiles/profile-entertainment.md) | 娱乐八卦：网感吃瓜，10min / 2500字 | 中 |
| finance | [profile-finance.md](../profiles/profile-finance.md) | 财经深度：客观中立，30min / 7500字，强制免责声明 | 高 |
| tech | [profile-tech.md](../profiles/profile-tech.md) | 科技前沿：极客比喻，20min / 5000字 | 低 |
| sports | [profile-sports.md](../profiles/profile-sports.md) | 体育热血：现场感，15min / 4000字 | 低 |
| politics | [profile-politics.md](../profiles/profile-politics.md) | 政治深度：中立时间线+结构锁，35min / 8500字 | 最高 |
| mystery | [profile-mystery.md](../profiles/profile-mystery.md) | 悬疑案件：氛围铺陈+无罪推定，25min / 6000字 | 高 |

## 技能（.trae/skills/）

| 技能 | 文件 | 一句话用途 |
|------|------|-----------|
| hook-generator | [SKILL.md](../.trae/skills/hook-generator/SKILL.md) | 黄金 15 秒开场白（3 套路，≤100字，必含「你/我们」） |
| podcast-format | [SKILL.md](../.trae/skills/podcast-format/SKILL.md) | 逐字稿排版规范（Markdown+录制提示标注） |
| script-json | [SKILL.md](../.trae/skills/script-json/SKILL.md) | 六字段打包规范（title/hook/main_content/sources/todo_list/media_assets） |
| web-scraper | [SKILL.md](../.trae/skills/web-scraper/SKILL.md) | 热点抓取（内置 WebSearch/WebFetch，带链接+日期） |

## 命令（.trae/commands/）

| 命令 | 一句话用途 |
|------|-----------|
| /scan-hot | 热点扫描入口 |
| /pick-topic | 选题（调 topic-curator） |
| /write-outline | 大纲（调 outline-architect） |
| /write-script | 逐字稿（调 script-writer，按 profile 控字数/配图/送审） |
| /fact-check | 事实核查 |
| /export-json | 六字段打包输出 output/podcast_draft_<slug>.json |

## 脚本（scripts/）

| 脚本 | 一句话用途 |
|------|-----------|
| [scraper.py](../scripts/scraper.py) | 独立热搜抓取脚本（人工/CI 直跑微博、知乎、抖音、小红书、豆瓣热榜，输出同格式 JSON；小红书经聚合站 nowhots 获取（二手热度）、豆瓣为电影热门榜） |

## 其他目录

| 路径 | 用途 |
|------|------|
| scenarios/ | 垂类参考范文（如 [scenario-girlstalk-sample.md](../scenarios/scenario-girlstalk-sample.md)） |
| sources/ | 嘉宾库等信源模板（如 [guest-pool.md](../sources/guest-pool.md)） |
| research/ | 情报类落盘：热点简报 `hotlist-<YYYYMMDD>.md` |
| output/ | 成稿类落盘：`<阶段>-<slug>-<YYYYMMDD>.md`（选题/大纲/逐字稿/审查报告）与 `podcast_draft_<slug>.json` |
| runtime/ | 临时草稿与运行时产物——中间稿也按 `<阶段>-<slug>-<YYYYMMDD>` 命名规则存放（可加轮次后缀），避免与 output/ 成稿冲突 |

## 新增垂类的标准动作

1. `profiles/profile-<name>.md` — 按统一骨架（人设/语气/时长字数/配图/红线区）
2. 本目录表格加一行
3. （可选）`scenarios/scenario-<name>-sample.md` 参考范文
