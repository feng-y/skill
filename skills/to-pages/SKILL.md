---
name: to-pages
description: 将材料生成高质量的本地 HTML 报告或静态图表，支持调研报告、技术方案、开发报告及基于实际证据的测试报告，统一排版、数据图、工程 SVG 与 pstack statechart；用户明确调用 to-pages 交付报告时，默认生成本地原件、脱密发布至配置的 GitHub / Cloudflare 并交付经核验的密码保护的原文链接；本地原件保留。支持明确指定仅本地、只读或发布已有报告；已有 HTML 和已授权 Pages 仓库时支持无 config 的直接仓库发布；可使用用户提供的站点配置读取密码保护的 Pages 正文、检索目录与全文索引。
---

# to-pages

用户明确调用 to-pages 进行完整报告交付，即授权生成、发布和核验正式报告。默认仅返回密码保护的原文 URL，不自动生成分享链接；本地原件保留。用户可在报告页面自行分享。仅明确要求分享时使用 publish --share 或 share。仅本地、只读、仅推送及其他平台按指定范围执行。Agent 自行选用渲染或修改 Skill 不产生发布或分享授权。已有可用 HTML 直接复用。

内部或其他平台的上传由对应 Skill 独立负责；用户指定该目标时，交付本地 HTML 给对应 Skill，不改走 Pages、不替其他 Skill 选择上传策略。仅安装或修改本 Skill 时不推送测试页面。

## 已有 HTML 的无配置直传

已有可用 HTML（或完整静态目录）、明确且可核实的 Pages 仓库/部署目标及当前 GitHub 写权限，但没有本地 to-pages config 时，直接执行 [仓库直传](references/repo-publish.md)：脱密、准备原子提交、登记 catalog、推送到授权部署分支并核对同一提交的部署状态。无需重新渲染、创建 config 或获取 Owner 密码；使用当前已授权 GitHub API/connector 或 Git 工具。也可显式要求「to-pages 直接上传 repo / 仅发布」。此路径不自动签发受限分享链接，返回实际正式页面 URL（私有站点仍需要登录）与部署核验状态；不能把提交成功当作部署或匿名阅读成功。只读、仅本地、指定其他目标或明确要求分享的授权边界保持不变。

## 读取与检索已有 Pages（只读）

用户要求查阅、搜索或分析已发布报告时，使用 [私有站点读取与检索](references/pages-read.md)。新站优先使用 `to_pages.py read` 和独立只读 token：未知路径先取已部署目录，已知路径直接读原文。不要求 GitHub 权限或站点 Owner 密码；不生成、推送、部署或签发分享。旧站 Basic 认证仅在用户明确指定对应旧站时使用，不作为新站失败后的回退。

## 工程报告类型

按当前交付目的选择以下按需参考；用户明确指定类型、内容重点、更新或仅预览等要求时直接遵循。通用报告不强制归入四类。

- `to-pages 调研报告`：读取 [调研报告规范](references/research-report.md)，围绕决策问题组织真实来源、机制、差异、适用性和建议；发布分类为「调研报告」。
- `to-pages 技术方案`（含方案构建等同义表达）：读取 [技术方案规范](references/design-proposal.md)，将目标、实际约束、目标设计、关键决策、实施与验收组织为可评审、可执行的方案；发布分类为「技术方案」。
- `to-pages 开发报告`：读取 [开发报告规范](references/development-report.md)，从当前任务和实际分支形成背景、方案、实现、验证及遗留项，不把计划当作结果。此类型的报告正文只保留经脱敏的当前分支作为开发追踪标识，本地生成的报告也不引入 MR/PR 或提交标识，原始工作材料不改动；发布使用 `--category 开发报告` 并触发对应预检。
- `to-pages 测试报告`（含 UI 测试报告、验收报告等明确的测试交付表达）：读取 [测试报告规范](references/test-report.md)，将受测对象、实际结果、验收结论及证据绑定；涉及 UI 视觉验收时须展示受测应用的真实运行截图，缺少必要证据不得判为通过。发布分类为「测试报告」。

