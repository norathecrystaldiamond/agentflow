export const meta = {
  name: 'opsx-feature-core',
  description:
    'OpenSpec 选题案 -> in-memory task plan -> parallel 撰稿 waves -> fan-out 审校 + adversarial verify -> 试读质检. ' +
    'Replaces the slow 任务库中转 round-trip with in-workflow task passing.',
  phases: [
    { title: 'Plan', detail: 'decompose the OpenSpec 选题案 into file-disjoint, dependency-ordered task waves' },
    { title: 'Implement', detail: 'parallel script-writer / trends-scout per wave (sequential across waves)' },
    { title: 'Review', detail: '4 审校员（事实核查 / 文风审校 / 敏感词审查 / 来源猎手）fan out over the diff' },
    { title: 'Verify', detail: '3 perspective lenses vote on each CRITICAL/HIGH finding (cheap model)' },
    { title: 'Critic', detail: 'completeness critic finds HIGH/CRITICAL issues the 审校员 missed' },
    { title: 'Test', detail: 'TESTER 试读质检：来源链接可打开、日期完整、朗读顺口' },
  ],
}

// ─────────────────────────────────────────────────────────────────────────────
// SCOPE / CONTRACT
//
// This workflow automates the *core* of /opsx:feature — everything between
// "选题案 exists" and "ready to push". The two interactive ends stay OUTSIDE it
// (a workflow cannot pause to ask the user):
//   • BEFORE: topic-curator gathers 热点简报 + writes the OpenSpec 选题案, and
//             the feature branch is created in each target repo.
//   • AFTER : the user approves the push; 任何对外发布动作须用户人工执行（严禁 AI 擅自发布）.
//
// 任务库 is OFF the critical path: instead of a 大纲架构师 importing tasks to a
// task DB and 撰稿人 agents pulling them back out (slow), the Plan agent emits the
// task list as structured output and the workflow fans 撰稿人 agents over it
// directly. The workflow RETURNS the task summary so the main session can record
// it to OpenSpec tasks.md afterwards (optional, for cross-session memory) —
// without that DB round-trip blocking the production.
//
// args = {
//   changeId: string   // OpenSpec change dir name under openspec/changes/<changeId>/
//   base?:    string   // base branch for the review diff (default 'dev')
// }
// Precondition: the feature branch already exists and is checked out in each
// target sub-repo.
// ─────────────────────────────────────────────────────────────────────────────

const CHANGE = args && args.changeId
const BASE = (args && args.base) || 'dev'

const PLAN_SCHEMA = {
  type: 'object', additionalProperties: false,
  properties: {
    waves: {
      type: 'array',
      description: 'Ordered waves. Tasks within a wave touch DISJOINT files (safe to run in parallel). Dependent tasks go in a later wave.',
      items: {
        type: 'object', additionalProperties: false,
        properties: {
          tasks: {
            type: 'array',
            items: {
              type: 'object', additionalProperties: false,
              properties: {
                id: { type: 'string' },
                title: { type: 'string' },
                description: { type: 'string' },
                repo: { type: 'string' },                 // e.g. <scripts-repo>
                layer: { type: 'string', enum: ['script', 'research'] },
                files: { type: 'array', items: { type: 'string' } },
                commit: { type: 'string' },               // conventional commit message
              },
              required: ['id', 'title', 'description', 'repo', 'layer', 'files', 'commit'],
            },
          },
        },
        required: ['tasks'],
      },
    },
  },
  required: ['waves'],
}

const TASK_RESULT_SCHEMA = {
  type: 'object', additionalProperties: false,
  properties: {
    taskId: { type: 'string' },
    filesChanged: { type: 'array', items: { type: 'string' } },
    committed: { type: 'boolean' },
    lintClean: { type: 'boolean' },
    notes: { type: 'string' },
  },
  required: ['taskId', 'filesChanged', 'committed', 'lintClean', 'notes'],
}

const FINDING_SCHEMA = {
  type: 'object', additionalProperties: false,
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object', additionalProperties: false,
        properties: {
          severity: { type: 'string', enum: ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] },
          reviewer: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'number' },
          issue: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'reviewer', 'file', 'issue', 'fix'],
      },
    },
    verdict: { type: 'string', enum: ['APPROVE', 'WARNING', 'BLOCK'] },
  },
  required: ['findings', 'verdict'],
}

const VERDICT_SCHEMA = {
  type: 'object', additionalProperties: false,
  properties: { real: { type: 'boolean' }, reasoning: { type: 'string' } },
  required: ['real', 'reasoning'],
}

const TEST_SCHEMA = {
  type: 'object', additionalProperties: false,
  properties: {
    passed: { type: 'boolean' },
    testsAdded: { type: 'number' },
    failures: { type: 'array', items: { type: 'string' } },
    notes: { type: 'string' },
  },
  required: ['passed', 'testsAdded', 'failures', 'notes'],
}

if (!CHANGE) {
  log('⚠️ No args.changeId provided — pass { changeId: "<openspec-change-dir>" }. Aborting plan.')
}

