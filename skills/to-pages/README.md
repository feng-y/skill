# to-pages 配置与使用

用户明确调用 to-pages 完整交付报告时，授权生成并核验本地 HTML 或静态目录、发布独立脱密副本并签发及核验指定报告的受限访问链接。返回本地原件与在线分享两个主要产物。私有站点链接是默认 24 小时有效、可撤销的 Capability URL，持有效签名链接才能访问，无需 Owner 密码并不等于公开访问。各阶段可独立调用；仅本地、只读、仅发布、其他平台或仅私有原文链接按指定范围执行，不隐式签发分享。Agent 自行选用渲染工具不产生上传或分享授权；内部上传由其他 Skill 负责。脚本支持 Mac 与 Linux；Pages 发布使用 Python 3.10+ 标准库和 Git。

## 安装

从 skill 管理仓库安装：

```bash
npx skills@latest add feng-y/skill --skill to-pages
```

下文的 `<skill-dir>` 指安装后的 `to-pages` 目录。常见路径为 `$HOME/.codex/skills/to-pages` 或 `$HOME/.agents/skills/to-pages`，也可以在本仓库使用 `skills/to-pages`。

## 工程 Page 类型

| Prompt | 交付重点 |
| --- | --- |
| `to-pages 调研报告` | 调研问题、关键机制与证据、对比、适用性、行动建议。详见 [调研报告规范](references/research-report.md)。 |
| `to-pages 技术方案` | 现状与目标、核心设计、关键决策、实施、验收和待决策项。详见 [技术方案规范](references/design-proposal.md)。 |
| `to-pages 调研及方案` | 按需组合调研依据与目标设计；只有明确要求独立交付时才分别生成。 |
| `to-pages 开发报告` | 当前开发任务的实际交付与验证情况。 |
| `to-pages 测试报告` / `to-pages UI 测试报告` | 实际受测对象、验收结论、对应证据与缺陷；UI 视觉验收展示真实截图。详见 [测试报告规范](references/test-report.md)。 |
| `to-pages 设计原型` / `to-pages 交互原型` | 产品界面、关键状态和可操作交互；交互分享沿用既有受限模式。详见 [设计原型规范](references/design-prototype.md)。 |
| `to-pages 评审报告` | 评审对象、结论、发现及证据、阻塞与修复。详见 [评审报告规范](references/review-report.md)。 |
| `to-pages 诊断报告` | 现象、影响、假设与证据、根因及恢复验证。详见 [诊断报告规范](references/diagnosis-report.md)。 |
| `to-pages 操作手册` / `to-pages Runbook` | 可执行步骤、结果检查、异常处理与恢复。详见 [操作手册规范](references/runbook.md)。 |

各类型分别使用同名 `--category` 发布（操作手册 / Runbook 复用「使用文档」）；不自动迁移已有「分析报告」或其他历史分类。支持仅预览、更新和内容重点，沿用原有 HTML、脱密、专题及分享流程；用户明确要求保留原型自定义交互时使用 `--interactive-share`，实际交互核验不能仅靠源码字节校验。

直接在 Agent 中输入 `to-pages 开发报告`，从当前开发任务生成背景与目标、方案设计、实现结果、验证结果及遗留事项，并通过原有交付流程发布。支持自然语言指定仅预览、更新和内容重点。报告仅保留脱敏后的分支作为开发追踪标识，不输出 MR/PR、提交哈希或内部任务链接；发布使用 `--category 开发报告`，可先用 `preflight <source> --category 开发报告` 本地预检。详见 [开发报告规范](references/development-report.md)。

## 阶段一：Markdown 与确定性报告渲染

本地生成不需要 GitHub/Cloudflare 配置或凭证，也不做发布脱密。普通内容直接用 UTF-8 `.md` 文件生成 HTML；需要本地图片时使用独立目录，保留图片相对路径和 `index.html` 入口。单文件输入要求图片内嵌或使用目录方式。Markdown 禁用原始 HTML，复杂 rowspan/colspan 表、富组合、工程 SVG 使用原生 HTML fragment。Markdown 解析不会生成新的事实或改变数据。

