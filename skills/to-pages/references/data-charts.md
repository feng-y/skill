# Data Charts：数据图表与组合表达实施方案

基线 main@71b59eb。目标：Agent 决定读者问题、数据和表达方式，固定离线工具承担数据→坐标/刻度/图形的转换；保留现有 Report Design System、工程 SVG、发布与脱密契约。不引入浏览器图表运行时、通用文档 DSL 或新的 Skill。

## 设计与边界

- 定量图形使用 `scripts/render_chart.py`，标准库 JSON 输入、原生 SVG + HTML figure、图例和可展开的完整数值表。输入携带标题、单位、来源说明；不做隐式聚合、插值、百分比转换或采样。图表使用独立序列颜色，不借工程状态色表达普通系列。所有报告仍通过原生 HTML 组装。
- Bar/stacked bar：分类比较、共享零基线、负值左右分开、非负/负值分别堆叠。Line/scatter：数值 x 轴保留真实间距，line 要求严格递增 x，null 打断线段，scatter 不连线。时间用同一单位的数值偏移并明确原点。Histogram：原始样本 + 严格递增 edges，左闭右开、最后箱右闭，按实际宽度绘制密度，精确计数保留在数据表。Heatmap：明确行列及连续数值尺度，null 与零不同。Sparkline：单序列、有单位和范围，不伪造缺失点。
- 首版针对静态短报告图（有限系列和数据规模）；超出密度预算拆图或用表格，不缩到手机端不可读。不自动缩略事实，不插入未提供数据。长标签使用编号映射到同一图的完整数据表；刻度允许明确近似，数据表保留原始值。图例和图内序列标识保持可区分。
- 图表片段带原输入，检查器重建比较以检测坐标、数据表和图例被独立篡改。该检查仅证明图与携带数据一致，源材料事实及选择仍由 Agent 核对。浏览器仍检查全部 SVG 的真实可读性；工程图路由/节点正确性不适用为定量证明。
- Comparison、Progress、Timeline、Steps、Evidence 和 Responsive Grid 采用现有 CSS 增量和 HTML 语义，不新增页面运行时。宽屏并列、窄屏按 DOM 顺序堆叠，进度必须有真实分母，未知不伪造百分比。证据可链接或标明未验证；不以卡片数量作为质量指标。

## 验收

七类图表用确定性测试覆盖真实数值映射、缺失、零/负值、非均匀 x、非均匀 bins、非法数据和篡改。合成代表性报告使用 320/390/768/1440 × Light/Dark 的现有浏览器检查；同时验证原有工程图、表格及发布流程。独立 Agent 表达选择评估采用固定事实、相同模型和预算、盲审及外部快照，复用已有 Eval 后端；未实际执行的行为收益保持 UNPROVEN。

## 输入与命令

```bash
python3 <skill-dir>/scripts/render_chart.py chart.json --out chart.html
python3 <skill-dir>/scripts/render_chart.py --check report.html
```

将输出的 figure 原样插入报告 fragment，再用 render_report.py 组装。详细字段与样例见本目录后续的输入约定和内置合成示例；检查成功不代表源数据真实。
