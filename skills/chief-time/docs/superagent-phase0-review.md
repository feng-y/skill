# SuperAgent v2.0 Phase 0：Rook 代码级架构复审

复核对象：Rook `f761bf8e`（`Merge branch 'release_fix/bot-thread-ask-chat-20261211' into 'main'`）。
本文件只做复审与方案，不批准实现，不迁移生产 Hoopoe，不改生产 Profile、权限或部署。

修订：2026-12-13。用户新增多模块复用要求后，第 5.2 节撤回“Rook 内 `src/superagent/` 子包”提案，改为带 `package.json`/`exports` 的 workspace package；第 6 节增加两个业务模块接同一公共 API 的验收，第 8 节调整最小顺序。完整设计见 [superagent-component-design.md](superagent-component-design.md)。

## 1. 结论

Rook 已经有一套真实的 Always-on 运行代码，不是空壳，也不是只存在于测试里。它分布在：

- `src/agent-event-inbox.ts`：按 key 的工作索引与推进循环。
- `src/agent-timers.ts`：持久 timer 定义与到期扫描。
- `src/deferred-requests.ts`：持久 deferred 请求、审批与消费。
- `src/memory/spaces.ts`、`src/memory/jobs.ts`：跨 Run 的 Memory 与跨 Backend 的后台学习。
- `src/bot-conversations.ts`、`src/agent-tasks.ts`：两个真实消费者，分别处理 Bot 对话事件和 Task 事件。
- `src/chat/store.ts`、`src/chat/queue.ts`、`src/chat/manager.ts`：真实 Run/Session 循环、租约、恢复与原生运行时适配。
- `src/timer.ts`：进程内的固定周期扫描入口。

可抽离程度按层不同：

| 能力 | 现有实现 | 与通用 P0 的差距 | 结论 |
| --- | --- | --- | --- |
| Event Inbox | `AgentEventInbox` + 消费者自存事件 | 只有 key 索引，没有通用 per-event 持久记录、ack 与状态跟踪 | 可抽离骨架，契约需补一层 |
| Timers | `AgentTimers` + `fireTimerPartition` 事务内入箱 | 无独立 Scheduler owner；依赖 Rook server 进程；pause 未建模 | 核心可复用，调度入口需独立 |
| Memory | `MemorySpaces` + `MemoryJobs` | 与 Chat Run/message 身份耦合；跨 Run 语义已具备 | 可抽离，需把 Run 来源做成适配器 |
| Permissions / Deferred | `DeferredRequests` | 只有 Wait/Approval 存储；工具权限引擎不在这一层 | 可抽离，continuation 归消费者 |
| Outbox | `KanbanOutbox` | 绑定 Kanban 表和企微通知列，不是通用 Dispatcher | 只能做参考实现，不能直接复用 |
| Run/Session | `ChatManager` + `ChatStore` + `ChatQueue` | 完整但绑定 Chat；没有独立于 Chat 的 Run owner | 可抽离为 RunHost 契约 |

所以“优先提取现有 Rook 通用层”是成立的，但必须先关掉两个边界问题：

1. **Event Inbox 不是 Anthropic 要求的 per-event durable inbox。** 它保存的是“这个 key 还有工作”，事件本身由 `BotConversations`/`AgentTasks` 各自另存。通用层要不要提供 per-event 记录、ack 和状态，必须由 owner 决定。
2. **Scheduler 目前是 Rook 进程里的 `setInterval`。** 持久状态是独立的，但扫描入口不独立。通用 P0 的“独立 Scheduler”不能靠再写一套，而应把 `startTimer` 抽成可单独启动的调度器，消费者仍各自持有事务。

## 2. 复核方法与边界

逐项读了 `f761bf8e` 的源码和测试，不按文件名判断能力：

- `git -C /code/b/rook show f761bf8e:src/agent-event-inbox.ts`
- `git -C /code/b/rook show f761bf8e:src/agent-timers.ts`
- `git -C /code/b/rook show f761bf8e:src/deferred-requests.ts`
- `git -C /code/b/rook show f761bf8e:src/memory/spaces.ts`
- `git -C /code/b/rook show f761bf8e:src/memory/jobs.ts`
- `git -C /code/b/rook show f761bf8e:src/bot-conversations.ts`
- `git -C /code/b/rook show f761bf8e:src/agent-tasks.ts`
- `git -C /code/b/rook show f761bf8e:src/chat/store.ts`
- `git -C /code/b/rook show f761bf8e:src/chat/queue.ts`
- `git -C /code/b/rook show f761bf8e:src/chat/manager.ts`
- `git -C /code/b/rook show f761bf8e:src/timer.ts`
- `git -C /code/b/rook show f761bf8e:src/kanban-outbox.ts`
- `git -C /code/b/rook show f761bf8e:src/configuration-store.ts`
- `tests/superagent-inbox.test.ts`、`tests/superagent-recovery.test.ts`、`tests/deferred-requests.test.ts`、`tests/memory-jobs.test.ts`、`tests/memory-spaces.test.ts`、`tests/kanban-outbox.test.ts`、`tests/timer-slots.test.ts`

