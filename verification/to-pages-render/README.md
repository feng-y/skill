# to-pages 报告渲染验收（main @ 65c359a）

## 结论

用仓库 `main` 最新提交 `65c359a` 的渲染链路重渲仓库自带样例 `skills/to-pages/assets/report/markdown-example.md`，`report_check.py` 在 1440 / 768 / 402 / 390 / 320 五档宽度、Light/Dark 两套主题共 10 张截图上全部通过（0 错误、0 警告）；逐张人工查看截图后，整体版式与 ChatGPT 阅读页同属一类：居中窄栏、无衬线正文、清晰的标题层级、代码块头部带语言与复制、原生 MathML、宽表局部横向滚动。

与 ChatGPT 的观感仍有四处可见差距：数学显示式偏小、上下限紧贴 `∑`；数据图图例出现重复系列字母（`A A · Baseline`）；数据图在桌面被限制在 520px，只占阅读栏约 59%；复制后「已复制」状态不会自动恢复。另有一处**规范与样例的冲突**：规范要求含代码复制的整页报告运行 `self_check.py --offline --report`，而仓库自带验收样例含一条外部链接，照此运行必然失败。

本次只做验证：没有修改 `skills/to-pages` 的任何文件，没有推送 main，没有发布到 Pages；被验证的代码取自已推送的 `main`（`65c359a`），没有使用本机 `~/.agents/skills/to-pages` 的旧安装（该副本仍停留在 11-25/26 版本，连 `render_report.py` 都没有，也未被更新）。

## 验证对象与环境

| 项 | 值 |
| --- | --- |
| 被验证提交 | `65c359a`（`origin/main`，`git fetch` 后取 `FETCH_HEAD`，用 `git archive` 导出到临时目录） |
| 输入 | `skills/to-pages/assets/report/markdown-example.md`（标题「to-pages 报告渲染验收」） |
| 渲染产物 | 42,638 字节，SHA-256 `bb9652a76b67931a41fba160e2e4ae2f391dc15636a99b952c010a0ccbcb1aee` |
| Python | 3.13.5，依赖按 `scripts/requirements-render.txt` 安装（markdown-it-py 3.0.0、mdit-py-plugins 0.4.2、Pygments 2.19.2、latex2mathml 3.78.1），另装 Playwright 1.65.2 |
| 浏览器 | Chromium 159.0.8154.6（Playwright）；WebKit 27.2 仅用于仓库自带的 402px 验收脚本 |
| 系统 | macOS 25.1.0 |

```bash
git archive 65c359a skills/to-pages evals/to-pages-svg | tar -x -C <临时目录>
cd <临时目录>/skills/to-pages
python3 scripts/render_report.py assets/report/markdown-example.md --out <临时目录>/markdown-example.html
python3 scripts/report_check.py <临时目录>/markdown-example.html --out <临时目录>/report-check
```

仓库自带的两个测试也一并运行：`test_markdown.py` 6 项全部通过；`test_markdown_browser.py --out …` 在 Chromium 1440×900 与 WebKit 402×874 上报告「static light/dark, geometry, copy and real design-report parity passed」。

## 自动检查结果

- `report_check.py`：`{"status": "pass", "errors": 0, "warnings": 0}`，退出码 0，10 张整页截图；`render.json` 已随本记录提交。
- 页面无外部请求（否则会以 `blocked-resources` 警告标记），唯一的脚本是组装器注入的 `copy-code-v1`。
- 显式主题覆盖也通过：追加 `--theme-attribute data-theme` 再跑一次，同样 `pass`，且 Light/Dark 的前景与背景色确实不同（`rgb(250,248,244)/rgb(27,28,26)` 对 `rgb(20,22,20)/rgb(230,232,228)`）。
- 表格指标：1440/768 下 880px/720px 不滚动；402/390/320 下四列表为 560px 宽、容器 370/358/288px，`scroll: true`，即局部横向滚动生效。

需要说明：`pass` 只覆盖可测的布局与对比度缺陷。下文的观感结论来自逐张查看截图，不是退出码。

## 版式基线逐条核对

依据 `skills/to-pages/references/report-design.md` 声明的基线，实测值取自渲染后的计算样式。

