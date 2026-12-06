# Report Design System

新生成的技术报告优先使用内置 [base.css](../assets/report/base.css)、[HTML shell](../assets/report/template.html) 与 [原生组件示例](../assets/report/examples.html)。已有可用 HTML/SVG 直接复用，不自动改写历史内容或第三方页面。本地生成保留原始技术信息，不依赖 Pages 配置，也不执行发布脱密或上传。

## 内容与呈现

先确定读者问题、结论、影响、行动和依据；通用报告不固定章节，指定工程报告类型时遵循其按需内容规范，不要求每份报告都有摘要框、指标卡、表格或图。使用原生 HTML/SVG 表达语义，统一基础 CSS 不随报告重新生成。技术事实、数字、代码标识、已实现/规划状态保持原样。

- 普通正文用标题、段落、列表；结论放前面，`summary` 仅用于真正需要集中呈现的结论；风险/约束用少量语义色和文字。
- 表格按比较目的组织，优先阅读 [Tables](tables.md)；定量比较、趋势、分布和实验矩阵按需使用 [Data Charts](data-charts.md) 的固定渲染器；工程关系继续使用 [图表制作与交付](diagrams.md)，不混用正确性口径。
- 表达选择：一个结论用正文或 metric，精确多维比较用表，差距/趋势/分布用数据图，结构/依赖用工程图，事件顺序用 timeline，执行顺序用 steps 或 task-list，证据就近用 evidence。只有表达提供新增决策信息时才组合图表，不重复展现同一结论。
- **主动表达状态行为**：当实体的生命周期、可达状态、合法转换或状态相关操作结果影响实现、验收或故障恢复时，在组织正文前主动选择状态图并纳入报告，不等待用户指定图型。按 [图表制作与交付](diagrams.md) 区分静态状态展示与需检查正确性的状态模型；多组件相互制约时表达联合状态及各自的权威来源。图中保留影响决策的触发/条件、异常与恢复、终态及已知竞争裁决；未知转换明确标记，不发明系统行为。仅有组件结构、线性步骤或历史事件顺序时不因此强制画状态图。
- 需要指标、对比、时间线、步骤、就近证据、数据探索、参数计算、图库或大表浏览时，优先使用 [Report Components V1](report-components.md) 的可选 Markdown fence；已有普通报告不改变样式。
- 跨组件组合用 report-grid / comparison（见 [组合示例](../assets/report/composition-examples.html)）；进度用真实分子/分母，未知仅用文字。按需加载图表 reference，不把样式和输入细节塞入普通发布上下文。
- `metrics` / `metric` 仅展示真实、有单位和口径的关键数字；`details` 收纳非必需附录，关键结论不能藏在折叠内容内。
- 长报告可加 `nav.report-toc`（本地 `#id` 链接）；桌面侧栏与正文不重叠，窄屏目录保留可见。不要复制原站点绝对锚点。
- 基础 CSS 使用系统字体、15px 正文、880px 阅读宽度、暖底墨色、弱分隔线、Light/Dark CSS Variables；原生 SVG 内 `class="engineering"` 映射既有 Slate/Teal/Amber 语义色。主题默认随系统，也支持根节点 `data-theme="light|dark"`（显式选择优先于系统）。图表色不代替文字状态。
- 只需给 body fragment 写原生标签；基础 CSS 与 shell 由组装器注入。列宽可用 colgroup，图中必要布局可用 SVG 属性。不要重写表格 CSS 或为每段正文造卡片。特殊布局确有必要时用已有 class 或局部 HTML 属性，不发明新的框架。

## 生成与核对

代码高亮、MathML 和 Markdown 中的定量图表按组件输入、渲染代码及依赖版本复用本地缓存；修改正文不重算未变化组件。每次仍重新解析 Markdown、检查图片和图表 ID、组装完整 HTML，图表确定性数据检查不因缓存命中而省略；视觉验收按本次实际选择的范围执行。缓存保存在 `${XDG_CACHE_HOME:-$HOME/.cache}/to-pages/render-components/`，仅当前用户可读写，可删除，`TO_PAGES_NO_CACHE=1` 禁用。默认保留最多 1024 个组件、32 MiB 有效载荷；单组件超过 4 MiB 不缓存。

```bash
python3 <skill-dir>/scripts/render_report.py ./fragment.html --title "报告标题" --out ./report.html --check-out /tmp/report-check
```

