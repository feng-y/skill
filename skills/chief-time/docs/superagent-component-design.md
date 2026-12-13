# SuperAgent 组件设计：多模块复用边界

版本：2026-12-13 v2.1
状态：设计评审稿。本轮只修订设计，不启动实现、不迁移生产 Hoopoe、不部署。
基础：`superagent-phase0-review.md` 对 Rook `f761bf8e` 的源码复审；本文件取代其中第 5 节的“Rook 内子包”提案。

## 1. 架构决定

SuperAgent 是一个可被多个业务模块复用的组件，不是 Rook 内部底座，也不是 Hoopoe 专用底座，更不是必须先拆成独立服务。

组件只负责通用生命周期：

- 事件持久化、去重、ack 与状态跟踪。
- 到期事件扫描与周期推进。
- Run 的领取、租约、恢复与释放。
- Deferred 请求/答案状态机。
- Memory 的跨 Run 持久化与后台学习。
- Outbox 的持久化、重试、回执与不确定状态。

业务状态留给调用方：Todo、Kanban 列、MR、HC 终端、Git 分支、Hoopoe 的监管判断、Bot 的对话业务都不进入组件。

业务模块提供四类 adapter：

- 事件源 adapter：把外部输入变成稳定 event id 与 payload。
- 指令/工具/权限策略 provider：决定 Run 的指令、可用工具、allow/deny/ask。
- 运行时 adapter：启动、恢复、观察、取消一个原生 Session。
- 持久存储/输出 adapter：状态存储、Outbox 投递、业务状态回写。

Rook Bot、Rook Work、Rook 故障处理、Rook Automation、Hoopoe 和独立应用都接同一个公共 API；它们可以共用一个宿主进程，也可以各自实例化；不得各自再建 Inbox、Scheduler、Run recovery 或 Outbox。

## 2. 边界判定：目录不是包

仅把现有文件移到 `src/superagent/` 不构成可复用边界。它缺少：

- 包元数据与 `exports` 映射，消费者仍可 deep import 内部文件。
- 依赖方向约束，组件仍可能反向 import Rook 业务代码。
- 独立测试入口与版本号，无法证明“只依赖公共 API”。
- 独立构建产物与类型声明，无法被另一个模块或仓库引用。

因此重新评审后的结论是：

**在现有 Rook 仓库内先建一个 workspace package，而不是只建一个子目录。**

```
packages/superagent-core/
  package.json          # name, version, type, exports, files
  tsconfig.json
  src/index.ts          # 唯一公共入口
  src/ports.ts          # adapter 契约
  src/testing.ts        # 内存 adapter 与 contract suite
  test/                 # 只通过公共入口测试
```

`package.json` 至少声明：

```json
{
  "name": "@rook/superagent-core",
  "version": "0.1.0",
  "type": "module",
  "exports": {
    ".": { "types": "./dist/index.d.ts", "import": "./dist/index.js" },
    "./testing": { "types": "./dist/testing.d.ts", "import": "./dist/testing.js" }
  },
  "files": ["dist"]
}
```

要求：

- 消费者只能从 `@rook/superagent-core` 与 `@rook/superagent-core/testing` 引用；不提供 `./internal`。
- 组件源码不得 import `src/kanban*`、`src/bot*`、`src/chat*`、`src/agent-*`、HC、Git 或任何应用类型。
- package 独立构建、独立测试；Rook 业务通过 workspace 依赖引用。
- 版本从 `0.1.0` 起，公共 API 变更按 semver；破坏性变更必须升级 minor（0.x 阶段）并写迁移说明。
- 若 Rook owner 不接受 workspace package，第二选项是拆成独立 npm 包；这是待决事项，不预设独立服务或新仓库。

### 2.1 依赖方向

```
Rook Bot / Work / 故障处理 / Automation ─┐
Hoopoe                                   ├─> @rook/superagent-core (public API)
Independent app                          ┘
                                              ^
                                              │ 只依赖 ports
Rook MySQL adapter / Rook runtime adapter ────┤
Rook Kanban output adapter ───────────────────┤
Hoopoe native adapter ────────────────────────┘
```

规则：

1. 业务 → 组件：只经公共入口。
2. 组件 → 业务：禁止。组件只认 ports。
3. adapter → 组件：实现 ports，可以 import 业务表；组件不 import adapter。
4. 一个业务模块可以只使用部分构件；未使用的 port 可以缺省，但缺省必须显式。

## 3. 公共 API 草案

以下只定语义，不定最终签名。最终 API 由 package owner 在实施第 1 步冻结。

