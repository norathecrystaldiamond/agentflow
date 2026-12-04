# agentflow

一个开源工具包，用于构建基于 Claude Code 的自主多智能体开发工作流。

**agentflow** 为你的 AI 智能体提供结构、记忆和纪律 —— 把 Claude Code 变成一支专业化的工人团队，自主地 **规划 → 实现 → 评审 → 测试 → 发布** 功能。

> 本仓库是一个**模板**。你把它复制到自己的项目中并填入几个占位符即可。这里没有任何内容绑定到特定产品 —— `<PROJECT_NAME>`、`<specs-repo>`、`<backend-repo>`、`<frontend-repo>` 和 `$REPO_ROOT` 都是需要你替换成自己值的占位符。

---

## 目录

- [工作原理](#工作原理)
- [前置条件](#前置条件)
- [安装](#安装)
- [配置](#配置)
- [日常使用](#日常使用)
- [命令参考](#命令参考)
- [智能体参考](#智能体参考)
- [技能](#技能)
- [约定](#约定)
- [仓库结构](#仓库结构)
- [常见问题](#常见问题)

---

## 工作原理

agentflow 将 **OpenSpec**（结构化规划）与 **Claude Code**（子智能体 + 动态工作流）配对使用。一个功能请求流经固定的流水线；缓慢的多智能体中间环节作为一个后台工作流运行，称为 **`opsx-feature-core`**。

```
用户请求
     ↓
  @ba ........................ 提问、编写 OpenSpec 规格          （交互式）
     ↓
  @devops .................... 从 `dev` 创建功能分支              （交互式）
     ↓
  opsx-feature-core 工作流 . Plan → Implement → Review →
                               Verify → Critic → Test          （并行、后台）
     ↓
  门禁：无阻塞性发现 且 测试通过？
     │ 否  → 呈现发现 → 重新运行 / 定向修复（最多 3 轮）
    是
     ↓
  用户批准推送 → @devops 创建 PR(s) → `dev`                       （交互式）
     ↓
  报告
```

该工作流把一个变更拆解为**文件互不重叠、按依赖排序的任务波次（waves）**，并把 DEV / 评审 / 测试智能体派发到这些任务上。任务在内存中传递 —— 关键路径上**没有外部任务数据库**。

---

## 前置条件

- **[Claude Code](https://claude.ai/claude-code)** —— 本工具包运行的 CLI。
- **[OpenSpec](https://github.com/fission-ai/openspec)** —— `openspec` CLI（BA 和各命令会用到）。
- **Git** —— 每个目标仓库应有一个长期维护的集成分支，名为 **`dev`**（流水线从 `dev` 拉分支并 PR 回 `dev`）。如果你用的是 `main`，请在 `AGENTS.md`/智能体中改名。
- *（可选）* **Node.js** —— 仅当你想在本地对 `opsx-feature-core.js` 工作流做 lint/运行时才需要。

---

## 安装

```bash
# 1. 克隆 agentflow
git clone https://github.com/VoVuongThanhDat/agentflow.git

# 2. 把工具包复制到你的项目中
cp -r agentflow/.claude       /path/to/your-project/.claude
cp    agentflow/CLAUDE.md      /path/to/your-project/CLAUDE.md
cp    agentflow/AGENTS.md      /path/to/your-project/AGENTS.md
```

`.claude/` 包含智能体、命令、技能和工作流。`CLAUDE.md`（Claude Code 用）会导入 `AGENTS.md`（工具无关版），所以两个文件都应放在你的项目根目录下。

---

## 配置

打开 `CLAUDE.md` 和 `AGENTS.md`，替换其中的占位符：

| 占位符 | 替换为 |
|--------|--------|
| `<PROJECT_NAME>` | 你的项目名称 |
| `$REPO_ROOT` | 包含规格仓库和所有目标仓库的工作区根目录 |
| `<specs-repo>` | 存放 `openspec/`、`.claude/` 和智能体定义的仓库 |
| `<backend-repo>` / `<frontend-repo>` | 你实际的代码仓库名称 |

然后编辑 `AGENTS.md` 中的 **Target Repos**（目标仓库）表 —— 智能体可能触及的每个仓库添加一行：

```markdown
| Repo | Default branch | Stack | Purpose |
|------|----------------|-------|---------|
| `your-api/`  | `dev` | Python / FastAPI | 后端服务 |
| `your-web/`  | `dev` | React + Vite     | 前端应用 |
```

> **单仓库？** 把 `<specs-repo>` 和你的代码仓库视为同一个目录即可 —— 智能体同样支持单仓库布局。

---

## 日常使用

主入口只有一个命令：

```
/opsx:feature
```

被提示时描述你想要构建的东西，流水线便会端到端运行：

1. **BA（交互式）** —— 提出 2~3 轮问题，阅读你的代码库，并在 `openspec/changes/<change-id>/` 下编写 `proposal.md`、`design.md`、`tasks.md`。
2. **DEVOPS** —— 在每个目标仓库**以及** `<specs-repo>` 中，从 `dev` 创建功能分支（`feature/…` / `fixbug/…` / `refactor/…`）。
3. **`opsx-feature-core` 工作流（后台）** ——
   - **Plan（规划）**：`dev-lead` 把变更拆分为文件互不重叠的任务波次。
   - **Implement（实现）**：`dev-be` / `dev-fe` 按波次并行处理任务，在分支上提交（不推送）。
   - **Review（评审）**：`python-reviewer`、`typescript-reviewer`、`security-reviewer`、`silent-failure-hunter` 并行审查 diff。
   - **Verify（验证）**：每个 CRITICAL/HIGH 级别的发现由 3 个视角进行裁决；仅 ≥2/3 投票通过才保留。
   - **Critic（批判）**：一名完备性批判者捕捉评审员遗漏的问题。
   - **Test（测试）**：`tester` 补写缺失的单元测试并运行完整测试套件。
4. **门禁** —— 只有在**没有阻塞性发现且测试全部通过**时才继续。否则呈现发现并重新运行 / 定向修复（最多 3 轮，之后上报给你）。
5. **推送（交互式）** —— 绝不自动进行。在你批准后，DEVOPS 推送分支并为每个仓库创建一个 PR 合入 `dev`。
6. **报告** —— 波次、发现、测试和 PR 链接的汇总。合并后运行 `/opsx:archive <change-id>`。

### 只想要规格文档？

```
/opsx:propose add user authentication
```

只创建 OpenSpec 变更及其产物，不做实现。之后用 `/opsx:feature` 实现（BA 会接续已有的变更）。

### 只想思考，不想动手写？

```
/opsx:explore should we use postgres or sqlite here?
```

一个只读的思考伙伴 —— 调研代码库、记录想法，但绝不写代码。

---

## 命令参考

### 编排（`opsx`）

| 命令 | 用途 |
|------|------|
| `/opsx:feature` | 完整流水线：BA → 分支 → 工作流 → 门禁 → 推送 |
| `/opsx:propose` | 仅创建 OpenSpec 变更及产物（不做实现） |
| `/opsx:explore` | 只读思考模式 —— 调研、澄清、记录想法 |
| `/opsx:status`  | 展示某个变更的进度（或所有变更的概览） |
| `/opsx:archive` | 变更合并完成后归档 |

### 设计与质量（单一用途）

17 个聚焦命令，用于打磨现有的 UI/代码 —— 可对文件、组件或选区运行：

`/polish` · `/harden` · `/audit` · `/critique` · `/simplify` · `/optimize` · `/normalize` · `/extract` · `/clarify` · `/onboard` · `/animate` · `/delight` · `/bolder` · `/quieter` · `/colorize` · `/adapt` · `/teach-impeccable`

---

## 智能体参考

定义在 `.claude/agents/` 中。流水线自动运行**核心**智能体；**手动**智能体用于流水线之外的一次性调用。

### 核心智能体（在 `/opsx:feature` 中自动运行）

| 智能体 | 角色 | 模型 |
|--------|------|------|
| `ba` | 收集需求、编写 OpenSpec 规格 | Opus |
| `dev-lead` | 把变更拆解为文件互不重叠的任务波次 | Sonnet |
| `dev-be` | 实现后端任务（Python/FastAPI） | Sonnet |
| `dev-fe` | 实现前端任务（React/Vite） | Sonnet |
| `python-reviewer` | Python 代码评审 | Sonnet |
| `typescript-reviewer` | TS/React 代码评审 | Sonnet |
| `security-reviewer` | OWASP Top 10、密钥泄露 | Sonnet |
| `silent-failure-hunter` | 被吞掉的报错、空 catch 块 | Sonnet |
| `tester` | 验证 + 补写缺失测试 | Sonnet |

### 仅手动调用

| 智能体 | 角色 |
|--------|------|
| `devops` | Git 生命周期 —— 分支、提交、PR |
| `build-error-resolver` | 修复构建/类型错误 |
| `code-explorer` | 追踪代码库中的执行路径 |
| `researcher` | 网络调研（库、UX、竞品） |

直接调用任意智能体：

```
@ba analyze this feature idea
@dev-be work on the backend tasks
@security-reviewer scan the auth flow in <backend-repo>
@code-explorer trace the checkout flow
```

> 不要手动启动那些已在 `/opsx:feature` 中运行的变更所对应的核心智能体 —— 工作流已经在编排它们了，重复运行只会浪费工作量。

---

## 技能

`.claude/skills/` 中的 48 个行为技能改变的是智能体**如何工作**，而非**做什么**。每个智能体通过自己的 frontmatter 加载与其角色相关的技能。分类如下：

- **工程纪律** —— `test-driven-development`、`tdd-workflow`、`systematic-debugging`、`verification-before-completion`、`verification-loop`、`safety-guard`、`coding-standards`
- **后端** —— `python-patterns`、`backend-patterns`、`fastapi-templates`、`postgres-patterns`、`docker-patterns`、`api-design-principles`、`python-testing-patterns`、`python-performance-optimization`
- **前端与设计** —— `frontend-patterns`、`vercel-react-best-practices`、`web-design-guidelines`、`minimalist-ui`、`design-taste-frontend`、`redesign-existing-projects`
- **规划与工作流** —— `brainstorming`、`writing-plans`、`executing-plans`、`dispatching-parallel-agents`、`subagent-driven-development`、`using-git-worktrees`、`council`、`search-first`
- **评审与安全** —— `requesting-code-review`、`receiving-code-review`、`security-review`
- **OpenSpec** —— `openspec-propose`、`openspec-apply-change`、`openspec-explore`、`openspec-archive-change`
- **元技能** —— `writing-skills`、`using-superpowers`、`full-output-enforcement`、`context-budget`、`strategic-compact`、`agent-introspection-debugging`、`git-workflow` 等

---

## 约定

这些约定由各智能体和 `AGENTS.md` 强制执行：

- **分支** —— 从 `dev` 拉功能分支：`feature/<name>`、`fixbug/<name>` 或 `refactor/<name>`。每个任务再从功能分支拉任务分支：`agent/<task-id>-<short-desc>`。
- **提交** —— 每个任务一次提交，遵循约定式提交：`feat: <title> [<task-id>]`（或 `fix:` / `refactor:` / `docs:` / `chore:`）。
- **规格仓库同样要有分支** —— `<specs-repo>` 也建同样的功能分支，这样 OpenSpec 的勾选提交就能随同一个 PR 发布。
- **推送策略** —— **未经用户明确批准，绝不推送。** TESTER（工作流的门禁）必须先通过。
- **外科手术式修改** —— 智能体只改任务要求的内容；发现无关的死代码会主动上报而不是删除。

---

## 仓库结构

```
.claude/
├── agents/         # 13 个智能体定义（核心 + 手动）
├── commands/
│   ├── opsx/       # feature, propose, explore, status, archive
│   └── *.md        # 17 个设计/质量命令
├── skills/         # 48 个行为技能（每个含一个 SKILL.md）
└── workflows/
    └── opsx-feature-core.js   # 实现核心的动态工作流
CLAUDE.md           # Claude Code 编排（导入 AGENTS.md）
AGENTS.md           # 工具无关的智能体指令 + Target Repos 表
```

---

## 常见问题

**我需要 Beads / 任务跟踪系统吗？** 不需要。早期版本用过 Beads；当前流程在 `opsx-feature-core` 工作流内部以内存方式协调任务。持久化记录是 OpenSpec 的 `tasks.md`。

**能在单仓库上使用吗？** 能 —— 把 `<specs-repo>` 和你的代码仓库视为同一个目录即可。智能体同时支持单仓库和多仓库布局。

**它会自己推送或开 PR 吗？** 不会。推送和创建 PR 始终需要你的明确批准。

**怎么把集成分支从 `dev` 改成别的？** 更新 **Target Repos** 表以及 `AGENTS.md` / `devops` 和 `dev-*` 智能体中的分支引用。

---

## 构建所依赖

- [OpenSpec](https://github.com/fission-ai/openspec) —— 结构化变更管理
- [Superpowers](https://skills.sh/obra/superpowers) —— Claude Code 的行为技能
- [Claude Code](https://claude.ai/claude-code) —— Anthropic 的 Claude 命令行工具

## 许可证

MIT