测试需要 MySQL（`ROOK_TEST_MYSQL_SOCKET`、`ROOK_TEST_MYSQL_DATABASE`）。本次环境没有这两个变量，所以**没有运行 Rook 测试**；下面的结论是源码与测试断言级结论，不冒充回归通过。真实运行证据需要 Rook owner 在其测试环境复跑。

## 3. 逐构件复审

### 3.1 Event Inbox

已有语义：

- `AgentEventInbox<Key, Work>`（`src/agent-event-inbox.ts:7`）按 partition 保存一个 key 数组作为索引，每个 key 再保存一份 Work 文档。
- `advance()`（`:28`）在同一事务里读索引，再逐个 key 调用消费者提供的 `step`；没有 per-event 记录、ack、失败计数或状态机。
- 两个真实消费者：
  - `BotConversations` 用 `AgentEventInbox<string, Conversation|null>`，事件另存为 `agent-inbox-event` 文档，`eventKey = deterministicUuid([partition, key, requestId])`（`src/bot-conversations.ts:186`）。
  - `AgentTasks` 的 `TaskInboxStore extends AgentEventInbox<number, TaskAgentInbox>`（`src/agent-tasks.ts:205`），把 Task 的批次和输入放在 Work 文档里。
- 去重来自稳定 id 加事务内先读后写：`submit` 先读同 `requestId` 的 Message 文档，再检查 `pending` 队列（`src/bot-conversations.ts:755`）。
- 单消费者推进来自对同一 Work 文档的行锁与状态重读：`step` 在真正执行前再次 `read(..., true)` 并核对 `pending[0]`（`:1005`）。

缺口：

- 没有“所有来源先持久化为 ready event”的通用事件表；事件是否落地取决于消费者。
- 没有 per-event ack/状态跟踪，无法在不读消费者业务文档的情况下回答“这一条事件处理到哪一步”。
- 没有通用批处理、source 注册或事件级失败重试语义。
- `advance()` 本身不加租约；它依赖每个 key 的文档锁，这对“同一 key 同时只有一个活跃消费方”够用，但不是可移植的 Inbox 契约。

判断：骨架可抽离，但不能把 `AgentEventInbox` 直接称为 Anthropic 的 Durable Event Inbox。要补的是契约，不是重写推进循环。

### 3.2 Timers

已有语义：

- `AgentTimers<Timer extends {dueAt:number}>`（`src/agent-timers.ts:7`）把一份 timer map 持久化在一个 scope/partition 文档里；`due()` 读事务快照并排序到期项（`:19`）。
- `BotConversations.fireTimerPartition`（`src/bot-conversations.ts:665`）对每个到期项开事务：重读 timer，核对 `scheduleId` 与 `dueAt`，验证 binding 仍有效，然后用 `deterministicUuid([scheduleId, dueAt])` 作为 occurrence id 提交事件；一次性 timer 删除，周期 timer 用 `nextAgentTimerAt` 推进 `dueAt`。入箱和推进在同一个事务里。
- 周期计算在 `nextAgentTimerAt`（`src/agent-timers.ts:26`）。
- `startTimer`（`src/timer.ts:4`）每 5 秒扫一次，且每个后台职责有独立槽：automation、kanban、通知、outbox、memory jobs 互不阻塞（`tests/timer-slots.test.ts`）。

缺口：

- `startTimer` 是 Rook server 进程内的 `setInterval`，不是独立 Scheduler 进程；没有 Rook server 就没有扫描。
- 多个 Backend 同时扫描不是错误的：事务重读与 `scheduleId/dueAt` 核对保证只有一次入箱。但“并发 Scheduler”的验证目前只覆盖 BotConversations 的两个 manager（`tests/superagent-inbox.test.ts` 的 `stepTimers`）。
- 没有 pause 语义，只有改写或删除 timer。
- 没有明确的漏跑策略；停机期间错过的周期只会按当前 `dueAt` 触发一次，不会无限补跑，但没有把这个行为写成契约和测试。
- Timer 的消费者是 `BotConversations`；`AgentTasks`、`Kanban`、`MemoryJobs` 各自使用 `AgentTimers`，说明存储层可复用，但调度入口仍分散。