| 规范项 | 实测 | 结论 |
| --- | --- | --- |
| 880px 阅读宽度并居中 | 1440px 视口下 `main` 宽 880px、左右各 280px；768/402/320 下分别为 720/370/288px，左右留白 24/16/16px | 通过 |
| 15px 正文 | 正文 15px，行高 24.75px（1.65） | 通过 |
| 系统字体 | `system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif`；代码为 `ui-monospace, SFMono-Regular, Menlo, …` | 通过 |
| 暖底墨色 | 浅色背景 `#faf8f4`、正文 `#1b1c1a`；深色背景 `#141614`、正文 `#e6e8e4` | 通过 |
| Light/Dark 切换 | 跟随系统配色；`data-theme="light|dark"` 显式覆盖同样生效 | 通过 |
| 代码高亮 | Pygments 着色，浅/深两套色板；未知语言保留原始空格与换行 | 通过 |
| 代码复制 | 无脚本时按钮隐藏、代码照常可读；有脚本时右上角出现「复制」，点击写入剪贴板并显示「已复制」 | 通过（问题 #5） |
| MathML 公式 | 行内与块级均为原生 MathML，无外部 JS；但显示式尺寸偏小 | 部分通过（问题 #3） |
| 宽表局部横向滚动 | 四列表在 ≤402px 时为 560px 宽，容器内滚动；滚动到底可见「范围 / 数量」完整列，未被裁切 | 通过（`table-scroll-390.png`） |
| 图表无 JS | 静态内联 SVG；零值画细线、缺失值画短横，图例与脚注说明；深浅色各一套配色 | 通过（问题 #2、#4） |

## 与「接近 ChatGPT 的渲染」逐项对照

### 通过项

- 居中等宽阅读栏，首屏就是标题 + 引导段，没有多余容器或卡片。
- 标题层级清楚：h1 30px/650、h2 22px、h3 17px；段落、列表、引用（左侧竖线）与链接（下划线）都是常见的文档观感。
- 行内代码为浅底等宽；围栏代码块有头部行（左侧语言名、右侧复制），与 ChatGPT 的代码块结构一致。
- 公式不依赖 JS：禁用脚本后行内 `x²+y²=z²` 与块级公式仍然完整显示。
- 宽表在手机上局部横向滚动，桌面完整展示；滚动后字段没有被裁切。
- 折叠的「查看精确数据」展开后可读，且内部的精确数据表与图一致。
- 深浅色都能正常阅读，图表与代码配色随主题切换。

### 不符 / 不协调之处

编号与下文「发现的问题」一致。

1. **数据图图例重复系列字母（问题 #2）。** 图例渲染为「A A · Baseline」「B B · Optimized」——色块字母与「字母 · 名称」各出现一次。见 `chart-detail.png`。
2. **数学显示式偏小且拥挤（问题 #3）。** 块级公式整体只有 28px 高，`∑` 的上下限分别只占 6px 与 8px 高，紧贴 `∑` 本体；分数与正文比例偏小（`math` 计算字号 15.75px）。ChatGPT 的 KaTeX 显示式会明显放大并留出上下限空间。见 `math-4x.png`。
3. **数据图在桌面被限制在 520px（问题 #4）。** 阅读栏 880px 时图表只占约 59%，右侧留出约 360px 空白；而在 402/390/320 下反而占满整栏。宽屏下图表看起来比正文「缩了一号」。
4. **复制状态常驻（问题 #5）。** 点击后「已复制」一直显示，不会像 ChatGPT 那样短暂出现后恢复为「复制」。
5. **320px 下代码块横向溢出 18px（问题 #6）。** 首段代码容器 288px、内容 306px，`/ len(values` 被截断；虽然可横向滚动，但没有任何可见提示。390px 及以上不出现。见 `320-light.png` / `320-dark.png`。
6. **≤402px 时宽表只露出前两列（问题 #7）。** 需要横滑才能看到「范围 / 数量」，静态截图里像是内容被截断；行为与 ChatGPT 的宽表一致，但缺少「可横向滚动」的视觉线索。
7. **表格没有表头底色与单元格边线。** 只有表头下边线与行间细线，观感更接近技术文档而不是 ChatGPT 的网格表。设计规范明确写的是「弱分隔线」，因此这是有意差异，不算缺陷。

另外，正文 15px / 行高 1.65 比 ChatGPT 常用观感略紧，但这是规范写死的 15px，按规范判定为通过。本次没有对 ChatGPT 页面做像素测量，以上对照只按截图的整体观感，不对其 CSS 数值作断言。

## 发现的问题（按可修复优先级）

