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
npx skills@latest add feng-y/skill --skill eval
npx skills@latest add feng-y/skill --skill unknowns-first
npx skills@latest add feng-y/skill --skill wake
npx skills@latest add feng-y/skill --skill to-pages
npx skills@latest add feng-y/skill --skill weekly-report
```

## Agent 工程

Hoopoe（原 Chief Time）、SuperAgent、RDR 和 Herdr Tools 的代码归 [Agent Stack](https://github.com/feng-y/agent-stack)。使用 `chief-time install-skill` 安装 Hoopoe 的操作说明；此仓只分发独立 Skills。已安装的 CLI、配置及 Profile 无需迁移。需要旧源码路径时，请使用[拆分前提交](https://github.com/feng-y/skill/tree/041d8a23ce7f0a753b0c2328fdd8a05e43db51d7)，而非跟随本仓 main。

## Skills

- `northstar` — canonical engineering-intent skill. 持续维护一个 current Draft；一旦形成可供后续 review / implementation / handoff 使用的方案，就把它作为 repo/workspace 中真实 Markdown 方案文件落盘。material / cross-session execution 在同一文件中继续维护 canonical Taskbook 状态。Northstar 交出执行但保留 Intent 与 material task acceptance；Issue 只作 tracker / 外部引用，session handoff 只保存恢复差量。
- `bearing` — improvement-direction judgment skill. 当“什么改变值得推进”尚未形成时，从重要 usage/change 场景、verified reality 与相关 feedback 中推荐值得推进的 improvement direction，给出 complete target capability、causal mechanism、tradeoff 与 revision premise；不接管 canonical Intent、Architecture、proof 或 implementation。
- `beacon` — caller-neutral、主要由 model 按需调用的核心原型 specialist。基于真实 repo，把一个 bounded 功能 Intent 或故障具体化为最小、可检查的核心原型；可以是接口/调用草图、代表性输入输出、最小实现或故障复现，不要求可执行代码；caller 指出 live fork 时，在同一原型中并列表达变体。原型是主体，问题和 Evidence 服务于原型；结果返回原 caller。
- `architecture-evolution` — long-term Target Architecture judgment + Current → Target structural Evolution Program。Target 与 Program 是两层不同 judgment，但由一个外部 Skill 承担。
- `verify` — engineering verification skill. 从 authoritative completion/safety claim 出发定义 proof obligation，选择并驱动最直接的 real-artifact verification backend，收集 Evidence 并判断 proven / false / unproven。
- `eval` — agent behavioral evaluation engineering skill. 从 repo / agent surface / traces 中选择 material capability 或 failure，构建 Task + Environment + Verifier，运行并检查 agent/verifier trajectory，形成可重复 behavioral measurement。
- `unknowns-first` — factual map-versus-territory specialist. 只关闭会改变下一步判断的 repo/runtime/data/source fact，不接管 Intent、Beacon、Architecture、engineering proof 或 agent behavioral eval judgment。
- `wake` — Human-invoked review of the trail left by past work. Wake 指工作留下的航迹： 读真实 session transcript（Claude Code / Codex）与项目 feedback log，找出被纠正或吃亏的具体时刻，先对照当时生效的 contract 归因，再把改进候选分流到目标 repo（最强可成立修复）或本 Skill system 的 ledger；Human 逐条选中前不改任何东西。


- [`to-pages`](skills/to-pages/) — 默认生成高质量本地 HTML / 静态报告，显式要求发布时才推送到配置的 GitHub / Cloudflare 站点并核对远端内容；使用方法见独立的 [README](skills/to-pages/README.md)。
- [`weekly-report`](skills/weekly-report/) — 根据一个或多个 Git 仓库整理工作周报，支持 Markdown、腾讯文档粘贴文本和 to-pages 交付。

## Invocation model

各 Skill 均可独立调用并直接交付各自职责范围内的结果。委托调用只交出 bounded question，结果返回实际 caller；不会自动转移整体任务或 canonical artifact ownership，也不要求先经过 Northstar 或创建通用 Taskbook。

主要 Human-facing / direct capabilities：

- `northstar` — “我们到底要什么？”
- `bearing` — “基于当前 reality，什么改变现在最值得推进，为什么？”
- `architecture-evolution` — “长期结构应该怎么归位？”
- `verify` — “产品/工程结果是否真的符合 claim？”
- `eval` — “这个 Agent / Skill / prompt / harness 行为是否真的变好，怎么稳定测？”
- `wake` — “这段工作哪里被纠正或吃了亏，下次改什么让它不再发生？”（只由 Human 调用）

主要 model-invoked specialists：

- `beacon` — 一个局部功能 Intent 或故障需要基于 repo 的核心原型，或已有原型需要局部修订；Human 很少需要主动调度。
- `unknowns-first` — 当前判断依赖未核实事实时自动/按需关闭 factual gap；Human 也可以直接要求先查事实。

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

## Runtime tools

- [`rdr`](rdr/) — Remote Diagnostic Runtime. A separate Python runtime, not an Agent Skill and not installed by `skills`. It gives development-side agents local-like remote shell, PTY, signal, and file-transfer access to a target runtime when SSH is unavailable; all AI reasoning remains on the development side.