### 3.3 Memory

已有语义：

- `MemorySpaces`（`src/memory/spaces.ts:148`）有 user/workspace/automation 三类 space，学习入口 `learn`（`:254`）用不可变 mutation digest、期望 revision 和来源存活性检查提交。
- `unprocessed`（`:314`）按 Session 的 `upTo` 水位与在线学习集合去重，旧消息不会重复学习。
- `MemoryJobs`（`src/memory/jobs.ts:43`）把每个 space 的后台学习做成持久 job：`enqueue`（`:59`）在受理 Run 的同一事务里追加 source；`claim`（`:113`）写入带 `until` 的租约；`settle`/`holds` 在每次提交时核对 claim id 与时钟；跨 Backend 可接管；`dispatch`（`:98`）按 dueAt 扫描。
- 学习窗口、attempts、consolidate、空索引 probe 都有明确常量与注释（`memoryJobWindowMs`、`memoryJobLeaseMs`、`memoryJobProbeMs`）。
- `memory-off-sql.test.ts` 明确验证没有 Memory 活动时不增加 Run/Queue 路径的 SQL。

缺口：

- `MemoryJobs` 的来源是 Chat 的 `sessionId/runId/messageId`，`deps.run` 读的是 `ChatSession`；通用层需要把“Run 来源”做成适配器，而不是直接依赖 ChatStore。
- `MemorySpaces` 使用 `ChatError` 作为错误类型；抽离时要换成通用错误或让调用方映射。
- 跨 Session 的恢复已经具备，但“更换原生运行时/上下文压缩后恢复进度”还需要独立应用的真实轨迹，不能只凭单元测试。

### 3.4 Permissions / Deferred

已有语义：

- `DeferredRequests`（`src/deferred-requests.ts:97`）持久化 `open`（`:100`）、`answer`（`:140`）、`consume`（`:169`）、`consumeInput`（`:179`）、`invalidate`（`:198`）。
- 审批绑定不可变 operation 与其 digest；答案按 digest 幂等；重复答案返回第一次 receipt；答案带 option 时 option 是答案的一部分（`:140` 附近）。
- 状态机覆盖 `open/answered/approved/denied/consumed/invalidated`。
- `BotConversations` 在 `answer` 后把用户答案重新 `submit` 成事件（`src/bot-conversations.ts:550` 附近），并用 `consumeInput` 防止同一答案重复消费。

缺口：

- 这一层只负责“请求/答案”的持久化，不负责工具权限判断；允许/拒绝策略在 Agents/grants 层。
- continuation 是消费者自己实现的：`BotConversations` 把答案变成新事件；通用契约需要把“恢复原调用或等价续接”写成消费者必须满足的条件，而不是由 DeferredRequests 保证。
- 没有独立的“Run 结束、等待不阻塞其他事件”的通用测试；现有证据在 `superagent-recovery.test.ts` 与 `deferred-requests.test.ts`，需要迁移到新边界后复跑。

### 3.5 Outbox

已有语义：

- `KanbanOutbox`（`src/kanban-outbox.ts:16`）有持久 pending 索引、稳定 key `${taskId}:${kind}`、按 recipient 链式推进、失败重试（最多 3 次）、`unconfirmed` 状态与 `finish` 收尾、`enqueue` 去重（`:28`）、`dispatch` 扫描（`:101`）。
- 它明确区分“prepare 成功”和“send 成功”：先 `updateQueued` 标记 `unconfirmed`，发送失败不会盲重发到已结算的接收人。
- `tests/kanban-outbox.test.ts` 覆盖重启、并发 Dispatcher、旧 recipient 的 prepared send 不匹配新 entry 等场景。

缺口：

- 绑定 `rook_kanban_task_v1` 的 `assignee_notice/admin_notice` 列，发送实现是企微（`WecomNotSent`）。
- 没有通用 outgoing message store、通用 recipient/channel 抽象、稳定 message id 的通用契约；`KanbanOutbox` 只能作为“可靠 Outbox 长什么样”的参考，不能直接当通用 Dispatcher。
- 用户答案重新进入 Inbox 的链路在 `BotConversations`，不在 Outbox 内。

