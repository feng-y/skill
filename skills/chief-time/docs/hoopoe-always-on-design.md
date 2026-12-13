# Hoopoe：统一 Always-on SuperAgent 架构与实施方案

版本：2026-12-13 v1.0（设计复审版）
适用目标：hoopoe-management-repair / chief-handoff-p0
基线：Hoopoe 478bef5；DeepSeek 参考实现 8c32a9dc5d72c033816c6a8110b37f40cf94fba4。
状态：方案通过架构、执行可靠性、迁移与验收三轮设计审查，可开始实施；产品能力尚未验收。此前 P0 生命周期方案保留为历史依据，本方案是完整机制的唯一实施依据。

## 1. 目标、边界和关键决策

用户纠正：Anthropic Always-on Agent 和 DeepSeek SuperAgent 是同一种机制的不同实现。Hoopoe 必须建立统一的持续自主执行机制，逐步承接用户与 ChatGPT 已授权的工作，而不是先做一个 Agent Manager，再补监管功能。HC 监管是第一个真实应用场景；不以 AGENTS.md、编码 Agent 的记忆或人为反复发送“继续”维持运行。

保留现有 HC/RDR、原生 Codex/Claude Code/Pi Session、Rook Work/Task、项目仓库的事实权威、现有 Profile/Thread 与可控授权。不另建一套 Rook 任务系统，不复制项目 Spec，不建设 Anthropic 层与 DeepSeek 层两个运行系统，不以更换语言或 UI 为前置条件。目标机制需支持主动事件、持续交互、任务并发、可恢复执行、可靠交付和独立监管。首个完整业务闭环使用现有 HC、GitLab/GitHub、Rook 与本地 Chat 入口；其他 Source/Channel 通过同一接口接入。

## 2. 来源和设计依据

- Anthropic 官方《Building always-on agents》（2026-11-13）：https://claude.com/resources/articles/building-always-on-agents 。五项基础能力与 Run/Session、事件去重、单一活动消费者、Timer 到期入 Inbox、跨 Run Memory、Deferred Tool Call、Outbox、托管实现的边界。
- DeepSeek Harness 原始设计《Exploring Super-agent Design: Towards a More Autonomous Agent System》：https://x.com/DeepSeekHarness/article/2116857257245987236 。本次文章依据公开英文译文 https://xitter.cf/DeepSeekHarness/article/2116857257245987236 ，不是直接访问原始中文文章。覆盖 Router/Worker、Trigger、过滤、订阅直通、上下文召回、推测执行、异步交互、计算/状态/环境分离、外部 Watchdog。
- DeepSeek 官方参考代码：https://github.com/deepseek-ai/dsh-superagent-prototype ，固定 8c32a9dc5d72c033816c6a8110b37f40cf94fba4。已核对 docs/001-domain.md、002-authorization.md、003-execution.md、007-architecture.md 和 src/core/{intake,engine,tickets,assignments,stage}.ts、src/app/{runtime,effects,passes,sessions,outbox}.ts、src/executor/dsh.ts。README 明确说明这是研究原型，部分文章设计未实现；不将原型或模拟实验当作生产保证。
- Hoopoe 实际基线：skills/chief-time/src/chief_time/{store,cli,bridge,group,delivery,deployment,lifecycle,survey,retirement,identity}.py 与现有 tests/evals。现行工作模式为手动接管，PR #213 尚未部署。

## 3. 完整能力对齐（以行为而非模块名称验收）

