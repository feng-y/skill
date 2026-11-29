# Timeline

> 来源：diagram-design 795eec4（MIT）；保留该类型的布局语法。当前仅支持静态、系统字体、单个本地示例；文中涉及其它图型、暗色/全版变体或上游专项检查的说明是背景，不要求安装或调用。实际执行入口与检查范围以 [to-pages 展示图工作流](../../../../references/diagram-design.md) 为准。类型语义需人工/源文核对，未纳入的专项检查不视为通过。

**Best for:** release history, project milestones, incident timelines, roadmaps, changelog visualizations.

## Layout conventions
- Horizontal hairline baseline across the middle (`stroke-width=1`).
- Tick marks at time boundaries (quarters, months, sprints) with date labels below in the `arrow-label` role.
- Events: small filled circles (`r=4`) on the baseline. Labels alternate above and below to prevent collision, connected to the circle with a 1px hairline drop.
- Major milestones: `accent` circle (`r=6`) + bold `node-name`-role label.
- Time scale must be honest: if intervals are non-equal, space the circles non-equally. Don't fake linear spacing for aesthetics. Break the axis visibly if a region is too dense.

## Anti-patterns
- Equal-spacing events that aren't equally spaced in time.
- Missing axis labels ("what unit is this?").
- Crowded labels without vertical offset — illegible.

## 本地示例


[example-timeline.html](../assets/example-timeline.html)
