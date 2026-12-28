# skill

Personal agent skills following the [Agent Skills](https://agentskills.io/) directory convention.

## Install

Discover and select skills interactively:

```bash
npx skills@latest add feng-y/skill
```

Install all skills:

```bash
npx skills@latest add feng-y/skill --all
```

Install one skill:

```bash
npx skills@latest add feng-y/skill --skill northstar
npx skills@latest add feng-y/skill --skill bearing
npx skills@latest add feng-y/skill --skill beacon
npx skills@latest add feng-y/skill --skill architecture-evolution
npx skills@latest add feng-y/skill --skill verify
npx skills@latest add feng-y/skill --skill inoculate
npx skills@latest add feng-y/skill --skill eval
npx skills@latest add feng-y/skill --skill unknowns-first
npx skills@latest add feng-y/skill --skill wake
npx skills@latest add feng-y/skill --skill to-pages
npx skills@latest add feng-y/skill --skill weekly-report
```

## Agent 工程

Hoopoe（原 Chief Time）、SuperAgent、RDR 和 Herdr Tools 的代码归 [Agent Stack](https://github.com/feng-y/agent-stack)。使用 `chief-time install-skill` 安装 Hoopoe 的操作说明；此仓只分发独立 Skills。已安装的 CLI、配置及 Profile 无需迁移。需要旧源码路径时，请使用[拆分前提交](https://github.com/feng-y/skill/tree/041d8a23ce7f0a753b0c2328fdd8a05e43db51d7)，而非跟随本仓 main。

## Skills

可以直接带着一次失败、一个提议或已有草稿开始。下表是独立请求示例，按需要选一项即可。

| 手头的事 | 可以这样说 | 交付 |
|---|---|---|
| 想法还很模糊 | `$northstar 交接老出错，我还说不清原因，先帮我理清。` | 可纠正的解释和区分原因的下一步 |
| 已有提议 | `$northstar 想加缓存。给一版能开工的方案，再看看哪些工作可以直接省掉。` | 同一份 Markdown 方案，含约束、取舍与验收 |
| 方案可行，想挑战上限 | `$northstar 这版能过验收。若要再快 100 倍，哪段工作必须消失？用同一份输入检查，别改代码。` | 现有机制的上限、可替代的做法和验证依据 |
| 不确定该投哪里 | `$bearing 这些投诉里，哪个问题最值得先解决？` | 建议、依据和改变建议的条件 |
| 想看实际效果 | `$beacon 用仓库里的失败样本演示重试时调用方会看到什么。` | 可检查的局部原型或复现 |
| 两处都在做决定 | `$architecture-evolution 权限判断应该归谁？旧路径怎么退出？` | 长期边界与迁移顺序 |
| 文档和线上不一致 | `$unknowns-first 这个请求实际读了哪份配置？` | 事实来源和仍未查明的部分 |
| 需要验收 | `$verify 重启后昨天的任务还能接着跑吗？` | 实际证据、复跑方式和判定 |
| 要防止旧故障复发 | `$inoculate 复盘历史故障，把检查接进 CI，迭代到能拦住 90%。` | 自动化防线、逐起回放证据和前后预防率 |
| 交付报告 | `$to-pages 把方案做成报告，仅本地。` | 本地 HTML。去掉“仅本地”按[发布约定](skills/to-pages/README.md)交付 |
| 汇总工作 | `$weekly-report 从这两个仓库整理我本周交付的成果。` | 可追溯到 Git 的周报 |

明确调用 to-pages 完整交付时保留本地原件，发布独立脱敏副本并核验受保护的正式原文。明确要求分享时才在支持的站点签发分享链接。仅本地、只读、指定其他平台或由助手自行选择渲染时，不自动发布到 Pages。

### 维护 Skill

- `$wake 复盘这次会话，找出我反复纠正的地方。` 仅由人发起，先列可追溯的改进候选，逐项选中后再落地。
- `$eval 这次改动是否减少了误报？` 用同一批任务和环境比较行为，检查判分与执行轨迹。

## Invocation model

各 Skill 均可独立调用并直接交付各自职责范围内的结果。委托调用只交出 bounded question，结果返回实际 caller；不会自动转移整体任务或 canonical artifact ownership，也不要求先经过 Northstar 或创建通用 Taskbook。

`beacon` **不属于 Northstar 私有流程**。Northstar、Architecture Evolution、Verify、Unknowns First 或其他 caller 都可以按需调用；不必先制造设计歧义或查清全部故障根因。Beacon 返回一个局部核心原型（可含 caller 指定的变体），原 caller 负责选择、采用、比较与组合；需要独立结构候选时，caller 并行发起独立的 Beacon 调用；Northstar 仅在承接该 Intent 工作时持续拥有其完整 Intent。

`eval` 与产品 engineering flow 正交。它可以由 Human 直接调用，也可以在 Skill/prompt/tool/harness 变更需要 behavioral Evidence 时由 model 按需调用；它观察 agent behavior，不取得被测 Skill 的 semantic ownership。

## Capability map

下图的 Northstar 分支只描述由 Northstar 承接的 Intent work，不是所有请求的总入口或固定流程。

```text
conversation / request / incident
              ↓
          northstar
      canonical Intent
              │
   ┌──────────┼───────────┬──────────────────┐
   │          │           │                  │
   ▼          ▼           ▼                  ▼
 bearing    beacon   architecture-evolution  unknowns-first
   ▲          │                  │
   └──── model-invoked by any semantic caller ────┘
              ↓
    persisted plan / Taskbook
              ↓
       worker execution
              ↓
       result / Evidence / PR
              ↓
 Northstar judgment → update Taskbook / next task

accepted completion / safety / structural claim
              ↓
            verify        # optional before / during / after execution
              │
              ├── bounded behavior / fault needs core prototype → beacon
              ↓
      proof obligation
              ↓
   verification backend(s)
 test / build / DaVinci Replay / runtime / data / profile
              ↓
            verify
   Evidence + proven / false / unproven
              ↓
  affected semantic owner / Executor

agent / Skill / prompt / tool / harness behavior
              ↓
             eval
       repo + traces + Human priority
              ↓
  Task + Environment + Verifier
              ↓
       eval backend(s)
 Harbor / clean-session runner / trajectory recorder / project harness
              ↓
             eval
  Run Evidence / trajectories + trustworthy measurement
              ↓
 Skill / prompt / tool / harness improvement → rerun
```

Northstar owns **meaning and composition**. Bearing owns **improvement direction judgment** when what is worth changing is still unresolved, and returns its recommendation to the caller without taking canonical ownership. Beacon owns **repo-grounded core prototypes of bounded feature intents or faults** and returns them to its caller. Architecture Evolution owns **structural judgment**. Unknowns First owns **factual uncertainty**. Verify owns **product/engineering verification and proof judgment**. Eval owns **agent behavioral measurement design and judgment**. Verify Evidence 和 Eval Run Evidence 都不是新的 semantic owner。

Verify is not a mandatory post-PR stage. It may be invoked before implementation to make a material proof route explicit, during implementation when verification premises change, or after implementation to judge realized results. Clear local changes can rely on an already-authoritative focused check without extra ceremony.

Verification backends are orthogonal to this capability map. A project may use tests, build, integration harnesses, runtime probes, data checks, profiles, or project-specific systems. **DaVinci harness Replay is one such executable verification backend; it is not a Skill or semantic owner in this repo.** If a backend already owns Launch / Doctor / Drive / Capture / Cleanup, Verify follows that contract rather than recreating a second harness lifecycle.

Eval backends are likewise orthogonal. **Harbor is one possible task/eval execution backend, not the `eval` Skill identity.** Existing clean-session runners、trajectory recorders 或 project-local evaluation harnesses 都可以承载同一个 Task / Environment / Verifier contract；Eval 负责 measurement semantics 与可信度，而不是框架生命周期。

Execution orchestration / control plane is also orthogonal. It may start, route, pause, resume, or retry work, but it does not own or transform Intent, architecture, verification/eval semantics, material Graph, or artifact authority.

There is no independent `Goal` layer. Durable intent is expressed directly as Problem / Draft / Constraints / Acceptance / Decisions / Evidence when needed.

Breaking semantic migrations are recorded in [`CHANGELOG.md`](CHANGELOG.md), including removed surfaces, successor owners, and intentionally retired semantics. The changelog is historical context; runtime truth remains in `AGENTS.md`, each `SKILL.md`, and focused evals.

## Artifacts

- **Northstar plan / Taskbook** — the primary Northstar artifact is a real Markdown plan file persisted in the repo/workspace. Once a Draft becomes reusable for review, implementation, or handoff, it must exist as that file; material / cross-session execution adds task state and next owner to the same file. Taskbook is the execution role of the plan, not a second artifact. Chat/UI/canvas/container views are non-authoritative.
- **Feedback Log** — optional append-only cross-session learning artifact shared by all seven Skills in a project. Any Skill appends where its judgment or output was overturned by a Human correction, review finding or later Evidence. In Northstar material work, the worker session records its return/Evidence and execution observation; a later Northstar session may append its judgment and material Taskbook delta. It never becomes current Intent, task state, an evaluator, or an execution controller.
- **Session handoff** — Taskbook pointer plus resume delta, never a second plan.
- **Drafted Issue** — tracker / external carrier pointing to the Taskbook, not a parallel Intent source.
- **PR** — realized Change / Delivery；implementation How、diff、implementation-local validation 与 review 默认留在这里。
- **Beacon artifact** — a minimal, repo-grounded core prototype of a bounded feature intent or fault, normally disposable. An interface/usage sketch, representative behavior, minimal implementation, or reproducer may express the core; when the caller names a live fork, its variants sit side by side on the same repo anchors. The prototype and supporting correction / Evidence return to the caller; variant selection, adoption, comparison, composition, and persistence remain there.
- **Architecture handoff** — only when a durable structural handoff is independently useful; otherwise return structural decisions to the caller. Northstar adopts durable corrections into its current Draft / canonical Taskbook; the Issue only references it.
- **Verify result** — Claim + proof obligation + Evidence basis + proven/false/unproven verdict + owner routing. It normally stays with the PR/review/verification surface unless it changes durable Intent or Architecture.
- **Eval artifact** — Capability/failure + Task + Environment + Verifier + backend binding + Run Evidence/Trajectory + measurement status. It belongs under `evals/` or the project's existing eval surface, not in canonical Intent or product verification state.

## Verification model

Verify follows a simple rule: define the finish/safety claim first, then prove the real artifact rather than a proxy. Existing project harnesses are preferred over inventing new verifier workflows. If required proof cannot run or source identity is not trustworthy, the correct result is `unproven`, not a confident PASS.

For behavior-preserving migration/refactoring, pin an authoritative baseline/oracle and compare the same inputs/config against the candidate. For replacement, also prove adoption and legacy residue. For performance, compare aligned workloads. For architecture, AE defines the Target and Verify checks already-adopted structural claims using direct owner/dependency/authority facts.

## Eval model

Eval measures **agent behavior**, not product correctness. It starts by mapping the actual agent surface—prompts/instructions, models, tools/permissions, Skills/hooks, repo/data/services—and mines available traces for recurring request shapes, tool failures, incorrect state changes, false claims, or other material behavior. Traces are observations, not automatic golden answers.

A stable executable eval is modeled as:

```text
Task
 + Environment
 + Verifier
 + Run Evidence / Trajectory
```

Task should be organic and not leak the rubric or expected Skill route. Environment should reproduce only the tool/data/permission/state semantics that drive the target behavior; expensive or destructive production dependencies may be simulated when their relevant contract is preserved. Verifier prefers deterministic state/artifact/tool-call checks and uses an independent semantic judge only where needed. Candidate self-report never proves an action occurred.

After each run, inspect **both** the agent trajectory and verifier Evidence/trajectory. If the measurement is broken or reward-hackable, fix the eval before changing the runtime Skill/prompt. One-shot PASS is smoke; stochastic behavior or behavior-uplift claims require repeated, preferably blinded comparisons with run identity pinned.

## Loop

Research、execution、review 和 Verify 都可能产生 new verified engineering Evidence。Evidence 只重开真正受影响的 owner：Intent premise 回 Northstar；material improvement pressure / mechanism / value 重新未决时回 Bearing；长期结构 fork 回 Architecture Evolution，factual uncertainty 回 Unknowns First；当一个局部功能或故障需要核心原型、或已有原型需修订时，可 model-invoke Beacon 并只处理对应 local surface；复杂 material work/dependency 变化但 Intent 仍成立时，只重算 Northstar material graph 的 affected cone。

Agent improvement 走另一条反馈环：每个 Skill 的 judgment / output 被 Human correction、review finding 或后续 Evidence 推翻时，在使用现场写入项目 feedback log（与 Northstar 的 material worker Feedback Log 同一文件）；其中修正落点为 `skill` 或 `pending`（已有规定未被执行）的条目进入 [`evals/feedback/LEDGER.md`](evals/feedback/LEDGER.md)，`target-repo` 条目留在项目内，每行给出 disposition，带 measurement 或理由指针才关闭，同类复发链接旧行；只有值得复现或跨 case 验证的模式才进入 Eval → executable measurement → Skill/prompt/tool/harness 改进 → rerun。Feedback Log 不是 mandatory stage，也不能把单条经验直接升级成 runtime rule。产品 Replay/test 结果不能替代 behavioral Eval；Eval measurement 也不能替代产品 Verify。

## Architecture Evolution usage

Use `architecture-evolution` directly when an engineering request or existing Intent creates structural pressure, or when a named subsystem must evolve toward clearer long-term responsibility. A prior Northstar invocation is not required; when a canonical Northstar Draft / Taskbook exists, AE treats it as the accepted boundary and follows any Issue reference to that authority.

Architecture Evolution first reuses or re-establishes the Target Architecture from current intent + authority + verified reality, then compares Current → Target and converges a focused Program with real exits. Program convenience cannot redefine Target. When structural completion itself is an accepted claim, Verify may check realized owner/dependency/authority facts against the already-adopted Target without redesigning it.
