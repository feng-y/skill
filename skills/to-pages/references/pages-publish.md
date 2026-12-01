# Pages 发布

仅在用户明确授权向配置的 Pages 站点发布、上传、推送或更新时使用本流程；只读查询、核对按所请求的范围执行。普通 `$to-pages` 调用或本地生成不进入此流程。若用户指定其他发布 Skill/平台，返回本地 HTML 交给相应 Skill，不改为 Pages。

首次使用、凭证缺失或 Cloudflare 尚未连接时，读取 [README.md](../README.md) 中的配置说明。默认配置为当前用户的 `$HOME/.config/to-pages/config.json`。沿用实际配置的仓库、生产分支和站点地址，不从机器用户名或仓库名推断目标。

## 准备发布副本

已有可用 HTML 或含 `index.html` 的静态目录直接使用，不重新生成报告。生成和发布同时被要求时，先完成本地 HTML，再基于该产物准备独立脱密副本。下列操作仅针对 Pages 发布，不修改本地原始报告。

- 确认源文件和目标路径。新报告使用 `reports/<slug>`。先用 `catalog` 查已有文档的主题 ID、项目、专题、路径和版本。项目按材料实际服务的工程项目归属，文中提及的参考产品或部署入口不自动成为独立项目；专题围绕一项可辨认、可继续追踪的具体工作。同一工作的方案、原型、评审和验收复用同一 `--collection`，保留各自的 `--topic`；同一文档的修订才使用原 `--topic` 和新版本路径。核对正文及相关材料，不能只按标题、文档类型或宽泛能力域归组。
- HTML 源文件使用 UTF-8。脚本为发布副本补齐编码声明和「返回导航」链接，保留源文件、资源基准地址和 CSP。回链通常指向当前域名的站点首页。若报告含有效的 `<base href>` 且脚本被禁用或被 CSP 阻止，回链使用配置的生产首页。
- 先在原始材料之外做可公开的副本：正文、注释、JSON、截图等均替换真实人员、内部系统、工单和会话内容；优先用合成数据重拍。必须使用截图时，裁剪或实色遮盖后导出为无图层、无元数据的新图片，别把原图放进发布目录。只对最终副本执行发布前复核。
- 运行 `preflight`。脚本拦截能识别的凭据、内网主机名、非示例邮箱；图片、SVG、其他不透明附件及常见内嵌媒体须复核。只有人工看过最终文件、确认可公开后，才把同一份清单传给 `plan` 和 `push/publish`。Hash 只绑定文件，不能证明内容无敏感信息。操作见 [README.md](../README.md#发布前脱密)。
- 源文件仍在修改时，固定本次发布快照，以该快照核对，说明发布版本，不循环追赶其他进程的修改。

## 推送与核对

将 `<skill-dir>` 替换为to-pages 的安装目录。

```bash
python3 <skill-dir>/scripts/to_pages.py doctor
python3 <skill-dir>/scripts/to_pages.py plan /path/report.html --path reports/topic
python3 <skill-dir>/scripts/to_pages.py publish /path/report.html --path reports/topic
```

首次发布新文档时，通过 `--title`、`--project`、`--collection` 保存标题、项目和专题，优先复用目录已有且内容相符的归属；证据不足时留空。缺少专题的文档仍各自作为独立入口，不能合成一个虚假的专题。`--category` 只表示文档类型，优先使用「设计原型」「技术方案」「分析报告」「使用文档」，依据不足时使用「未分类」。已有文档及其新版本沿用已记录的归属，不因再次发布重新猜测；有明确纠正依据时只更新归属元数据。核对 `plan` 的 `publication` 中归属和操作类型，按需要用 `--summary` 记录版本变更。用户授权更新原路径时加 `--replace`，其他版本仍可打开。

脚本在同一提交中更新报告、目录元数据和受管理首页。首页优先展示项目与知识；可通过站点的 `.to-pages/knowledge.json` 维护长期工作主线与跨项目证据关联，不改变原专题、文档或版本身份。原专题可继续浏览；搜索默认检索最新版本的公开正文、章节、路径和元数据，以文档为单位按相关度分页（每页 10 条），可直接打开命中章节或扩大搜索范围。历史版本仍可展开。长期主线与关键依据仅在有明确材料或用户判断时更新，不根据最新报告自动宣布生产状态。手机端项目导航默认收起，自定义首页保留原样。权限、保护分支或并发 push 错误需检查后处理，不 force push，不改用其他站点或其他身份。目录格式与历史迁移见 [README.md](../README.md)。

用户只要求 GitHub 推送时使用 `push`。报告含有效的 `<base href>` 时，`push` 也需要配置 `cloudflare.base_url`。若已连接 Cloudflare，推送仍会触发自动部署。

```bash
python3 <skill-dir>/scripts/to_pages.py push /path/report.html --path reports/topic
```

脚本默认使用 token 通过 HTTPS 推送。HTTPS 传输失败时，可使用目标机器上已配置且核实为同一 GitHub 账号的 SSH 凭证完成推送，并核对远端文件。SSH 成功不能证明 token 有写权限，`doctor` 返回的仓库角色也不能证明 token 的写入范围。

`publish` 会核对准备后的报告、资源和受脚本管理的导航首页，内容相同而未产生新提交时也会核对。等待超时后可用 `verify` 只读核对所选报告及其资源。

```bash
python3 <skill-dir>/scripts/to_pages.py verify /path/report.html --path reports/topic --timeout 300
```

`verified` 才表示公网内容已逐个核对，`pushed` 只表示 GitHub 接收成功。Cloudflare 转换 HTML 导致字节不同时，明确说明未通过字节核对；不能称为验证成功。最终回复必须返回可点击的完整原始链接：发布报告返回报告正式 URL，仅重建导航返回首页 URL。私有站点 `publish` 单篇报告时，在原文核验成功后通过受限发布接口创建一条 24 小时分享链接并匿名核验其静态正文。最终输出两个链接：原始 URL（需要密码）以及 `share_url`（无需密码、仅该报告、24 小时有效）和 `share_expires_at`。`share_status: verified` 才表示免密码正文核对成功；资源及浏览器表现不由该正文核对证明。明确只需私有链接时加 `--no-share`。私有站点缺少管理密码、发布失败或分享核验失败时返回实际已获得的链接并报告对应未验证状态，不能编造链接或改为公开站点；不要自动重复创建。`index publish`、`verify`、`push`、`plan` 和本地渲染不创建分享，首页不可分享。用户仍可从原报告页面手动创建其他有效期链接或撤销分享。若核验失败，说明阻塞并附已推送的提交链接。