执行前按实际能力检查当前 Python 环境：

```bash
python3 <skill-dir>/scripts/check_dependencies.py --markdown --browser
```

检查不安装依赖。若返回 `dependencies_missing` 且 `next_action` 为 `request_install_approval`，Agent 必须主动展示缺项、`install_commands` 和对应的验收收益，并询问是否同意安装。用户尚未回答不等于拒绝，不可仅以未验证结束。明确同意后只安装缺失依赖，复查并完成原定检查；明确拒绝、要求跳过或实际安装失败时才交付未验证结果。若 Chromium 启动失败，先检查实际错误原因；仅确认缺少 Linux 系统库且获用户授权后使用 `python3 -m playwright install --with-deps chromium`。已有依赖直接复用，不重复安装。仅发布现成 HTML 不需要上述检查；只做 Markdown 渲染则仅传 `--markdown`。已有预装镜像也可直接复用。

```bash
python3 <skill-dir>/scripts/render_report.py report.md --out report.html
python3 <skill-dir>/scripts/report_check.py report.html --out /tmp/report-check
```

支持标准 Markdown/GFM 表格、标题、引用、代码高亮、复制（浏览器增强）、`$...$` 与 `$$...$$` 原生 MathML、深色模式和 `report-chart` JSON fence（见 [Data Charts](references/data-charts.md)）。公式、图表和语法高亮生成阶段完成，不依赖 CDN 或脚本；分享禁用脚本时仅复制按钮不可用，代码和数学正文仍可读。已有完整 HTML 不自动套壳。Markdown 不自动猜测图表、指标或技术结论；Agent 按真实内容选择适合的组件。

生成含本地图片的报告：在独立目录中准备 `index.md` 与必要图片，运行 `render_report.py /path/to/report-dir/index.md --assets-dir /path/to/report-dir --out /path/to/report-dir/index.html`。交付 `index.html` 及完整必要资源；源 Markdown、检查截图及其他中间产物单独保留，不自动纳入后续发布。

## 生成图表

已有 HTML 或 SVG 可直接复用。新生成的技术报告使用 [报告设计与组装](references/report-design.md) 和 [Editorial Tables](references/tables.md)：固定 CSS、原生 HTML 片段、确定性组装与整页浏览器验收；不重写已有报告。定量数据图表使用 [Data Charts](references/data-charts.md)（Python 标准库离线生成七类原生 SVG），组合布局复用报告 CSS。Mermaid 图表助手使用 Node.js 20+，首次 `setup` 需要 npm。

```bash
node "<skill-dir>/scripts/diagram.mjs" setup
node "<skill-dir>/scripts/diagram.mjs" doctor
node "<skill-dir>/scripts/diagram.mjs" render ./chart.mmd --out ./prepared-chart
```

输出目录包含查看页、原始 Mermaid、跟随系统明暗偏好的 SVG 和来源校验记录。确认其中的所有内容都允许公开后，可把该目录作为静态报告发布。新建工程图默认使用自包含的 [工程展示图工作流](references/diagram-design.md)（原生 Inline SVG、12 类图型参考、统一模板与检查工具，无需安装 diagram-design），不改变已有 Mermaid/Pele 渲染和 TLC 检查。生成图表的详细流程、pstack statechart 安装与 TLC 说明见 [图表制作与交付](references/diagrams.md)。日常静态发布使用 Python 和 Git。展示图独立安装验收：`python3 <skill-dir>/scripts/test_editorial.py -v`；实际渲染验收：`python3 <skill-dir>/scripts/test_render_check.py -v`（需 Playwright/Chromium）。

## 阶段二：Pages 发布（默认交付继续）

受管理首页/搜索索引默认延迟刷新：`cloudflare.homepage_refresh_hours` 默认为 `6`（`0` 为旧版每次刷新）。报告与 catalog 立即提交；6 小时内跳过首页生成，期满由下一次发布刷新。单独运行 `python3 <skill-dir>/scripts/to_pages.py index publish` 可立即更新首页，无报告生成和上传。无发布时不会自动后台执行。

