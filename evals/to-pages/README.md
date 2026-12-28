# to-pages 交付回归

## 设计依据

用户明确要求保住主要功能。现有脚本已能直接产出可打开的报告、发布脱密副本、保留版本并回验交付，继续让这些工具承担重复工作。根约定和 CLI 已一致，普通发布不创建分享。本次保留全部命令与模板，在入口区分用户要求的交付范围。

- [Boris](https://x.com/bcherny/status/2135821803000156538) 使用可直接解释工作的成品。[Thariq](https://x.com/trq212/status/2080710971228918066) 总结指令精简经验。这里优先呈现每种请求实际交付什么，保留四类报告及原有参考入口。
- [poteto](https://x.com/poteto/status/2111133080526495985) 讨论如何建立对代理工作的信任。[pstack visual parity](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/poteto-mode/playbooks/visual-parity.md) 固定基线比图。用相同输入和浏览器比较旧版与候选的生成文件。
- [Matt](https://x.com/mattpocockuk/status/2118313863917564136) 强调可验证性，[TDD](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/tdd/SKILL.md) 经公共入口测行为。[Addy](https://x.com/addyosmani/status/2133821323004760171) 强调给代理可运行的反馈。保留原始 read 输出，增加可选的摘要比对，直接从命令行测失败。
- [Folio 构建](https://github.com/feng-y/lemon-pages/blob/main/folio/build.py) 按审核摘要选择并复制文件。期望值取自同一提交的审核记录或构建结果。读回一致只证明单个文件，部署归属、其余资源及分享仍独立确认。

## 可重复验证

从完整仓库的 e41a54f 和候选各运行一遍，输出目录分别设置。需已安装渲染依赖、浏览器和 Pele。

```sh
cd skills/to-pages/scripts
python3 -m unittest test_adaptive_validation test_data_charts test_direct_bundle test_discovery test_editorial test_markdown test_private_verify test_render_check test_report_design test_site_reader test_to_pages
python3 test_markdown_browser.py --out "$OUT/ui"
python3 test_report_components.py --out "$OUT/components"
node --test diagram.test.mjs
```

按 [TLC 工作流](../../.github/workflows/to-pages-tlc.yml) 指定上游和校验过的 JAR 单独跑 test_statechart_check.py。不要直接 discover 整个目录，该脚本需要上游路径。旧版快照也要包含 evals/to-pages-svg 的验收报告。

| 检查 | 基线 | 候选 |
| --- | --- | --- |
| Python 工具测试 | 142 通过 | 146 通过 |
| Pele 图表、换源、缓存和批量输出 | 8 通过 | 8 通过 |
| Chromium 桌面、WebKit 手机，浅深主题 | 23 个文件 | 全部逐字节一致，含 18 张 PNG |
| 真实 TLC | 通过 | 通过，依赖变化和损坏触发重验，错误不变量失败 |

首次把 TLC 当普通单测收集、随后快照遗漏外部 HTML 夹具，分别按上游参数和完整夹具修正后重跑。旧 CLI 不支持新参数，新增前三项测试在旧版失败。四项新增测试覆盖精确匹配、旧正文和登录页、错误响应、无效参数。保持原始读取、私有认证、脱密、仅推送、分享、静态目录和直接打包测试。使用本地 Git、回环站点或模拟传输，无生产写入。额外运行的 SVG capture 测试一项通过，另一项需要本机 mock 镜像，留给 CI。
