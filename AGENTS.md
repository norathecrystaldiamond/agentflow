# <PROJECT_NAME> — Agent Instructions

Tool-agnostic instructions for any AI agent (Claude Code, Codex, Cursor, Aider, etc.) working in this repo. Claude Code reads `CLAUDE.md` which imports this file.

<!-- This file is a TEMPLATE. Replace <PLACEHOLDERS> and the Target Repos table with your project's values. -->

## Project Overview

播客内容工厂：围绕「持续抓取近期各大热点 → 选题 → 撰稿 → 审稿 → 试读」的内容流水线，通过 **OpenSpec**（选题规划）+ **`opsx-feature-core` dynamic workflow**（任务编排）组织生产。

### Target Repos

Edit this table to list your repos. `<scripts-repo>` / `<research-repo>` are placeholder names — add or remove rows as needed.

| Repo | Default branch | Stack | Purpose |
|------|----------------|-------|---------|
| `<scripts-repo>/` | `dev` | Markdown | 口播脚本库（选题案、成稿、shownotes） |
| `<research-repo>/` | `dev` | Markdown / JSON | 热点情报库（来源链接、发布日期、摘要） |

**Conventions used throughout this toolkit:**
- `$REPO_ROOT` — the workspace root that contains the specs repo and all target repos.
- `<specs-repo>` — the repo that holds `openspec/changes/`, `.claude/`, and agent definitions.
- `<scripts-repo>` / `<research-repo>` — placeholder names for your content repos.

If each target repo is its **own** `.git` repository nested inside `<specs-repo>/`, content lives in the target repos while `<specs-repo>/` tracks `openspec/changes/`, `.claude/`, and agent definitions. (If you instead use a single repo, treat `<specs-repo>` and your content repo as the same directory.)

Agents working in this repo should:
- Keep OpenSpec artifacts scoped to one of the target repos above.
- Run `git` commands from the **target repo**, then `cd` back to `<specs-repo>/`.

## Branching & Commit Conventions

- Feature branch from `dev`: `feature/<name>`, `fixbug/<name>`, or `refactor/<name>`
- Task branch per task (from feature branch, NOT dev): `agent/<short-desc>`
- One commit per task: `feat: <title>` (or `fix:`/`refactor:`/`docs:`/`chore:`)
- Task branches merge into the feature branch; the feature branch PRs into `dev`
- `<specs-repo>/` itself ALSO gets the feature branch (OpenSpec tasks.md ticks land there)

## 发布与推送政策（Push & Publish Policy）

- **严禁 AI 擅自动用外部网络执行未经授权的发布操作** —— 自动发帖、上传音频、调用平台发布 API、群发推送等一律禁止。网络访问仅限「抓取 / 检索 / 核实来源」。
- **所有产出（JSON 或 Markdown）必须包含时间戳和数据来源。** 无来源、无时间戳的产出视为不合格，退回重做。
- **NEVER push to remote without explicit user approval.** Commit locally, then wait.
- **ALWAYS run the TESTER agent（试读质检）before any push.** 试读必须通过（来源完整、日期完整、口语化达标）。
- `git push --force` 和 `git reset --hard origin/*` 只在用户明确要求时执行。
- 对播客平台 / 社交媒体的任何「发布」动作，都需用户明确批准后人工执行 —— 批准之前，内容只落在本地仓库。

## 产出落盘政策（Output Persistence Policy）

- **每条命令的最终产出必须同步落盘，禁止只留在对话里** —— 没写成文件 = 任务未完成。
- 目录分工：`research/` 存情报类（热点简报 `hotlist-<YYYYMMDD>.md`）；`output/` 存成稿类（选题案、大纲、逐字稿、审查报告、最终 JSON）；`runtime/` 存临时草稿（重写轮次的中间稿等）。
- 命名规范：`<阶段>-<slug>-<YYYYMMDD>.md`（slug 为选题短名）；JSON 成稿为 `podcast_draft_<slug>.json` —— 带日期/短名，天然不覆盖历史。
- 落盘文件头部必须带生成时间戳与数据来源（呼应上一节「无来源、无时间戳的产出视为不合格」）。

## Task Coordination — `opsx-feature-core`

Task coordination runs through the **`opsx-feature-core` dynamic workflow** (`.claude/workflows/opsx-feature-core.js`). It decomposes an OpenSpec 选题案 into in-memory, file-disjoint, dependency-ordered task *waves* and fans `outline-architect`（拆波次）、`script-writer` / `trends-scout`（写稿 / 核源）、4 审校员、试读质检 over them. There is **no task DB** to import to or pull from — the wave plan lives in memory for the duration of the run.

### Workflow