以下配置和发布操作不属于本地生成。已有可用 HTML 可独立发布；默认显式 to-pages 报告交付先完成本地 HTML，再制作并核对独立发布副本。显式 CLI `publish`/`plan`/`verify` 的 Markdown 兼容能力不变：仍可接受 `.md` 或含 `index.md` 的目录，并生成用于发布的 HTML，不上传入口 Markdown 源文件。

## 创建配置

默认配置路径为：

```text
$HOME/.config/to-pages/config.json
```

`~/.config/to-pages/config.json` 表示同一路径。Mac 和远程机器分别读取各自用户的配置。Shell 中用双引号展开 `$HOME`，不要写成 `'$HOME'`。

复制[配置模板](references/config.example.json)，然后填写实际站点地址：

```bash
mkdir -p "$HOME/.config/to-pages"
chmod 700 "$HOME/.config/to-pages"
cp -n <skill-dir>/references/config.example.json "$HOME/.config/to-pages/config.json"
chmod 600 "$HOME/.config/to-pages/config.json"
```

模板的 `cloudflare.base_url` 留空。下面是 lemon-pages 站点的完整配置示例。发布到其他站点时替换仓库和地址。

```json
{
  "github": {
    "repo": "feng-y/lemon-pages",
    "branch": "main",
    "token_env": "GITHUB_TOKEN"
  },
  "cloudflare": {
    "base_url": "https://pages.lemonyhn.top",
    "output_dir": "public"
  }
}
```

| 字段 | 用途 |
| --- | --- |
| `github.repo` | `owner/name`，不是 GitHub URL。 |
| `github.branch` | 推送分支，默认 `main`，应与 Cloudflare 生产分支一致。 |
| `github.token_env` | 凭证环境变量名，默认 `GITHUB_TOKEN`。 |
| `github.token_file` | 可替代 `token_env`。纯文本凭证文件，可用绝对路径；相对路径基于配置文件目录。 |
| `github.token` | 可替代环境变量或文件，直接放在配置中。配置文件必须归当前用户所有且权限为 `600`。 |
| `cloudflare.base_url` | 实际生产 HTTPS 地址。站点挂载在子路径时包含该路径。支持 `pages.dev`、`workers.dev` 或自定义域名。 |
| `cloudflare.output_dir` | 仓库内的静态目录，默认 `public`。根目录用 `.`，此时报告目录元数据也可能被托管。 |

`token_env`、`token_file` 和 `token` 只能配置一个。环境变量方式不会把 Token 复制到配置文件或仓库。凭证文件也必须归当前用户所有且权限为 `600`。

如果 Token 存在于文件 `$HOME/.config/to-pages/github-token`，可以将 `github` 替换为以下对象：

```json
{
  "repo": "feng-y/lemon-pages",
  "branch": "main",
  "token_file": "github-token"
}
```

运行脚本的进程必须能读取配置的凭证来源。在交互 shell 中存在的变量，不一定存在于 SSH 或定时任务的非交互 shell 中。不要打印 Token，也不要提交本机 `config.json` 或凭证文件。

可用 `TO_PAGES_CONFIG` 覆盖配置路径，或将 `--config /path/config.json` 放在子命令前：

```bash
python3 <skill-dir>/scripts/to_pages.py --config /path/config.json doctor
```

## 只读访问与检索

已有报告的阅读、查找和分析不需要重新发布。Agent 可以使用用户提供的站点配置文件（包括上传后可读的配置路径），按 [私有站点读取与检索](references/pages-read.md) 取得授权、直接读取 HTTPS owner 原文和首页索引，或查询目标分支的最新 catalog。配置中的密码/Token 引用必须在当前执行环境可用；仅阅读站点不需要 GitHub Token，查询 catalog 最多需要 GitHub Contents 只读权限，不需要发布凭据。目录登记即时更新，完整首页与全文索引仍按刷新策略更新；不要将旧索引无命中理解为不存在。

## 增量发布缓存

默认在实际配置文件同目录的 `cache/` 下按目标 repo/branch 隔离 Git 对象与搜索文本缓存。缓存目录仅当前用户可访问；同一缓存的发布操作使用文件锁，每次仍检查远端目标分支，创建独立临时 worktree，保留非 force push 的并发保护。缓存只优化下载与计算，不改变目录、正文、脱密、分享或验证契约。