```ts
export type Scope = {
  module: string;        // 'rook-bot' | 'rook-work' | 'hoopoe' | ...
  owner: string;         // 用户/租户
  workRef?: string;      // 可选的工作单元
};

export type AgentEvent = {
  eventId: string;       // 来源内稳定；同一事件重投必须相同
  source: string;
  kind: string;
  occurredAt: number;
  payload: unknown;      // 组件不解释
  workRef?: string;
};

export interface SuperAgent {
  submit(scope: Scope, event: AgentEvent): Promise<{ duplicate: boolean; eventId: string }>;
  start(): Promise<void>;
  stop(): Promise<void>;
  health(scope?: Scope): Promise<Health>;
}

export interface AgentDefinition {
  instructions(scope: Scope): Promise<string>;
  tools(scope: Scope): Promise<ToolSpec[]>;
  policy(scope: Scope, call: ToolCall): Promise<'allow' | 'deny' | 'ask'>;
  runtime(scope: Scope): RuntimeAdapter;
  state(scope: Scope): BusinessStateSink;
}
```

Ports：

```ts
export interface EventLog {
  append(scope: Scope, event: AgentEvent): Promise<{ duplicate: boolean; revision: number }>;
  claim(scope: Scope, limit: number): Promise<ClaimedEvent[]>;
  ack(scope: Scope, eventId: string, outcome: AckOutcome): Promise<void>;
  pending(scope: Scope): Promise<number>;
}

export interface TimerStore {
  put(scope: Scope, timer: TimerSpec): Promise<void>;
  due(scope: Scope, now: number): Promise<TimerOccurrence[]>;
  advance(scope: Scope, scheduleId: string, dueAt: number): Promise<void>;
  cancel(scope: Scope, scheduleId: string): Promise<void>;
}

export interface RunHost {
  admit(scope: Scope, event: ClaimedEvent): Promise<RunLease>;
  recover(scope: Scope, runId: string): Promise<RunLease | undefined>;
  release(lease: RunLease, outcome: RunOutcome): Promise<void>;
}

export interface DeferredStore { /* open / answer / consume / invalidate，均带 Scope */ }
export interface MemoryStore { /* load / learn / unprocessed，均带 Scope 与 RunSource */ }
export interface OutboxStore { /* enqueue / claim / sent / failed / unconfirmed，均带 Scope */ }
```

约束：

- 所有 port 方法第一个业务参数是 `Scope`；没有跨 scope 的隐式查询。
- `payload` 对组件不透明；组件不解析业务字段。
- `AgentDefinition` 由业务提供；组件在 Run 开始和工具调用时调用，不缓存跨 scope 的策略。
- 组件不暴露内部表名、内部 document id 或 Rook 类型。

## 4. Scope 隔离与跨模块协作

Scope 是组件的隔离单位，不只是命名空间：

| 维度 | 规则 |
| --- | --- |
| 存储 | 所有 key 由 `module + owner + workRef` 组成；adapter 不得返回跨 scope 结果 |
| 事件 | 事件只能被同一 scope 的 worker 领取 |
| Timer | timer 只能触发同一 scope 的事件 |
| Memory | memory space 绑定 scope；跨 scope 读取必须显式授权 |
| Deferred | wait 绑定 scope 与 recipient role；跨 scope 不能 answer/consume |
| Outbox | message 绑定 scope；不能用 A 的 channel 发 B 的消息 |
| Run | run 绑定 scope；runtime adapter 按 scope 选择 |

跨模块协作只通过显式授权：

```ts
type CollaborationGrant = {
  grantId: string;
  from: Scope;
  to: Scope;
  workRef: string;
  capabilities: Array<'event' | 'memory' | 'deferred' | 'outbox'>;
  expiresAt?: number;
};
```

组件只检查 grant 存在且未过期；grant 的签发、撤销与业务含义由应用层负责。默认拒绝。组件不能自行推断“同一用户所以可以共享”。

## 5. 部署与实例边界

`SuperAgent` 是可嵌入组件，不是必须独立运行的服务：

- 一个宿主进程可以创建一个或多个 `SuperAgent` 实例。
- 一个实例可以承载一个模块，也可以承载多个模块；模块之间仍按 Scope 隔离。
- 多实例可以共用一个 MySQL，但必须使用不同的 instance id 与 scope 前缀；重试与恢复靠持久状态和租约，不靠进程内单例。
- 也可以独立实例化：独立进程、独立存储、独立 adapter，不启动 Rook server。
- 不要求网络 API；如果未来需要跨语言接入，再在组件外做 host service，不把网络层塞进 core。

