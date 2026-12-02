# Data Charts：数据图表与组合表达实施方案

基线 main@71b59eb。目标：Agent 决定读者问题、数据和表达方式，固定离线工具承担数据→坐标/刻度/图形的转换；保留现有 Report Design System、工程 SVG、发布与脱密契约。不引入浏览器图表运行时、通用文档 DSL 或新的 Skill。

## 设计与边界

- 定量图形使用 `scripts/render_chart.py`，标准库 JSON 输入、原生 SVG + HTML figure、图例和可展开的完整数值表。输入携带标题、单位、来源说明；不做隐式聚合、插值、百分比转换或采样。图表使用独立序列颜色，不借工程状态色表达普通系列。所有报告仍通过原生 HTML 组装。
- Bar/stacked bar：分类比较、共享零基线、负值左右分开、非负/负值分别堆叠。Line/scatter：数值 x 轴保留真实间距，line 要求严格递增 x，null 打断线段，scatter 不连线。时间用同一单位的数值偏移并明确原点。Histogram：原始样本 + 严格递增 edges，左闭右开、最后箱右闭，按实际宽度绘制密度，精确计数保留在数据表。Heatmap：明确行列及连续数值尺度，null 与零不同。Sparkline：单序列、有单位和范围，不伪造缺失点。
- Pie：非负构成、总值必须大于零，最多 4 类；零值在精确表保留。Area：单序列、数值 x 严格递增、零基线、缺失点断开填充。Box：显式提供五数概括（Min/Q1/Median/Q3/Max），不自动估算分位数。Waterfall：起始值与逐项增减，显示逐步累计和最终值。
- 首版针对静态短报告图（有限系列和数据规模）；超出密度预算拆图或用表格，不缩到手机端不可读。不自动缩略事实，不插入未提供数据。长标签使用编号映射到同一图的完整数据表；刻度允许明确近似，数据表保留原始值。图例和图内序列标识保持可区分。
- 图表片段带原输入，检查器重建比较以检测坐标、数据表和图例被独立篡改。该检查仅证明图与携带数据一致，源材料事实及选择仍由 Agent 核对。浏览器仍检查全部 SVG 的真实可读性；工程图路由/节点正确性不适用为定量证明。
- Comparison、Progress、Timeline、Steps、Evidence 和 Responsive Grid 采用现有 CSS 增量和 HTML 语义，不新增页面运行时。宽屏并列、窄屏按 DOM 顺序堆叠，进度必须有真实分母，未知不伪造百分比。证据可链接或标明未验证；不以卡片数量作为质量指标。

## 验收

原七类图表及新增四类图表用确定性测试覆盖真实数值映射、缺失、零/负值、非均匀 x、非均匀 bins、非法数据和篡改。合成代表性报告使用 320/390/402/768/1440 × Light/Dark 的现有浏览器检查；同时验证原有工程图、表格及发布流程。独立 Agent 表达选择评估采用固定事实、相同模型和预算、盲审及外部快照，复用已有 Eval 后端；未实际执行的行为收益保持 UNPROVEN。

## 输入与命令

```bash
python3 <skill-dir>/scripts/render_chart.py chart.json --out chart.html
python3 <skill-dir>/scripts/render_chart.py --check report.html
```

将输出的 figure 原样插入报告 fragment，再用 render_report.py 组装。图表依赖该报告的 base.css，不是独立带样式的 SVG 文件。所有输入均被嵌入最终 HTML；不得带入未经脱密的原始样本或来源标识。检查成功不代表源数据真实。

## 输入约定

UTF-8 JSON 对象或最多 40 个对象的数组，每图必须含 `id`（整页唯一 ASCII 标识）、`type`、`title`、`unit`（无量纲也明确写出）、`source`（来源及必要统计口径）。附加字段如下，不支持的字段会被拒绝。

| type | 附加字段 | 约束 |
| --- | --- | --- |
| bar / stacked-bar | categories, series | 最多 12 个分类、4 个系列 |
| line / scatter / sparkline | x, x_label, series | 数值 x 共 2–240 项；line/sparkline 严格递增；scatter 允许重复；sparkline 1 系列 |
| pie | categories, values | 1–4 类；非负数、总和大于零 |
| area | x, x_label, series | 2–240 个数值 x，严格递增；仅一系列 |
| box | categories, boxes | 每类对应有序的 5 个数值，最多 12 类 |
| waterfall | categories, deltas, start | 最多 12 步，增减及累计值必须有限 |
| histogram | edges, samples | 2–25 个递增边界，1–10000 个样本，样本不得越界 |
| heatmap | rows, columns, values | 最多 16 行 × 12 列；矩阵与行列一一对应 |

series 形式为 `[{"name":"P99","values":[12.5,null,8.2]}]`，与 categories/x 一一对应；null 表示未知、不可插值。heatmap values 为二维数组。数值须有限、绝对值不超过 1e12；需要更大/更小尺度时先以明确单位或时间偏移转换。刻度最多显示 8 字符，范围太接近或标签过长导致无法区分时拒绝渲染，改用更合适的单位/偏移或表格。不要把不同单位的数据塞进同一坐标轴。

完整输入见 [chart-examples.json](../assets/report/chart-examples.json)。生成图中有序列字母或不同点形、真实坐标、刻度与数据表；堆叠按零线向两侧依图例顺序，热图使用同一强度尺度。极小几何标记可能低于像素分辨率；精确数值仍在表中。优先让图在正常阅读宽度内直接可读，超过数据密度预算时按同一业务维度拆图或直接用表。

## 组合组件

参见 [composition-examples.html](../assets/report/composition-examples.html)：`.comparison` / `.report-grid` 宽屏并列、窄屏按 DOM 顺序堆叠；`.progress-list > .progress-item` 含 `.progress-heading` 与有明确 value/max 和可访问名称的原生 progress，标题显示真实分子/分母；未知进度用文字。原生 `ol.timeline` 每项含 time 或 .time-label；`ol.steps` 按真实步骤；`.evidence` 使用 .source 说明依据或未知状态。不要将所有组件都套入同一份报告。

report_check.py 在同一浏览器流程检查定量 SVG 可见性、图与嵌入数据的一致性，以及组合布局顺序/溢出、进度范围、时间标签和证据来源结构。完整数值表在 details 中，默认折叠，实际审查需要展开；复杂样式覆盖及数据出处仍需独立验证。