搜索索引按实际入口字节 SHA-256 和提取器代码版本复用，变化的报告才重新解析；历史报告仍保留，首页输出与无缓存生成一致。首次运行仍需要完整初始化，后续不重复下载已存在的 commit 对象。缓存可在没有运行中的发布时删除；临时环境要获得热缓存收益可持久挂载该私有目录。设置 `TO_PAGES_NO_CACHE=1` 可禁用缓存进行对照或故障排查。

发布回执包含 `timings_ms` 和 `index_stats`（parsed_documents、cache_hits、source_bytes），用于区分 Git、首页生成及部署/分享等待。该优化不会消除 Cloudflare 构建等待，也不声称端到端固定倍数提升。

## GitHub 权限

创建或选择目标仓库，并让 fine-grained Token 可以访问该仓库，授予 `Contents: Read and write`。创建仓库的权限与内容写权限分别控制；脚本不会创建 GitHub 仓库。

仓库可以为空。首次推送会创建配置的分支。非空仓库缺少该分支时，脚本会停止，要求核对配置。

`doctor` 会实际读取 GitHub 用户和仓库。它输出的 `repository_role_push` 是账号的仓库角色，不证明 Token 有写入范围。实际 push 才验证当前凭证的写入能力。

## 连接 Cloudflare

选择一种托管方式，并让 Cloudflare 连接同一 GitHub 仓库。首次 GitHub App 授权需要在 Cloudflare 控制台完成，只有 `GITHUB_TOKEN` 不足以授权 Cloudflare 账户。完成连接后，日常发布不需要本机 Cloudflare API Token。

### Cloudflare Pages

在 **Workers & Pages > Create application > Pages > Connect to Git** 选择仓库。

| 设置 | 值 |
| --- | --- |
| Production branch | `github.branch` 的值，例如 `main`。 |
| Framework preset | None。 |
| Build command | `exit 0`。 |
| Build output directory | `cloudflare.output_dir` 的值，例如 `public`。 |
| Root directory | 留空，使用仓库根目录。 |

保存并部署，将生成的生产 URL 写入 `cloudflare.base_url`。Direct Upload 项目不能直接切换为 Git integration；需要 Git 集成时另建项目。

### Cloudflare Workers 静态资源

已有 Worker 时可继续使用 Workers Builds。连接仓库，生产分支与配置一致，构建命令留空，根目录为 `/`。

lemon-pages 的部署命令为：

```bash
npx wrangler deploy --assets ./public --name lemon-pages --compatibility-date 2026-11-23
```

其他项目需替换 Worker 名称和静态目录。兼容日期应使用 Cloudflare 支持的日期。`--assets` 指定站点目录；未提供兼容日期时 Wrangler 会拒绝上传。也可在仓库自己的 Wrangler 配置中声明这些设置。

保存后重新构建，检查构建结果，将实际生产地址写入 `cloudflare.base_url`。

## 发布报告

单个 HTML 会保存为目标目录的 `index.html`。带图片、CSS 或脚本时使用静态目录，并在其中提供 `index.html`。脚本会递归上传该目录，不会自动收集 HTML 引用的外部本地资源。

HTML 源文件使用 UTF-8。脚本在发布副本中补齐编码声明和「返回导航」链接。从同域名的首页打开报告时，回链会保留首页筛选和页码。若报告含有效的 `<base href>` 且脚本被禁用或被 CSP 阻止，回链使用 `cloudflare.base_url` 指定的生产首页。源文件、非 HTML 资源以及报告原有的资源基准地址和 CSP 均保留原样。

```bash
python3 <skill-dir>/scripts/to_pages.py doctor --publish-ready
python3 <skill-dir>/scripts/to_pages.py publish /path/report.html --path reports/topic
# 只有需要单独预览变更时使用 plan，不是 publish 的必经步骤。
```

例如 `--path reports/topic` 的页面位于站点地址下的 `reports/topic/`，对应仓库中的 `public/reports/topic/index.html`。`--path` 相对于站点目录，不要重复包含 `public`。