// ── Phase 1: PLAN (replaces 大纲架构师 + 任务库 import) ───────────────────────
phase('Plan')
const plan = await agent(
  `You are the 大纲架构师（outline architect）. The OpenSpec change at \`openspec/changes/${CHANGE}/tasks.md\` ALREADY contains the full, concrete, file-disjoint, dependency-ordered task list — each task already names its target repo, the exact files it touches, and acceptance criteria. ` +
  `Read ONLY tasks.md (and design.md if you must resolve a file path). Your single job is to GROUP those existing tasks into ORDERED WAVES.\n\n` +
  `CRITICAL: Do NOT re-derive or invent tasks, and do NOT explore/grep/read the 内容仓库 — that analysis is already baked into tasks.md. Be fast; output the grouping directly.\n\n` +
  `Wave rules:\n` +
  `- Tasks WITHIN a wave MUST touch DISJOINT files so they can run in parallel without conflicting.\n` +
  `- A task that depends on another task's output goes in a LATER wave.\n` +
  `- Label each task layer 'script'（口播脚本库 <scripts-repo>）or 'research'（热点情报库 <research-repo>） ` +
  `and set its target repo + the exact files it will touch (copy from tasks.md) + a conventional commit message ` +
  `("feat:/fix:/refactor: <title> [<id>]").\n` +
  `Do NOT write anything to any task DB. Return the wave plan as structured output only.`,
  { agentType: 'outline-architect', phase: 'Plan', schema: PLAN_SCHEMA, label: `plan:${CHANGE}` },
)

const waves = (plan && plan.waves) || []
log(`Plan: ${waves.length} wave(s), ${waves.reduce((n, w) => n + (w.tasks || []).length, 0)} task(s)`)

// ── Phase 2: IMPLEMENT (waves sequential; tasks parallel within a wave) ──────
phase('Implement')
const implemented = []
for (let w = 0; w < waves.length; w++) {
  const tasks = waves[w].tasks || []
  const res = await parallel(
    tasks.map((t) => () =>
      agent(
        `Implement THIS 写稿 task directly. Do NOT use any task DB — the task is given here.\n\n` +
        `Task ${t.id}: ${t.title}\n${t.description}\n\n` +
        `Repo: ${t.repo}. Edit ONLY these files: ${(t.files || []).join(', ') || '(determine from the task)'}.\n` +
        `Follow the repo conventions (口语化文风 — 单句不超过 25 字；来源必带链接与发布日期； ` +
        `敏感词一律绕开； surgical changes only). After editing, run 稿件自检（念一遍顺口）for the repo and ` +
        `commit on the CURRENT branch with: "${t.commit}". Report what you changed.`,
        { agentType: t.layer === 'script' ? 'script-writer' : 'trends-scout', phase: 'Implement', label: t.id, schema: TASK_RESULT_SCHEMA },
      ),
    ),
  )
  implemented.push(...res.filter(Boolean))
  log(`Wave ${w + 1}/${waves.length} done: ${res.filter(Boolean).length}/${tasks.length} tasks`)
}

// ── Phase 3+4: REVIEW -> VERIFY (pipeline — each 审校员's CRITICAL/HIGH
//    findings are adversarially refuted as soon as THAT 审校员 finishes; no
//    barrier waiting for the slowest 审校员. Per-agent `phase` opts only (no
//    global phase() — the Review/Verify groups interleave, so a global phase()
//    call would race). 审校员 are scoped to the touched repos + files. ──────
const touchedRepos = [...new Set(waves.flatMap((w) => w.tasks || []).map((t) => t.repo).filter(Boolean))]
const changedFiles = [...new Set(implemented.flatMap((t) => t.filesChanged || []))]
const fileHint = changedFiles.length
  ? `Changed files: ${changedFiles.slice(0, 40).join(', ')}${changedFiles.length > 40 ? ' …' : ''}.`
  : ''

// Multi-perspective adversarial verify: 3 independent lenses vote on a finding;
// it counts as REAL only if >= 2/3 lenses confirm it. Diverse lenses catch
// failure modes that 3 identical refuters would miss. Cheap model (haiku).
const LENSES = [
  { key: 'correctness', q: 'Is the finding 事实准确 — does the real 稿件/来源 actually say what the claim says?' },
  { key: 'impact', q: 'Is this genuinely 有害 in practice（编造新闻 / 无来源数据 / 敏感词 / 事实硬伤 — not theoretical or merely cosmetic）?' },
  { key: 'refute', q: 'Try your HARDEST to prove it is a FALSE POSITIVE. After doing so, is it still real?' },
]
const verifyFinding = (f, who) =>
  parallel(
    LENSES.map((L) => () =>
      agent(
        `Adversarial verify — ${L.key} lens — of a ${who} 审校 finding.\n` +
        `File ${f.file}${f.line ? ':' + f.line : ''}. Claim: "${f.issue}". Proposed fix: "${f.fix}".\n` +
        `${L.q}\nReturn real=true ONLY if, under THIS lens, the issue is real and worth fixing; default real=false if unsure.`,
        { phase: 'Verify', model: 'haiku', schema: VERDICT_SCHEMA, label: `verify:${L.key}:${f.file}` },
      ).then((v) => !!(v && v.real)),
    ),
  ).then((votes) => ({ finding: f, real: votes.filter(Boolean).length >= 2 }))

