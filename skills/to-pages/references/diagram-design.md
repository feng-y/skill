# 工程展示图（内置）

适用于需要精细布局的静态技术报告。这里选择性吸收了 Diagram Design 2.6 的绘图方法、12 类示例及检查工具；**只需要已安装的 to-pages 和 Python 3.10+，不需要安装 diagram-design、另一个 Skill、网络下载或品牌配置。** 实际渲染检查和 PNG 预览另需本机已有 Playwright 与 Chromium。Mermaid/Pele 和 pstack/TLC 仍按原有工作流安装与使用。

## 选择图型

先确定读者需要理解的关系；可用表格或已有图表达时不要重绘。需要新图时读取 [本地风格](../assets/diagrams/editorial/references/style-guide.md)、[通用 SVG primitives](../assets/diagrams/editorial/references/primitives-core.md)、[输出约定](../assets/diagrams/editorial/references/output-spec.md)，再只读取一个匹配的类型 reference；行为是重点时按需读取 [semantic patterns](../assets/diagrams/editorial/references/semantic-patterns.md)。按 [布局预算](../assets/diagrams/editorial/references/layout-budget.md) 控制密度，关键失败和恢复路径不省略。

优先参考已按统一 SVG 规范更新的 architecture、data-flow、sequence、state 四类示例；其余内置示例只作为历史布局/结构参考，不直接复制视觉样式。基础模板是新图的可选起点，不要求所有图同一布局。

| Type | 读者问题 | 示例 |
| --- | --- | --- |
| [architecture](../assets/diagrams/editorial/references/type-architecture.md) | 系统组件与逻辑连接 | [HTML](../assets/diagrams/editorial/assets/example-architecture.html) |
| [architecture-delta](../assets/diagrams/editorial/references/type-architecture-delta.md) | Current → Target 结构变化 | [HTML](../assets/diagrams/editorial/assets/example-architecture-delta.html) |
| [layers](../assets/diagrams/editorial/references/type-layers.md) | 责任分层、控制归属 | [HTML](../assets/diagrams/editorial/assets/example-layers.html) |
| [sequence](../assets/diagrams/editorial/references/type-sequence.md) | 调用顺序、返回和分支 | [HTML](../assets/diagrams/editorial/assets/example-sequence.html) |
| [swimlane](../assets/diagrams/editorial/references/type-swimlane.md) | 跨角色交接 | [HTML](../assets/diagrams/editorial/assets/example-swimlane.html) |
| [data-flow](../assets/diagrams/editorial/references/type-data-flow.md) | 数据移动、处理、存储 | [HTML](../assets/diagrams/editorial/assets/example-data-flow.html) |
| [event-modeling](../assets/diagrams/editorial/references/type-event-modeling.md) | Command → Event → Read Model | [HTML](../assets/diagrams/editorial/assets/example-event-modeling.html) |
| [state](../assets/diagrams/editorial/references/type-state.md) | 状态、触发与转移的展示 | [HTML](../assets/diagrams/editorial/assets/example-state.html) |
| [dependency](../assets/diagrams/editorial/references/type-dependency.md) | 多父依赖、环与共享组件 | [HTML](../assets/diagrams/editorial/assets/example-dependency.html) |
| [deployment](../assets/diagrams/editorial/references/type-deployment.md) | 运行位置、网络边界、实例数 | [HTML](../assets/diagrams/editorial/assets/example-deployment.html) |
| [requirement-traceability](../assets/diagrams/editorial/references/type-requirement-traceability.md) | 需求 → 设计 → 测试及缺口 | [HTML](../assets/diagrams/editorial/assets/example-requirement-traceability.html) |
| [timeline](../assets/diagrams/editorial/references/type-timeline.md) | 按日期或阶段呈现变化 | [HTML](../assets/diagrams/editorial/assets/example-timeline.html) |

## 生成与检查

