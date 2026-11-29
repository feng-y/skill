# 工程展示图风格（本地）

基于 diagram-design 2.6 (795eec4, MIT) 的角色化颜色、字号、网格、留白和视觉层级，默认静态系统字体。报告已有工程配色优先，不做品牌采集或持久 profile。

| Role | Light | Dark（手动适配，非内置模板） | 用途 |
| --- | --- | --- | --- |
| paper | #f5f5f5 | #20242b | 画布、标签遮罩 |
| paper-2 | #ffffff | #292e36 | 次级区域 |
| ink | #2d3142 | #e7ebef | 标题、主要文字 |
| muted | #4f5d75 | #b3bdc9 | 次级文字与连线 |
| soft | #687483 | #a4afbd | 区域标签 |
| rule / rule-solid | #bfc0c0 | #56616e | 分隔边界 |
| accent | #bf4520 | #f19878 | 主路径、1–2 个焦点 |
| accent-tint | #f7e6df | #442f2a | 焦点背景 |
| link | #2e5aa8 | #9cbbff | 跨系统调用 |

## Node type → treatment

- 普通组件：paper/ink，1px 边框，圆角约 6px；主要组件可加 accent 边框或浅填充。
- 存储与持久状态：在标题或类型标签中明确 store/state，不仅依赖颜色。
- 外部系统：soft/muted 边框；异步或可选关系用虚线和文字标注。安全域/责任边界用独立区域而非节点色。
- 连接线从边界端口出发，避免穿过无关节点；标签留空白并用 paper 遮罩。主路径之外保持 subdued，含义不能仅靠颜色。
- 默认 4px 网格，节点间至少 24px；常规图以 9 节点/12 条连接为拆图提示，语义优先于限额。故障、重试、取消与终态不能为简洁而消失。

## Typography

使用系统 sans（`system-ui, -apple-system, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif`），技术标识可用 `ui-monospace, monospace`。上游示例中的 Geist / Instrument Serif 可使用本地安装的字体，否则走系统回退；不加载网络字体。标准画布建议节点名至少 12px、中文技术标签优先 12px 以上；标题 24–28px，补充标签依实际文本长度调整。中文宽字符按 1em、拉丁字符约 0.6em 预算，保留至少 8px 文字内边距，最终实际渲染检查。

不使用阴影、渐变炫光、大圆角、无信息连接线或只在 hover 才能看到的关键事实。图例只解释图中实际使用的语义。

参考 [primitives-core.md](primitives-core.md)、[layout-budget.md](layout-budget.md)。默认静态，不引入上游动画、品牌 profile 或终端主题。
