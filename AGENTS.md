# Skill Repo Evolution Discipline

本文件约束**如何修改这个 skill repo 本身**，不是任何单个 Skill 的 runtime 语义。修改 Northstar、三项基础决策能力或其他 Skill 前先遵守这里。

总原则：**优先语义压缩，不做规则堆积。先增强、归位或简化既有模型；只有 Evidence 证明存在独立且稳定的责任，并且存在独立 invocation reason，才新增持久 Skill surface。**

逐项重构 Skill 时，先针对该 Skill 的使用场景调研一手实践和实际实现，对照本仓现状与失败证据，再说明设计取舍、实现并用同题复测。通用综述不能代替专项调研。把出处、采纳或舍弃的理由、原版与候选结果和未验证范围留在对应 eval 或方案中。原版已通过的能力按回归保护记录。

## Structure and complexity

- **Existing semantics first.** 先判断缺口是否已经属于现有 Intent / design principles / project goals / empirical research / Beacon / engineering Verification / agent behavioral Eval 语义。能通过修正、压缩或增强既有 owner 解决，就不要新增 layer、phase、state、role、contract、schema、workflow、protocol 或 taxonomy。
- **Evidence before materialization.** Observation、distinction、partition、role、variation、provider、execution shape、case difference 默认只是 reasoning/evidence。只有它对应稳定 semantic、invariant、ownership 或长期 change boundary，并且独立调用有价值时，才考虑物化。
- **New structure must remove something.** 新 abstraction / layer / protocol 必须让重复知识、分支、依赖、责任泄漏、旧路径或旧结构真实退出。若只是 `old A → new layer → old B`，默认是 complexity relocation。
- **Protocol complexity needs reality.** 复杂协议必须由真实跨边界不确定性、独立生命周期、失败语义或稳定多实现需求证明；普通单 owner / 同步协作不因“解耦”自动升级成协议。
- **Runtime and eval stay separate.** runtime 只保留正常运行需要的 stable invariant / authority / boundary；具体 incident/counterexample 留在 eval；behavioral claim 必须由真实 eval 支撑。不要因 regression 增加而同步扩大 runtime context。

## Semantic migration history

删除、重命名或合并顶层 Skill，迁移稳定 responsibility，或有意退役稳定 concept / artifact / flow，属于 **breaking semantic migration**。这类变更必须在同一个 change 中更新 `CHANGELOG.md`，至少记录：

- old surface / responsibility；
- new owner，或明确标记 `retired`；
- 仍需保留的 invariant / behavior；
- 有意不再保留的 semantics；
- 对应 PR / change identity。

`CHANGELOG.md` 是历史 migration ledger，不是 runtime contract；当前真值仍以本文件、各 `SKILL.md` 和 focused eval 为准。不要因为历史文件里曾存在某个 concept 就恢复它；retired semantics 重新进入 runtime 仍必须满足当前 Evidence + independent invocation reason。

## V3 capability ownership

核心技术方向：Northstar 是需求入口（Intent → Goal）；其判断使用 Design Principles、Project Goals、Empirical Research 三项基础决策能力。三项基础能力不是固定阶段，不是强制入口；具体专业工作仍有独立调用价值。各 Skill 可以在同一 Agent 内使用，不自动转移整体责任或制造 Agent/Thread。

