---
name: design-principles
description: "Establish or apply durable engineering and product decision principles, architectural boundaries and feedback-based improvements. Use for consequential tradeoffs, structural ownership, persistent design rules and retrospective corrections."
---

# Design Principles

明确遇到取舍应坚持什么、何时有例外，以及为什么。原则是可复用判断依据，而不是实施流程或知识大全。

- 先看项目现行权威约定；区分硬约束、默认偏好和待验证假设。只引用影响当前决策的原则。安全、权限、外部承诺不能靠模型自行放宽。
- 构建或修订原则时，从真实取舍、可重复错误及代价提炼适用范围、冲突优先级、依据、例外。一正一反校验它能否区分选择；一次反馈不是自动永久规则。
- 架构决策从下一次真实变化反推知识、责任、状态、失败边界和变化 locality。优先消除重复判断、跨界耦合及旧职责；保持外部契约。重大结构取舍以 Evidence 与实际候选判断，按需读 [设计约束](references/brooks-constraints.md)、[兼容退出](references/legacy-lenses.md) 或 [交付反例](references/delivery-examples.md)，事实/实验交 Empirical Research。
- 历史纠正和防复发按需读 [经验与原则](references/learn-and-enforce.md)。能消灭错误路径优先；确定性检查的实施与历史回测交 Inoculate；Agent 行为改进交 Eval。文字只保留需要真正判断的部分。

普通技术取舍由已有原则和事实决定，真实未定的价值、风险、投入和权限交人。新增持久原则在获准时写入项目既有权威位置，不再建第二份事实源。证据推翻原则时提出最小修订，不为当前任务过关而放宽。

当前判断被用户纠正、Review 或可核验证据推翻时，把有复用价值的纠正和证据指针追加到项目已有反馈日志（无现有位置时 .agents/feedback-log.md）；已有约定未执行就记录实际漏执行，不补同义规则。不得把日志当成新授权、任务状态或行为增益证据。
