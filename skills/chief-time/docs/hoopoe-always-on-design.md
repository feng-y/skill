# SuperAgent 通用底座与 Hoopoe 应用建设方案

版本：2026-12-13 v2.1（用户新增多模块复用要求，修订 v2.0）
状态：方向与组件边界已明确；通用底座代码归属需先核实 Rook 已有实现，再完成针对该实现的架构复审。未通过完整底座验收前，不进行 Hoopoe 的运行机制迁移。组件设计见 [superagent-component-design.md](superagent-component-design.md)。
原实施记录：git 852a132 / 7a6414f；PR #213 保留现有 Hoopoe 应用修复与证据。

## 1. 架构决定

SuperAgent 是通用 Always-on Agent 运行机制；Anthropic 的完整公开架构是第一基线。DeepSeek SuperAgent 参考实现提供经过研发场景验证的补充设计，按实际必要性采用。Hoopoe 是 SuperAgent 上的个人工作与研发监管应用，不是 SuperAgent 本身，不能让 HC、Chief、Todo、MR 或研发交付语义决定通用底座的结构。

第一阶段先完整实现并独立验收 SuperAgent。第二阶段复核通用能力不足之处，吸收 DeepSeek 必要的增强。第三阶段让现有 Hoopoe 应用接入已验收底座，迁移其重复运行机制；不重建现有业务界面、工作状态、原生 Session、Rook 任务或项目事实。已有研发照常推进。

