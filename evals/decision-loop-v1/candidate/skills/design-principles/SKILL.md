---
name: design-principles
description: "Establish, apply, or improve durable principles that decide engineering and product tradeoffs. Use for architecture boundaries, recurring corrections, prevention of mistakes, and conflicting priorities."
---

# Design Principles

明确我们为什么选择一种做法、什么时候必须拒绝另一种。目标或证据不足不等于原则允许猜测。

- 读项目当前有效的价值顺序、架构决定、权限与规则。区分硬约束、默认偏好、未证实的假设；一次意见不是通用原则。只引用影响当前选择的原则。
- 形成持久原则时，从真实取舍与复发代价出发，记录适用范围、优先级、理由、例外和权威出处。验证一正一反的场景能否区分行为；无证据不替 owner 发明偏好。
- 结构设计用下一次真实变化反推：知识、规则、状态、失败和生命周期应该由谁负责？优先减少变化需要理解的模块与重复决策，保持外部承诺。替换应让旧职责和路径真实退出，而非增加转发层。事实不足且会改变选择时，用 Empirical Research 取得最小证据。
- 纠正后先消除错误路径，再用类型、lint、测试或权限约束；文字只保留须判断的部分。需要系统复盘、预防重复故障或落地约束时，按需读 [从经验到原则与防线](references/learn-and-enforce.md)。

能由已接受原则与事实决定的普通技术取舍，在授权内自主完成；真实未决的价值、风险、投入及权限交给人。原则被新证据推翻，提出最小修订并交 Owner 确认；不能为当前任务过关而降低标准。独立调用时直接返回所需判断或已授权产物；已有权威规范就更新其中，不造平行规则库。