`--check-out` 使用新的证据目录，一次完成所需依赖检查、原渲染、静态及按需浏览器验收。默认 `--check-mode auto` 根据实际生成的 HTML 选范围：固定 Markdown、普通表格、标准组件及确定性数据图走 `static`，不导入或启动 Playwright；自定义 HTML fragment、工程 SVG、图片、跨行列、至少六列、超过 60 个表格行（含表头）或单元格文本超过 200 字符的非图表数据表走 `focused`（1440/402 × Light/Dark 四组）。确定性图表自身的精确数据表不触发宽表规则。`--check-mode full` 保留原完整十组；`--check-mode focused` 可显式选择四组；自定义 `--chromium` 或 `--reuse-evidence` 保持完整验收。所有生成路径运行静态文档检查，有数据图时执行确定性数据完整性检查，工程图额外进行几何检查。浏览器选中时仅探测安装情况，实际验收负责启动，不重复启动。缺依赖不自动安装，已能生成的 HTML 仍保留；选中浏览器而无法执行则 unverified，不能静默降级。回执含 `verification_scope`、`profile_reasons`、`browser_verification`、阶段耗时、HTML SHA-256 和证据路径；static pass 不表示已视觉核验。省略 `--check-out` 仍为只渲染；直接 `report_check.py` 默认完整十组，可显式 `--profile focused`。证据复用仍按原规则与实际视口矩阵绑定。

`fragment.html` 是 main 内部内容（如 header、section、table、svg、details），不是完整 HTML，不含 head/style/script 等页面级标签；组装器不是 HTML 安全净化器，发布仍需按原有 preflight/人工复核。不修改输入，输出 CSS 完全内联；内置组件示例同样用上述组装器渲染。无需网络资源、JS 库或外部 CSS。已有 HTML 直接使用，不需套壳。

`report_check.py` 复用既有 Playwright/Chromium 生命周期，默认两个独立浏览器上下文并行执行完整 1440/768/402/390/320 × Light/Dark 矩阵；`--jobs 1` 串行对照，最多 4 并发。 默认实际执行浏览器核验。对同一 HTML 的重复交付，可显式使用 `--reuse-evidence` 复用此前完整截图和检查记录；仅当输入字节、检查器、参数、Playwright、默认 Chromium 安装、本机启动及字体环境身份匹配时命中。命中时 `render.json` 中 `evidence.mode` 为 `reused`、保留 `captured_at`，表示历史证据而非本次新运行；未验证/失败结果不缓存，证据损坏或环境无法识别则实际重检。自定义 Chromium 不复用。缓存位于 `${XDG_CACHE_HOME:-$HOME/.cache}/to-pages/render-evidence/`，最多 8 个完整证据包、128 MiB 总量、64 MiB 单包，可删除或用 `TO_PAGES_NO_CACHE=1` 禁用。跨环境或需证明本次实际浏览器运行时不使用复用参数。有实际工程 SVG 时同一页面运行原有 SVG 检查，无图报告不要求 SVG。输出十张页面截图与源文件哈希绑定的 render.json，包括表格行数、宽度、实际最小字号、最大行高、最大首行顶部差、局部滚动、任务字段数量、折叠待审计数、目录和 SVG 信息。表格和任务的非空隐藏文本、逻辑单元格/字段不可见、裁切、平面背景下文字对比度低于 4.5:1 等为失败；不确定的复合绘制以及偏离默认表格视觉基线的样式进入 review。退出码同 SVG 检查（0 pass、1 fail、2 unverified、3 review）。`--chromium` 可指定本机浏览器；`--theme-attribute data-theme` 可显式设置根主题。缺少 Playwright/浏览器时先按 SKILL.md 的依赖探针主动询问安装，用户明确拒绝、要求跳过或安装失败才标记未验证，不称通过。对有工程图的独立静态片段继续使用原有自检/几何检查；数据图表片段由 render_chart.py 确定性生成、report_check.py 核对其数据和图形完整性。

自动检查能定位可测的布局缺陷，不证明文字视觉基线完全一致、源材料没有语义遗漏、复杂表头关联、复合绘制/非平面背景的准确对比度、打印或辅助技术表现；选中浏览器核验时查看实际截图、滚动到最后列、必要时展开附录；静态路径不声称完成这些视觉操作。确认文字和技术含义没有因为样式改造而丢失。交付前对照材料及正文中的关键状态行为，核对最终报告实际包含相应状态图，且关键转换与正文一致；有遗漏先补齐，事实或建模证据不足则明示范围，不以渲染通过代替语义核对。检查产物不默认发布，原有脱密、版本、发布与公网核对契约不变。

普通报告可直接使用 Markdown 输入；支持本地图片、原生 MathML、静态代码高亮、宽表滚动和 report-chart JSON fence。复杂结构继续使用原生 HTML fragment；不得将跨行表格强行降级成 Markdown，也不要从非定量事实虚构指标。代码复制为增强，分享静态版仍应保留代码、MathML、表格与 SVG。iPhone 尺寸 402px 纳入整页检查。

整页报告包含代码复制时，运行 `python3 <skill-dir>/assets/diagrams/editorial/scripts/self_check.py --offline --report report.html`。该模式仅允许组装器注入的内置 `copy-code.js` 和 `components-v1.js` 精确字节各一次，位于 HTML body 直属层级且在 SVG 外；任意其他脚本、SVG 内脚本、外部加载资源、事件属性及动画仍拒绝。普通 HTML 中的 HTTP(S)/mailto 超链接是用户发起导航，不是外部加载资源；不豁免 SVG 引用及资源加载属性。独立工程图检查不使用 `--report`，仍禁止所有脚本。