普通 Chat 的现有约束保留：普通 Chat 不会自动把所有消息送进 SuperAgent；只有显式路由的 adapter 才 `submit`。这个约束写在 adapter 契约与测试里，不靠文档口头约定。

## 6. 复用矩阵

| 业务模块 | 事件源 | Timer | Memory | Deferred/权限 | Outbox | Run/Session | 现有可复用代码 | 业务状态留在 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rook Bot | Bot 消息 HTTP 入口 | 对话 timer | Bot Memory | Ask/审批 | 对话回复 | Chat Run | `bot-conversations.ts`、`agent-event-inbox.ts`、`chat/*` | Bot 对话、消息状态 |
| Rook Work | Task 评论/指派 | Task follow-up | Task Memory | Task 审批 | Rook 活动/通知 | Task Run | `agent-tasks.ts`、`TaskInboxStore`、`chat/*` | Todo/Kanban 状态 |
| Rook 故障处理 | alarm/recovery 事件 | 巡检/重试 timer | 故障上下文 | 需人工确认的操作 | 告警/恢复通知 | 恢复 Run | `alarm-*`、`recovery-*` | 故障单、恢复判断 |
| Rook Automation | 定时/外部触发 | 周期 Schedule | Automation Memory | 自动化授权 | 结果通知 | Automation Run | `automation/*`、`AgentTimers` | 自动化任务定义 |
| Hoopoe | Todo/Worker/原生回复 | 监管周期 timer | 经验 Memory | Ask 决策 | 报告/通知 | 原生 Codex/Claude Run | `store.py`、`group.py`、`retirement.py` 的生命周期部分 | 目标、监管、证据、退役 |
| 独立验收应用 | 用户消息/文件变化 | Follow-up/Schedule | 用户 Memory | 写操作审批 | 文件/邮件输出 | Pi/Codex adapter | 组件自身 + 测试 adapter | 应用自己的任务状态 |

矩阵的用法：一个模块接组件时，必须逐列写出“用现有哪个实现、补哪个 adapter、哪些状态不进入组件”。没有写清的列，不允许进入实施。

## 7. 与现有 Rook 实现的映射

优先复用，不先造新抽象：

| 组件能力 | 复用来源 | 处理方式 |
| --- | --- | --- |
| Event 索引与推进 | `agent-event-inbox.ts` | 原样迁入，作为 `EventLog` 的 key/work 索引层 |
| 事件去重/ack | `bot-conversations.ts` 的 `eventKey` 与 Message 状态、`agent-tasks.ts` 的批次状态 | 抽出通用 `EventLog` 契约；默认 adapter 先沿用现有文档模型，不新表 |
| Timer 存储与周期 | `agent-timers.ts`、`fireTimerPartition` | 原样迁入；`nextAgentTimerAt` 保留 |
| Scheduler | `timer.ts` | 抽出可独立启动的 scheduler；保留多职责独立槽 |
| Deferred | `deferred-requests.ts` | 原样迁入，替换 `ChatError` 为公共错误 |
| Memory | `memory/core.ts`、`spaces.ts`、`jobs.ts` | 迁入；把 Chat Run 来源改为 `RunSource` port |
| Run/Session | `chat/store.ts` 的租约、`chat/queue.ts` 的 request receipt、`chat/manager.ts` 的恢复 | 抽出 `RunHost` port；Chat adapter 先实现，其他模块再实现 |
| Outbox | `kanban-outbox.ts` 的状态机 | 复用 pending/retry/unconfirmed 语义；通用 `OutboxStore` 只保留 recipient/body/messageId，Kanban/企微作为 adapter |

不新造：不新写 Scheduler、不新写 Inbox 存储、不新写 Run 租约、不新写 Outbox 重试。缺的只是 port 与 adapter 边界。

## 8. 验收计划

### 8.1 两个不同业务模块接同一公共 API

选择两个语义不同的模块，例如 Rook Bot（对话事件）与 Rook Work（Task 指派），同一个 `@rook/superagent-core` 版本、同一个宿主或两个实例。

必须真实复现：

1. 两个模块各自提交事件、各自触发 timer、各自产生 Run。
2. 两个模块使用不同的指令、工具策略、runtime 与存储 scope。
3. A 的事件不会进入 B 的 worker；A 的 timer 不会触发 B 的 Run。
4. A 的 Deferred 不能被 B 的 recipient 消费；A 的权限策略不会应用到 B。
5. A 的 Outbox 不能用 B 的 channel 发送。
6. 两个模块共用同一套 Scheduler/Run recovery 实现，计数上不出现第二套扫描器或重复 Run。
7. 跨模块协作只在签发 `CollaborationGrant` 后发生；撤销后立即失效。

