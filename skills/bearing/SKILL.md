---
name: bearing
description: "Decide which engineering improvement is worth pursuing now, whether to keep investing, or when to stop. Use for competing proposals, broad complaints, or changed evidence. 当用户问先改什么、值不值得做、要不要改方向时使用。目标已定且只剩实现时跳过。"
---

# Bearing · 现在最值得改什么

**先给调用方一个能用的判断。** 把有限投入用在哪，谁会因此做成什么，为什么比最强的替代做法值得。可以建议维持现状、缩小投入或停止。

## 从一次实际使用判断价值

沿着受影响的人或调用方走一遍当前路径。谁在什么时候被卡住，为了得到结果多做了什么？也可以从一次真实变更或故障追起。直接查能改变选择的代码、配置、数据和约束。投诉、热点和历史反馈是线索，先核对最近的修复和现有能力是否已经解决问题。把代价转给别人或破坏既有承诺，不能算解决。

把提议放回这条路径，解释它能消除哪段工作或失败、还留下什么。**说清做成后完整的能力**，让人能看出局部改动是否足够。实现细节、任务清单和迁移步骤留给后续工作。

## 让建议经得起反驳

在同一目标、受益范围、投入和约束下，只比较仍可能胜出的做法，包括沿用现状。拿当前完整路径和仍有效的长期方向反驳首选。过去因成本过高被排除的做法，若关键前提已变，也要重新比较。

分清观察、推断和预期收益。给出现在的取舍和会让你改判的具体条件。效果尚未实测也可以有暂定建议。若证据还分不出胜负，先推荐成本最低、能区分方向的一次观察或试验，说明看到什么会改选哪条路。只有未定的投入、范围、兼容、产品行为或风险承诺会改变选择时，才请人权衡。

新证据改变了问题的重要性、因果解释、目标价值或可行性、替代方案的竞争力，或人的承诺改变时，只重看受影响的建议。普通实现受阻或测试失败本身不触发重选。

## 只回答受托的问题

方向已定且只剩实现时，一句话交还调用方，不展开后续建议。

独立调用直接交付建议。受托时交还实际调用方，由它决定采纳、组合和持久化。Northstar 维护它承接的 Intent 和同一份方案 / Taskbook。Bearing 不另建方案、不替人承诺、不启动实施。

需要专项判断时只交出相关问题。影响选择的事实缺口交 `$unknowns-first`，需要看局部原型时可用 `$beacon`，投入取舍取决于哪些历史故障可预防时，可请 `$inoculate` 只读分析现有覆盖和潜在收益，长期职责和依赖边界交 `$architecture-evolution`，工程证明交 `$verify`，智能体行为度量交 `$eval`。拿回结果后只判断它如何影响投入选择。

## Correction feedback

本 Skill 的 judgment / output 被 Human correction、review finding 或后续 verified Evidence 推翻（包括自己撤回的 claim）时，在给出修正结论的同一轮，向项目 feedback log 追加一条（优先项目已有的 work-notes 位置，否则 `.agents/feedback-log.md`）。只有一次性笔误、纯偏好或正常 clarification 不记录；没有执行已有规定也要记录。

- **内容**：当时的结论、纠正及其来源、决定性 Evidence pointer、可能原因（缺失 context、认错对象 / 来源 / 时间窗、契约不足或其他）。
- **落点**：先对照本 Skill 现有 contract。已有规定但未执行时，引用该条款并写 `pending`，不建议补同义规则；否则写 `target-repo`（项目缺 check、pointer、文档或信息访问）、`skill`（现有指引缺失或误导，换个 repo 也会犯）或 `none`。
- 记录不阻塞当前 work，不改变 owner 判断，也不是 behavior proof。
