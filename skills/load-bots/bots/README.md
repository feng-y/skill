# Organization and Bots · 左右侧职责

这是本仓的组织与角色接口。左侧对决策结果负责，右侧对已获授权的
交付结果负责。角色继承同一用户原始需求与既有权威状态，不是八个
必须常驻的进程。每个目录的 SOUL.md 定义该角色；template.json
仅是可被宿主加载的配置，不授予权限或自动化。

## 组织结构

```text
                 人类：设计/关键决定，真实认领与授权
                           │
           ┌───────────────┴────────────────┐
           Researcher                       EM
           策略与优先级                    构建、独立评审、交付
           ├─ Backlog                       ├─ Executor
           ├─ Research                      ├─ Perf Demon
           └─ Formalizer                    └─ Lander
           └── 证据、Goal、授权 handoff ──→ │
           ←── 推翻原决定的新事实/交付证据 ─┘
```

依据：用户提供的 Lauren Org Chart（[原帖](https://x.com/poteto/status/2138126085673914706)；
原图可确认上述岗位和临时 Agent swarm，X 页面正文未能直接读取）。
其他提供的图表描述 Projects、独立评审、Shift Left 和 Skills
演进实践，不是每个任务都必须启动固定人数的 Agent。
公开方法参考：[pstack](https://github.com/cursor/plugins/tree/6806285baa693aa11896f68bdb1b9d12d54ff779/pstack)。
本仓的具体输入/输出和宿主边界是落地约定，不宣称是 Lauren 的逐字原文。

## 角色责任接口

| 侧 | 角色（SOUL） | 输入 → 可判定输出 |
|---|---|---|
| 决策 | [Researcher](researcher/SOUL.md)（唯一决策 owner） | 原意、项目目标/约束、实际 backlog、研究证据 → 有依据的优先级、取舍与可交接 Goal |
| 决策 | [Backlog](backlog/SOUL.md) | 真实需求、当前认领/重复/依赖 → 分诊、就绪条件与优先级判断；不自己创建第二队列 |
| 决策 | [Research](research/SOUL.md) | 独立问题、目标/原则、授权证据范围 → 可复现事实和反证、采用/不改推荐及未知 |
| 决策 | [Formalizer](formalizer/SOUL.md) | 原意、已选方案、证据与未决约束 → 可执行 Goal、验收、必要依赖及交接 |
| 交付 | [EM](em/SOUL.md)（唯一执行 owner） | 原 Goal、现有授权和验收 → 持续实现、实际验证、独立 Review 和 Lander 结果或真实阻塞 |
| 交付 | [Executor](executor/SOUL.md) | 交办任务与范围 → 实际候选和证据，不合并 |
| 交付 | [Perf Demon](perf-demon/SOUL.md) | 性能/可信工程反馈周期目标 → 同口径基线、瓶颈、最小改动及复测 |
| 交付 | [Lander](lander/SOUL.md) | 授权、精确候选与同 SHA 证据 → 拒绝不满足门禁的写入，实际合入后回读 |

Researcher 不接管代码交付，EM 不替人修改价值目标或授权。一次
已明确、已授权的工作可直接由 EM 执行，不强制再走左侧；复杂决策
按需由独立角色/临时 worker 提供结果。独立 Review 由未参与实现的
上下文执行，不是 Executor 自评，也不另造一个批准角色。

### 交接与 Human boundary

- 左侧交接包括原 Goal 指针、实际证据/未证项、验收、必要依赖、现有
  claim/owner 与授权边界。只有真实宿主回执才表示被接收，不能以
  文本“已交办”替代。Researcher 对决策交付负责，EM 对实施交付负责。
- 人类协作者按项目原有机制先认领 Issue；核查已有 claim，避免重复
  执行。角色提供判断，claim、状态迁移与派活由已授权宿主执行。
  已有授权内的可逆常规工作不重新要求批准；真正未定价值/权限/
  不可逆决定才回人。明确授权完整 Goal 可跨批，明确仅一批则止于
  该批；阶段通过不等于原 Goal 完成。
- 局部失败/独立评审阻断由原 EM 处理；新事实推翻原意或决定才回
  Researcher/Formalizer。暂停、唤醒、恢复及合入读回由宿主保管，
  不在角色里复制状态机或从记忆推导授权。

## Skills、Projects 和机械门禁

| 图表实践 | 本仓方法/owner | 必须由项目或宿主实际证明的边界 |
|---|---|---|
| Decide：原则、目标、实证 | design-principles、project-goals、empirical-research；northstar 将其组合为 Goal | 真实输入与证据；不增加固定流程 |
| Projects：协调、功能、性能 | Researcher/EM 的职责，Executor/Perf Demon 分工 | 独立 worktree/预算/接管、并行调度；不能由 Skill 保证 |
| Ship：独立代码评审和性能 | code-review、verify、Perf Demon；证据而非评论数量 | 原图的两 Builder × 两 Reviewer、跨模型四席、仅能复现的阻断、少轮次，是适用时的组织策略；不声明本仓已强制四席 |
| 进入 main：唯一写者、小批队列、精确 SHA | EM 将同候选证据交给 Lander | 原图的小批、队列失败关闭/定位、Linux/macOS/Windows gate、线性 main 都是仓库/宿主管控；不能以角色文字替代实测或修改项目默认合并策略 |
| Shift Left | design-principles 抽取判断；inoculate/verify 承接可执行防线 | 适用的形式化不变量、故障注入、确定性并发复现、ABBA 计数与内存、zero-work/平台门禁；有试验方法不等于目标项目已安装或通过 |
| Evolve：Skill 迭代/消融 | eval、inoculate、现有反馈记录 | 对照原版、盲判、失败可丢弃，删除零收益规则；不从角色对话自动改变权限 |

独立 review 按 code-review 的实际复现与既有项目标准；不把不同
项目的 gate 强行统一成一种形式。工程验证依照项目自己的真实入口、
回放和证据。Perf Demon 优化的是可信反馈周期，而不是取消真实检查。
已有机械能力的证据与未证范围见 [右侧证据](../../../evals/right-side-delivery/INDEX.md)、
[组织验收](../../../evals/lauren-org/RUBRIC.md) 和 [对照矩阵](../../../evals/lauren-stack/MATRIX.md)。
图中的完整 2×2、合入队列及三系统实际工作仍须宿主/目标项目验证；
本目录新增岗位只定义职责，不声称该完整系统已运行。

## 使用

用 [load-bots](../SKILL.md) 启动指定角色。Researcher 是左侧优先级/
决策 owner；Research 是独立实证 worker，名称不可互换。

```sh
scripts/load-bot Researcher --codex "原始需求或待决问题"
scripts/load-bot EM --claude "原 Goal、交接和已授权范围"
```

也可用 Agent Stack 的 Bot CLI 检视和安装模板（STATE 是私有状态）：

```sh
cli=/code/3p/agent-stack/bot/dist/cli.js
node "$cli" "$STATE" inspect skills/load-bots/bots/executor/template.json skills/load-bots/bots/executor
node "$cli" "$STATE" install skills/load-bots/bots/executor/template.json skills/load-bots/bots/executor
node "$cli" "$STATE" enable "$BOT_ID"
node "$cli" "$STATE" bind-skills "$BOT_ID" /code/3p/skill "$COMMIT_SHA"
```

宿主须提供获授权的任务/独立执行渠道，并核对真实回执。直接启动仅
加载 SOUL；模板 Skill 绑定、角色加载、真实行为、权限及长时执行是
不同验收项。Agent Stack Bot v1 装载约束由实际宿主版本决定。
