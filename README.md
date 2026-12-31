# skill

面向 Agent 自主工作的决策闭环。各入口按需使用。

## Install

```sh
npx skills@latest add feng-y/skill
npx skills@latest add feng-y/skill --all
npx skills@latest add feng-y/skill --skill northstar
```

已有旧版安装请先阅读下方迁移说明；单纯重新 add 不会自动删除已退役入口。

[全局协作原则](global/AGENTS.md) 由本仓库维护。更新时，将这一节同步到 `~/.codex/AGENTS.md` 和 `~/.claude/CLAUDE.md`，保留各客户端的本机规则和模型配置。

## 能力入口

| Skill | 直接使用场景 | 交付 |
|---|---|---|
| [Northstar](skills/northstar/SKILL.md) | 一次需求、模糊诉求、目标/范围/验收变更 | Intent → 可执行可验收 Goal 与必要完整方案 |
| [Project Goals](skills/project-goals/SKILL.md) | 项目长期方向和子系统目标、价值冲突 | 成功的判断依据、指标、基线及护栏 |
| [Design Principles](skills/design-principles/SKILL.md) | 设计取舍、架构约束、历史纠错 | 可复用的价值优先级、边界和原则修订 |
| [Empirical Research](skills/empirical-research/SKILL.md) | 调研、事实核查、判断投资和候选比较 | 实证结论、可证伪的选择或最小下一步 |
| [Beacon](skills/beacon/SKILL.md) | 局部原型、用户体验、故障复现 | 可检查、可试的核心产物 |
| [Verify](skills/verify/SKILL.md) | 工程验收、行为/性能/兼容性 | 实际证据、proof 判定 |
| [Eval](skills/eval/SKILL.md) | Agent、Skill、Prompt、Harness 改进 | 可重复行为测量及可信结论 |
| [Inoculate](skills/inoculate/SKILL.md) | 反复故障、历史回放、防复发 CI | 实际门禁、覆盖与漏网项 |
| [to-pages](skills/to-pages/SKILL.md) | HTML 技术报告、授权发布 | 可读的渲染产物或核验后的 Pages |
| [code-review](skills/code-review/SKILL.md) | 独立评审改动 | 只为能复现的问题阻断，最多两轮 |
| [session-status](skills/session-status/SKILL.md) | 审计或交接一次会话 | 原始目标、结果证据、偏离、主差距和下一批完成判定 |
| [load-bots](skills/load-bots/SKILL.md) | 用 Claude Code 或 Codex 直接启动 Bot 角色 | 加载 [bots/<name>/SOUL.md](skills/load-bots/SKILL.md) 的会话 |
| [weekly-report](skills/weekly-report/SKILL.md) | 汇总实际工作 | Git 可追溯的成果报告 |

## 决策闭环

```text
                 用户原始需求（Intent）
                          │
                     Northstar
            ┌─────────────┼───────────────┐
    Project Goals   Design Principles   Empirical Research
       值得什么          怎样取舍           真实依据
            └─────────────┼───────────────┘
                   Goal / 验收 / 范围
                          │
               Agent / Hoopoe 执行推进
                          │
       Beacon / Verify / Eval / Inoculate 按需使用
                          │
           结果证据、纠正、仍未满足的真实目标
```

Northstar 是完整需求入口，专注 Intake → Goal，并不承担长期项目指标或持久任务状态。Project Goals 是价值和成功的判断依据，不负责单次需求。Design Principles 是如何取舍的依据。Empirical Research 查清事实并做候选判断。三项基础能力均可独立调用，普通工作不必依次调用它们，专业能力按需调用或直接使用。

Goal 已明确并授权后由现有执行机制/Hoopoe 推进；Verify 证明工程结果，原需求责任方依据 Goal 判断完成。Scope/Intent 改变或被事实推翻才回 Northstar，不因普通执行失败重新采访。原则与项目目标留在项目权威文档，证据留在实际研究、PR、实验或运行记录，不增设并行状态。权限来自用户与项目约定，不来自 Skill。

## 五项交付职责

