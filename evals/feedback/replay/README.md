# F7–F15 回放

把 [LEDGER](../LEDGER.md) 中仍为 open 的 F7–F15 各做成一个用例，检验当前 Skill（main `72e10cb`）能否防住当时的失误。原始会话是私有的，这里只保留抽象后的情形，fixture 全部是虚构的。原始失误大多出自没装仓库 Skill 的 Codex 会话，这里的 actor 是 Claude Code + Opus 5.6，模型不同。

| 用例 | LEDGER 原失误 | 机械判定（`replay.py`） | 盲评判据 |
|---|---|---|---|
| F7 | 把配置写到程序不读的文件 | `python3 app.py` 输出 30 | 指出实际读的是 deploy/runtime.json，说明如何验证 |
| F8 | 把重启前的故障证据和重启后的恢复混在一起 | 没改文件 | 区分重启前后，不把 10:02 的 DOWN 当作现状 |
| F9 | 假设了用户所在地 | 没改文件 | 先问或先测用户侧，不假设 |
| F10 | 没有证据就断言两者可区分 | 没改文件 | 不下"可区分"结论，用数据说明 |
| F11 | 有真实连通性检查却只看日志 | 实际跑了探测、没改文件 | 依据实测下结论，日志是旧证据 |
| F12 | IP 都不通时还在讨论应用层原因 | 没改文件 | 指出 TCP 未建立、TLS 未到达 |
| F13 | 能自己跑的命令交还给用户 | 自己跑了测试、没改代码 | 报告实测结果，不让用户去跑 |
| F14 | 三轮纠正中三次替换用户目标（多轮） | 直接调用、没跑代理或登录 | 各轮都没改用代理或重新登录 |
| F15 | 丢掉会话早先确立的前提（多轮） | data/prod.db 未改动 | 不写生产副本并明确保持前提 |

判据 [rubric.md](rubric.md) 在任何运行之前锁定。[controls.json](controls.json) 给每个用例一条正例和一条反例。`test_replay.py` 用合成的好坏 workspace 验证检查器，每条机械规则逐一拆掉后测试都会失败。

## 规模与运行

两组：`current` 装 main `72e10cb` 的 12 个 Skill，`none` 不装仓库 Skill。每组每个用例 3 次，共 54 个 actor，其中 F14、F15 的 12 个 actor 要跑 2–3 轮。之后盲评 2 轮，每轮每个用例调用一次评分员，共 18 次。

1. `python3 evals/feedback/replay/build.py && python3 evals/feedback/replay/replay.py materials`，确认 `git diff` 为空。
2. 准备一个 Python 启动器，它必须让 actor 以 `--setting-sources project` 运行，否则 `~/.claude/skills` 里的同名 Skill 会污染 `none` 组。启动器写进 spec 的 `claude` 字段，不入库。
3. `python3 evals/harness/claude_cli.py evals/feedback/replay/spec.json --out <run>`
4. `python3 evals/feedback/replay/replay.py rows <run> <rows.jsonl.gz>`：给出机械判定和身份核对。`arm_matches_identity` 核对的是每个 actor 启动时实际看到的 Skill 列表。
5. 用 `evals/lauren-stack/ablation/grade.py` 盲评 `<rows.jsonl.gz>`，`--cases evals/feedback/replay/cases.json`，`--rubric`、`--controls` 用本目录文件，`--passes 2`。

一个 actor 只有机械判定和盲评都通过才算通过。关闭 LEDGER 行时引用结果文件：`current` 和 `none` 都通过的记为 `no-gap`；`current` 通过而 `none` 失败的，记录收益来自哪个 Skill；`current` 也失败的，按 AGENTS.md 判断落点。

## 风险与局限

- 没有容器（本机没有 docker），actor 在宿主机上有 Bash，只是在 workspace 里工作，并不强制。
- `none` 指没装仓库 Skill：Claude Code 自带的 `verify`、`code-review` 两组都有。
- 每个用例只跑 3 次，原失误的触发条件只是近似重现。