1. 把 `<skill-dir>` 替换为当前 to-pages 安装目录。直接编写 HTML/inline SVG，或按需复制 [基础模板](../assets/diagrams/editorial/assets/template.html) / 匹配示例到工作目录；不修改内置模板。新图以 [SVG 规范](../assets/diagrams/editorial/references/style-guide.md) 为准，不照搬历史示例的配色、主题或固定宽度。
2. 对独立图表运行本地检查（在嵌入报告或加入导航脚本之前）：

```bash
editorial="<skill-dir>/assets/diagrams/editorial"
python3 "$editorial/scripts/self_check.py" --offline ./diagram.html
python3 "$editorial/scripts/verify_geometry.py" ./diagram.html
# 如需独立 SVG
python3 "$editorial/scripts/export_svg.py" ./diagram.html ./diagram.svg --system-fonts
# 已有 Playwright/Chromium：检查最终自包含 HTML 的全部非装饰 SVG
python3 "$editorial/scripts/render_check.py" ./report.html --out /path/to/scratch/render-check
# 如需原始 viewBox 尺寸的单图 PNG（仅导出，不是响应式验证）
python3 "$editorial/scripts/export_png.py" ./diagram.html /path/to/scratch/preview.png 1
```

自检默认拒绝远程字体、脚本和 motion markup；几何检查能发现部分箭头路由、标签遮挡和节点几何缺陷。修复失败项或退回原图。静态检查不是完整视觉检查，也不证明业务语义。按 [SVG 规范](../assets/diagrams/editorial/references/style-guide.md) 核对最终实际渲染。`render_check.py` 在 1440px / 390px、Light / Dark 下检查真实缩放后的字号（默认最小 12 CSS px）、文字重叠、标记节点内文字、裁切、平面色对比度、整页溢出和 marker/ID；输出四张页面截图及 `render.json` 的具体问题。`--chromium` 指定本机 Chromium，`--theme-attribute data-theme` 可显式适配宿主根元素主题。检查器禁用页面脚本、阻止外部资源，仅用于自包含静态 HTML；它不能证明任意 CSS/复杂图形的几何和对比度，也不能证明业务语义。退出状态：`pass`=0；`fail`=1（修复后重跑）；`unverified`=2（检查不完整）；`review`=3（逐项核对警告，不是自动通过）；截图实际审阅仍必要。无浏览器时明确未完成视觉检查。检查结果及 PNG 不默认发布。

## 已有 Mermaid 的展示重绘

只有精细排版确实有收益时才重绘。可使用内置提取器：

```bash
python3 "$editorial/scripts/mermaid_extract.py" ./chart.mmd --json
```

支持 flowchart/graph、sequenceDiagram、stateDiagram(-v2)、erDiagram 和 quadrantChart 的受支持语法；不执行 Mermaid、链接或指令。提取不是确定性渲染，遇到不支持或遗漏的语法，以源文和原始渲染为准。保留原始 Mermaid、原有 Pele SVG 与模型检查证据；核对重绘的节点、方向、条件、异常、终态及数量，注明合并/省略理由。无法保留语义则退回原图。涉及协议、状态正确性时 TLC 才是检查依据，不能用手工图替代模型、报告、原始输出或故障标记。定量图保留原始数据、单位与口径。

## 交付与来源

独立 HTML 可直接发布，也可将检查过的 inline SVG 和必要样式嵌入报告（ID 前缀须唯一）。保留源文、检查记录和实际图表版本；仅发布明确允许公开的最终文件，仍走原有 preflight、附件复核和 plan/publish。无须为了发布重绘已有可用图。

独立安装验收：`python3 <skill-dir>/scripts/test_editorial.py -v`（静态工具），`python3 <skill-dir>/scripts/test_render_check.py -v`（实际浏览器，需本机 Playwright 与 Chromium；可通过 `TO_PAGES_CHROMIUM` 指定可执行文件）。不需要外部 Skill。来源与本地改动见 [UPSTREAM.md](../assets/diagrams/editorial/UPSTREAM.md) 及 [MIT LICENSE](../assets/diagrams/editorial/LICENSE)。上游链接仅用于追溯，不参与执行。