1. **Plan** — 大纲架构师（`outline-architect`）reads the OpenSpec 选题案 and decomposes it into file-disjoint, dependency-ordered task waves（一期节目的段落/任务波次）.
2. **Implement** — 撰稿人（`script-writer` 写逐字稿 / `trends-scout` 核来源情报）work the tasks in each wave; tasks within a wave are file-disjoint so they run in parallel.
3. **Review** — 审校员（事实核查、文风审校、敏感词审查、来源猎手）scan the implemented scripts.
4. **Verify / Critic / Test** — 3 视角对抗投票防误报、查漏员补抓高危问题、试读质检员 validates the work（来源链接可打开、日期完整、朗读顺口）.

### Rules

- ✅ OpenSpec `tasks.md` is the durable checklist; the wave plan is the live coordination layer for a run.
- ✅ Task descriptions must be **self-contained** so 撰稿人 can work a task without re-reading the full OpenSpec change.
- ✅ Keep tasks within a wave file-disjoint so they can run in parallel safely.
- ✅ 每次抓取热点必须给出**发布日期**，并附**来源链接** —— 没有日期的热点不算「近期热点」。
- ❌ Do NOT create separate markdown TODO lists or external trackers.

**Long-term memory:** a replacement memory system is being introduced (TBD).

## Content Principles

### 口语化文风
- 所有产出必须是**口语化**的：适合朗读，不能太书面。
- 短句优先，避免书面长句、术语堆砌；写完自检一遍「念出来顺不顺口」。
- 每次抓取热点必须给出发布日期；只追「近期」热点，过期热点明确标注日期后再用。

### 事实纪律
- 抓取的热点必须有**确凿来源**（附可点击链接）；绝不能编造新闻、引用或数据。
- 链接打不开、来源查无实据的热点一律弃用 —— 宁可少一条，不可假一条。
- 拿不准的信息标注「待核实」，不硬编成事实。

### 敏感词红线
- 不能碰敏感词：政治敏感、色情暴力等平台高危词，一律绕开或改写。
- 毒舌有底线：吐槽事件与现象，不进行人身攻击。

## Shell Safety

**ALWAYS use non-interactive flags** with file operations to avoid hanging on confirmation prompts. Shell commands like `cp`, `mv`, `rm` may be aliased to `-i` (interactive) mode on some systems, causing the agent shell to hang indefinitely waiting for y/n input.

```bash
# Force overwrite without prompting
cp -f source dest                # NOT: cp source dest
mv -f source dest                # NOT: mv source dest
rm -f file                       # NOT: rm file

# Recursive operations
rm -rf directory                 # NOT: rm -r directory
cp -rf source dest               # NOT: cp -r source dest
```

**Other commands that may prompt:**

```bash
ssh -o BatchMode=yes …           # fail instead of prompting
scp -o BatchMode=yes …
apt-get install -y …             # auto-yes
HOMEBREW_NO_AUTO_UPDATE=1 brew … # skip brew auto-update prompt
```

## OpenSpec

Planning artifacts live in `openspec/changes/<change-id>/`:
- `proposal.md` — 选题提案：这期聊什么、为什么值得聊
- `design.md` — 节目结构：分段、节奏、钩子设计
- `tasks.md` — checklist
- `specs/<capability>/spec.md` — delta requirements with `## ADDED/MODIFIED/REMOVED Requirements` and `#### Scenario:` blocks

CLI:

```bash
openspec list                       # Active changes
openspec show <change-id>           # Inspect
openspec validate <change-id>       # Check spec deltas
openspec archive <change-id> -y     # Archive when done (requires 试读通过 + user approval)
```

## Session Completion

**When ending a work session**, complete the steps below. Work is NOT complete until the user has explicitly approved the push and `git push` succeeds.

**Mandatory workflow:**

1. **Note follow-up work** — capture anything that needs further work in the OpenSpec change's `tasks.md` (or surface it to the user).
2. **Run quality gates** (if content changed) — 试读质检员、来源核查、敏感词扫描、文风检查. Do NOT skip.
3. **Update task status** — tick completed items in `tasks.md`; flag stuck items for the user.
4. **Ask the user before pushing** — per the 发布与推送政策 above, never auto-push. Once the user approves:
   ```bash
   git pull --rebase
   git push                    # push content branches
   git status                  # MUST show "up to date with origin"
   ```
5. **Clean up** — clear stashes, prune local task branches whose work has been merged, prune stale remote-tracking refs.
6. **Verify** — every touched repo (`<specs-repo>/` + each target repo) is in a clean state and the user has the PR/branch links they need.
7. **Hand off** — leave a short context summary for the next session (open PRs, blocked tasks, follow-up work).

**Critical rules:**
- Work is NOT complete until the user has approved the push AND `git push` succeeds.
- NEVER push without that explicit approval — leaving work local-only is acceptable; pushing without permission is not.
- 任何对外发布动作（播客平台、社交媒体）另行获得用户明确批准，绝不由 AI 擅自执行。
- If push fails, resolve and retry until it succeeds (or ask the user how to proceed).