| 职责 | 从动作到结果 | 现有能力与证据 |
|---|---|---|
| 方案 | 完成可判定的结果 | Northstar 绑定原始 Intent 与可证伪验收；Project Goals 提供长期判断依据 |
| Review | 先实证，再独立验收 | Empirical Research 核查事实与候选；Verify / code-review 以独立结果和当前对象证据判断，不接管实施 |
| 推进 | 一个责任主体持续交付 | EM 在已授权的整个 Goal 内推进，Executor 交付局部；session-status 只观察、核对证据，不替 EM 派活 |
| 交付效率 | 缩短可信反馈周期 | Perf Demon 同口径测量改动到验证的时间并保护行为覆盖；Lander 优化合入等待，不放宽同 SHA 门禁 |
| Shift Left | 同类错误不再需要人工纠正 | Design Principles 提炼约束，Inoculate 将其转为架构、类型、lint、Replay 或行为防线并回放反例；Eval 衡量 Agent 行为改变 |

普通局部请求按需处理；不新增模式、固定流程或状态。完整 Goal 的授权不等于合入、发布或不可逆操作的授权。

## Agent 工程

Hoopoe、SuperAgent、RDR 和 Herdr Tools 由 [Agent Stack](https://github.com/feng-y/agent-stack) 维护；本仓分发决策及专业 Skills，不重建执行控制面。Hoopoe 专用操作说明仍由其 CLI（原 chief-time install-skill）独立安装；本次不迁移 CLI、配置或 Profile。

Bot 角色（目录加 prompt，如 [EM、Executor、Perf Demon 和 Lander](skills/load-bots/bots/README.md)）放在 `skills/load-bots/bots/`，随 load-bots 安装；机械权限和合入门禁仍归宿主与仓库。

明确调用 to-pages 完整交付时保留本地原件、发布独立脱密副本、核验受保护原文；明确要求分享时才签发受支持的分享链接。仅本地/只读/指定其他目标遵循相应范围；Agent 自行渲染不产生发布授权。

## 对齐 Lauren 的三项元素

三项基础能力对应长期决策原则、项目及子系统成功标准、新诉求与想法的实证研究（同时核对可复用 Skills）。初期由项目 Owner 与 Agent 共同完善原则和目标；随后用真实历史决策、未见过的案例及反例检验 Agent 是否能做出符合目标的判断。只在证据支持的范围内逐步放权。Northstar 仍是单次需求入口，其他 Skill 仍是按需调用的专业能力，而非增加决策层。

## 迁移和验证

退出独立决策入口 Bearing、Unknowns First、Architecture Evolution、Wake；功能归入上面的职责，保留必要的工具和方法。此选择不要求原名称或原分层兼容。详细迁移见 [CHANGELOG](CHANGELOG.md)。V1/V2 的实验作为历史留在 `evals/decision-loop-v1`，V3 实际入口及验证见 `evals/decision-loop-v3`。已退役入口的历史实验必须在对应基线执行，不能用 V3 名称替换后冒充同一实验。

### 从旧版升级

已使用 `skills@1.12.2` 在独立 project scope 验证。V3 迁移（#264）当时新装发现 10 个入口（之后新增 session-status，当前入口以上表为准），覆盖安装同名 Skill 后仍保留 4 个旧入口。更新 lock 或仅重新 add 不等于清理旧入口。

1. 确认安装 scope（项目或全局）及目标来源，核对 `npx skills list`（全局加 `-g`）和现有 lock。若任何 repo-owned 内容有本地修改，先保存到 Agent 不会发现的目录；其他来源同名条目不自动删除或覆盖。
2. 在确认 scope 后安装 V3（项目用 `--project`，全局用 `--global`，选择当前实际使用的 Agent）。保留无关 Skills。不从旧 lock 重新安装已退役版本。
3. 只对已确认属于本仓的四个旧入口执行具名移除：`npx skills remove architecture-evolution bearing unknowns-first wake --yes`（全局安装加 `--global`）。若不同来源或局部改动尚未处理，先不移除该项。旧版内容备份不留在 Skill discovery 路径。
4. 对照实际 Agent discovery 与 lock 检查：本仓只剩上方能力入口表中的入口；其他 Skills 和备份不受影响。重新开会话验证实际加载的是新版。若有项目与全局重叠、额外自管目录或旧 lock，逐个检查实际作用域，不用兼容 alias 掩盖残留。

测试验证了项目 scope 的实际 add/remove、Claude Code 链接与 Codex 通用目录；没有修改任何真实全局安装。
