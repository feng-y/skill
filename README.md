# skill

面向 Agent 自主工作的决策闭环。三个基础决策能力、一个完整需求入口、四个专业能力与两个独立交付能力。并非十个必经阶段。

## Install

```sh
npx skills@latest add feng-y/skill
npx skills@latest add feng-y/skill --all
npx skills@latest add feng-y/skill --skill northstar
```

V3 实验分支可先显式选择对应分支/本地 checkout；main 未切换前不要把默认安装当作 V3。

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

## Agent 工程

Hoopoe、SuperAgent、RDR 和 Herdr Tools 由 [Agent Stack](https://github.com/feng-y/agent-stack) 维护；本仓分发决策及专业 Skills，不重建执行控制面。

明确调用 to-pages 完整交付时保留本地原件、发布独立脱密副本、核验受保护原文；明确要求分享时才签发受支持的分享链接。仅本地/只读/指定其他目标遵循相应范围；Agent 自行渲染不产生发布授权。

## 迁移和验证

退出独立决策入口 Bearing、Unknowns First、Architecture Evolution、Wake；功能归入上面的职责，保留必要的工具和方法。此选择不要求原名称或原分层兼容。详细迁移见 [CHANGELOG](CHANGELOG.md)。V1/V2 的实验作为历史留在 `evals/decision-loop-v1`，V3 实际入口及验证见 `evals/decision-loop-v3`。已退役入口的历史实验必须在对应基线执行，不能用 V3 名称替换后冒充同一实验。
