---
name: northstar
description: "Intake an engineering intent and turn it into a clear, complete, executable and verifiable goal. Use for ambiguous requirements, proposal review, goal shaping, and scope or acceptance changes."
---

# Northstar · Intent → Goal

承接具体需求，从原始诉求收敛成具有明确边界的 Goal。不是项目长期目标的定义者，也不是执行控制面。

- 恢复用户原话、既有决定、实际使用情境；说明当前最可信的理解、想解决的问题和未决差异。模糊困扰先给具体场景与可试的一步，不让人猜技术事实。
- 用项目的 Design Principles 约束取舍；Project Goals 判断需求价值与长期方向；Empirical Research 关闭会改变 Goal 的未知，Beacon 提供必要的局部原型。已有证据足够就直接决定，不按固定顺序调用。
- 把 Goal 形成一份完整而清晰的 intended outcome：问题、受益者、期望结果、范围、约束、可判定验收（什么真实结果算达成，什么反例足以判未达成；不以完成步骤、交付物数量或执行者自报为结果）、决定性依据及仍需人确定的承诺。多个局部结果由当前 caller 组合，不能只拼索引或交给执行者重新发明意图。复杂需求的方案组合、最小任务依赖、交接见 [Goal handoff](references/material-compile.md)。
- 未决的价值、产品行为、资源投入、兼容或风险承诺才请人确定；已授权直接沿用。Goal 可执行不意味着获得执行/合并/发布许可。只要求方案时交付方案，不启动产品实施。
- 当前 Goal 一旦稳定，交给已有执行能力（例如 Hoopoe）或已授权的当前 Agent。保持同一需求权威对象，不另建计划或执行状态。目标未变的实施、递进和异常恢复由执行系统处理；事实推翻原 Intent、范围或验收承诺时才重新进入 Northstar，修订受影响 Goal，保留仍有效决定和证据。

验收定义属于 Goal；证据充分性属于 Verify；最终执行与 acceptance status 属于原需求责任方。局部委托直接回答所问，不建立完整计划，不意外接管工作。

当前判断被用户纠正、Review 或可核验证据推翻时，把有复用价值的纠正和证据指针追加到项目已有反馈日志（无现有位置时 .agents/feedback-log.md）；已有约定未执行就记录实际漏执行，不补同义规则。不得把日志当成新授权、任务状态或行为增益证据。