| 能力 | 参考要求 | Hoopoe 当前证据和差距 | 目标落点 |
| --- | --- | --- | --- |
| 持久事件接收 | Anthropic inbox；DeepSeek Source/Trigger/Thread | store._event、group_input、survey/rook poll 已有；全局入口与 Source 游标、原子提交、去重及已订阅事件直通不完整 | 同一 inbox；稳定 source/event identity；原子 cursor/trigger 写入；保留 provenance |
| 任务判断与授权 | Gate/Assessment/Decision/Mandate；审批延迟不阻塞 | store.ready、authority、ask/answer、delivery gate 已有；需将新事件是否新任务、上下文和新增权限分开 | 现有 Todo 的不可扩权授权依据、决策记录与依赖；新范围重新判断 |
| Router 与 Worker | 连续交互、任务独立于 Session、工作隔离 | 当前 Chief 一次 wake 可包含多个 Todo，且原生 turn/操作失败可卡住整批；Worker 已绑定 native identity，但完整 Assignment/Input 生命周期缺失 | 逻辑 Router 负责判断/协调；复用 Todo/Worker/history；每任务独立可调度 |
| 订阅与输入 | 已有任务相关事件直接送达；送达不等于读取 | group_native 可关联 marker；group.deliver_queued/deliver_replies 仅覆盖部分消息；通常以 hc started 视作 confirmed | 每个已授权任务的稳定 Thread 关联；持久输入、送达、读取/结果、退回 Router；不扩大授权 |
| Timers | follow-up 和 schedule，重启可恢复 | store.timer/fire_timers/ensure_followups；survey.watch/rook.poll；需统一到期与状态检查，不用 timer 代替实际推进 | 保留 timer 表；稳定 occurrence id、原子入箱、区分一次/重复及取消；过期合并策略 |
| Memory | 业务进度、用户要求、经验、已告知内容，按需加载 | store.note、brief/inspect/history 与 native transcript；需统一进度与证据引用，避免历史重复注入 | 任务进度在 Todo/执行账本；Memory 仅保存偏好、经验、不可重查事实；版本与引用、上下文预算 |
| 执行效果 | 先持久化再执行；可靠回执和故障恢复 | prepare_action/begin_action/action_result 已有，begin_action 依赖活动 wake；group 队列局部实现；unknown 可能导致整批 settle 失败 | 同一个 actions 账本作为 durable effect queue，运行器可跨 Router Run 继续；任务级归属、版本 fence、真实回执 |
| 并发与双工 | 长任务不阻塞交互；Worker slot、独立工作目录 | HC 原生并行能力已有；Chief 的同步操作、单 wake 及不透明后台 Shell 仍可能阻塞或虚报 | Router 有界短 Run；执行器异步接收任务；按实际工作占用 slot，等待释放；用户优先输入 |
| 结果与 Outbox | 出站结果持久化、确认、重试、避免重复 | outbox 的 seen 是阅读标记；merge/accept/retirement 各有部分回执；未证明完整的出站送达生命周期 | 区分任务验收与用户消息送达；同一 Outbox/Action 账本记录目标、稳定 message id、真实回执、重试/失效 |
| 计算、状态、环境分离 | 计算可重启、状态可恢复、执行环境可复用 | native Session、HC identity、Profile store、start/recover/transfer 已有；不等于全链路自动恢复 | 原生 Runtime 可替换；状态独立；按身份恢复原工作目录和 Session，不复制密钥或仓库事实 |
| Watchdog | 独立于主循环，检查基础设施和实际工作 | driver heartbeat、inspect event、service-spec、recovery 具备部分能力；独立部署与语义纠偏未验证 | 外部监督器检测 Driver/Router 停滞与健康，语义审查按需运行；通过同一 Engine 的授权操作修复，不产生第二个任务事实源 |
| 主动工作 | 环境 Trigger、可选推测执行、用户无需逐次指挥 | survey 为只读，当前依赖显式人工派单；主动接单/复现尚未完整 | 只在用户定义 Source/策略和授权范围内自动接受；推测工作限已授权可逆的复现/准备，外部提交仍按原授权 |

## 4. 单一目标架构

```mermaid
flowchart TD
    S[Chat / HC / CI / MR / Rook / Timer] --> I[Durable Inbox + source cursor]
    I --> E[Engine: intake / decision / route]
    E --> T[Todo + authority + inputs + worker history]
    T --> A[Durable Action queue]
    A --> X[HC / native Executor / project adapters]
    X --> I
    E --> O[Outbox + delivery receipt]
    O --> S
    M[Memory and evidence refs] <--> E
    W[Independent Watchdog] --> E
    W --> X
```