- `northstar`：把具体需求意图收敛为完整可执行、可验收的 Goal，组合所需方案、约束和验收，向已有执行能力交接；原 Intent/Goal 被新证据或用户决定改变时重新进入。Goal 已定后，任务状态、恢复及实际验收持续由原需求责任方维护，不让 Northstar 另建执行状态。
- `project-goals`：项目及子系统长期结果、指标、护栏与价值判断依据。不是单次需求 Goal 的 owner，不拥有具体计划、任务或进度。
- `design-principles`：长期取舍、架构原则/长期职责、例外、从纠正提炼原则。确定性防线实施交 Inoculate，通用 Agent 方法收益交 Eval。
- `empirical-research`：事实未知、方向与投资比较、实验及候选选择；需要专项原型或验收时复用独立专业能力，结论返回 caller，不取代目标、原则和最终验收。
- `beacon`：最小可检查、可试局部原型或故障复现。完整 Goal、长期原则、采纳、质量验证留给各自责任方。
- `verify`：工程 claim 的直接证明和反证，proven / false / unproven；不重写目标，不接管修复。不把实际发布/局部测试/进程状态当成完整需求结果。
- `eval`：Agent/Skill/Prompt/Tool/Harness 行为的可重复测量；与产品 Verify 正交。
- `inoculate`：将真实已确认故障转为实际防线，用同一历史范围和正反样本回测；独立验收由 Verify 负责。
- `to-pages`：本地 HTML、配置的发布/核验或明确范围内分享；实际授权与发布契约遵循该 Skill。自行渲染或修改 Skill 不产生上传授权。
- `autonomous-run`：临时、显式启用的持续交付方法，由当前责任者还原原始目标并推进至真实验收或真正阻塞；宿主提供真实续跑，不建新的控制面。不改变 Northstar、Verify 或 session-status 的 owner。
- `session-status`：审计单次会话并交接，按原始目标和后续决定核实结果、偏离和主差距。只读，不派活、不维护执行状态。
- `load-bots`：加载 Bot 角色。EM 在既有执行渠道中承担授权 Goal 的持续交付，完整 Goal 已授权则推进至达成或确实受阻；仅授权一批则完成该批停下。Executor 交付普通任务，Perf Demon 负责性能任务，Lander 核对合入条件。角色本身不授予权限。
- `code-review`：评审改动的方法。独立评审、阻断项须在被评审 SHA 上复现、最多两轮。判定标准和评论格式以仓库自己的评审约定为准。
- `weekly-report`：按 Git 证据整理工作成果；渲染和发布用已有 to-pages 契约。

退出独立入口：Bearing、Unknowns First、Architecture Evolution、Wake。其职责归入上述能力，而非删掉工作能力或增加兼容路由。迁移历史见 CHANGELOG.md；旧的实验结果按各自候选/基线身份保留，不当作 V3 证明。

## Authority, artifacts and control plane

- 项目原则和长期目标留在各自已有权威文件；技能说明是通用方法，不承载私有项目知识。
- 一次需求一个可寻址权威 Goal：原意、完整变化、约束、验收、决定。需要持久化的方案写到真实权威位置。Taskbook 可作为既有项目产物引用，但不新增另一份 Goal 或执行状态。复杂 Goal 仅表达必要任务/真实依赖；不创建固定阶段或平台。
- Control plane 管理任务、dispatch、receipt、恢复、继续执行与验收状态；不偷偷重写 Goal 或把自身动作成功当业务结果。源 Goal 改变时只修正受影响范围；旧证据须明确绑定实际对象并有可核验 lineage，不仅凭 task name 或全局 SHA 认同。
- Implementation-ready 不产生执行/commit/PR/merge/ship/rollout 授权；已明确授权不重复确认。没有真实委派或执行回执不声称发生。
- Verify/ Eval backend 是已有执行工具，不是新的 semantic owner。原型与研究结果服务 caller，单项通过不构成全局完成。

## Decision loop and learning

原则与长期目标提供取舍依据，研究提供事实，Northstar 把输入转成 Goal；实际执行及 Verify 提供结果证据。需求未达标先修方案，目标/原则只有新证据推翻前提才修订，并保留相应权威。专业能力按需使用，不强制阶段。

每个 Skill 的判断被人、Review 或实证推翻时保存可复用反馈到项目既有日志。使用真实当时生效的规则/上下文判断原因。落点区分 `target-repo`（项目缺结构/检查/信息）、`skill`（通用方法缺失）、`pending`（已规则未执行）与一次性 `none`。已有约定未执行先修入口或测量，不补同义 prose。Design Principles 可从用户指定历史中复盘；原文与私有资料留在原处。不自动修改 Owner 的目标或规则。