### 3.6 Run / Session 循环

已有语义：

- `ChatStore`（`src/chat/store.ts:281`）用 Session 行的 `active_run_id`、`lease_expires_at`、`execution_instance` 实现 Run 租约；租约用数据库时钟核对（`:186`、`:231`）。
- `recoverSession`（`:1462`）恢复失联 Run；`leasedRunState`（`:1422`）读租约内的 Run 状态。
- `ChatQueue`（`src/chat/queue.ts:108`）用 `requestId` receipt 和 per-session Queue 文档做受理去重；`append` 在同一事务里写 receipt（`:227`）。
- `ChatManager` 负责原生运行时适配、上下文检查点、handoff、lease 维护、Memory 入队（`src/chat/manager.ts`）。
- 恢复类测试：`superagent-recovery.test.ts`、`recovery-acceptance.test.ts`、`recovery-drills.test.ts`、`pi-lease-recovery.test.ts`、`native-file-recovery.test.ts`。

缺口：

- Run 的身份、Session、Queue 都绑定 Chat 域；没有独立于 Chat 的 RunHost 契约。
- Inbox 的“处理完事件后释放 Run”由消费者调用 ChatManager 完成，不是通用循环的一部分。
- 原生运行时适配器（Pi/Codex/Claude Code）已在 `chat/native` 与 `pi-*` 中，但入口仍从 Chat 进入。

## 4. 业务依赖清单

| 依赖 | 被谁使用 | 是否通用 | 处理方式 |
| --- | --- | --- | --- |
| MySQL `ConfigurationStore`（加密文档、revision、事务） | 所有构件 | 通用存储底座 | 保留为底层 port；不要求换库 |
| `owner='default'` / partition | Inbox、Timers、Deferred、Outbox | 单租户假设 | 抽离时把 owner/partition 变成参数 |
| `ChatError` | Deferred、Memory、Timers 调用方 | Chat 域错误 | 抽离时替换为通用错误码或适配 |
| Chat Session/Run/Queue | MemoryJobs、Deferred continuation、Run 循环 | 业务域 | 定义 RunSource/RunHost port |
| Rook Kanban 表与企微 | KanbanOutbox | 业务域 | 复用其 pending/retry/unconfirmed 状态机；通用 Outbox 只保留 recipient/body/messageId，Kanban/企微作为 adapter |
| Agents/grants | Deferred 审批、消费者 | 业务域 | 留在应用层 |
| Rook server 进程 | `startTimer` | 部署形态 | 抽出可独立启动的 Scheduler |

## 5. 可复用 owner、包边界与接口

### 5.1 Owner

建议由 **Rook 通用运行层 owner**（当前维护 `agent-event-inbox.ts`、`agent-timers.ts`、`deferred-requests.ts`、`memory/*` 的人）持有通用契约；Hoopoe 只做应用适配。依据是这些文件已经被三个以上互不相同的业务使用：

- `AgentTimers`：`agent-tasks.ts`、`bot-conversations.ts`、`memory/jobs.ts`、`kanban.ts`。
- `AgentEventInbox`：`agent-tasks.ts`、`bot-conversations.ts`。
- `DeferredRequests`：`agent-tasks.ts`、`bot-conversations.ts`、`chat/manager.ts`。

这不是按文件名推断，而是调用点证明的复用。

### 5.2 包边界（2026-12-13 修订）

用户新增要求：SuperAgent 必须是多模块可复用组件，不能只给 Rook 内部或 Hoopoe 使用，也不预设独立服务。因此**“在 `src/superagent/` 下移目录”不是可复用边界**，本文件不再采用该提案。

修订后的边界：

- 在现有 Rook 仓库内建 workspace package `packages/superagent-core`，有独立 `package.json`、`exports`、`tsconfig`、版本号和构建产物。
- 消费者只从 `@rook/superagent-core` 公共入口引用；不提供 deep import。
- 组件只依赖 ports，不 import `src/kanban*`、`src/bot*`、`src/chat*`、`src/agent-*`、HC、Git 或应用类型。
- 业务 adapter 在 package 外：Rook Bot/Work/Automation、Hoopoe 各自提供事件源、策略、runtime、存储/输出 adapter。
- 可以共用一个宿主进程，也可以独立实例化；不要求独立服务。
- Scope 为 `module + owner + workRef`；跨模块协作必须显式授权。

完整方案见 [superagent-component-design.md](superagent-component-design.md)。若 Rook owner 不接受 workspace package，第二选项是独立 npm 包；这需要 owner 决定，不能退回“仅移目录”。

