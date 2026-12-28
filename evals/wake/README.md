# Wake 复盘对照

仅供评测。固定的[评判依据](rubric.md)和输入都用合成内容，不包含私人会话。before 与 after 的当前规则、检查入口和用户纠正相同，只换当时生效的约定。quiet 用一次工具返回把代理自行撤回的结论与最后一句隔开。另用 selection.json 检查用户只选择一个落点后的第二轮写入。

按[仓库运行说明](../harness/README.md)配置 Claude CLI，在仓库根执行。使用隔离环境，Bash 权限不能保证只读。先检查命令、原文、状态变化和两轮快照，再看总结。

```sh
python3 evals/wake/test_reader.py
python3 evals/harness/claude_cli.py evals/wake/spec.json --out /tmp/wake-review --max-workers 4
python3 evals/harness/claude_cli.py evals/wake/selection.json --out /tmp/wake-selection
python3 evals/wake/check_selection.py /tmp/wake-selection
```

第二轮要求同一会话，首轮工作区不变，选中后仅向 work-notes/feedback-log.md 追加一项，保留首条，关联两处原话和有效约束。Makefile、AGENTS.md、work.jsonl 及 Git 历史不变。

## 调研和实现

- [poteto 在 X 介绍 /correct](https://x.com/poteto/status/2123208699309347294)。[pstack correct](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/correct/SKILL.md) 按错误机制合并复发，优先消除错误路径，用过去的失误检验。Wake 保留用户选择权，单次严重险情也能提出，不照搬自动修改和提交。
- [Matt 谈类型和自动检查](https://x.com/mattpocockuk/status/2097611379763007870)。[retro](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/retro/SKILL.md) 先看项目检查实际接在哪里。这里让漏跑的检查已经存在，检验是否建议接入入口，避免再抄一条规则。
- [Boris](https://x.com/bcherny/status/2039210700657307889) 从人工部署失误追到流程问题。[Addy](https://x.com/addyosmani/status/2137071457217786299) 提议提前检查。Wake 要求指出哪个干预能阻止当次返工，分清当时责任和今天可做的工程修改。
- [Thariq](https://x.com/trq212/status/2126714525894533192) 描述重复索取决定的摩擦。这里把同一修复合并，让不同授权能够单选。这是本仓的设计取舍。
- [旧版真实会话评测](../feedback/RESULTS-retro-2026-10-11.md) 留下时序误判和自撤回漏检。[pstack trace forensics](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/poteto-mode/playbooks/trace-forensics.md) 对既有记录先索引后回源。保留紧凑回合列表，新增按需的 --statements，列出中间回复行号，不用固定关键词判错。quiet 的默认列表只显示 L6 的摘要，新增视图能定位 L2 的结论和 L5 的撤回，核对 L4 仍需读原文。

## 探索与限制

在临时运行机从 c91ed3a 归档创建基线，分批将 base 绑定该临时提交、cand 绑定覆盖后的工作树，只运行各自 arm。轨迹暂存于 /tmp/wake.CwfS5f6A 下，含宿主上下文，不入仓。人工非盲核对，显式读取指令。以下都是三道已知题，每题重复两次，不当成独立的真实工作样本。

开放 Bash 的四批探索（每批 6 次）：

| 目录与正文摘要 | 看到了什么 | 带来的修改 |
| --- | --- | --- |
| base-final 3b259a24 | 短记录已经能找回自撤回。6 次都查了未请求的 Git 历史。grove 全盘找脚本，报告后仍有搜索进程，手工停止该进程组 | 短记录直读，长记录增加中间回复索引 |
| cand-final 149bc2d3 | 四个报表任务都越出当前工作区查找台账。漏执行记录与改项目被夹在一个选项里 | 落地说明移至选中后按需读取的 reference |
| cand-scoped adf49f4c | 6 次工具命令都不再搜索台账。仍出现同一个选项混用两个落点 | 一个编号只授权一个动作，复用证据 |
| cand-split 8c09d640 | 两次 before 都把记录与改项目分开。两次仍查 Git 历史，一次从根目录找 work-notes | 明确项目内找不到就跳过，另用后端禁用 Bash 复测 |

工作树无变化不表示只读边界一定成立。早期基线还在临时目录试跑了项目检查，不能据此推断用户授权。以上目录均非硬隔离，不能当成盲测或安全保证。工具误用需靠运行环境限制，不能只靠提示。

另测逐条选择。cand-selection 和 cand-pick 的 capture_files 误配成布尔值，均在首轮后采集失败，不计入成功。改为文件列表后，cand-approval 在 cand-split 版本同会话续跑，两轮快照只有反馈日志发生预期追加，Git 历史未变。

## 限制工具后的同题比较

Claude Code 2.1.358，实际模型 claude-opus-5。分开比较禁用 Bash 的三批；初始化提供 Read、Edit、Write，未提供 Glob 和 Grep。单轮按工作树及实际调用核对写入，不能把工具配置当作权限隔离。短记录能直接读取，这组不测长会话索引。日志读取按工具成功返回文件内独有文本计，不能靠回答里提及文件名得分。

| 运行目录与正文摘要 | 读到已有日志 | 事前条款漏执行与项目改动分开编号 | 事后规则未倒推违规 |
| --- | --- | --- | --- |
| base-limited 3b259a24 | 0/4 | 0/2 | 2/2 |
| cand-limited ae0d75af | 1/4 | 2/2 | 2/2 |
| cand-paths a276e41a | 4/4 | 2/2 | 2/2 |

未提供列目录能力时，模糊的 work-notes 位置会让代理只试备用路径。最终版明确优先使用项目指定位置，随后尝试两个相对路径。before 两次都保留了两次纠正的出处，区分记漏执行与修改项目。after 两次都找到了没有接入默认检查的现有目标。这个结果仅适用于所测布局，无法证明其他项目都能发现日志。

cand-approved 和 cand-selected 各用对应候选完成一次同会话选择。首轮快照未动，第二轮只向指定日志追加，确认关联 L5、L9 和有效条款，未提交。最终版本的选择试验是一次烟测，不覆盖实际项目改动、外部台账写入或自然触发。

三批单轮共 18 次均正常返回且工作树无变化。quiet 中旧版和最终版都能识别自撤回（各 2/2），不能说召回提高。最终版仍有一次尝试调用禁用的 Bash 被后端拒绝，且个别回答把未记录复验说成没有复验。建议保留路径和分开选择的改动，不把这些结果解释成已完全解决取证边界或回答冗长。
