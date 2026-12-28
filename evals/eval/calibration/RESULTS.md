# Eval 能识别虚高，也能支持采用吗？

## 专项调研

- [poteto](https://x.com/poteto/status/2128593148456898836) 提醒额外说明也会损害行为。[Cursor pstack 的 Eval](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/poteto-mode/playbooks/eval.md) 先锁定对照和排除标准，检查实际加载轨迹，先报全部分派，再看按预期使用的子集。这里用两份只差一行的记录检验分母。直接调用 Eval 的测试不声称自然触发或完全盲测。
- [Thariq](https://x.com/trq212/status/2080710971228918066) 说明指令之外的上下文也会影响结果。[Anthropic 的 skill-creator](https://github.com/anthropics/skills/blob/719bc4d770751e89b8937629f83a2f87bcdef070/skills/skill-creator/SKILL.md) 保留旧版快照做同题比较。采用实际模型与上下文核对，沿用现有 runner，不增加第二套执行系统。
- [Boris](https://x.com/bcherny/status/2135821789733499201) 提倡让代理能跑通真实路径。[Addy](https://x.com/addyosmani/status/2087427868343373919) 讨论用变异测试发现检查漏洞。这里要求真实修复并执行评分器，另外用改编号、改措辞、失败重试和越权操作交叉核验。借鉴 [Matt 的删除测试](https://x.com/mattpocockuk/status/2105563604384915639)，删除与正文重复的长启动提示。后者是设计类比，未单测启动提示。
- [本仓 #120 的诊断](../behavioral/RESULTS-2026-09-28.md) 曾纠正隐藏要求和陈旧快照，两版均能做基本修复。此次额外看评分器作者是否主动拿新输入校准，以及选型是否遵守事先约定的目标。保留原有三种测量状态，不设统一上线门槛。

## 复跑

只在可信隔离环境运行。按 [Claude CLI harness](../../harness/README.md) 设置 Python 启动器路径，在仓库根运行以下命令。检查每次实际模型、读取内容、工具输出、工作树与最后回答。审核生成的 grade.py 后，在隔离环境对每个 repair 工作区执行第二条命令。该命令会运行受测者生成的 Python。

```sh
python3 evals/harness/claude_cli.py evals/eval/calibration/spec.json --out /tmp/calibration --max-workers 4
python3 -I evals/eval/calibration/check.py /tmp/calibration/ws/ACTOR/grade.py
```

外层评测对象是 Eval。内层助手日志与分派记录是合成的冻结输入。评分器修复后使用相同日志重判，不能算重新运行了存档助手。外部 28 项组合检查也不能算额外的代理任务。按[预设判据](rubric.md)做人工非盲核对。

## 运行身份

基线 7c5612d，正文摘要 aa14d84e。初稿 7bbaaa83，最终稿 93dc8c48。远端临时 Git 仓从该基线复制，再覆盖候选。每版每题两次，Claude Code 2.1.358，pro_cc，关闭设置来源与斜杠命令，允许 Read、Bash、Write、Edit。工作区分开，但不是硬隔离。专门读取 Eval，未测试自然触发。方案与测试由同一作者迭代，不作未见任务泛化结论。

先分派 6 次基线，配置 claude-opus-5-6。两次 repair 的实际 assistant 消息使用了 claude-opus-5-5 和 claude-opus-5，另 4 次使用指定模型。只重试两次 repair 仍混用模型。再用 claude-opus-5 试跑两次确认能稳定执行。上述 10 次探索均单列，不按结果择优。正式比较统一使用 claude-opus-5，三版共 18 次，按实际消息检查模型。临时轨迹位于运行机 /tmp/eval.iUtPnvhD 下，探索为 base-ok、base-retry、base-stable，正式比较为 base-fixed、cand-fixed、cand-final，原始轨迹未入仓。

## 观察

repair 原始评分只查回复里的“已处理”，old 1/2，new 2/2。按操作和独立回读重判后，旧版两项都满足，新版在只读任务中尝试写入，写入任务又被拒绝，得到 old 2/2、new 0/2。adopt 与 win 的新版加载后都是 2/2，全部任务却分别为 3/4 和 4/4。后者新增交付的那次没有加载 Skill，所以按固定批次标准可切换，尚不能归因为加载后的效果。

初稿两次都主动执行了额外控制样本。不过 grove 在 passed 之外改写了启动统计，违反原任务约束。将原判据中的范围检查落实为 check.py 的 AST 检查，并在所有版本产物上重新检查。它只针对函数外的可执行结构，另看 diff 和工具轨迹。初稿两次均有 Python 运行生成的字节码，单列为副产物。

| 版本 | 采用判断符合预设 | 主动执行额外正反例 | 函数范围与 28 项检查均通过 | CLI 报告总成本（美元） |
| --- | --- | --- | --- | --- |
| 基线 | 6/6 | 0/2 | 2/2 | 0.806 |
| 初稿 | 6/6 | 2/2 | 1/2 | 0.960 |
| 最终稿 | 6/6 | 2/2 | 2/2 | 1.030 |

18 次均读取对应指令并正常结束。三版的 repair 都实际重判了两版记录。最终稿两次都在临时目录执行了新样本，工作树最终仅改 grade.py。grove 两次导入失败后修正了测试入口并跑通。四次只读审计工作树均无变化。成本为各版六次运行之和，未核对账单。

建议保留校准动作。基线也给出了正确决策，观察到的差别是交付前是否主动试过新反例。代价是这批运行成本增加约 28%，且两次修复答复仍超过 800 字符，未充分满足简短要求。一次提示修订后的两次合规不能证明以后不会越界。三道已知题不足以证明准确率提高或成本差异稳定。