来源：
- Anthropic 官方 [Building always-on agents](https://claude.com/resources/articles/building-always-on-agents)，2026-11-13。依据 custom build 的完整机制，不声称获得 Claude Managed Agents 内部源码，也不依赖托管产品替代自建能力。
- [DeepSeek SuperAgent 公开参考代码](https://github.com/deepseek-ai/dsh-superagent-prototype)，固定 8c32a9dc5d72c033816c6a8110b37f40cf94fba4。已核对 docs/001-domain.md、002-authorization.md、003-execution.md、007-architecture.md，及 core/engine、intake、tickets、assignments、app/runtime、effects、passes、sessions、outbox、executor/dsh。README 明确原型不是完整文章设计或生产实现。
- 当前 Hoopoe：skills/chief-time/src/chief_time/{store,cli,bridge,group,delivery,lifecycle,survey,retirement}.py。原包是应用而非通用底座。skill 仓库当前未发现独立 superagent 包；Rook origin/main 有 tests/superagent-inbox.test.ts、superagent-memory-runtime.test.ts、superagent-memory.test.ts、superagent-recovery.test.ts。尚未判定这些实现可以作为通用底座。

## 2. 目标架构：唯一通用运行机制

```mermaid
flowchart TD
  H[Hoopoe application] --> P[Application contract: instructions / tools / policy / sources / channels]
  Q[Independent non-HC application] --> P
  P --> I[Durable Event Inbox]
  T[Timer store] --> S[Scheduler]
  S --> I
  I --> W[Inbox Worker]
  W --> R[Run in new or resumed Session]
  M[Durable Memory] <--> R
  G[Permissions / deferred calls] <--> R
  R --> T
  R --> O[Outbox]
  O --> D[Dispatcher]
  D --> U[User or application channel]
  U --> I
  R --> X[Runtime adapter]
```

五项基础构件均是通用底座责任。Inbox Worker、Scheduler、Dispatcher 是各自独立的后台职责，不是三个 LLM，也不必各建一个微服务。运行器与持久状态、执行环境分离。Hoopoe 通过应用契约提供工作目标、监管工作方式、业务工具和业务权限；它的业务状态可以引用底座的 Event/Run/Session/Effect 标识。

### 2.1 多模块复用与组件边界

SuperAgent 必须是一个有独立公共 API 的可复用组件，不是只给 Rook 内部或 Hoopoe 使用的运行层，也不预设为独立服务。

- **公共 API**：组件以 package 形式发布，声明 `package.json`、`exports` 与版本；消费者只从公共入口引用，不能 deep import 内部文件。只把文件移进 `src/superagent/` 不算边界。
- **依赖方向**：业务模块（Rook Bot、Rook Work、Rook 故障处理、Rook Automation、Hoopoe）依赖组件；组件只依赖 ports，不反向依赖 Rook Kanban/Bot/Chat 业务表、HC、Git 或任何应用类型。
- **Adapter 归业务**：业务提供事件源、指令/工具/权限策略、运行时、持久存储/输出 adapter；组件负责事件、Timer、Run、Deferred、Memory、Outbox 的通用生命周期。业务状态（Todo、Kanban、MR、HC 终端、监管判断）留在调用方。
- **部署**：多个模块可共用一个宿主进程，也可各自独立实例化；不要求独立服务或网络 API。
- **隔离**：以 `module + owner + workRef` 作为 scope，事件、Timer、Memory、Deferred、Outbox、Run 全部按 scope 隔离；跨模块协作必须显式授权，默认拒绝。
- **普通 Chat**：保留现有约束，只有显式路由的 adapter 才把消息提交给 SuperAgent，不自动捕获全部 Chat。
- **复用优先**：先提取现有 Rook 的 `AgentEventInbox`/`AgentTimers`/`DeferredRequests`/`Memory*`/Run 租约/Outbox 状态机，再补 port 和缺失契约，不新写第二套 Scheduler、Inbox、Run recovery 或 Outbox。

详细 package/exports、ports、复用矩阵、验收与实施顺序见 [superagent-component-design.md](superagent-component-design.md)。

## 3. P0：完整复现 Anthropic 的机制

| 基础构件 | 必须实现的契约 | 独立验收 |
| --- | --- | --- |
| Event Inbox | 所有来源先持久化 ready events，再通知消费方；稳定 source/event id 去重、快速 ack、状态跟踪；每个 inbox 同时只有一个活跃消费方；支持批处理、恢复原 session 或创建新 session | 重复、并发、进程崩溃、消费中新增输入均不漏事件或重复启动竞争 Run |
| Timers | 独立 durable timer store，仅到期事件进入 Inbox；支持 Agent 自主创建的 Follow-up 与用户配置的 recurring Schedule。Scheduler 按固定周期扫描，单次标完成、周期计算下一次到期并原子入箱。Timer 不直接启动模型，不依赖 HC/外部 Source/当前 Session | Session 结束后仍触发；Provider/Source 不可用时事件不丢；重启、并发 Scheduler、取消、重复周期及漏跑策略可验证 |
| Memory | 跨 Run 持久化用户 instructions、user notes、past messages/reported、task progress。每次 Run 加载必要指令、索引、已告知信息与相关进度；事实在外部系统时只保存指针；保存更新，不依赖旧聊天全文；支持压缩/新 session | 更换原生 Session、进程重启和上下文压缩后，能恢复进度及用户修正，不重复通知、不扩权 |
| Permissions | 工具调用的允许、拒绝、延期；持久权限/授权依据、最小权限；敏感凭据通过环境外的既有受控代理/适配器注入，不进模型上下文；自动批准/拒绝策略；Deferred Call 持久化 continuation 和请求，Run 结束，用户答案作为 Event 恢复原调用或进行等价可证明续接；等待不阻塞其他事件 | 恢复前重新核对身份、权限与版本；允许/拒绝/延期/用户回复/撤权均有真实结果；另一独立任务继续；不通过 Prompt 伪造权限 |
| Outbox | 独立 durable outgoing message store 与 Dispatcher；稳定 message id、发送回执、失败重试、可确认失效；支持安静结束、发送结果、需要决策的请求；用户答案重新进入 Inbox | Channel 临时失败、重启、回执不确定时不丢失或盲重发；已读不冒充送达；任务结果与通知状态分离 |

Run/Session 是贯穿五构件的完整循环：Inbox Worker 领取 ready events -> 启动或恢复 Session -> 加载必要 Memory 与权限 -> 执行 agent loop -> 保存进度、后续 Timer、待延期调用和结果 -> 处理完事件 -> 释放 Run；无事件时不消耗模型。短 Run 不等于业务目标完成。运行状态、授权的外部副作用、待交付输出须具备因果标识及可靠恢复。运行器适配原生 Codex/Claude Code/Pi，不把任何一个具体 Runtime 当作底座。

Timer 必须是 P0 核心实现与验收，不能降级成监督 fallback。调度职责可独立于 Inbox Worker 工作，同一持久存储允许复用。周期表达至少先支持明确时间、固定周期；时区、日历及遗漏 occurrence 的规则明确定义并按用户任务需要扩展，不能让重启产生无限补跑。使用稳定 occurrence id、事务内更新 timer 与写入 inbox。暂停区别于删除/取消；是否补跑由明确策略决定。

## 4. P1：根据 DeepSeek 补足必要通用能力

以 P0 实际端到端结果为基线，逐项证明必要性，不引入第二套框架。

| 补充能力 | 归属和理由 |
| --- | --- |
| Source / Channel、Trigger 去重与游标、Thread 订阅 | 通用事件适配与路由能力；应用决定哪些外部事件相关、哪些只是上下文 |
| Durable Effects | 通用外部操作的意图、领取、回执、幂等/对账、有限重试；跨 Run 的执行不能丢失；未知结果只阻塞相关操作/任务 |
| 任务与执行分配、并发与输入投递 | 多工作并发时提供可复用的工作标识、执行生命周期、输入送达/读取、恢复与隔离；具体 Ticket 业务、完成标准和 Mandate 的领域解释由应用负责。避免平行任务事实源 |
| 独立 Watchdog | 底座负责运行器、消费、调度与投递健康和异常恢复；应用提供业务进展、停滞及纠偏判断。复用同一授权/执行入口，不另建常驻主管 |
| 主动触发与订阅 | 现有来源和权限下主动处理；上下文不授予权力。投机执行、特定平台机器人、GitHub 合入规则不强制纳入底座 |

公开 DeepSeek 原型不是 P0 完整实现的替代品；不得为了复制其研发领域模型而将 generic core 限定于 PR/工单/HC。

## 5. Hoopoe 应用责任

Hoopoe 的 Soul/工作方式、用户目标管理、HC Agent 发现和接管、研发质量审核、任务拆解/回派、权限内合入、发布验收、正常退役、业务进展判断和经验学习留在应用层。它使用 SuperAgent 的 events/timers/memory/permissions/outbox/run/effects。Rook Task、Git 仓库、CI 与原生会话继续是各自事实权威。Hoopoe 本身不应维持另一套 Scheduler、Inbox Worker、Run recovery 或 Outbox delivery。当前 Todo/Worker/Action/Wake 的业务及基础职责需要分离，迁移时保留已有身份、证据、未决输入、授权和历史引用。没有通过底座验收不切换生产 Profile。

## 6. 实施、Review 与 Gate

0. 先核实已有 Rook SuperAgent 的代码、包、运行入口、Anthropic 五构件与独立性；对照 chief-time 当前实现。明确可复用的通用 owner 与包边界，选定实现位置；不按文件名判断能力，不创建第三套重复机制。若 Rook 可独立提取，优先提取通用层；否则使用现有仓库中独立的通用包，Hoopoe 通过稳定接口依赖它。技术栈/仓库选择需有实际复用和迁移依据，不预设新仓库。边界必须是带 `package.json`/`exports` 的 package，不能只是目录；依赖方向、adapter 与部署/实例边界按 [superagent-component-design.md](superagent-component-design.md) 执行。
1. 按 Anthropic 五构件和完整 Run/Session 循环实现通用 P0；先做一个不依赖 Hoopoe、HC、Git、Rook server 的真实应用，通过明确用户指令、独立 Follow-up、周期 Schedule、跨 Session Memory、延期审批、可靠 Outbox 完成工作。优先利用原生运行时适配器和现有可复用代码。
2. 用上述通用应用的真实轨迹验证 crash/restart、重复事件、权限延期、跨 session、Timer/Scheduler、Outbox 失败及恢复；同时用两个语义不同的业务模块接同一公共 API，验证 scope/权限/Outbox 隔离、无反向依赖、无第二套运行机制。全部五构件与多模块实证通过后再进入 P1。
3. 结合 DeepSeek 的具体代码和真实多任务反例，补足第 4 节必要增强，验证任务独立性、后台执行与回执恢复。
4. Hoopoe 作为首个真实业务应用接入。对存量 Idle/Done/Blocked、CI 绿色但审查失败、MR 已合入仍 Working、原生 Session 恢复、用户草稿保护做端到端验收；至少三次独立轨迹含故障及多任务顺序，用户不需要反复发送继续。零丢失授权事件、零重复已确认操作、零无证据完成、零越权；可执行任务不无故超过已配置监管周期。保留真实用户/外部阻塞。独立记录 ChatGPT 代办与 Hoopoe 自主完成，不以单测、Prompt Eval 或 Working 数当最终验收。

Review 修订：R1（职责）：用户明确 SuperAgent 是底座、Hoopoe 是应用，撤销 v1.0 将两者合一的判断。R2（实现依赖）：严格以 Anthropic 五构件先行，Timer/独立消费方/Dispatcher/Memory/延期权限完整验收，DeepSeek 必要能力后补。R3（工程复用）：当前 Rook 已发现 SuperAgent 相关测试，必须继续核实实际实现与通用性，先关闭 owner/包边界再批准通用实现；不把现有 Hoopoe 修复当作 P0 完成。代码级复审已完成，结论见 [superagent-phase0-review.md](superagent-phase0-review.md)：现有构件可抽离程度分层明确，但 Event Inbox 的 per-event 契约与独立 Scheduler owner 尚未由 Rook owner 确认。R4（复用边界）：用户明确 SuperAgent 必须做成多模块可复用的组件，不是 Rook 内部或 Hoopoe 专用底座，也不预设独立服务；仅移目录不构成边界，必须有 package/exports、稳定公共 API、明确依赖方向、adapter 与部署/实例边界。修订见 [superagent-component-design.md](superagent-component-design.md)。在 owner/包边界关闭前，不宣布设计全部实施通过，也不批准新实现。

## 7. 已有工作保留与当前状态

- 478bef5：现有 Hoopoe 应用初次 Idle、Blocked 事件处置。
- 7a6414f：现有应用未决 Action 隔离与 Inbox 保留；67 项相关回归通过。此项不等于通用 Effect dispatcher。
- 上一轮已复现 Timer 依赖 HC 观察成功的缺陷；66 项相关回归通过的修复将作为现有应用兼容性修复保留，不计入通用底座完成度。真正独立 Scheduler、周期 Schedule 与非 HC 场景仍须在通用 P0 验收。
- 原 t25p 会话的未发送草稿保留；当前生产 Profile 不切换、现有研发不停止、不扩大 merge/deploy 权限。