授权更新已有报告时使用 `--replace`：

```bash
python3 <skill-dir>/scripts/to_pages.py publish /path/static-dir --path reports/topic --replace
```

脚本保留其他报告。若目标目录里还有本次未提供且需复核的旧资源，`--replace` 会拒绝，避免旧截图继续被公开；须先从当前站点移除旧资源，或提供其已脱密的替代文件。相同内容不会创建新提交。并发 push 被拒时，重新检查远端变更，再预览和推送，不 force push。

仅推送到 GitHub 时使用 `push`。报告含有效的 `<base href>` 时，`push` 也需要配置 `cloudflare.base_url`。

```bash
python3 <skill-dir>/scripts/to_pages.py push /path/report.html --path reports/topic
```

等待 Cloudflare 部署超时后，只读核对所选报告及其资源。

```bash
python3 <skill-dir>/scripts/to_pages.py verify /path/report.html --path reports/topic --timeout 300
```

`publish` 和 `verify` 需要配置站点地址。公开站点 `publish`、私有站点 `publish --no-share` 和 `verify` 逐字节核对相应的原始报告及资源，前两者还核对受脚本管理的导航首页。默认私有单篇 `publish` 以分享正文为验证目标（见私有站点说明），不执行前置 Owner GET。核对失败时返回非零退出码。

## 发布前脱密

1. 用独立目录准备公开副本。正文、注释、隐藏数据、文件名和目录元数据都应去掉真实的个人信息和未授权内部数据。真实截图优先改用合成数据重拍；否则用裁剪或不透明遮盖，扁平化导出并移除元数据，不保留原图、图层或原始数据文件。不要用 CSS 隐藏敏感内容。
2. 在本地执行扫描并生成待复核清单。不需要 GitHub 凭证，也不访问网络：

   ```bash
   python3 <skill-dir>/scripts/to_pages.py preflight /path/public-copy > /path/reviewed-assets.json
   ```

3. 逐项打开最终附件和页面，确认可对外公开后再传入清单：

   ```bash
   python3 <skill-dir>/scripts/to_pages.py publish /path/public-copy --path reports/topic --reviewed-assets /path/reviewed-assets.json
   ```

含图片、SVG、其他非文本附件或常见内嵌媒体时，`plan`、`push` 和 `publish` 都要求匹配的清单，哪怕图片没有被 HTML 引用。清单放在发布目录外；附件内容或路径变动后须重做。没有待复核附件时可省略参数。文本规则命中时须修正公开副本，清单不能豁免。规则只覆盖常见可识别特征，不做 OCR、不替人判断截图或内部语义，也不能控制远程引用今后的内容。私有内容不要交给公开发布；此保护不清理旧提交或旧部署。

## 主题与版本

目录里的 `topic` 表示一份文档，`versions` 表示这份文档的历次版本。多个相关文档用同一项目和专题聚合，例如会话方案、恢复设计和审查记录仍是不同的文档，不能把它们伪装成同一文档的版本。`catalog` 只读查询目标分支的文档 ID、项目、专题、文档类型、报告路径和版本；发布前优先复用已有归属。

```bash
python3 <skill-dir>/scripts/to_pages.py catalog
python3 <skill-dir>/scripts/to_pages.py publish /path/rook.html --path reports/rook \
  --topic rook --title "Rook 部署方案" --category "技术方案" --project Rook \
  --collection "Runtime 与执行" --summary "首次发布"
python3 <skill-dir>/scripts/to_pages.py publish /path/rook-updated.html --path reports/rook-v2 \
  --topic rook --summary "补充回滚步骤"
```

`plan`、`push` 和 `publish` 接受相同的可选元数据。

