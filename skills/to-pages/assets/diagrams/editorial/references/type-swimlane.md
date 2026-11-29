# Swimlane

> 来源：diagram-design 795eec4（MIT）；保留该类型的布局语法。当前仅支持静态、系统字体、单个本地示例；文中涉及其它图型、暗色/全版变体或上游专项检查的说明是背景，不要求安装或调用。实际执行入口与检查范围以 [to-pages 展示图工作流](../../../../references/diagram-design.md) 为准。类型语义需人工/源文核对，未纳入的专项检查不视为通过。

**Best for:** cross-functional processes, RACI-style flows, vendor handoffs, multi-team shipping workflows.

**Not this type:** what the customer sees vs what stays hidden, on one shared stage grid → **Service blueprint** (not included in this local subset). A blueprint has no arrows; stage order is the sequence.

## Layout conventions
- Horizontal lanes (or vertical columns) — one per actor/team. Label each lane in the left margin (or top) with an `eyebrow`-role label.
- Lane dividers: 1px hairlines.
- Process steps are rectangles placed inside the lane of the actor performing them; arrows show flow.
- Handoffs (arrows crossing lane boundaries) are the most important edges — consider coral on the handoff that introduces the most coupling or latency.
- Don't force equal step count per lane; a lane with one step is fine.

## Anti-patterns
- Lanes without labels.
- A step drawn across two lanes (pick one owner).
- Arrows that snake back and forth — reorder steps so the flow is mostly straight.

## 本地示例


[example-swimlane.html](../assets/example-swimlane.html)
