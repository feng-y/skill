---
name: to-pages
description: 将材料生成高质量的本地 HTML 报告或静态图表，支持统一排版、数据图、工程 SVG 与 pstack statechart；只有明确要求发布到 Pages 时，才上传至配置的 GitHub / Cloudflare 站点并核对远端内容。用于 to-pages、生成 HTML 报告、生成工程图和发布已有报告。
---

# to-pages

两个可独立调用的阶段：本地生成（Render）交付 HTML，Pages 发布（Publish）消费已有 HTML 或静态目录。默认仅在本地生成或使用现成产物；没有明确的上传/发布指令，不执行上传。用户明确要求发布到 Pages，或在本 Skill 调用中明确要求发布且未指定其他目标，才使用配置的 Pages 站点。明确要求本地生成并发布时依次完成两阶段；已有可用 HTML 且只要求发布时直接进入第二阶段。

内部或其他平台的上传由对应 Skill 独立负责；用户指定该目标时，交付本地 HTML 给对应 Skill，不改走 Pages、不替其他 Skill 选择上传策略。仅安装或修改本 Skill 时不推送测试页面。

## 执行前依赖检查

按本次实际使用的能力检查依赖，而不是等脚本失败后安装。Markdown 渲染加 `--markdown`，整页浏览器验收加 `--browser`，两者同时需要就合并一次检查：

```bash
python3 <skill-dir>/scripts/check_dependencies.py --markdown --browser
```

使用与实际执行相同的 Python 和浏览器配置（如 `--chromium`）。检查只读，不安装。返回 `ready` 直接继续；返回 `dependencies_missing` 时，按 `next_action` 处理。对于 `request_install_approval`，必须主动向用户展示缺项、安装命令和安装后可完成的验收，并明确询问是否同意安装（不能以“未获授权”为由直接跳过，也不能只在最终报告里标记未验证）。其他独立的本地生成/静态检查可先完成，但在安装决定尚未得到回复时，整页验收仍为待处理，不算任务已完成。用户同意后执行安装，复查通过并实际运行浏览器检查；仅当用户明确拒绝、要求跳过、环境无法安装或安装/复查失败时，才以未验证收尾。浏览器启动失败先定位具体原因，不直接安装系统包。已有明确安装授权时不重复询问。仅发布现成 HTML 不要求 Markdown 或浏览器依赖；Markdown 直传只检查渲染依赖。Mermaid/Pele 等可选能力按各自工作流检查，不为本次不用的能力安装依赖。

## 阶段一：本地生成（默认）

- 将当前材料组织为可直接阅读的技术报告，保留原始技术事实、数据、术语、内部标识和必要资源。本阶段不做 Pages 脱密，不读取站点配置/凭证，不访问远端目录，不查询 catalog，不执行 preflight、plan、push 或 publish，也不添加站点导航回链。
- 已有可用的完整 HTML 或 SVG 直接复用。普通文本、代码、公式、常规表格优先 Markdown（`.md` 或含 `index.md` 与必要图片的目录，首次按 README 的本地渲染与浏览器检查环境一次性安装依赖）；复杂跨行表格、工程 SVG、精细组合采用原生 HTML fragment。定量数据可在 Markdown 中使用 `report-chart` JSON fence 或直接用 [Data Charts](references/data-charts.md)，不凭空推导数据。新生成技术报告时读取 [报告设计与组装](references/report-design.md)，复用固定 HTML shell、CSS 和整页检查；需要表格时按需读取 [表格布局](references/tables.md)。需要生成工程图时，读取 [图表制作与交付](references/diagrams.md)，按需加载 SVG 规范和匹配图型；保留已有 Mermaid 源文及需验证的 pstack statechart 工作流。
- 输出 UTF-8 完整 HTML；单文件可独立查看，包含本地资源时准备独立静态目录，入口为 `index.html`，保留相对路径和必要资源。不要把无关源材料、检查截图或日志放入交付目录。已有 HTML 不强制套壳；已有 SVG 保留原图，必要时用 HTML 查看页承载。
- 使用本地渲染工具（`<skill-dir>` 为本 Skill 安装目录）：

```bash
python3 <skill-dir>/scripts/render_report.py report.md --out report.html
python3 <skill-dir>/scripts/report_check.py report.html --out /tmp/report-check
```

HTML fragment 使用 `render_report.py fragment.html --title "标题" --out report.html`；含图片的 Markdown 使用 `--assets-dir` 指向源文件所在目录并保持资源相对路径。工程图和状态图沿用对应检查工具，详见 [图表制作与交付](references/diagrams.md)。先检查内容完整性和实际布局，修复发现的缺陷；缺少浏览器等依赖时必须先遵循“执行前依赖检查”中的主动安装询问流程，不能直接将视觉核验降级为静态检查。不把检查命令的存在当作验收通过。

返回实际存在的本地 HTML 绝对路径；若有资源，同时返回完整目录及入口路径，说明已完成的验收与未验证项。到此结束，除非用户已明确授权第二阶段。

## 阶段二：Pages 发布（按请求）

只在用户要求本 Skill 发布时，读取并执行 [Pages 发布流程](references/pages-publish.md)。先执行本地 `doctor --publish-ready`，缺少私有发布凭据立即停止；目标已知时直接 publish，不把 catalog、plan 变成每次必经步骤。已推送但确定未签发分享时使用显式 `share` 恢复，不重复上传。使用已生成的本地 HTML 或静态目录，保留原始报告；站点配置、脱密副本、catalog 归档、导航、推送、版本及远端字节核对均属于这一阶段。私有站点的单篇报告发布默认通过受限发布接口创建 24 小时临时分享链接（Worker 核对已部署报告的 SHA-256），直接匿名核验分享正文，不以前置 Owner 原文或首页 GET 核验为条件，Agent 必须再从真实 `share_url` 匿名读取远端报告正文，核对标题、主要结论和关键技术事实，完成阅读后首先返回免密码单篇分享链接（默认阅读入口），其次返回原始密码保护链接、到期时间及阅读结果；仅需私有链接时使用 `--no-share`。本地生成、公开站点发布、首页重建及只读核验均不自动分享。

用户只要求查询、预检、plan 或 verify 时只完成该操作，不上传。既有 CLI 继续兼容 Markdown 直接 publish 等显式发布调用；正常 Skill 工作流先交付本地 HTML，再发布该产物，不把渲染命令替换成 publish。
