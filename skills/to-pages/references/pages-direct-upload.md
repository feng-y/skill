# 私有 Cloudflare Pages：Direct Upload

本流程适用于已部署、已验收鉴权的 Direct Upload 项目。发布时先生成供审核的独立 ZIP，再用已登录的 Cloudflare 后台上传到现有项目的**生产环境**。不要连接旧仓库，不用阅读 token 部署，不创建预览或分享。此命令不修改旧 Git 发布配置，不会自动部署。

1. 保留原始报告。在另一个本地目录准备静态脱敏副本；只放本报告需要的文件。先运行 `preflight`；图片、SVG、PDF 等需要按当前内容哈希取得人工审查。技术内容与附件的公司标识、真实表名、账号和内部数据不得带入发布版。
2. 从上一次线上验收通过的 ZIP 和记录下来的 SHA-256 开始，而非重新对来源不明的 ZIP 取哈希。首次部署应先单独审查 Worker 和路由，再用纯合成内容验收。不要用 Direct Upload ZIP 恢复旧网站或旧报告。
3. 下例在源文件目录**之外**生成 ZIP，首次只加新路径，不覆盖其他报告；原鉴权 Worker 和全路径路由保持不变。输出含部署包 SHA-256 及新入口，`bundle_prepared_not_deployed` 只代表打包。

```bash
python3 <skill-dir>/scripts/to_pages.py preflight ./sanitized
python3 <skill-dir>/scripts/to_pages.py direct-bundle ./sanitized \
  --base /private/last-verified.zip --base-sha256 "$VERIFIED_BASE_SHA256" \
  --path reports/new-report --out /private/next.zip
```

如果预检列出需要人工审查的文件，核对后将原样的预检 JSON 私下保存，并传 `--reviewed-assets /private/approved.json`。此流程支持静态报告，不将脚本或 Cloudflare 配置文件装入报告目录。不要为互动内容放宽生产站鉴权或内容安全策略。

部署前核对现有生产版本仍与记录的基线一致，避免将别人的更新覆盖。项目设置须是耗尽 Functions 额度时拒绝访问，不回退静态资源。后台选择现有项目 → 创建部署 → 生产 → 上传完整 ZIP。部署后核验新目录、已授权正文与附件、上一版正文仍可读，且正式域名与新旧部署直链对匿名都不返回内容；浏览器用站点所有者凭据，Agent 用独立 token。全部通过才把此次 ZIP 和 SHA-256 作为下次发布基线。只给用户原文链接，不自动创建分享链接。