`to-pages 调研及方案` 读取前两份参考，调研依据服务于目标设计，不重复堆叠报告；单篇按主交付目的分类，明确要求分别交付时各自成篇并复用同一工作专题。to-pages 拥有报告表达、渲染与交付，不接管调研、Intent、架构、工程验证或 canonical 方案文档的责任；如当前任务还要求实际调研、方案构建或测试，先完成该工作或如实保留未确认部分，不能用排版代替。仅整理已有材料时不无故扩大调查或测试范围。四类均沿用下文 Render / Publish / Share。

## 执行前依赖检查

新生成的报告使用下文 `render_report.py --check-out` 一次执行依赖探测、渲染与按需核验；无需另跑探针。默认固定 Markdown/标准组件只做静态检查，不需要安装浏览器；复杂 HTML、工程 SVG、图片或复杂表格自动增加桌面与手机双主题浏览器核验。用户要求完整视觉验收时加 `--check-mode full`。独立命令按实际能力探测：Markdown 加 `--markdown`，浏览器加 `--browser`，仅核对安装可加 `--no-launch`：

```bash
python3 <skill-dir>/scripts/check_dependencies.py --markdown --browser
```

使用与实际执行相同的 Python 和浏览器配置（如 `--chromium`）。检查只读，不安装。返回 `ready` 直接继续；返回 `dependencies_missing` 时，按 `next_action` 处理。对于 `request_install_approval`，必须主动向用户展示缺项、安装命令和安装后可完成的验收，并明确询问是否同意安装（不能以“未获授权”为由直接跳过，也不能只在最终报告里标记未验证）。其他独立的本地生成/静态检查可先完成；本次已选中的浏览器验收缺依赖时，在安装决定尚未得到回复前仍为待处理。默认静态路径不因没有浏览器而阻塞，也不宣称已经进行视觉验收。用户同意后执行安装，复查通过并实际运行浏览器检查；仅当用户明确拒绝、要求跳过、环境无法安装或安装/复查失败时，才以未验证收尾。浏览器启动失败先定位具体原因，不直接安装系统包。已有明确安装授权时不重复询问。仅发布现成 HTML 不要求 Markdown 或浏览器依赖；Markdown 直传只检查渲染依赖。Mermaid/Pele 等可选能力按各自工作流检查，不为本次不用的能力安装依赖。

## 阶段一：本地生成与核验

- 将当前材料组织为可直接阅读的技术报告，保留原始技术事实、数据、术语、内部标识和必要资源。本阶段不做 Pages 脱密，不读取站点配置/凭证，不访问远端目录，不查询 catalog，不执行 preflight、plan、push 或 publish，也不添加站点导航回链。
- 已有可用的完整 HTML 或 SVG 直接复用。普通文本、代码、公式、常规表格优先 Markdown（`.md` 或含 `index.md` 与必要图片的目录，首次按 README 的本地渲染与浏览器检查环境一次性安装依赖）；复杂跨行表格、工程 SVG、精细组合采用原生 HTML fragment。定量数据可在 Markdown 中使用 `report-chart` JSON fence 或直接用 [Data Charts](references/data-charts.md)，不凭空推导数据。新生成技术报告时读取 [报告设计与组装](references/report-design.md)，复用固定 HTML shell、CSS 和按需验收；需要表格时按需读取 [表格布局](references/tables.md)。按报告设计主动判断必要工程图（含关键状态行为），读取 [图表制作与交付](references/diagrams.md)，按需加载 SVG 规范和匹配图型；保留已有 Mermaid 源文及需验证的 pstack statechart 工作流。
- 输出 UTF-8 完整 HTML；单文件可独立查看，包含本地资源时准备独立静态目录，入口为 `index.html`，保留相对路径和必要资源。不要把无关源材料、检查截图或日志放入交付目录。已有 HTML 不强制套壳；已有 SVG 保留原图，必要时用 HTML 查看页承载。
- 使用本地渲染工具（`<skill-dir>` 为本 Skill 安装目录）：

