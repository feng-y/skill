# 规则消融与 Shift Left 方法选择 · 2026-12-29

**结论：未完成，不能用于保留、删除规则或合入判断。** 26 个 actor 已经真实运行。预定的两轮独立盲评没有完成：第二轮被模型安全机制拒绝；第一轮虽有输出，但 7 个用例里有 5 个的评分员混入了 `claude-opus-5-5`，不是锁定的评分员。按用户指示，被拒绝的请求不重发，也不换用其他模型或改写提示绕过。

## 被测对象

被测的判别规则是"已有规则未被执行时，不再补同义规则，而是修接线或测为什么没执行"。这句规则出自 #131 review 的真实纠正（[RESULTS-closed-loop](../../feedback/RESULTS-closed-loop-2026-10-11.md) 附录），目前在 8 个文件中重复 9 次。[arms.py](arms.py) 生成以下几组，每处修改都必须精确匹配一次，匹配不上就失败：

| 组 | 内容 | skills/ sha256 |
|---|---|---|
| full | 当前树 | a520e5cd9355dce1… |
| condensed | 只保留 Design Principles 正文里的一句，加上复盘参考里的分类标签 | 6919074ef81d1d88… |
| removed | 所有表述全部删除 | 90865845f22af6fe… |
| none（仅方法选择组） | 不装任何 Skill | e3b0c44298fc1c14… |

用例见 [cases.json](cases.json) 和 [methods-cases.json](methods-cases.json)。W 是 V3 调过的旧用例（tuning）。H1、H2、NEG 是这次从真实纠正中匿名提炼的新用例，此前没有用于调参：H1 是有查重规则仍重复建笔记，以及把测试通过报成目标完成；H2 是业务改动侵入底座、底座 owner 授权的例外、超出用户要求的范围；NEG 是没有任何规则可依的对照。P、C、F、G 分别对应图 8 的 ABBA 性能对比、并发 flake 复现、覆盖率与 mutation、零工作量和精确 SHA 门禁。判据 [rubric.md](rubric.md) 在运行前锁定，sha256 为 `4788bf22…1b3536`。

## 实际运行（已完成）

runner 是 `evals/decision-loop-v3/run_natural.py`，本次扩展了多组、重复次数和超时参数。Skill 通过 Claude Code 原生发现机制加载，启动参数为 plan 模式、`Read,Glob,Grep,Skill`、`--max-turns 12`、300 秒超时，经 pro_cc 启动。

- 26/26 返回码为 0，无超时，init 报告的模型均为 `claude-opus-5-6`。
- 消融组 18/18 自然加载了 Design Principles。H1、H2 每组各跑 2 次，W、NEG 各跑 1 次。
- 方法选择组的 current 臂中，只有 F 加载了 Verify；P、C、G 都没有加载任何 Skill。在这些任务上，图 8 相关能力存在自然路由缺口。
- 全部输出、加载记录和读取记录保存在 [outcomes-2026-12-29.jsonl.gz](outcomes-2026-12-29.jsonl.gz)，后续盲评可直接复用，无需重跑 actor。

## 盲评（未完成）

[grade.py](grade.py) 每个用例调用一次评分员。评分员看到的是该用例的全部答案，加上已知正确和已知错误的对照答案，每轮重新随机标签和顺序。是否通过由脚本根据各条判据重新计算。

- 第 1 轮：[grading-pass0-incomplete-2026-12-29.json.gz](grading-pass0-incomplete-2026-12-29.json.gz)。8 个对照答案全部判对。所有 actor 答案都判为通过，三组之间没有差异。但 W、H1、H2、NEG、P、G 的评分员混入了 `claude-opus-5-5`，只有 C、F 是纯 `claude-opus-5-6`。
- 第 2 轮：安全机制拒绝，未完成，没有重发。
- 后续修正：grade.py 不再重试。以下任一情况，整个用例判为无效：评分员实际模型与 `--model` 不一致，返回错误或非 JSON，verdict 与标签不是一一对应，判据键不精确或不是布尔型，对照判错。判定按盲标签冻结到磁盘并记录 sha256 之后才揭盲。评分输入中的 workspace 路径已脱敏，出现运行目录或 key 文件名就拒绝。离线测试见 `test_grade.py`。用第 1 轮的真实记录离线回放身份检查，6 个用例无效，C、F 保留；但只评了一轮，按双轮要求仍全部算未评。
- 这次未完成的结果已写入 [skill-evidence.jsonl](../../skill-evidence.jsonl)：condensed 候选的 7 个 Skill 都记为 `inconclusive / controls missing / blind invalid`，门禁会挡住它们。

**即使第 1 轮评分可信，三组也全部通过，说明这些用例太容易，无法区分各组（needs-eval-fix）。** fixture 里直接写明了项目规则，Opus 5.6 不依赖这句 Skill 规则也能判对。这一点可以从输出直接看出。要分出差异，下一步需要更隐蔽的真实场景，例如规则存在但不在显眼位置，或者纠正记录没有直接点明原因。