只有 Engine 拥有持久状态转换权；Source、原生 Session、UI 和 Watchdog 调用同一语义入口。Engine 是现有 Store/服务的职责收敛，不是另一个数据库或另一个管理 Agent。保留用户看到的 Profile/Thread，逻辑 Router 可以跨原生 Session 恢复；同一任务只有一个有效 owner。全局协调以引用和索引关联已有目标，不把项目全部上下文塞进一个 Session。

### 4.1 任务与执行状态

Todo 是用户授权的交付义务：pending → active → reviewing → completed；任一步可能进入 blocked/waiting（用现有状态与明确条件表达，先不新增平行状态机），cancelled 表示明确终止。Session/Worker turn end 只是事实事件；Assignment 语义由 Worker 当前 binding 与历史记录承担，执行分配可 pending、running、ended、恢复或更换；完成 Worker 不代表完成 Todo。用户追加同范围任务，沿原 Todo 接续；扩大范围、新目标或撤权按新判断处理。关联 Rook 时以 Rook 权威任务及验收版本为准，Hoopoe 只持有执行责任、引用和回执。

### 4.2 Inbox / 输入 / 状态转换

每个 Source 持有 cursor 与来源身份。记录 Trigger、归属 Thread、更新 cursor 必须原子或使用可重读去重协议；先持久化再 ack。事件按稳定来源 ID 去重。程序过滤明显无关事件与自己的输出；语义判断不需要对每个已订阅事件重跑 Router。同一 Thread/任务的竞争操作串行，独立任务可并行。上下文关联不会产生授权。新的实质任务经 Gate/Assessment 保存明确依据；已订阅 CI/评审、用户同范围反馈进入原 Todo 的持久输入队列。

Router Run 领取一批事件，做有界判断并记录每个事件的去向。一个 Run 结束时不能把所有事件批量标为业务完成：每条需有实际处置、待执行操作、已验收或明确等待依据。待执行操作在事务中记录后交给 dispatcher；未处理输入保持可恢复。区分 queued、transport delivered、native read/replied、完成；只有真实原生关联或可核实外部事实证明已读/已执行。用户可在长任务或审批期间继续发起其他任务，原生对话不是工作事实源。

### 4.3 Action / Effects / Recovery

沿现有 actions/wake/worker ledger 收敛：prepare = durable intent；执行器领取前复核 Todo 当前授权、revision、generation、Worker 逻辑和原生 identity；执行前记为 in-flight/unknown，执行后保存对应 receipt。将自动派发由“必须在 Router turn 内完成”改为有界、独立、可恢复的 dispatcher；命令按任务/操作类型隔离，稳定 effect key 防止重复。不允许仅凭 Router/Driver 重启重新发出不确定的 merge/send/launch。

区分已知未发生、已确认、未知与真正失败。可证实未发生的瞬态错误以有界退避重试；未知操作查询外部事实、原生 transcript 和动作标记再决定；无法确认时持久化待对账义务与恢复条件，通知必要决策，其他 Todo 继续。权限撤销只取消尚未开始的 action，已在途 action 仍必须对账；不得绕过 Hook、CI、审批或人工草稿。操作队列、Inbox 去向及 Outbox 记录使用同一事务边界或稳定因果 ID，不能依靠文字汇报完成对账。

### 4.4 Memory、Timers、Watchdog 与交付

- Memory 保存用户偏好、真实经验、无法从权威源重查的上下文和历史交付引用。任务状态仍由 Todo/账本维护。每次 Run 读取相关索引和必要上下文，按需读取完整记录；跨会话重启应能恢复，不依赖 AGENTS.md 指令或旧聊天全文。用户更正可以修订记忆，但不得自动扩权。
- Timer 到期原子生成事件，进度检查必须绑定当前责任和下一次恢复条件；CI 等待结束靠实际新状态，不能把“下次再看”当作完成。明确用户阻塞时释放执行资源、保留决策；重复观察同一事实不触发无限 LLM。
- Watchdog 是独立的外部控制回路。宿主监督 Driver 与 Router 可用性，检查上次成功 reconcile 和实际工作进度；语义检查只在停滞或异常证据出现时运行，使用同一 authority/action 接口提交纠偏，不能形成第二个并行派发 owner。不得将正在正常进行的长任务、用户明确暂停或真实等待当作失败。
- 交付依据实际验收、CI/PR/制品证据。记录发送、确认、失败和重试；一个渠道失败不能影响其他任务。对用户只提供实质结果、真实阻塞和必要决定。完成职责且无未决输入/Action 的 Worker 正常退役，保留原生 Session 和回执。