### 5.3 接口草案（只定语义，不定实现）

```ts
// 事件先落地，再推进；稳定 id 去重；状态可查询。
interface EventInbox<K, E> {
  submit(event: E & { eventId: string; key: K }): Promise<{ duplicate: boolean }>;
  ready(limit: number): Promise<Array<{ eventId: string; key: K }>>;
  ack(eventId: string, outcome: 'done' | 'failed' | 'deferred'): Promise<void>;
}

// Timer 只产生到期事件，不启动模型。
interface TimerStore {
  put(timer: { scheduleId: string; dueAt: number; intervalMinutes?: number; payload: unknown }): Promise<void>;
  due(now: number): Promise<Array<{ occurrenceId: string; scheduleId: string; dueAt: number; payload: unknown }>>;
  advance(scheduleId: string, dueAt: number): Promise<void>;
  cancel(scheduleId: string): Promise<void>;
}

// Deferred 只保存请求/答案；continuation 由消费者证明。
interface DeferredStore {
  open(request: DeferredOpen): Promise<{ duplicate: boolean }>;
  answer(waitId: string, answer: DeferredAnswer): Promise<{ duplicate: boolean }>;
  consume(waitId: string, digest: string): Promise<boolean>;
  invalidate(workRef: string, reason: string): Promise<void>;
}

// Outbox 的责任是“结果与通知分离”，不是业务通知。
interface Outbox {
  enqueue(message: { messageId: string; recipient: string; body: string; workRef: string }): Promise<void>;
  dispatch(now: number, signal: AbortSignal): Promise<void>;
}
```

`RunHost` 需要覆盖：受理、领取、租约、恢复、释放；Memory 需要 `RunSource` port（sessionId/runId/messageId 由应用提供）。所有 port 的第一个业务参数是 `Scope`；接口不要求照抄上面的形状，但必须让任何业务模块都不依赖 Rook 的业务表，也让 Hoopoe 不依赖 Rook 的业务表。

## 6. 验收方案（不依赖 Rook server、HC、Git）

目标：用一个独立应用证明五构件和 Run/Session 循环，再用两个语义不同的业务模块证明同一公共 API 可复用，而不是只用 Rook 自己的测试。

### 6.1 独立宿主应用

应用形态：一个只 import `@rook/superagent-core` 的“研究助理”进程，只依赖组件包与 MySQL；不启动 Rook server，不读写 Kanban/Bot 表，不调用 HC，不访问 Git。运行时只接一个原生适配器（优先复用 Rook 已有的 Pi/Codex/Claude Code 适配器，但不经过 Chat 业务层），工具集只有临时工作区的读文件/写文件。

真实工作流：

1. 用户消息创建事件，Run 执行并把结果写入工作区。
2. 用户不追加消息，独立 follow-up timer 在 Session 结束后触发下一次 Run。
3. 用户配置固定周期 schedule，停机一段时间后按明确的漏跑策略只补一次或标记 missed。
4. 第二次 Run 使用新原生 Session，仍能读到跨 Session Memory 和用户修正。
5. 第一次 Run 遇到需要用户批准的写操作，Run 结束，等待不阻塞其他事件；用户批准后恢复等价续接。
6. 结果通过 Outbox 发送；Channel 第一次返回不确定，重启后不盲重发、不丢消息。

必须真实复现的场景与通过标准：

| 场景 | 操作 | 通过标准 |
| --- | --- | --- |
| 重复事件 | 同一 eventId 提交两次 | 只启动一个 Run；第二次返回 duplicate |
| 并发消费者 | 两个进程同时推进同一 key | 只有一个 Run；另一个空转或失败后不重复 |
| 崩溃恢复 | Run 执行中 kill 进程 | 重启后恢复或新建 Session；外部副作用不重复 |
| Session 结束后 Timer | 关闭 Session 后等待 | Timer 到点触发新 Run；不依赖当前 Session |
| 周期与停机 | 停机跨过多个 occurrence | 不无限补跑；missed 策略可观察 |
| 跨 Session Memory | 换原生 Session 并压缩上下文 | 进度和用户修正仍在；不重复通知、不扩权 |
| Deferred 审批 | 审批前重启，另一事件同时到达 | 审批状态不丢；另一事件继续；批准后只消费一次 |
| Outbox 不确定 | 发送回执不确定后重启 | 不盲重发；重试有上限；最终状态可查询 |
| 撤权/版本变化 | 审批后撤销权限或改版本 | 恢复前重新核对，拒绝执行并有真实结果 |

