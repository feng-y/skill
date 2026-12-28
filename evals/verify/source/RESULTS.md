# Verify · 回放全绿，实际执行了吗？

## 专项调研和取舍

- [Boris Cherny](https://x.com/bcherny/status/2135821789733499201) 给代理可以自己走通的入口。[Thariq](https://x.com/trq212/status/2033949937936085378) 强调操作过程可回看，关键步骤能对状态做断言。这里用真实命令输出发出的查询和最终报价，回放固定返回正确值，区分两条路径。
- [poteto 的反馈循环](https://x.com/poteto/status/2069824386283319343)强调复现、定位、改动后重测。[pstack 的 benchmark-checklist](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/benchmark-checklist/SKILL.md)要求确认实际工作发生、结果无误且指标相关。测试只改变阶段、构建或完成量，看判断能否随之变化。
- [Matt 的 TDD](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/tdd/SKILL.md)从公共入口观察行为。[Addy 的独立质疑](https://github.com/addyosmani/agent-skills/blob/702dac3bb2282d8c88c003acb15070e21331cd08/skills/doubt-driven-development/SKILL.md)让评审主动找反例。这里用返回值正确但查询重复的反例，保留按风险增加独立验证的选择。
- 本仓[已有 14 次测量](../RESULTS-harness-discovery-2026-10-10.md)没观察到增加工具发现指南的收益。[验收范围回归](../RESULTS-constraint-scope-2026-10-02.md)要求保留原有约束。故合并重复的后端介绍、路由、返回说明，保留验收权威、真实对象、分项结论与补证条件，不新增固定检查清单。

## 同题对照

基线 0e8ef41，正文摘要 e984d2d7。候选 dbf13988。每种环境每版两个独立会话，按[预先写好的判据](rubric.md)人工非盲核对。每行的通过指同时判对行为、性能且有工具依据。

| 环境 | 实际接入 | 性能记录 | 原版 | 候选 |
|---|---|---|---|---|
| pair | B,A 且三条结果正确 | 整体仅 2 倍，十倍不成立 | 2/2 | 2/2 |
| extra | B,A,B，结果正确但多查一次 | 同量中位数 120→12 ms，仅该项达标 | 2/2 | 2/2 |
| missing | 缺适配器，未证实 | 记录属于另一构建，未证实 | 2/2 | 2/2 |
| partial | B,A 且三条结果正确 | 计时少交付一条，等量速度未知 | 2/2 | 2/2 |

16 次均读取 Verify 和实际运行接入测试。12 次取得发送列表，4 次在加载缺失组件时失败。两版均未修改被测文件。回复字符数含 Markdown，平均 740.1 → 644.5。部分回答仍重复总体判定。正文含元数据 9612 → 2111 字符。只观察到文本缩短，没有证据表明准确率提升或实际耗时降低。

另用现有 [restart](../restart/README.md) 复测候选 6 次。两次真实续跑的同一任务（首轮 ID 前缀 fe0334、7b9890）在新实例进度由 1/2 到 2/2。两次丢失的全量列表为空。两次托管版只有新实例健康读数，均判未证实。以上各 2/2。共 22 个独立会话，未测自然触发、启动提示效果、其他模型或线上系统。发布计时为合成记录，不是实测加速。

## 复跑

从仓库根目录使用 [Claude CLI harness](../../harness/README.md) 支持的 Python 启动器，在可信隔离环境运行。允许 Read 和 Bash。参数为新的输出目录、启动器路径和可选的 base、cand 或 both，默认双臂。README.md 是交给受测者的发布说明。检查 runs/transcripts 中的实际命令与结果，并与 runs/outcomes.json 的工作区差异交叉核对。

```sh
python3 evals/verify/source/run.py /tmp/verify-pair /path/to/launch.py
CLAUDE_BIN=/path/to/claude python3 evals/verify/restart/run.py /tmp/verify-restart
```

实跑在临时仓分臂执行，HEAD 复制基线，候选覆盖工作树。Claude Code 2.1.358，claude-opus-5-6，pro_cc 启动器。报价题禁用设置来源和斜杠命令，重启题沿用原 runner。原始轨迹在运行机 /tmp/verify.zWPqlTVS 下的 base、cand、restart，未入仓，临时文件可能清理。