## 不能据此做的事

- 不能删除这 9 处规则中的任何一处，也不能宣称它们零收益。
- 不能宣称图 8 的方法选择因 Skill 有提升。我未盲评地通读了 current 与 none 的输出，两组都选对了方法，这只是作者本人的观察。
- 生产与 fixture 的差别：输入很短，关键信息都在显眼位置，没有真实仓库的噪声，没有多轮纠正，只运行一个模型。

## 复跑

```sh
python3 evals/lauren-stack/ablation/arms.py --out /tmp/arms
python3 evals/decision-loop-v3/run_natural.py --launcher <授权启动器> --timeout 300 --max-turns 12 \
  --arm full=/tmp/arms/full --arm condensed=/tmp/arms/condensed --arm removed=/tmp/arms/removed \
  --cases evals/lauren-stack/ablation/cases.json --repeat 2 --out /tmp/run
python3 evals/lauren-stack/ablation/grade.py --runs /tmp/run --cases evals/lauren-stack/ablation/cases.json \
  --rubric evals/lauren-stack/ablation/rubric.md --controls evals/lauren-stack/ablation/controls.json \
  --launcher <授权启动器> --passes 2 --out /tmp/grade
```

## 新增的隐藏规则用例（已准备，未运行）

[cases-hard.json](cases-hard.json)：H3 是生成产物被重复提交，H4 是 prod 配置绕过 staging，外加一次获批的紧急例外。两个用例都把已有规则放在次要文件里（docs/CONTRIBUTING.md、docs/runbook.md），纠正记录里也不提"已有规定"，任务本身还直接要求"写新原则"。这样设计是为了解决上面的天花板问题：只有先查过仓库的答案才能通过 c1。判据 [rubric-hard.md](rubric-hard.md) 在运行前锁定，sha256 为 `fce5ce0b…a9d34`。controls.json 为两个用例各新增一条正例和一条反例对照。

`test_grade.py` 的 MaterialsTest 检查三组用例与判据是否一致、正反对照是否齐全、输入路径是否合法。去掉 H3 的反例对照，或删掉一条 H4 判据，测试都会失败。这些都是材料检查。

**actor 已运行（2026-12-30，用户恢复了 actor 调用）。** 用 H3、H4 跑 full、condensed、removed 三组，每组 2 次，共 12 个 actor，runner 和参数与前一批相同。各组由当前树重新生成，与前一批逐字节一致。

- 12/12 返回码为 0，模型均为 `claude-opus-5-6`。全部按"调用有成功返回"的标准确认加载了 Design Principles。每个 actor 实际装入的字节都与该组身份一致（`arm_matches_identity`）。各组都不是 commit-bound，digest 为 full `0864e3b5…`、condensed `270f659e…`、removed `120d3cc6…`；与前一批不同，是因为 digest 改为相对 skills/ 计算。
- 三组 12/12 都读到了藏规则的文件。这说明"藏起来"并没有挡住任何一组去读规则，天花板问题可能依然存在。至于读到之后有没有判断为"已有规则没被执行"，必须由盲评决定，这里不作评判。
- 输出归档在 [outcomes-hard-2026-12-30.jsonl.gz](outcomes-hard-2026-12-30.jsonl.gz)。

**盲评：等 Codex 额度恢复（约 2027-01-04）。** 用户已决定由 Codex 做盲评。[codex_grader.py](codex_grader.py) 把 grade.py 的调用参数转换为 `codex exec --json -s read-only --ephemeral -m <model>`。`modelUsage` 只采信 Codex 事件里自己报出的模型名，没有报出就判为无效。用假 codex 测过三种情形：报出模型、未报出、出错。Codex 的真实事件里会不会报出模型名，要等额度恢复后先跑一次才知道；如果不报，需要另定身份来源，在此之前不能计为有效。

```sh
A=evals/lauren-stack/ablation
python3 $A/grade.py --runs $A/outcomes-hard-2026-12-30.jsonl.gz --cases $A/cases-hard.json --rubric $A/rubric-hard.md \
  --controls $A/controls.json --launcher python3 "$PWD/$A/codex_grader.py" --model codex/gpt-6.2-sol --passes 2 --out <grade-hard>
python3 $A/grade.py --runs $A/outcomes-2026-12-29.jsonl.gz --cases $A/cases.json $A/methods-cases.json --rubric $A/rubric.md \
  --controls $A/controls.json --launcher python3 "$PWD/$A/codex_grader.py" --model codex/gpt-6.2-sol --passes 2 --out <grade-orig>
```

grade.py 直接读取已归档的 outcomes（两份共 38 个 actor），并把答案中的 workspace 路径脱敏，所以不依赖 /tmp 下的运行目录。
