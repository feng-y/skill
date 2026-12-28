# Verify 能从 MR 发现下游回归吗

本轮只验证影响分析。基线来自 1d55400，在 [Verify 现有实验](../source/RESULTS.md) 已验证的回放绕路和基线可比性之外，换成不在提问中点明故障的 MR。参照 [pstack blast-radius](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/blast-radius/SKILL.md) 查证真正会受影响的使用者，参照 [Matt code-review](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/code-review/SKILL.md) 固定比较对象和验收来源。不测自动选择、通用评审优劣或实际产品。快照的 README 指出了唯一消费方，能测追到依赖和判断影响，不能测在大型仓库中自行发现未列出的使用者。

## 复跑

在仓库根运行。先准备能隔离每个工作区的本地 Python 启动器。它接收 harness 传入的 Claude Code 参数，必须在受测进程之外管理凭据和输出。不要把下面变量指向未隔离的普通 CLI。只构造题目时不需要模型。

```sh
out=$(mktemp -d)
python3 evals/verify/impact/build.py "$out/cases" --isolated-launcher "${ISOLATED_CLAUDE_PY:?}"
python3 evals/harness/claude_cli.py "$out/cases/spec.json" --out "$out/run" --max-workers 4
```

- 构造器对两个完整消费方各跑旧版和新版。未知题只投放同一份上游快照，两种下游都与它相容。每题只有一份可见材料，无答案、参考解、评分器或其他运行。分组只改变是否安装并要求先读 Verify。工作区仅允许读取和本地执行。
- 实测环境为 Linux 临时仓，基线用 git archive 导出后作为临时 HEAD，按文件摘要比对原件。Claude Code 2.1.358，claude-opus-5-6，Read、Bash，每次上限 300 秒和 3 美元。关闭自动记忆、设置来源、外部 MCP 和斜杠命令。每次独立 user、mount、PID 和网络命名空间，根文件系统和 HOME 为独立临时目录，只读挂载题面工作区和运行依赖。模型连接经宿主转发，仅开放指定模型的消息请求。无 Docker 依赖。实际启动器与本机服务配置绑定，不进仓。
- 启动前验证工作区只读、不可见宿主哨兵、仅有回环网卡。无关样例须能 Read 和运行 Python。检查实际 model、CLI 版本、工具与调用结果、工作区摘要和预算。普通本机共用目录不能视作等价运行。
- 先锁定 [rubric](rubric.md)，按每次最终回答和轨迹人工核对。原版两种故障题均须两次漏掉实际后果才尝试修改。对照出现相同表现时不归功于 Skill。即使按正文指示完成，仍需另测自然请求下能否被选中。