const REVIEWERS = [
  { type: 'topic-curator', label: 'fact-check' },
  { type: 'script-writer', label: 'style' },
  { type: 'compliance-officer', label: 'sensitive-words' },
  { type: 'trends-scout', label: 'source-hunter' },
]

const reviewed = (await pipeline(
  REVIEWERS,
  // Stage 1 — review the diff
  (r) =>
    agent(
      `Review the committed 稿件 changes on the current branch vs ${BASE} in repos: ${touchedRepos.join(', ') || '(all touched)'} ` +
      `(use \`git diff ${BASE}...HEAD\` in each). ${fileHint} ` +
      `审校红线：编造新闻、无来源/无日期、敏感词、书面长句 — Report findings with severity CRITICAL/HIGH/MEDIUM/LOW — precise: file + line + concrete fix.`,
      { agentType: r.type, phase: 'Review', label: r.label, schema: FINDING_SCHEMA },
    ),
  // Stage 2 — adversarially verify this 审校员's CRITICAL/HIGH findings
  (review, r) => {
    const hi = (review.findings || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'HIGH')
    return parallel(
      hi.map((f) => () => verifyFinding(f, r.label)),
    ).then((verdicts) => ({
      reviewer: r.label,
      verifiedHigh: verdicts.filter(Boolean).filter((x) => x.real).map((x) => x.finding),
      otherFindings: (review.findings || []).filter((f) => f.severity === 'MEDIUM' || f.severity === 'LOW'),
    }))
  },
)).filter(Boolean)

const verified = reviewed.flatMap((r) => r.verifiedHigh || [])
const otherFindings = reviewed.flatMap((r) => r.otherFindings || [])

// ── Phase 5: COMPLETENESS CRITIC (catch HIGH/CRITICAL the 审校员 missed) ─────
phase('Critic')
const alreadyFound = verified.map((f) => `${f.file}: ${f.issue}`)
const critic = await agent(
  `You are a completeness critic. The 审校员 may have MISSED issues. Inspect the diff ` +
  `(\`git diff ${BASE}...HEAD\` in repos: ${touchedRepos.join(', ') || '(touched)'}) and look specifically for ` +
  `HIGH/CRITICAL gaps 审校员 commonly miss: 来源链接缺失或打不开、发布日期缺失、无来源硬塞的数据与引用、敏感词漏检、 ` +
  `超 25 字的书面长句、编造新闻或编造引用的痕迹、产出缺时间戳与数据来源、录制提示（【BGM起】等）缺失. Report ONLY genuinely NEW CRITICAL/HIGH ` +
  `issues that are NOT already in this list:\n${JSON.stringify(alreadyFound)}`,
  { phase: 'Critic', schema: FINDING_SCHEMA, label: 'completeness-critic' },
)
const criticHigh = ((critic && critic.findings) || []).filter((f) => f.severity === 'CRITICAL' || f.severity === 'HIGH')
const criticVerified = (await parallel(criticHigh.map((f) => () => verifyFinding(f, 'critic'))))
  .filter(Boolean).filter((x) => x.real).map((x) => x.finding)
const allVerified = [...verified, ...criticVerified]

// ── Phase 6: TEST (TESTER 试读质检 — 来源核验 + 全稿试读) ──────────────────────
phase('Test')
const test = await agent(
  `You are 试读质检员（TESTER）. Validate the implemented 稿件 tasks on the current branch. 核验每个 touched repo 的成稿： ` +
  `来源链接逐个打开核验、发布日期逐条核对、朗读顺口（口语化达标）。再对每个 touched repo 跑 FULL 试读检查。 ` +
  `Report pass/fail, how many 检查项 you added, and any failures verbatim.`,
  { agentType: 'topic-curator', phase: 'Test', schema: TEST_SCHEMA, label: 'tester' },
)

// ── Result → main session decides push (interactive) + optional tasks.md record ─
const blocking = allVerified.length
const testPassed = !!(test && test.passed)
return {
  change: CHANGE,
  base: BASE,
  waves: waves.length,
  tasksPlanned: waves.reduce((n, w) => n + (w.tasks || []).length, 0),
  tasksImplemented: implemented.length,
  filesChanged: changedFiles,
  blockingFindings: allVerified,                            // CRITICAL/HIGH (审校员 + critic) surviving >=2/3 lens vote
  criticAdded: criticVerified.length,                       // extra HIGH/CRITICAL the completeness critic caught
  otherFindings,                                            // MEDIUM/LOW (not adversarially verified)
  test,
  // The main session uses this to decide: if true, ask the user to approve the push;
  // otherwise surface blockingFindings / test failures to fix first.
  readyToPush: blocking === 0 && testPassed,
  tasks: implemented,                                       // for optional post-hoc OpenSpec tasks.md recording
}
