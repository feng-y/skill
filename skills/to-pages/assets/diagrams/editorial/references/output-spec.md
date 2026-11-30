# 本地输出约定

静态 HTML 是展示图工作源；先从 assets/template.html 或对应示例复制，修改到工作目录，保留独立原图源文（如 Mermaid）及事实依据。HTML 采用 UTF-8、inline SVG、唯一 ID、role="img"、aria-labelledby、非空 title/desc，不使用远程资源或脚本。多个图嵌入时避免 SVG id 冲突。

| Preset | viewBox | 适用 |
| --- | --- | --- |
| doc-inline | 0 0 960 600 | 报告正文 |
| doc-wide | 0 0 1280 720 | 宽屏架构 |
| fit | 内容边界加合理留白，4px 对齐 | 复杂图 |
| slide-16x9 | 0 0 1280 720 | 投影，增大字体 |

新建工程图的响应式、主题与可读性以 [SVG 规范](style-guide.md) 为准。默认 `width:100%`、`height:auto`，父 flex/grid item 设置 `min-width:0`。缩放不可读时优先拆图；确需局部滚动的精细图才设置适当 min-width 和 `overflow-x:auto`，确保可滚动到最右端，打印释放最小宽度。不要通过隐藏溢出丢失内容。

默认系统字体；可用本地 export_svg.py --system-fonts 导出单独 SVG，PNG 是可选预览（需要已安装 Playwright/Chromium）。详见 [工作流](../../../../references/diagram-design.md)。
