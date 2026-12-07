---
name: to-pages
description: 将材料生成高质量的本地 HTML 报告或静态图表，支持调研报告、技术方案、开发报告及基于实际证据的测试报告，统一排版、数据图、工程 SVG 与 pstack statechart；用户明确调用 to-pages 交付报告时，默认生成本地原件、脱密发布至配置的 GitHub / Cloudflare 并交付经核验的限时受限分享链接与本地原件。支持明确指定仅本地、只读或发布已有报告；已有 HTML 和已授权 Pages 仓库时支持无 config 的直接仓库发布；可使用用户提供的站点配置读取密码保护的 Pages 正文、检索目录与全文索引。
---

# to-pages

用户明确调用 `to-pages`（包括 `$to-pages`）进行完整报告交付，即授权在已配置的目标范围内完成本地生成与核验（Render）、独立脱密副本发布（Publish）、签发并核验指定报告的限时受限分享链接（Share），无需重复确认。私有站点的分享链接是访问凭证（Capability URL），不是公开网页权限：无需 Owner 密码，但必须持有有效签名链接，默认 24 小时、绑定指定报告版本、可撤销，不授予其他报告或 Owner 权限。仅本地生成、只读、仅上传或部署、仅私有原文链接及指定其他平台等请求按明确范围执行，不隐式扩大为分享授权。Agent 自行选用本 Skill 渲染、安装或修改 Skill 不产生上传或分享授权。已有可用 HTML 直接复用，不重复渲染。

内部或其他平台的上传由对应 Skill 独立负责；用户指定该目标时，交付本地 HTML 给对应 Skill，不改走 Pages、不替其他 Skill 选择上传策略。仅安装或修改本 Skill 时不推送测试页面。

## 已有 HTML 的无配置直传

已有可用 HTML（或完整静态目录）、明确且可核实的 Pages 仓库/部署目标及当前 GitHub 写权限，但没有本地 to-pages config 时，直接执行 [仓库直传](references/repo-publish.md)：脱密、准备原子提交、登记 catalog、推送到授权部署分支并核对同一提交的部署状态。无需重新渲染、创建 config 或获取 Owner 密码；使用当前已授权 GitHub API/connector 或 Git 工具。也可显式要求「to-pages 直接上传 repo / 仅发布」。此路径不自动签发受限分享链接，返回实际正式页面 URL（私有站点仍需要登录）与部署核验状态；不能把提交成功当作部署或匿名阅读成功。只读、仅本地、指定其他目标或明确要求分享的授权边界保持不变。

## 读取与检索已有 Pages（只读）

用户要求查阅、搜索或分析已发布报告时，直接进入 [私有站点读取与检索](references/pages-read.md)，不走生成、发布或分享签发流程。接受用户提供的非明文凭据配置文件路径或已上传配置，沿用实际 HTTPS owner origin；通过环境变量或受限本机文件取得 Owner 密码。配置文件不会自动提供所引用的凭据。已知报告路径直接读取原文，未知路径先查目录或首页索引，再读取命中正文；区分最新 catalog 与可能延迟的全文索引。缺少凭据时说明实际缺项，不绕过密码保护，不要求 GitHub 写权限，不把检索命中或登录页当作已读报告。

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

## 阶段二：Pages 发布与匿名核验（默认继续）

默认完整交付及明确 Pages 发布请求，按用户授权范围读取并执行 [Pages 发布流程](references/pages-publish.md)。仅授权发布私有原文而未授权分享时使用 `publish --no-share`；完整交付仍使用默认 `publish`。正常配置通路先执行本地 `doctor --publish-ready`；没有本地 config 且满足上述仓库直传条件时改走仓库直传，不要求补建 config。其他缺少私有发布凭据的情况仍停止对应配置通路；目标已知时直接 publish，不把 catalog、plan 变成每次必经步骤。已推送但确定未签发分享时使用显式 `share` 恢复，不重复上传。报告与 catalog 实时登记，受管理首页默认不足 6 小时不重建；需立即刷新首页时单独执行 `index publish`，超过 6 小时由下一次发布刷新（非后台定时任务）。使用已生成的本地 HTML 或静态目录，保留原始报告；站点配置、脱密副本、catalog 归档、导航、推送、版本及远端字节核对均属于这一阶段。已授权分享的私有单篇报告优先在支持的 Lemon Pages 站点自动使用 commit 快照，其他场景使用原部署绑定分享；通过受限发布接口创建 24 小时 Capability URL，传入 `--share-readback-dir` 保存首次成功核验的匿名正文，不以前置 Owner 原文或首页 GET 核验为条件，Agent 必须阅读同一次真实匿名 GET 保存的 `readback_path`（未保存或不可用时才重新 GET 真实 `share_url`），核对标题、主要结论和关键技术事实，完成阅读后按下方交付契约返回本地原件及免密码链接；仅需私有链接时使用 `--no-share`。明确仅本地、首页重建及只读核验均不自动分享；公开站点使用已匿名核验的报告正式 URL 作为远端入口。

默认分享优先静态（含 commit 快照）；部署绑定静态分享无法准备时，由站点在签发前依次尝试隔离 JavaScript、降级静态。根据回执的 `share_kind` 和 `share_auto_fallback` 说明实际模式及资源限制；交互模式分别核验分享外层和匿名 iframe 原文，降级静态不声称资源完整。明确要求保留 JavaScript 的已审查离线单 HTML 原型仍使用 `--interactive-share`，此显式模式不自动降级。具体使用与边界见 [Pages 发布流程](references/pages-publish.md)。

用户只要求查询、预检、plan 或 verify 时只完成该操作，不上传。既有 CLI 继续兼容 Markdown 直接 publish 等显式发布调用；正常 Skill 工作流先生成本地 HTML，再发布独立脱密副本，不把渲染命令替换成 publish。

## 最终交付

正常完整分享交付默认只展示两个主要产物；仓库直传按其独立交付约定返回正式页面与实际部署状态：

1. **本地报告**：实际存在的原始 HTML 绝对路径（多文件报告注明目录及 `index.html` 入口），保留原始内容与资源。
2. **在线分享**：本次核验通过的 Cloudflare 受限访问链接，私有站点注明实际到期时间（默认 24 小时），仅在当前授权范围内交付，同时简述远端阅读核验结果和一项关键事实。密码保护的原文 URL 不作为默认第三项，用户明确需要时再附上。

本地生成成功但上传、分享或远端阅读失败时，仍交付本地原件，明确第二项未完成及实际阻塞；不得编造分享地址、把需要密码的原文或 GitHub Raw 代替分享，也不得擅自公开原件或换站点。