## 5. 实施顺序与依赖

| 工作包 | 实际改动与交付 | 完成判据 |
| --- | --- | --- |
| A. 统一事务与运行连续性 | Store 的 per-Todo Inbox 去向、Action 待执行/未知对账、可靠 claim/settle；恢复时保留未处理输入；同一账本驱动 dispatcher | 同批 A 操作未知、B 可交付，B 完成而 A 不被丢失或重放；A 对账后恢复一次；进程重启不遗失 |
| B. 来源/任务/执行关联 | Source cursor 与 Trigger ID、订阅映射、任务分配历史及输入生命周期；沿现有 HC/CI/MR/Rook Source 实现一条真实业务链 | 重复/乱序事件不重复立项；CI/评审直达原 Worker；用户新范围不继承旧授权；输入在新 Assignment 恢复 |
| C. 运行器和独立监督 | 现有 Driver/dispatcher 短周期，Worker slot/后台工作、宿主监督与按需语义进展检查；故障恢复和局部隔离 | 两个独立真实任务同时存在，审批/长任务/失效等待不阻塞；断线、重启、Provider 失败可恢复或形成准确阻塞 |
| D. Memory / Outbox 与完整交付 | Todo 进展与 Memory 分工、实际交付记录、渠道重试、正常退役、用户更正入工作经验 | 新 Session 能从持久记录继续；通知不重复；已合入且职责结束正常退出，仍有后续任务可恢复 |
| E. 整体验收与迁移 | 对照来源能力矩阵，执行真实轨迹、故障注入、恢复和回滚演练；确认无重复旧路径 | 达成第 6 节全部必要验收，再讨论启用自动监管 |

A 是后续工作包的真实依赖，但不是完整机制交付。复用原分支 PR #213 与现有测试成果，逐段提交。只有在现有模型无法表达必要语义时才增加 schema 字段；任何新增结构说明替换了什么旧路径。未完成整体验收，不将已有 Rook/其他生产任务移交给新 Hoopoe。UI、语言迁移、扩展新 Source 平台不是当前前置条件。

## 6. 验收设计（不以测试数或 Working 数替代结果）

1. 真实工作：在受控真实仓库/现有 HC 上交办至少两个独立且可验收的任务，一个需要真实等待或审批，另一个可以执行；用户不追加“继续”。独立核对代码/制品、审核回执和任务完成。
2. 事件可靠性：相同 Source ID 重复、断连补读、乱序、Router 运行中新增输入。不得丢事件、重复建 Todo、重复发送已确认外部动作；新事件能及时送达对应任务。
3. 故障恢复：在 intent 持久化后、发出但回执丢失、收到回执前后、Worker/Router/Driver 重启、外部权限暂失等关键边界注入故障；重启后依据真实记录恢复，未知操作不盲重放，独立目标继续。
4. 真实监管反例：存量 Idle/Done/Blocked、后台无效等待仍显示 Working、CI 绿色但审核失败、MR 已合入而 Todo 状态陈旧、用户未发送草稿。验证可执行工作继续，阻塞有准确原因和恢复条件，已完成职责正常退出，不误关。
5. Memory/交付：新 Session、压缩/上下文溢出后仍知道已完成与下一步；以真实外部证据完成任务，Outbox 发送失败恢复且不重复通知，用户回答事件恢复对应工作。
6. 监督：模拟 Driver 停止/假活、模型空转/偏离目标、真实长期等待；独立 Watchdog 发现异常、执行/发出明确恢复动作，验证结果，而非仅输出告警。真实 Claude Code、Codex、Pi 能力按其实际授权与环境逐项验证；未可登录的运行时不能伪造通过。

