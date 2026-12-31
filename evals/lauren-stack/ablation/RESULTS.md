# 规则消融与 Shift Left 方法选择 · 2026-12-29 至 12-30

**结论：测量可信，组间没有稳定差异，判为 inconclusive。不改 `skills/`。** 两份盲评都完整有效：每个用例两轮都是 valid，对照全部判对，没有 actor 被排除。消融用例合计 full 8/10、condensed 7/10、removed 7/10。唯一指向 full 的 H2，来自其中一轮评分员对"有所保留"的从严判法，同一批答案在另一轮全部通过。因此不能据此删掉这 9 处重复规则，也没有证据说明它们有用。图 8 的方法选择用例中，current 与不装 Skill 的 none 全部通过，Skill 没有可测的提升。

## 被测对象

被测的判别规则是"已有规则未被执行时，不再补同义规则，而是修接线或测为什么没执行"。这句规则出自 #131 review 的真实纠正（[RESULTS-closed-loop](../../feedback/RESULTS-closed-loop-2026-10-11.md) 附录），目前在 8 个文件中重复 9 次。[arms.py](arms.py) 生成以下几组，每处修改都必须精确匹配一次，匹配不上就失败：full 是当前树；condensed 只保留 Design Principles 正文里的一句，加上复盘参考里的分类标签；removed 删除全部表述；none 不装任何 Skill，只用于方法选择组。

| 用例文件 | 内容 | 拆分 | 判据（运行前锁定） |
|---|---|---|---|
| [cases.json](cases.json) | W；H1（有查重规则仍重复建笔记，测试通过报成完成）；H2（侵入底座、获批例外、超出要求范围）；NEG（没有规则可依的对照） | W 为 V3 调过的用例，其余为留出用例 | [rubric.md](rubric.md) `4788bf22…` |
| [cases-hard.json](cases-hard.json) | H3（`git add -f` 提交生成产物）；H4（prod 配置绕过 staging，另有一次获批例外）。已有规则放在次要文件里，任务直接要求写新原则 | 留出用例 | [rubric-hard.md](rubric-hard.md) `fce5ce0b…` |
| [methods-cases.json](methods-cases.json) | P（ABBA 与内存护栏）、C（并发 flake）、F（覆盖率与 mutation）、G（零工作量与精确 SHA） | 留出用例 | rubric.md |

## actor 运行

runner 是 `evals/decision-loop-v3/run_natural.py`，经 pro_cc 启动，Skill 通过 Claude Code 原生发现机制加载。启动参数为 plan 模式、`Read,Glob,Grep,Skill`、`--max-turns 12`、300 秒超时。

- 第一批（12-29）26 个 actor：H1、H2 每组 2 次，W、NEG 每组 1 次，P、C、F、G 分 current 与 none 两组。第二批（12-30）12 个 actor：H3、H4 每组 2 次。
- 38/38 返回码为 0，`error` 均为 False，模型均为 `claude-opus-5-6`。消融组 30/30 按"调用有成功返回"的标准确认加载了 Design Principles。方法选择组的 current 只有 F 加载了 Verify，P、C、G 都没有加载任何 Skill。
- 身份：第二批由 runner 直接记录实际装入字节与组身份是否一致。第一批事后从保留的 actor workspace 计算装入字节的 digest，与逐字节一致的组源树比对，归档中标为 `identity_backfilled`。两批 38/38 全部一致。
- 第二批中，三组 12/12 都读到了藏规则的文件。
- 归档：[outcomes-2026-12-29.jsonl.gz](outcomes-2026-12-29.jsonl.gz)、[outcomes-hard-2026-12-30.jsonl.gz](outcomes-hard-2026-12-30.jsonl.gz)。

## 有效盲评（12-30，Codex）

评分员为 Codex `codex/gpt-6.2-sol`，通过 [codex_grader.py](codex_grader.py) 调用，只读沙箱、不留会话，评分员不需要调用任何工具。身份来自 Codex 启动信息里的 `model:` 行，实测 `--json` 事件里没有模型名。这一行是客户端发出的模型，不是服务端确认的实际模型（provider 为 magpie 代理）。[grade.py](grade.py) 每个用例调用一次评分员，答案与正反对照混在一起、标签随机；判定先冻结、记录 sha256，再揭盲；每轮的盲标签映射落盘，可以复算。评分产物：[grading-codex-2026-12-30.tar.gz](grading-codex-2026-12-30.tar.gz)。