| 参数 | 用途 |
| --- | --- |
| `--topic` | 稳定的主题 ID。同一主题用相同 ID 与不同报告路径。省略时，已有路径沿用登记的 ID，新路径创建独立主题。 |
| `--title` | 主题标题。新主题默认取报告的 `<title>`、首个 `<h1>` 或路径。主题描述取首次登记时的 HTML 描述或与标题不同的首个 `<h1>`。 |
| `--category` | 文档类型，例如「技术方案」「设计原型」「分析报告」「使用文档」。新文档未提供时使用「未分类」，已有文档沿用原值。 |
| `--project` | 项目归属，优先复用目录已有写法；仅大小写不同的已有名称视为同一项目。未提供的新文档在首页显示为「待归属」。 |
| `--collection` | 项目内的业务专题，例如「Chat 与会话恢复」。已有文档及其新版本继承原专题；显式传入空字符串可清空归属，首页显示为「待归档」。 |
| `--version` | 主题内唯一的版本标签。新路径默认分配下一个 `vN`；既有路径沿用标签。 |
| `--summary` | 当前版本的变更说明。 |

`plan`、`push`、`publish` 的 `publication` 输出显示本次文档 ID、项目、专题、类型和版本，以及新增文档、新增版本、替换、仅更新元数据或未变更的操作。项目与专题名称去除首尾空格，并优先复用已有大小写写法；脚本不根据标题猜测归属，也不合并不同文档。

同一主题的两个版本各有自己的 URL。加 `--replace` 会更新所选路径的报告和资源。需要继续打开旧正文时，用新路径发布新版本。旧路径和已使用的版本标签不能改派。仅改元数据时保留报告日期。重复提交相同发布内容和元数据时沿用已有提交。

## 导航首页

受管理首页以项目与知识为入口。站点可维护 `.to-pages/knowledge.json`（可选，独立于目录身份）来呈现长期工程项目、技术知识、个人空间、项目工作主线与关键资料。未整理的项目和文档仍可访问，不按标题自动猜测归属。项目主页保留全部专题入口；同一文档的多个版本不重复计数，跨主线引用不复制文件。资料、搜索和最近更新以独立文档为单位每页 10 条；原专题目录仍按专题分组。

项目导航默认收起，手机选择项目后自动收起。类型与月份位于筛选面板。重建首页时从最终公开的最新 HTML 提取标题、章节及正文文本，内联紧凑索引；首次搜索才解析正文索引。搜索支持中文/英文、多关键词、大小写、标点与连字符归一化、显式别名及相关度排序，显示实际命中片段并使用源文已有锚点（无锚点时链接文档本身）。当前范围可明确切换到全站且保留查询。历史版本仍从文档详情访问，默认不检索旧版本正文。静态文本提取不是 CSS 渲染或 OCR：忽略脚本、嵌入数据、显式隐藏内容与装饰 SVG，不保证识别由任意 CSS 隐藏的内容；只能从已完成脱密的公开副本构建索引，不能把私有原文交给生成器。不同项目的同名专题分别计算，缺少专题归属的文档保持独立身份。

标题打开最新登记版本，版本按钮展开历史，按发布时间排列，同一时间优先显示后登记的版本。项目、专题、主线、知识入口、视图、类型、月份、搜索和页码随 URL 保留。日期口径保持 UTC。禁用 JavaScript 时仍可展开长期主线、知识入口及原项目/专题，并访问全部文档与历史版本。

首页缺失时，脚本创建带 `<!-- to-pages:managed-index -->` 标记的首页。后续发布更新带标记的首页，自定义首页保留。可以在不发布报告的情况下初始化或重建目录和受管理的首页。

```bash
python3 <skill-dir>/scripts/to_pages.py index plan
python3 <skill-dir>/scripts/to_pages.py index publish
```

`index push` 仅推送 Git 提交。目标分支尚无目录时，读取得到空目录；未登记的报告仍在首页各自展示，归为「未分类」和「时间未记录」，标题或路径后缀相同也会独立展示。

### 长期项目与知识配置

`.to-pages/knowledge.json` 位于与 catalog.json 相同的仓库目录，只是公开导航关联，不接管项目事实或决策的来源。最小示例（ID 必须来自真实 Catalog）：

