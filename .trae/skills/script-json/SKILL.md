---
name: script-json
description: 结构化草稿输出规范。打包最终成稿为 output/podcast_draft_<slug>.json 时使用。必含六个字段：title、hook、main_content、sources（引用链接数组）、todo_list（待人工确认问题数组）、media_assets（多媒体素材数组）。
---

# Script JSON — 结构化草稿输出

最终打包输出的数据格式说明书——纯格式规范，无执行代码。执行 `/export-json` 或任何「打包成稿」动作时激活本技能。

## When to Use

- 执行 `/export-json` 命令
- 任何「打包成稿」动作——逐字稿定稿后落地为 JSON

## Output Path

`output/podcast_draft_<slug>.json`（slug = 本期选题短名；目录不存在则先创建 `output/`）。**禁止用固定文件名 `podcast_draft.json`**——多期并存会互相覆盖。

## Required Fields（六字段缺一不可）

| 字段 | 类型 | 说明 |
|------|------|------|
| `title` | string | 本期标题 |
| `hook` | string | 开场白（黄金 15 秒，含录制提示标注） |
| `main_content` | string | 逐字稿正文（Markdown，含【BGM起】等录制提示，含 `[IMAGE@mm:ss]` 配图锚点） |
| `sources` | array | 引用链接数组——每条含 `{"title":…, "link":…, "date":…}`，**没来源的不许硬塞** |
| `todo_list` | array | 待人工确认问题数组——收拢全流程的【请主理人核实】/「待核实」项 |
| `media_assets` | array | 多媒体素材数组——每条配图/视频/音频占位，与正文锚点一一对应 |

## media_assets 字段规范

写稿时（`/write-script` 已按垂类预设埋好 `[IMAGE@mm:ss]` 锚点）在合适位置规划配图，每条素材字段：

| 子字段 | 类型 | 说明 |
|--------|------|------|
| `timestamp` | string | 出现时间点（`mm:ss`，与 main_content 中的 `[IMAGE@mm:ss]` 锚点一一对应） |
| `type` | string | `image` / `video` / `audio`（当前以 `image` 为主） |
| `description` | string | 图片内容描述（按垂类预设的配图规则写，如「一张 DeepSeek 跑分对比图」） |
| `source_hint` | string | 找图建议（如「建议从 AA 榜单截图」；版权不明时标「需确认版权」） |

## Example Structure

```json
{
  "title": "本期标题",
  "hook": "【BGM起】你有没有想过……（≤100字，含'你'或'我们'）",
  "main_content": "## 段落一\n\n【语速加快】…… [IMAGE@03:15]\n\n【停顿2秒】……",
  "sources": [
    { "title": "来源标题", "link": "https://…", "date": "2026-12-03" }
  ],
  "todo_list": [
    "论点2的案例数据无来源，请主理人核实"
  ],
  "media_assets": [
    {
      "timestamp": "03:15",
      "type": "image",
      "description": "此处插入一张 DeepSeek 跑分图",
      "source_hint": "建议从 AA 榜单截图"
    }
  ]
}
```

## Rules

- 六字段一个不能少；空值用 `[]` / `""`，不许删字段
- `media_assets` 与 `main_content` 的 `[IMAGE@mm:ss]` 锚点**互相呼应**：锚点必须有对应素材条目，素材条目必须有锚点；孤儿锚点（有锚点无素材）记入 `todo_list`
- 配图遵循本期所用垂类预设（`profiles/profile-<name>.md`）的配图规则——政治题材只用官方发布图，悬疑题材现场图必须非血腥
- `sources` 每条必须带链接与发布日期
- `todo_list` 必须收拢全流程所有「待人工确认」项——漏一项就是漏一个雷；字数不达标、高危送审未过等 `/write-script` 环节的问题项也要收进来
- 只写本地文件，**不做任何对外发布**

## Integration

Pair with:
- `/export-json` 命令——打包流程入口
- `/write-script` 命令——正文中 `[IMAGE@mm:ss]` 锚点的生产环节，锚点时间按 240–270 字/分钟折算
- `/fact-check` 命令——产出的红标项全部收进 `todo_list`
- `podcast-format` skill——正文与开场白的格式源头
- `profiles/` 垂类预设包——配图规则与红线区的定义源头