通过标准：以上每条都有脱敏轨迹与可重跑断言；不是只断言“没有抛错”。

### 8.2 脱离 Rook server 的独立宿主

一个只 import `@rook/superagent-core` 的测试宿主：

- 不 import `src/server.ts`、`src/kanban*`、`src/bot*`、`src/chat*`、`src/agent-*`、HC、Git。
- 用内存或测试 MySQL adapter，启动 `SuperAgent`，走完“事件 → Run → Timer → Outbox”垂直切片。
- kill 进程后重启，验证事件不丢、Run 可恢复、Outbox 不盲重发。
- 用 `npm pack` 或 workspace 消费方验证 `exports`：只允许公共入口，deep import 必须失败。

通过标准：独立宿主可启动、可恢复、可停止；没有 Rook server 进程。

### 8.3 无反向依赖与无重复机制

静态检查：

- 组件源码的 import 图不包含 Rook 业务模块、HC、Git 或应用类型。
- 业务模块只从 package 公共入口 import，不 deep import。
- 业务模块不自行创建 `setInterval` Scheduler、Inbox 存储或 Run 租约。

运行检查：

- 两个模块共用同一实例时，scheduler 扫描计数与 Run 启动计数可对账；同一 occurrence 只产生一个 Run。
- 停止组件后没有残留 timer 或未释放租约。

## 9. 最小实施顺序

每一步都有明确 Gate，前一步不通过不进入下一步。

1. **包边界（无行为变化）**
   - 在 Rook 仓库建 `packages/superagent-core` workspace package，声明 `package.json`/`exports`/`tsconfig`。
   - 迁入 `agent-event-inbox.ts`、`agent-timers.ts`、`deferred-requests.ts`、`memory/core.ts`、`memory/spaces.ts`、`memory/jobs.ts` 的通用部分；保留兼容 re-export。
   - 加 import 边界检查与 package 消费 smoke test。
   - Gate：现有 Rook 相关回归通过，业务 import 路径不变，组件包可独立构建。

2. **Ports 与 Host**
   - 冻结 `Scope`、`AgentEvent`、`EventLog`、`TimerStore`、`RunHost`、`DeferredStore`、`MemoryStore`、`OutboxStore`、`AgentDefinition` 的最小签名。
   - 抽出可独立启动的 Scheduler；`ChatStore` 租约实现第一个 `RunHost` adapter。
   - Gate：组件公共 API 的 contract test 通过；没有业务类型泄漏。

3. **独立宿主**
   - 只依赖组件包的测试宿主，走完事件→Run→Timer→Outbox；加 crash/restart。
   - Gate：不启动 Rook server；无反向依赖；Outbox 不确定回执不盲重发。

4. **两个业务模块**
   - 选 Rook Bot 与 Rook Work（或 Work 与故障处理）接同一 API。
   - 加 scope 隔离、权限隔离、跨模块授权与撤销测试。
   - Gate：8.1 全部通过；没有第二套 Scheduler/Inbox/Run recovery。

5. **迁移其余模块**
   - Rook Automation、故障处理；最后 Hoopoe。
   - 每次迁移保持业务状态与现有数据，不双写、不并行运行两套机制。
   - Gate：模块级真实轨迹通过后才切换生产 Profile。

6. **P1 增强**
   - 只有 P0 两个模块与独立宿主都通过后，才评估 DeepSeek 的任务分配、Watchdog、主动触发等增强。

## 10. 待决事项

- Rook owner 是否接受 `packages/superagent-core` workspace package；若不接受，由 owner 指定现有包或独立包，不能退回“仅移目录”。
- 组件包名是否用 `@rook/superagent-core`；名字不影响边界，但一旦发布需按 semver 维护。
- `EventLog` 是否在第一版就提供 per-event ack，还是先复用现有 key/work 索引并明确其语义缺口；这是唯一需要 owner 裁决的契约问题。
- Rook Bot 与 Rook Work 谁先迁移；按改动面最小者优先，不按业务重要性排序。

## 11. 明确不做

- 不把 SuperAgent 做成只有 Rook 或 Hoopoe 能用的底座。
- 不预设独立服务、新仓库或新语言。
- 不让组件反向依赖 Rook Kanban/Bot/Chat 业务表、HC、Git 或应用类型。
- 不重复建 Inbox、Scheduler、Run recovery、Outbox。
- 不把普通 Chat 自动接入 SuperAgent；只保留显式路由。
- 本轮不启动实现、不迁移生产 Hoopoe、不部署。