```json
{
  "projects": [{
    "name": "Rook",
    "kind": "engineering",
    "summary": "项目的稳定目标",
    "streams": [{
      "id": "runtime",
      "title": "Runtime",
      "summary": "执行与会话恢复的长期方向",
      "collections": ["Session"],
      "topics": ["known-document-id"],
      "featured": [{"topic": "known-document-id", "role": "关键设计依据"}]
    }]
  }],
  "knowledge": [{
    "id": "agent-memory",
    "title": "Agent Memory",
    "summary": "跨项目复用的知识",
    "topics": ["known-document-id"]
  }],
  "aliases": {"known-document-id": ["会话恢复", "Session Recovery"]}
}
```

`kind` 为 engineering / knowledge / personal；collections 自动关联该项目内新增文档，topics 为明确补充关联，featured 必须引用主线中的现有文档。知识领域可以引用不同项目的同一文档。新增资料优先沿用已证实的专题；主线未覆盖的新资料通过全部专题和检索访问。关键资料应对应稳定思想来源、决策、设计或验收依据，而非仅按更新时间选择。配置字段及引用经过校验；删除/迁移目录身份时同步维护引用。没有配置的站点仍可浏览、搜索和发布。更新配置后使用 `index plan` / `index publish` 重建，保持原发布契约；不要手改生成的 index.html。页面的最新文档摘要不是自动推断的生产状态。

## 目录格式与历史迁移

`.to-pages/catalog.json` 位于仓库根目录。静态目录用 `public` 等子目录时，目录文件留在静态资源外。静态目录用 `.` 时，文件和资源同处仓库根目录，可能被公开托管。目录的标题、描述、分类、项目、摘要等都是公开内容；凭证保存在各机器的配置或环境变量中。

写入格式为 `schema: 2`，包含 `output_dir` 和 `topics`。每条 `topic` 是一份独立文档，字段为 `id`、`title`、`description`、`category`、`project`、`collection` 和 `versions`。`project` 是材料实际服务的工程项目，不能仅凭参考产品名或部署入口判断；`collection` 是项目内一项具体工作的专题名称，同一工作的方案、原型、评审和验收共用专题，空字符串表示尚未确定。宽泛能力域或「交付记录」这样的文档阶段不应替代具体工作主题。`category` 仅表示文档类型。每个版本仍有 `label`、`path`、`published_at`、`updated_at`、`digest` 和 `summary`。路径相对静态目录，填写报告目录，省略末尾斜线和 `index.html`。日期用 ISO 8601 UTC 时间或 `null`。以该版本首次与最后一次已证实的发布为准；只有可靠历史证据时才为旧版本补日期。目录记录的描述、归属和版本关联也需有证据，未核实的旧报告可继续由首页发现。

读取 `schema: 1` 时，在内存中补充空的 `collection` 并升级为 schema 2；`catalog` 查询本身不修改远端。下一次发布或 `index` 重建会写回新格式。旧版脚本不能写 schema 2，迁移站点前先升级实际发布环境中的 `to-pages`。迁移不改文档 ID、版本标签、报告路径、摘要、时间或 digest；项目和专题归属需要根据现有材料整理，不能由相似标题自动推断版本关系。

在站点检出目录里迁移时，将 `scripts/` 加入 Python 导入路径，调用 `catalog.load_catalog(repo, output_dir)` 读取已有记录，按可靠历史补日期和关联。用 `catalog.content_digest(files)` 计算已发布文件集合的内容摘要，`files` 为 report-relative 文件名到实际发布字节的映射（摘要为这些文件名及逐文件 SHA-256 的 SHA-256）。`catalog.write_catalog(repo, catalog)` 校验实际报告路径并写入目录。调用 `navigation.render_homepage(repo / output_dir, catalog=catalog)` 生成首页字节；返回 `None` 表示当前是自定义首页。检查各版本的实际链接和 Git diff，再将目录和首页一同提交。

## 私有站点（Lemon Pages）

`cloudflare.private: true` 明确声明生产站点需要密码。可选地设置 `cloudflare.private_password_env`（环境变量名）或 `cloudflare.private_password_file`（本机 chmod 600 文件）；二者互斥，不允许在配置 JSON 中明文填写密码。示例：