| # | 问题 | 证据 | 位置 |
| --- | --- | --- | --- |
| 1 | 规范要求含代码复制的整页报告运行 `self_check.py --offline --report`，但仓库自带验收样例含一条 `https://github.com/...` 外部链接，照规范运行直接失败：`FAIL markdown-example.html - remote reference on <a>: https://github.com/feng-y/skill/...`。也就是说，任何带了外链引用的报告都无法通过这条自检；检查器把「外部资源加载」和「普通外链」一并拒绝，与样例本身矛盾。 | 运行 `self_check.py --offline --report markdown-example.html`，退出码 1 | 规范：`skills/to-pages/references/report-design.md` 末段；样例：`skills/to-pages/assets/report/markdown-example.md:59`；规则：`skills/to-pages/assets/diagrams/editorial/scripts/self_check.py:497` |
| 2 | 图例重复系列字母（`A A · Baseline`） | `chart-detail.png` | `skills/to-pages/scripts/render_chart.py:248-249`：色块写 `SERIES[i]`，标签又写 `SERIES[i] · name` |
| 3 | 显示式数学偏小、上下限紧贴 `∑` | `math-4x.png` | `skills/to-pages/assets/report/base.css:191`（`math { font-size: 1.05em }`） |
| 4 | 桌面端数据图最大 520px，宽屏下只占阅读栏一半多 | `1440-light.png`、`chart-detail.png` | `skills/to-pages/assets/report/base.css:129`（`max-width: 520px`） |
| 5 | 复制状态不自动恢复 | `code-copy-light.png` | `skills/to-pages/assets/report/copy-code.js:16` |
| 6 | 320px 代码块横向溢出且无滚动提示 | `320-light.png` | `skills/to-pages/assets/report/base.css:51`（`pre { overflow: auto }`，无渐隐/滚动条线索） |
| 7 | 手机宽表无「可横滑」提示（行为本身符合规范） | `390-light.png`、`table-scroll-390.png` | `skills/to-pages/assets/report/base.css:108-110` |

本次按要求只验证，未修改上述任何文件。第 1 条与第 2 条是明确的实现/规范不一致，建议优先处理；第 3、4 条影响「接近 ChatGPT」的观感；第 5–7 条为细节。

## 截图

全部 10 张整页截图由 `report_check.py` 以禁用脚本的方式生成，见 `screenshots/`：

| 宽度 | Light | Dark |
| --- | --- | --- |
| 1440 | ![](screenshots/1440-light.png) | ![](screenshots/1440-dark.png) |
| 768 | ![](screenshots/768-light.png) | ![](screenshots/768-dark.png) |
| 402 | ![](screenshots/402-light.png) | ![](screenshots/402-dark.png) |
| 390 | ![](screenshots/390-light.png) | ![](screenshots/390-dark.png) |
| 320 | ![](screenshots/320-light.png) | ![](screenshots/320-dark.png) |

细节截图（额外开启脚本后在 Chromium 中捕获）：

- `code-copy-light.png` / `code-copy-dark.png`：代码块头部、语言名、复制按钮，以及点击后的「已复制」。
- `math-4x.png`：块级公式 4 倍放大，可见 `∑` 上下限与 `∑` 本体贴紧、整体偏小。
- `chart-detail.png`：数据图本体；图例显示「A A · Baseline」。
- `table-scroll-390.png`：390px 下四列表滚动到最右，「范围 / 数量」完整可见。
- `details-open-390.png`：展开「查看精确数据」后的精确数据表。

## 未验证 / 限制

- ChatGPT 侧未做像素级测量，仅按渲染观感对照。
- `report_check.py` 默认禁用脚本，截图里不含复制按钮；复制功能是在额外开启脚本、经 `http://localhost` 安全上下文后单独验证的（点击后剪贴板内容与代码逐字一致，包含缩进）。
- 未在真实 iPhone/Safari 设备上查看；WebKit 只运行了仓库自带的 402px 验收脚本。
- 未验证打印样式、屏幕阅读器与折叠内容的审计流程。
- 未验证发布链路（preflight、脱密、GitHub 推送、Cloudflare 部署与公网核对）：本次按要求不发布。
- 本记录针对 `main` 的 `65c359a`；本次工作分支基于较早的 `000454d`，验证代码取自 `FETCH_HEAD`，两者对 `skills/to-pages` 的内容差异即 #154、#156、#157 三个 PR。

本文件是产品渲染的一次性验收记录，不是 Agent 行为评测，也不构成对 `evals/` 下任何 behavior claim 的补充。
