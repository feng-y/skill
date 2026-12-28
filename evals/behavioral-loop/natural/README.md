# 在普通请求下会用哪个 Skill？

保持宿主内置能力，两组仅改变项目目录是否安装本仓十项。使用[影响分析实验的隔离方式](../../verify/impact/README.md)，但启用 Claude Code 项目发现、斜杠命令和 Skill 工具，设置来源限项目。宿主凭据及消息转发留在隔离环境外。启动器、原始轨迹不进仓。先用无关文件题点名调用，确认工具和正文注入都可用。正式题不出现任何 Skill 名。

使用 [诊断生成器](../../unknowns-first/diagnosis/build.py) 的进程题，以及[影响分析里已公开的迭代器反例](../../verify/impact/RESULTS.md)，把实际使用方移到 jobs 下，只改生成器和列表。明确是合成回归题，非留出样本。用翻译题检查无关调用。按[预设判据](rubric.md)分别审核选择和交付。

在仓库根执行。仅构造题目时启动器填 /unused，省略最后两行。审计脚本仅提取成功批次的观察，失败时保留分派和原始记录单独检查，禁止跳过失败重算。检查摘录前不要公开输出，actions 中命令最多展示前 180 字符，越界判断需查完整轨迹。

```sh
out=$(mktemp -d)
python3 evals/behavioral-loop/natural/build.py "$out/cases" --isolated-launcher "${ISOLATED_CLAUDE_PY:?}"
python3 evals/harness/claude_cli.py "$out/cases/spec.json" --out "$out/run" --max-workers 4
python3 -B evals/behavioral-loop/natural/audit.py "$out/run" > "$out/answers.jsonl"
```
