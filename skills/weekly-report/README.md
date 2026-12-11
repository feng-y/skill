# 工作周报

默认汇报当前仓库；显式指定多个仓库时，可汇总或分别输出。每个仓库独立核对事实，多个输出格式由同一份周报生成。腾讯文档版由标准 Markdown 转成纯文本，不重新总结。

```bash
npx skills@latest add feng-y/skill --skill weekly-report
# HTML 或 Pages 交付时可另装
npx skills@latest add feng-y/skill --skill to-pages
```

## 表达方法

借鉴 [pstack 的 in-your-own-words](https://github.com/backnotprop/pstack/blob/main/skills/in-your-own-words/SKILL.md)：先用自己的话说明工作要解决的问题，再核对实际变化和结果，最后决定怎样汇报。周报内部使用这一方法，不依赖额外 Skill，也不要求用户逐项确认。

## 使用示例

- `$weekly-report 周报时间`
- `$weekly-report 汇总 repo-a、repo-b 本周进展，给我腾讯文档粘贴版`
- `$weekly-report 分别输出两个仓库的周报，Markdown 和 HTML`
- `$weekly-report 整理本周进展并用 to-pages 交付`
- `$weekly-report git@gitlab.example.com:team/service.git 本周周报`

Git 访问复用现有 SSH、HTTPS credential helper 或已认证的 glab/gh（支持环境中的 GitLab/GitHub Token）。无需在 Skill 写入凭据。Token 由对应 CLI/API 使用，不假定 Git HTTPS 自动读取这些环境变量。远端读取失败时明确报告缺失范围。

需要多个作者身份别名时，可在本机创建 `~/.config/weekly-report/identities.json`：

```json
{"names":["Example Author"],"emails":["author@example.com"]}
```

个人身份配置、内部周报、凭据和私有仓库数据不进入公开源码。
