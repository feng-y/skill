---
name: beacon
description: "Show how a specific feature or failure would play out in the current repo. Use for a concrete example, side-by-side variants, a hands-on prototype or a minimal reproducer when the caller needs to see or correct behavior."
---

# Beacon

先让调用者看到自己想判断的那一刻。读真实入口、类型和消费结果的代码，拿一个有辨别力的输入，从触发动作演到指定使用者能看到的结果。把现状、拟议变化、推演和实测分清。原型放在回答最前面，能指出哪一步不对就停。只剩生产实现时直接交还，不为补文件再做原型。

## 用什么演示

- 一组输入输出或调用草图能看清，就直接给。固定调用者没要求改变的部分。只展示所问路径，一旦看见结果就停在这里。另一个使用者的表现、让结果更理想的补丁，等调用者要看时再演。
- 调用者要亲自试顺序、手感或参数时，交付能直接试的最小原型。让人能改关键输入、看到每步状态、从同一起点重试。给出打开方式和最值得试的一步。
- 分歧取决于实际运行时，在隔离环境做能观察该差异的最小实验。故障从已知触发条件演到预期与异常，能复现就复现。缺条件时给可核对的路径，标清报告、假设和具体缺口。只把实际跑过的结果称为实测，复现不等于查明根因或验证修复。

调用者给了分歧，就在同一原型里固定其余条件，并排或切换展示各自前提和后果。若结果一样，指出差异在哪一步消失。只演指定变体，不替调用者选。需要独立结构候选时，由调用者在独立上下文并行发起，每次只做其中一个。

收到局部纠正，沿用原型，只返回改动和必须联动的原因。保留其余行为。用户期望不充当运行证据。

## 交还

默认原型可丢弃。被委托时把原型和必要证据单独交还实际调用者，由其比较、组合、决定采用和持久化。事实缺口阻塞时指出具体问题或交给 `$empirical-research`。Goal 归 Northstar，长期架构原则归 Design Principles，证明充分性归 Verify，生产实现和任务状态归原执行系统。

## Correction feedback

When a Human correction, a review finding, or later verified Evidence overturns this Skill's judgment or output (including a claim it retracts), append one entry to the project feedback log in the same turn that gives the corrected result (the project's existing work-notes location, otherwise `.agents/feedback-log.md`). Skip only one-off slips, pure preferences, and ordinary clarification; failing to follow an existing rule is still recorded.

- **Content**: what was concluded, the correction and its source, the decisive Evidence pointer, and the likely cause (missing context, wrong object / source / time window, contract gap, or other).
- **Fix location**: check this Skill's current contract first. If an existing rule already covered the case and was not followed, quote it and write `pending` instead of proposing a synonymous rule; otherwise write `target-repo` (the project lacks a check, pointer, doc or information access), `skill` (existing guidance was missing or misleading and the error would recur in another repo), or `none`.
- Recording never blocks the current work, changes owner judgment, or counts as behavior proof.