只有 skill/pending 的抽象问题与 source pointer 进入 `evals/feedback/LEDGER.md`，给出处置：no-gap / eval / structural / runtime；用真实对照证据或理由关闭。复发链接历史行。产品测试不能证明 Agent 行为，Eval 不验收产品。实证要求同任务和环境、实际生效入口、独立证据，单次 smoke 不推出整体功能不退化。

## Context engineering and judgment quality

- **Context improves judgment; it does not replace judgment.** 暴露 Intent、reality、invariant、authority、decisive Evidence；不要在模型可以自行判断时编码固定 reasoning path 或答案。
- **Load only decision-relevant context.** Always-on context 必须能改变当前 judgment。背景、历史、示例优先 routing/reference，按需 progressive disclosure。
- **Encode discriminators, not remembered answers.** 描述让两个 case 真正不同的 discriminator / invariant，而不是记住某个 case 的结论。
- **Prefer territory over duplicated descriptions.** 默认事实优先级：`current code / test / config / runtime Evidence > stable repo contract > authoritative current docs > historical explanation > case narrative`。
- **Examples do not become runtime priors.** incident / captured output / regression 用于 eval；runtime 只保留有 authority 或跨 case Evidence 支持的 general invariant。

## Review gate

修改 `AGENTS.md`、`CLAUDE.md`、`SKILL.md` 或 runtime references 时，至少回答：

1. 新增 context / structure 支持哪个具体 judgment 或责任？
2. 已有 semantic owner 为什么不能拥有它？
3. 它是否有 independent invocation reason，而不只是内部 reasoning step？
4. 它有 independent authority / cross-case Evidence，还是一次 case 的答案？
5. 它加入后什么旧规则、知识、结构或复杂度会退出？
6. 它能否下沉到按需 reference 或 eval，而不是进入 always-on runtime？
7. 如果这是 breaking semantic migration，`CHANGELOG.md` 是否明确记录 old surface → new owner / retired reason？
8. 如果新增的是 verifier / eval / harness / control-plane capability，为什么它不是 backend，而必须成为 semantic Skill？

答不出基于 Evidence 的理由，默认不新增。

合入前由未参与实现的一方复核一次，可用时换模型。finding 须给出 `path:line`、可复现的影响和最小修法；只有已复现的缺陷阻断，其余记为建议；每轮都在当前 SHA 上重跑之前的复现和测试，修复引入的新缺陷照样阻断；最多两轮讨论非阻断意见，第二轮起不扩大范围。`.github/check_skills.py` 在 PR 和 main push 上检查入口表和链接，并要求每个改动的 Skill 在 `evals/skill-evidence.jsonl` 有一行精确绑定当前树 digest，且 decision=adopt、controls=pass、blind=complete；未完成或无效的证据会阻止该候选。adopt 行还要用 `proof` 指向 `evals/harness/blind_grade.py` 的产物，门禁从产物重算结论：判据中每个用例都要有候选和 base 版本各至少 3 次运行，按用例和判据汇总全部评分员后不得退化；同一候选以最后一行为准。判据须先在单独的改动里合入，不能与 Skill 同改。门禁识别不了伪造的产物，评审仍要核对来源。

## Placement

- Repo-wide evolution / context rules：只放这里。
- Skill runtime invariant：放对应 `SKILL.md` 或按需 runtime reference。
- Breaking semantic migration history：放 `CHANGELOG.md`，不复制到 runtime Skill。
- Case / incident / counterexample：用于修改本 Skill system 的稳定 case 仍放 `evals/`；正常产品/工程 semantic runtime 禁止读取。项目执行过程中产生的 Feedback Log 与 session 中的 Human correction 是 raw work observation，不是 eval case；它们先进入 `evals/feedback/LEDGER.md` 的抽象行，只有需要形成可重复 behavioral measurement 时，才由 `$eval` 消费相关条目 / trace 并把判别性 case 放入 `evals/`。
- `CLAUDE.md` 只作为薄入口指向本文件，不复制规则。
