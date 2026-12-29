---
name: design-principles
description: "Establish or apply durable decision principles for a project or subsystem. Use for conflicting priorities, architectural boundaries, repeated corrections, or deciding which tradeoffs are acceptable."
---

# Design Principles

把长期取舍变成项目中可查、可纠正的决策依据，而不是一份通用的优秀工程习惯清单。

- 先读项目范围内现行的 owner 决策、规格、架构与约束；已有权威位置就复用。区分必须遵守的约束、通常优先的偏好、尚待验证的假设。不要把历史事实或一次纠正当作永久命令。
- 形成或修订原则时，找出反复发生、会改变后续选择的实际取舍。每条只记适用范围、在冲突时优先什么、原因与证据、允许的例外。用一正一反的真实场景检验它是否能区分决策。无证据不要编造 owner 偏好。
- 应用原则时，指出决定性的一两条，以及它们如何排除或支持具体选择。事实已经足够就决定；事实不足但可测，就测；涉及未授权的风险、承诺或价值冲突，交人选择。普通局部实现不要重开长期决策。
- 对已确认且可机械执行的原则，优先从设计上去掉错误路径，其次用类型、检查或测试约束。只把真正需要判断的部分留在文字中。新增规则必须能避免真实错误或减少判断成本。

人明确要求形成持久原则时，写入项目已有权威规范；没有现行位置时先交付一份简短草案供采用。证据推翻原则时提出有依据的最小修订，不因当前任务困难自行降低约束或扩大授权。仅处理当前选择时不新增文件。
