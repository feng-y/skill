# Requirement traceability

> 来源：diagram-design 795eec4（MIT）；保留该类型的布局语法。当前仅支持静态、系统字体、单个本地示例；文中涉及其它图型、暗色/全版变体或上游专项检查的说明是背景，不要求安装或调用。实际执行入口与检查范围以 [to-pages 展示图工作流](../../../../references/diagram-design.md) 为准。类型语义需人工/源文核对，未纳入的专项检查不视为通过。

**Best for:** answering which identified requirements come from a source, have a design element that satisfies them, and have a test or inspection that verifies them. The fixed source × requirement × design × verification trace makes an absent link visible. Use it only when the IDs and relationships come from supplied sources. An illustrative example must say so.

**Not this type:** A generic package dependency graph has no required requirement or verification column; use [Dependency graph](type-dependency.md) for that. Use Heatmap（非本地支持类型） when each cell encodes a value rather than a cited element ID and a typed relationship. Use UML class（非本地支持类型） for type structure and inheritance.

Keep the shipped SVG static: place each paper rectangle behind its own labels, use explicit house ink and readable text, and keep page styles off SVG marks. The verifier checks this bounded layout; the browser render gate checks the shipped pages.

## Layout conventions

- One row per requirement, in a stable source order. Four fixed columns: **Source**, **Requirement**, **Satisfied by**, **Verified by**. The latter two headings state the relationship direction without relying on arrow placement.
- Each source cell prints a source ID and citation. Each requirement cell prints a stable ID and short statement. Each linked cell prints its element ID and short name. Its relationship type is visible in the column heading and in the cell label.
- Keep the three cells on the same horizontal row. Separate rows with a solid neutral rule. Do not draw links across rows or rely on color alone to imply coverage.
- If a relationship is absent in real input, show `No linked element` or `No verification` in its cell. Do not invent a link or turn a missing relationship into an empty box.
- Preserve one focal row at most. Accent may mark a coverage gap or an important requirement, but the text must name the condition.

### Machine-readable contract

Each row is a `<g data-trace-row="REQ-ID" data-trace-source="source reference">` containing:

- one source and one requirement with `data-trace-kind`, unique `data-trace-id`, and a visible matching ID;
- an optional design and test element with the same kind and ID attributes;
- one `derives` relationship from source to requirement;
- one `satisfies` relationship from design to requirement, or an explicit missing relationship;
- one `verifies` relationship from test to requirement, or an explicit missing relationship.

Relationships use `data-trace-rel`, `data-trace-from`, and `data-trace-to`. A missing relationship uses `data-trace-missing="true"` and `data-trace-to` with no `data-trace-from`. The row ID and printed ID must agree. Every endpoint must be an authored ID in the same SVG. An ID is not evidence that the relationship is true; the source reference and visible label are still required. （未纳入的上游专项检查；本地人工核对） checks the structural contract for the shipped examples.

## Complexity budget

- At most 6 requirement rows, each with one primary design link and one primary verification link in this overview. Split complex many-to-many trace data into an overview and a detail or use a table.
- At most one focal row. Do not shrink text to fit more rows.

## Anti-patterns

- Anonymous boxes, untyped lines, or a design-to-test arrow presented as proof that a test verifies the requirement.
- A green status that hides a missing test ID or source reference.
- Repeating one test across requirements without checking that it actually verifies each requirement.
- Treating an illustrative specimen as evidence of a real system's compliance.

## 本地示例


[example-requirement-traceability.html](../assets/example-requirement-traceability.html)