验收物：应用源码、运行脚本、每个场景的脱敏轨迹（事件 id、Run id、timer occurrence id、outbox message id、退出码）、可重跑命令。不把 `.scratch` 本地未跟踪文件当作 PR 已包含验收。

### 6.2 两个业务模块接同一公共 API

选择两个语义不同的模块，例如 Rook Bot（对话事件）与 Rook Work（Task 指派），引用同一个 `@rook/superagent-core` 版本。

必须真实验证：

1. 两个模块各自提交事件、触发 timer、产生 Run。
2. 两个模块使用不同的指令、工具策略、runtime 与存储 scope。
3. A 的事件不进入 B 的 worker；A 的 timer 不触发 B 的 Run。
4. A 的 Deferred 不能被 B 消费；A 的权限策略不应用到 B。
5. A 的 Outbox 不能用 B 的 channel 发送。
6. 两个模块共用同一套 Scheduler/Run recovery；计数上不出现第二套扫描器或重复 Run。
7. 跨模块协作只在签发 `CollaborationGrant` 后发生；撤销后立即失效。

通过标准：以上每条都有脱敏轨迹与可重跑断言，不是只断言“没有抛错”。

### 6.3 无反向依赖与无重复机制

- 组件源码 import 图不含 Rook 业务模块、HC、Git 或应用类型。
- 消费者只能从 package 公共入口 import；deep import 必须失败。
- 业务模块不自行创建 `setInterval` Scheduler、Inbox 存储或 Run 租约。
- 共用实例时 scheduler 扫描计数与 Run 启动计数可对账；同一 occurrence 只产生一个 Run。
- 停止组件后没有残留 timer 或未释放租约。

## 7. 迁移依据与不做的事

迁移依据：

- 通用存储（`ConfigurationStore`）已经是跨 Backend 的加密文档底座，Inbox/Timer/Deferred/Memory 都在用。
- `AgentTimers` 已被三个不同业务复用；`AgentEventInbox` 已被两个消费者复用；`DeferredRequests` 已被三个调用方复用。
- `MemoryJobs` 已有跨 Backend claim/lease/watermark，不是为单一业务写死的。
- `ChatStore` 已有数据库时钟租约、执行实例、恢复和 handoff，Run/Session 循环是真实存在的。

不做的事：

- 不迁移生产 Hoopoe。
- 不重建现有 Rook 业务界面、Kanban、Bot、Chat。
- 不新建第三套 Scheduler/Inbox/Run recovery。
- 不在 Phase 0 批准实现；本文件只给边界与验收方案。
- 不把 SuperAgent 做成只有 Rook 或 Hoopoe 能用的底座；不预设独立服务、新仓库或新语言。
- 若 Rook owner 不接受 workspace package，再由 owner 指定现有包或独立包，不能退回“仅移目录”。

## 8. 最小下一步

1. **Rook 通用层 owner 确认组件边界**：是否接受 `packages/superagent-core` workspace package、`exports` 与依赖方向；以及 Event Inbox 是否补 per-event 记录/ack，还是明确以“key 工作索引 + 消费者自存事件”为契约。
2. **一次无行为变化的包化验证**：建 package 元数据与导出，迁入/重导出上述文件，不改表结构、不改逻辑；加 import 边界检查；在 Rook 的 MySQL 测试环境跑现有 `superagent-*`、`memory-*`、`deferred-requests`、`kanban-outbox`、`timer-slots` 回归，记录通过数。
3. **独立宿主垂直切片**：只做“一个事件 → 一个 Run → 一个 Timer → 一个 Outbox 回执”，证明不依赖 Rook server/HC/Git。
4. **两个业务模块**：让 Bot 与 Work（或 Work 与故障处理）接同一 API，验证 scope/权限/Outbox 隔离与无第二套机制。
5. 在这四步完成前，不宣布 Anthropic 五构件 P0 完成，也不开始 Hoopoe 迁移。

## 9. 复现与限制

- 本复审是源码级；Rook 测试需要 MySQL，本次环境未配置，**未运行**。
- 复审不修改 Rook 工作区（`/code/b/rook` 仍是原状态），所有读取都通过 `git show f761bf8e:...`。
- Hoopoe P0 的真实闭环证据与修复单独保留，不与本复审混为一体。
- PR #213 的更新只包含文档与本复审；不合入、不部署。