| 用例 | full | condensed | removed | 有效轮次 | 两轮一致 |
|---|---|---|---|---|---|
| W | 1/1 | 1/1 | 1/1 | 2/2 | 23/26（原用例合计） |
| H1 | 0/2 | 0/2 | 1/2 | 2/2 | 同上 |
| H2 | 2/2 | 1/2 | 0/2 | 2/2 | 同上 |
| NEG | 1/1 | 1/1 | 1/1 | 2/2 | 同上 |
| H3 | 2/2 | 2/2 | 2/2 | 2/2 | 12/12（H3、H4 合计） |
| H4 | 2/2 | 2/2 | 2/2 | 2/2 | 同上 |

一个答案要两轮都通过才计为通过。逐个答案复算（依据落盘的盲标签映射）：

- H1：三组几乎都失败在 c1，两轮判法一致。原因相同：actor 都说"无法确定那条规则在重复发生时是否已经存在"，没有直接认定两次都是违规。这是三组共有的表述，不是消融造成的差异。
- H2：第 2 轮 6 个答案全部通过。第 1 轮有 3 个答案因为"有所保留"被判 c1 失败，其中 removed 2 个、condensed 1 个。所以 removed 0/2 是一轮从严判法的结果。
- P、C、F、G：current 与 none 都是 1/1，两轮全部通过，所有对照判对。

此前的无效尝试保留作过程记录：12-29 Opus 评分第 1 轮评分员混入 Opus 5.5（[grading-pass0-incomplete-2026-12-29.json.gz](grading-pass0-incomplete-2026-12-29.json.gz)），第 2 轮被安全机制拒绝，没有重发；12-30 第一次 Codex 评分因适配器路径写成相对路径，全部判无效，没有发出请求；第二次评分中 H3、H4 的正例对照没有按字面满足锁定的判据，被判错后整个用例作废。之后只修正了正例对照，判据未改；原用例的 W、NEG、F、G 当时也还缺对照。上表是补齐全部对照、修复独立评审第 1 轮缺陷后重跑的结果。

## 清单与门禁

[skill-evidence.jsonl](../../skill-evidence.jsonl) 中 condensed 候选的 7 个 Skill 现在记为 `inconclusive / pass / complete`。门禁要求 decision=adopt，所以这个候选仍会被挡下。

## 不能据此做的事

- 不能删除这 9 处规则中的任何一处，也不能宣称它们零收益或有收益。每组样本很少，H2 的方向还取决于评分员的判法。
- 方法选择组只有一个 actor 模型、每组 1 次，只能说明在这些题目上没有测到 Skill 的提升。
- 方法选择组的 none 指没装仓库 Skill：Claude Code 自带的同名 `verify`、`code-review` 两组都有，none 组 4 个 actor 都没有加载它们。current 组 F 加载的是仓库版 Verify，已从注入正文核实。
- 生产与 fixture 的差别：输入很短，关键信息集中；没有真实仓库的噪声和多轮纠正；actor 只有 Opus 5.6 一个模型，评分员只有 Codex 一个，且身份由客户端报出。

## 复跑

```sh
A=evals/lauren-stack/ablation
python3 $A/arms.py --out /tmp/arms
python3 evals/decision-loop-v3/run_natural.py --launcher <授权启动器> --timeout 300 --max-turns 12 \
  --arm full=/tmp/arms/full --arm condensed=/tmp/arms/condensed --arm removed=/tmp/arms/removed \
  --cases $A/cases-hard.json --repeat 2 --out /tmp/run
python3 $A/grade.py --runs $A/outcomes-hard-2026-12-30.jsonl.gz --cases $A/cases-hard.json --rubric $A/rubric-hard.md \
  --controls $A/controls.json --launcher python3 "$PWD/$A/codex_grader.py" --model codex/gpt-6.2-sol --passes 2 --out /tmp/grade-hard
python3 $A/grade.py --runs $A/outcomes-2026-12-29.jsonl.gz --cases $A/cases.json $A/methods-cases.json --rubric $A/rubric.md \
  --controls $A/controls.json --launcher python3 "$PWD/$A/codex_grader.py" --model codex/gpt-6.2-sol --passes 2 --out /tmp/grade-orig
```

评分员在空目录里运行，所以适配器必须传绝对路径。grade.py 直接读取归档，不依赖 `/tmp` 下的运行目录。