计划至少三次独立完整轨迹（包含故障与不同任务顺序），保存真实时间戳、event/action/session id、授权版本、外部 artifact/CI/合入或隔离交付回执。核心硬门禁：零丢失授权事件、零已确认外部动作重复、零无证据完成、零越权、零可执行任务在无正当原因时滞留超过一个已配置监管周期；真实等待不计失败。记录用户干预次数、完成率、首次有效动作及交付延迟、无效唤醒数和模型消耗；比较原版与新候选。三次轨迹不是统计充分保证，只是上线前最低行为验收；后续按真实运行复盘。

## 7. 三轮方案 Review 记录

### R1 — 来源语义与能力覆盖
发现：此前把两份参考分成两套层，使用模块存在作为完成；遗漏已订阅事件直通、跨 Run 输入恢复、Outbox 送达语义和外部 Watchdog 的真实职责。纠正：第 3/4 节统一能力矩阵与生命周期，使用同一 Engine/Todo/Worker/Action，参考原型未实现项单独保留验收，不能声称直接复制即可。结论：方案覆盖目标机制，可以进入可靠性审查。

### R2 — 执行可靠性与权限
发现（基线代码核对）：store.prepare_wake 一批收集多 Todo；store.settle 对 turn-end 的 prepared/unknown action 可直接抛 Conflict，即便显式 defer_unknown，导致一个未知动作阻塞整批；begin_action 绑定活动 wake，使 intent 持久化不等于独立执行队列；group.deliver_queued 把 started 作为确认而不证明读取；outbox.seen 不是外部交付。纠正：第 4.2/4.3/4.4 节要求每事件处置、任务隔离、真实 receipt、可恢复队列与输出重试，未知操作不盲重放，权限/身份/version 重新核对。结论：通过设计审查；需 A/D 代码和真实验收验证，不给当前实现通过结论。

### R3 — 实施、迁移、验收与独立监督
发现：直接大改所有模块、切换现有生产 Profile 或增加常驻 LLM 管理者，会复现原来的管理失效；旧 P0 真实两次 Codex retirement 和局部回归不足以证明完整工作。纠正：第 5/6 节按实际依赖先交付一个真实闭环，再扩大并发/来源；保留原 Taskbook/Session/权限，隔离测试后才切换；Watchdog 独立于主运行但复用执行权；保留真实阻塞和失败轨迹。结论：通过设计审查，批准从 A 开始工程实施。三轮为主控逐项审查，不冒充独立审查 Agent 的结论；实施 PR 仍需独立代码审核和真实验收。

## 8. 当前开始点与交付限制

先针对 R2 的整批阻塞问题增加可复现回归并修复。复用现有原分支和 Store；不启动重复开发 Worker，不覆盖原 HC 会话未发送草稿。保留 478bef5 及此前证据。方案审批仅授权执行已交办的研发，未新增生产发布、合入或其他权限。运行完成后以实际 commit、测试结果和剩余未验收能力更新现有 Todo。

### A1 实施记录（2026-12-13）

- 原版两个新增回归均复现失败：同批次未知 Action 使 Worker turn-end 无法结算。
- 本轮沿原 Store 修改：显式 defer_unknown 时将相关 Todo 的 Inbox 原事件保留为未处理，解除对其他 Todo 的 Wake 阻塞；等待对账的事件在实际回执确认前不重复触发；定时器只用于检查未决动作，旧回执不能抵销新事件。已知未发生时允许按原动作约束再次执行。
- 回归：test_state、test_product、test_patrol、test_local_goal、test_driver 共 67 项通过；三个新增用例覆盖跨重启隔离、旧回执因果关系、对账定时器与已知未发生后恢复。原始 RED/GREEN 日志保存在当前工作区 .scratch/hoopoe-retirement-p0/unified-action-isolation-{red,green}.log。
- 仅为 A 的首个实现切片；独立 effect dispatcher、完整 Source/Input 生命周期、Watcher 独立运行、实际多任务端到端验收仍未完成，不因此启用新自动监管。
