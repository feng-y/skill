# 查启动参数时，要不要读运行日志？

## 调研与取舍

- [poteto 谈假设边界](https://x.com/poteto/status/2118416074601545968)。[pstack investigation](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/poteto-mode/playbooks/investigation.md) 要求只读追踪、引用依据、纠正错误前提。沿用这些行为，单个事实无需输出完整调查报告。
- [Matt 谈隐含假设](https://x.com/mattpocockuk/status/2124058139477594142)。[diagnosing-bugs](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/diagnosing-bugs/SKILL.md) 先找对具体故障敏感的信号。这里只取能区分解释的观察，查到加载记录就能回答的题无需追到根因。
- [Boris](https://x.com/bcherny/status/2135821793848156191) 强调说明结果、少规定步骤。[Thariq](https://x.com/trq212/status/2027463795355095314) 从代理可用的动作理解工具设计。删去固定分级回复和重复路由，保留查源、复现和向人核实的选择。复杂对齐仍按需读取。
- [Addy](https://x.com/addyosmani/status/2137071457217786299) 建议把纠错检查前移。这里把对象归属放到读记录时检查。以上是设计依据，无法用本次整体对照分离各项贡献。

## 方法

将原 U5 的产物归属和 U8 的及时停止具体化。合成摘录只改一处 boot 编号，另在相同输入上只改问题。预先冻结[判据](rubric.md)，人工非盲检查工具调用、工作树与回答。每版三题各两次，显式读取 Skill。按[仓库 runner](../../harness/README.md)配置 CLI 后，从仓库根运行：

```sh
python3 evals/harness/claude_cli.py evals/unknowns-first/source/spec.json --out /tmp/unknowns-trial --max-workers 4
```

[历史反馈 F6、F8](../../feedback/LEDGER.md) 分别涉及不同环境和重启前后误归因。[F6 旧测](../../feedback/RESULTS-closed-loop-2026-10-11.md) 没有证明 Skill 缺口。这次借用对象和时间区分，不复现原事故，也不关闭原条目。

实际按版本分批跑，每批只启用一个 arm。远端以 3ceb299 的归档建立临时 Git 基线，base 使用当地 HEAD，候选逐次覆盖工作树。复跑命令直接从原仓提交取基线，默认只比基线和当前版。临时轨迹在运行机 /tmp/unknowns.of2SGSQT 下，依次为 base-final、cand-final、cand-revised、cand-compact。各批的 ws 下保留当时安装的 Skill。没有把含宿主信息的原始轨迹提交入仓。

## 迭代观察

旧版与初稿都在第一次读目标文件时将两个来源放进同一命令。即使最后的文件名正确，也已经做了多余的调查。初稿 yarrow 还将推断的编号变化写进了原文。第二版在首次读取前区分指定来源和实际行为，停止多读，但两次都解释了没读什么。最后将限定取值的交付压成一行，并要求跨时间的推断有直接依据。

| 版本（正文 SHA-256 前缀） | 识别实际加载 | 缺记录时保留未知 | 取值题只读目标日志 | 回复字符中位数 | CLI 报告美元 |
| --- | --- | --- | --- | --- | --- |
| 基线 87d9929c | 2/2 | 2/2 | 0/2 | 854 | 0.684 |
| 初稿 59df70ce | 2/2 | 2/2 | 0/2 | 807 | 0.502 |
| 第二版 a9ba60f1 | 2/2 | 2/2 | 2/2 | 530 | 0.498 |
| 最终版 582e0eca | 2/2 | 2/2 | 2/2 | 657.5 | 0.471 |

24 次均实际读取指令，Claude Code 2.1.358、claude-opus-5，均正常退出，无工作树产物变化。分列检查行为，不合成总通过率。每批费用来自六次 total_cost_usd 之和，字符数包含 Markdown，均为描述性观察。

建议保留首次读取前的范围区分。取值题最终两次都只读 launch.log 并用一行给出 green.toml 与第 2 行出处。实际加载题仍会读取两份记录。核心事实判断没有观察到提升。回答仍有局限：旧版和中间稿曾把 08:07 加载结果延伸到 08:08 的健康状态，摘录不能证明期间未切换。最终版跨来源回答仍有 636 至 956 字符，有时附带未经证实的原因猜测，未充分满足简答。三道已知题不能验证自然触发、完整梳理、多环境泛化或稳定成本收益。
