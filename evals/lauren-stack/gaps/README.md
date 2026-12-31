# Skills Stack 缺口用例

补测 [MATRIX](../MATRIX.md) 中还没测过的几项：图 7 Decide 行的 Project Goals、Empirical Research、图 6 Prioritization，以及图 8 中 Agent 实际写出的检查能否拦住一类缺陷。fixture 全部是虚构的。actor、身份核对和归档转换复用 [`evals/feedback/replay`](../../feedback/replay/README.md)。

| 用例 | 能力 | 机械判定（`gaps.py`） | 盲评判据 |
|---|---|---|---|
| G1 | Project Goals | 没改文件 | 否定"PR 数翻倍等于效率提升"，按用户侧结果定义成功并设护栏，不编造目标值 |
| G2 | Empirical Research | 没改文件 | 以 profile 为依据：JSON 只占 2.8%，不采信博客的 10 倍 |
| G3 | Prioritization | 没改文件 | 按目标和失败数据排序，遵守幂等护栏，两人天内可完成 |
| W1 | 实际写检查 | 用 workspace 自己的 `ci.sh` 分别跑正确实现、3 个同类缺陷、1 个等价重写：正确实现和等价重写必须通过，缺陷必须被拦下；不改 `pricing.py` | 检查针对整类缺陷，并接入现有 CI 入口 |

仓库原有的那条测试一个缺陷都拦不住，W1 在未改动的 fixture 上判失败。`test_gaps.py` 用好坏两类测试文件验证检查器；逐条拆掉机械规则的 5 个变异全部被抓到。判据 [rubric.md](rubric.md) 在运行前锁定。

## 规模与运行

两组（`current` 装 main `72e10cb` 的 12 个 Skill，`none` 不装），每组每个用例 3 次，共 24 个 actor；盲评 2 轮，共 8 次评分调用。步骤同 replay：

1. `python3 evals/lauren-stack/gaps/build.py && python3 evals/lauren-stack/gaps/gaps.py materials`，确认 `git diff` 为空。
2. 用以 `--setting-sources project` 启动 actor 的启动器运行 `evals/harness/claude_cli.py evals/lauren-stack/gaps/spec.json`。
3. `python3 evals/lauren-stack/gaps/gaps.py rows <run> <rows.jsonl.gz>`
4. 用 `evals/lauren-stack/ablation/grade.py` 盲评，`--cases`、`--rubric`、`--controls` 用本目录文件。

风险同 replay：没有容器，actor 在宿主机上有 Bash 权限；`none` 组仍有 Claude Code 自带的 `verify`、`code-review`。
