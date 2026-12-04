---
name: "Export JSON"
description: 打包输出——调用 script-json 技能，输出 output/podcast_draft_<slug>.json（六字段，含 media_assets）
category: Podcast
tags: [podcast, export, json, media-assets]
---

把本期成稿打包输出为 JSON。本命令**系统直接执行**（不委派 agent）。

**Input**: 本期成稿（标题、开场、逐字稿正文、来源清单），来自前面各步产出。

**Steps**

1. **调用 script-json 技能**，按其规范组装数据。

2. **写入 `output/podcast_draft_<slug>.json`**（slug = 本期选题短名，先确认 `output/` 目录存在，不存在则创建）。

3. JSON 必须包含以下字段：
   - `title` — 本期标题
   - `hook` — 开场钩子
   - `main_content` — 逐字稿正文（含 `[IMAGE@mm:ss]` 配图锚点）
   - `sources` — 数据来源列表（含链接与发布日期）
   - `todo_list` — 待办事项（含所有【请主理人核实】项）
   - `media_assets` — 多媒体素材数组（每条含 `timestamp` / `type` / `description` / `source_hint`，与正文锚点一一对应）

**Output**

```
output/podcast_draft_<slug>.json 已生成：
{
  "title": "...",
  "hook": "...",
  "main_content": "...",
  "sources": [...],
  "todo_list": [...],
  "media_assets": [
    { "timestamp": "03:15", "type": "image", "description": "…", "source_hint": "…" }
  ]
}
```

**Guardrails**
- 六个字段一个不能少
- 文件名必须带 slug（本期选题短名），多期并存不互相覆盖；禁止用固定的 `podcast_draft.json` 覆盖往期成稿
- `media_assets` 条目与 `main_content` 里的 `[IMAGE@mm:ss]` 锚点一一对应；孤儿锚点记入 `todo_list`
- `sources` 每条含链接与发布日期；没来源的不许硬塞
- `todo_list` 收拢全流程遗留的「待核实」「请主理人核实」项
- 只写本地文件，不做任何对外发布