```bash
python3 <skill-dir>/scripts/render_report.py report.md --out report.html --check-out /tmp/report-check
```

HTML fragment 使用 `render_report.py fragment.html --title "标题" --out report.html --check-out /tmp/report-check`；含图片的 Markdown 使用 `--assets-dir` 指向源文件所在目录并保持资源相对路径。工程图和状态图沿用对应检查工具，详见 [图表制作与交付](references/diagrams.md)。先检查内容完整性，选中浏览器核验时检查实际布局；修复发现的缺陷。CLI 回执 `verification_scope` 区分 `static`、`focused`、`full`，静态通过不等于实际视觉通过。选中浏览器后缺少依赖须遵循主动安装询问流程，不能将已选视觉核验降级。

保留实际存在的本地 HTML 绝对路径；若有资源，同时保留完整目录和入口路径。仅当用户明确限定本地交付或没有发布授权时在此结束；普通显式 to-pages 交付继续第二阶段，不能把本地生成当作完整交付。

## 阶段二：Pages 发布与原文核验（默认继续）

本机默认正式目标是私有 Folio（https://folio-4q7k.pages.dev/），已连接 GitHub 私有仓库 `feng-y/lemon-pages/main`。以该仓库 `folio/README.md` 为发布契约；使用 `preflight` 准备脱密副本，并用授权 GitHub connector 或 Git 工具将审核版 HTML（`.to-pages/folio-reviewed/<slug>/index.html`）、`.to-pages/catalog.json` 与 `.to-pages/folio-audit.json` 原子提交至 main。Cloudflare Pages 自动执行 `python3 folio/build.py`，输出 `folio-dist`。Folio 报告路径可以包含多个安全路径段，但每个 catalog path 必须同时满足 `folio/build.py` 的路径校验、存在对应 `index.html`、并在 `.to-pages/folio-audit.json` 登记正文 SHA-256。发布器在提交前运行同一个 Folio build，失败时禁止 push。核验对应 commit 成为生产部署并用 `to-pages read` 回读核对正文 SHA-256。不得再对 Folio 执行 Direct Upload，不回退旧站。其他明确指定的目标仍按其独立配置执行。

若目标是已经验证的私有 Cloudflare Direct Upload 项目且未接 Git，使用 [Direct Upload 打包](references/pages-direct-upload.md)，不回退到旧发布仓库。其他站点按 [Pages 发布流程](references/pages-publish.md) 执行。默认 publish 发布独立脱密副本、登记目录并核验正式报告及其资源，不创建分享；--no-share 兼容旧调用。先执行 doctor --publish-ready；无 config 且满足仓库直传条件时使用仓库直传。保留本地原件。受管理首页仍按既有刷新策略处理。仅明确要求分享时使用 publish --share 或 share，核验真实匿名响应并阅读回读内容。

默认分享优先静态（含 commit 快照）；部署绑定静态分享无法准备时，由站点在签发前依次尝试隔离 JavaScript、降级静态。根据回执的 `share_kind` 和 `share_auto_fallback` 说明实际模式及资源限制；交互模式分别核验分享外层和匿名 iframe 原文，降级静态不声称资源完整。明确要求保留 JavaScript 的已审查离线单 HTML 原型仍使用 `--interactive-share`，此显式模式不自动降级。具体使用与边界见 [Pages 发布流程](references/pages-publish.md)。

用户只要求查询、预检、plan 或 verify 时只完成该操作，不上传。既有 CLI 继续兼容 Markdown 直接 publish 等显式发布调用；正常 Skill 工作流先生成本地 HTML，再发布独立脱密副本，不把渲染命令替换成 publish。

## 最终交付

默认返回正式报告 URL（私有站点需登录）与核验状态，保留本地原件；按需附本地路径。仅明确要求分享时签发并交付核验通过的分享链接与到期时间，注明实际模式。发布或核验失败时说明实际阻塞，不编造链接或改为公开发布。仅本地任务返回本地原件。
