# 仓库直传（Repo-only Publish）

## 适用入口

已有可直接使用的 HTML 或包含 `index.html` 的完整静态目录，用户明确调用 to-pages 发布，实际 Pages 仓库、部署分支和站点入口已知且当前 GitHub connector/API 或 Git 工具具有相应写权限，但没有本地 to-pages config。直接完成仓库发布与已有部署更新，不重复渲染，不安装报告渲染依赖，不要求创建 config、复制 token、Owner 密码或新建部署服务。

这不是绕过认证的匿名分享入口。只有明确授权的仓库和站点可以写入；仅预览、只读请求不进入此通路。正常有配置的完整交付默认使用 Publish；明确要求分享时才使用 Share。显式要求仅 repo 发布时可直接选择本路径；缺 config 时按用户现有授权完成 repo-only 交付。若用户明确要求免密码/交互分享，说明 repo-only 不满足分享部分，不能用私有正式 URL 冒充已签发分享。

## 目标与部署契约

从已确认的部署目标核对站点域名、授权分支、目录文件、报告存放位置和构建入口。同一仓库和分支可以服务多个站点。以目标仓库当前发布契约为准。

`feng-y/lemon-pages/main` 同时服务两个站点：

- **Folio（默认）** 以 `folio/README.md` 为准。使用 `preflight` 检查脱密副本，将 `.to-pages/folio-reviewed/<slug>/index.html`、必要资源、`.to-pages/folio-catalog.json` 和 `.to-pages/folio-audit.json` 原子提交。上传前执行 `python3 folio/build.py`，确认每个目录路径对应正文和审核 SHA-256。Cloudflare Pages 构建输出 `folio-dist`。核对生产部署对应的 commit，再用[只读回验](pages-read.md#核对已部署的审核副本)逐文件比对该提交审核清单的正文和资源摘要。缺少只读凭据时单列正文未核验，不以部署成功替代。
- **Lemon Pages** 仅在明确指定时使用。报告在 `public/`，登记到 `.to-pages/catalog.json`，由 `worker/build.py` 生成分享清单和导航。普通 `publish` 和 `repo_prepare.py` 处理这一目录，Folio 的目录和审计由 Folio 发布维护。

如果出现 `Catalog version requires an existing index.html without symlinks`，在同一个 Git commit 中对照目录路径和目标站点所需文件。旧布局曾把仅存在于 Folio 复核目录的报告登进 Lemon Pages 目录，导致整份目录在写入前被拒绝。修复时按两站归属迁移登记，保留历史报告与审核记录，并分别运行两个构建确认目录与正文一致。

下述轻量准备器适用于已存在标准 to-pages catalog 且构建或运行时会投影最新 catalog 的站点。其他静态目录站点需同时通过其既有索引生成机制更新必要首页资源（可使用正常 checkout/发布脚本），不能在没有 live catalog 的站点上宣称仅提交 catalog 就刷新了目录。

## 直接发布

1. 保留原始 HTML。按 [Pages 发布流程](pages-publish.md) 准备独立脱密副本，包括必要资源、标题、路径、project/collection/topic/version/summary。即使 Pages 站点需要密码，GitHub 仓库公开也意味着源码公开。沿用现有 `preflight`、资产人工复核、`--reviewed-assets` 和开发报告专项追踪信息检查；不将原始报告、日志、证据目录或未审查图片直接上传。
2. 固定授权部署分支 HEAD。读取该 commit 的 Git tree（完整递归结果，不能使用 truncated 快照）和同一 commit 下的标准 catalog 原始字节。维护旧版共享目录的仓库时还需要对应的 audit 原始字节；只需这些元数据与当前报告文件，不用下载全部历史报告或本地检出整个仓库。确认目标路径不与其他版本/资源冲突；更新同一报告路径须有用户授权的替换范围，不能任意覆盖旧报告。
3. 使用标准库离线准备器计算最终要提交的内容，不读取 config、凭据，不访问网络或修改源文件。输入为已取得的 commit JSON（Git commit 对象）、recursive tree JSON、catalog 原始文件以及旧版共享目录仍在使用的 audit 原始文件（如适用）。示例：

```bash
python3 <skill-dir>/scripts/repo_prepare.py ./redacted-report.html \
  --commit-json /tmp/pages-commit.json \
  --tree-json /tmp/pages-tree.json \
  --catalog-json /tmp/pages-catalog.json \
  --base-url https://reports.example.com \
  --path reports/my-report --title "Report title" \
  --project Rook --collection "Known work topic" --category 技术方案 \
  --out /tmp/pages-publication.json
```

准备器复用现有 HTML charset/导航处理、资产预检、catalog schema/归属/版本及 content digest 算法。可选 `--topic`、`--version`、`--summary`、`--replace`、`--reviewed-assets`；目标已知时不用再生成全站 catalog 或 plan。文件夹输入时必须有 `index.html`，包含完整必要资源。准备器拒绝缺失/截断快照、旧 catalog 字节与 Git tree 不符、目标重叠、未经授权替换、遗留旧资源或不安全的树路径；失败时修正输入，不回退到盲写。只在当前环境使用现有执行能力运行；没有安装 Skill 时可从已授权 skill repo 读取这些标准库脚本，在可用执行环境完成相同确定性准备。连接器宿主可以直接按相同源码执行/复用算法，不需要本机配置或额外 Git 登录，不把 Git blob SHA-1 当作 catalog SHA-256。

4. 使用已授权 GitHub 工具提交准备器的结果。对 `blobs` 中的二进制/非 UTF-8 文件按 base64 创建 blob，核对返回 SHA 与期望 `sha` 一致；UTF-8 文件已在 `tree_elements` 中提供 `content`。通过 Git Data API/connector 以 `base_tree` 为基础创建一个 tree，包含准备器返回的所有报告资源和目录变更；以 `base_commit` 为 parent 创建一个 commit，使用该 HEAD 的 compare-and-set/expected SHA 对授权分支做非 force 更新。若返回 `unchanged` 不创建重复 commit。整个报告与目录登记必须在同一提交中生效，禁止逐个 create_file 使报告与 catalog 出现中间不一致状态。分支已移动时读取最新 HEAD、catalog 和目标路径，重新准备并核对冲突，不强推或覆盖其他发布者。分支保护要求 PR 时遵循现有权限和流程，不绕过限制。
5. 核对提交成功：回读实际分支及该 commit 的目标文件/blob 与 catalog 登记，确认版本、路径、分类和内容 digest 一致。由目标站点已配置的 Git-connected 部署机制消费该 commit，无需另建 webhook、重新部署脚本或调用 Owner 分享接口。检查同一 commit 的 provider check（例如 `GET /repos/{owner}/{repo}/commits/{sha}/check-runs` 的 Cloudflare Workers Builds）或明确关联的现有部署回执；必要时使用可用的站点/部署连接器核实生产部署。普通 CI 通过、Git push 成功或其他 commit 的部署成功不能证明本次页面已经部署。

## 交付状态

返回实际本地 HTML（可获得时）、正式页面 URL、已核实的仓库提交/目录登记及部署状态：已提交、部署进行中/失败/未核实，或 provider 已报告对应生产部署成功。不能虚构 URL、时间或分享凭据。已有登录权限时可进一步读取正式页面并核对正文与必要资源；私有站点没有 Owner 凭据时明确页面需要登录、正文/匿名阅读未核实。配置缺失本身不阻塞 repo-only 发布，也不将该路径伪装为正常完整分享。用户需要分享时可在正式页面使用现有登录会话创建，或在已有合法分享认证的环境按正常 Share 流程处理；不重复上传。

任何错误只报告实际阻塞；不新建公开站点、不绕过现有访问控制、不上传测试页面作为探针。仓库直传不会自动重建完整首页，不新增独立目录、发布服务或后台任务。