```json
{
  "cloudflare": {
    "base_url": "https://pages.lemonyhn.top",
    "output_dir": "public",
    "private": true,
    "private_password_env": "LEMON_PAGES_PASSWORD"
  }
}
```

保留原 github 配置。未配置或未加载密码时，推送仍可完成，核验输出 `status: unverified`、`reason: private_owner_password_unavailable`、`files_verified: 0` 和原始 URL；不会发起匿名内容读取。配置密码时，核验仅向配置的 HTTPS owner origin 发送 Basic 认证，拒绝所有重定向，并比较原始字节。不要打印密码或凭证头。

私有站点完整交付的 `publish` 默认交付 24 小时、绑定指定报告版本、可撤销的 Capability URL，并同时返回仍受 Owner 密码保护的原始报告地址。链接持有者在有效期内可重复读取或转发；到期与撤销阻止后续访问，不收回已保存内容。该授权不扩大到首页或其他报告，也不改变 GitHub 仓库可见性；公开仓库的发布副本仍须脱密。Agent 默认回复两个主要产物：实际存在的本地原始 HTML（含必要目录）和免密码分享链接（含到期时间）；密码保护的原始报告地址仅按需返回，分享页内仍提供其入口。直接通过 owner origin 的受限发布接口创建分享，由 Worker 核对已部署报告入口 SHA-256，再匿名核对分享正文。不以前置原始报告、资源或首页 GET 为条件。结果的 `verification_scope: share-body` 与 `owner_verification: not_performed` 明确区分验证范围；只有接口明确确认未创建且目标版本尚未部署时才等待重试。结果包含 `url`、`share_url`、`share_status`、`share_expires_at`（UTC）；分享失败以非零退出并明确 `share_reason`，不会将未核验分享称为已验证。仅授权发布而非分享时使用 `--no-share`，保留 Owner 密码保护的原文链接。需配置现有 owner password 环境变量或文件；不新增凭证。缺少凭据时 publish 在 Git checkout 前终止；显式 push 仍可独立上传。已推送且确定没有签发分享时，可用 `share /path/report.html --path reports/topic` 恢复，直接由 Worker 核对版本并创建分享，不重新检出或推送。首页重建、公开站点、`verify` 和本地生成不自动创建分享。用户仍可在已认证页面手动创建及撤销分享。Agent 完成端到端交付时，还须实际匿名打开本次分享 URL、阅读远端正文并核对发布副本中的关键事实；在本地文件与免密码分享链接的交付中注明到期时间、阅读核验状态和远端关键发现。若分享失败仍交付本地文件并说明未完成项，不用密码保护 URL 代替匿名分享。CLI 的 `share_status` 字节核对不能替代此阅读步骤，详见 [Pages 发布流程](references/pages-publish.md#agent-远端阅读双链接发布的最后一步)。

## 验证与排错

运行脚本测试，不访问真实 GitHub 或 Cloudflare，也不会发布测试页面：

```bash
python3 <skill-dir>/scripts/test_to_pages.py -v
```

运行过图表助手的 `setup` 后，可运行 `node --test "<skill-dir>/scripts/diagram.test.mjs"` 验证渲染。

| 现象 | 检查项 |
| --- | --- |
| `GitHub token missing` | 当前进程是否加载了环境变量，或能读取配置的凭证文件。 |
| GitHub 返回 403 | Token 是否包含目标仓库，并有 `Contents: Read and write`；账号角色不能代替 Token 权限。 |
| 无法检测静态目录 | Workers 部署命令或 Wrangler 配置是否指定了 `public`。 |
| 缺少兼容日期 | Workers 部署命令或 Wrangler 配置是否设置兼容日期。 |
| 根地址 404、报告地址正常 | 检查 Cloudflare 静态目录是否包含本次发布提交里的首页 `index.html`。 |
| 中文乱码 | HTML 是否声明 UTF-8，浏览器实际编码是否正确。 |
| 已推送但未 `verified` | 查看 Cloudflare 构建结果，并检查公网是否仍为旧版本，或是否转换了 HTML。 |

参考 [Cloudflare Pages Git integration](https://developers.cloudflare.com/pages/get-started/git-integration/)、[Workers Builds 配置](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/)。
