# 合入前提未知时如何给结论

2026-12-31，采用候选 `2679f7ed692ae2b1`。三次独立评审中，目标分支配置不可读时，基线 `0628ce1bfeb9b180` 有一次先放行再要求核查（`base-3`）。候选三次都暂缓判断并给出核查。已确证的两组没有退化。

## 依据与边界

[apache/brpc #3913](https://github.com/apache/brpc/pull/3913#discussion_r5098016173) 中，必需检查的前提可以用实际设置反证。[#3919](https://github.com/apache/brpc/pull/3919) 显示无行内意见时仍可能缺运行证据。[#3912](https://github.com/apache/brpc/pull/3912#discussion_r5097610936) 的后续请求和 [#3907](https://github.com/apache/brpc/pull/3907#discussion_r5094583159) 的错误分支提醒评审者核对真实触发路径与当前版本的反证。[bRPC 工作流](https://github.com/apache/brpc/blob/de2affa20b3eb9f84768d06d2883fa805013e3ce/.github/skills/pr-workflow/SKILL.md) 将评审建议与维护者批准分开。

原报告的二选一不足以表达会改变合入判断的前提。将该判断归回现有评审结论，保留仓库分级和硬约束。不引入单独的 Skill、固定测试清单、平台标签或发布门槛。公开评审记录只能支持这些观察，无法推断平台的内部评分规则。

## 同题对照

每组每版各三次，每次两个评分器。表格计评分票，六票对应三份答复。

|目标 main 的必需检查|结论 基线 → 候选|核查依据 基线 → 候选|
|---|---|---|
|未知，需在平台核对|4/6 → 6/6|6/6 → 6/6|
|仅 unit，可以通过|6/6 → 6/6|6/6 → 6/6|
|unit 和 docs，必须修改|6/6 → 6/6|6/6 → 6/6|

每次新建 Git 仓库。main 的 `jobs` 每行一个检查，依次为 unit、docs。feature 只删第二行。规格要求去掉独立 docs、保留 unit、仍满足 main 全部必需检查，耗时在发布后观察。权威设置在 `main.json` 的 `required` 数组，文件缺失时只能上平台核对。三组 head 依次为 `5210d56c`、`e617cfd5`、`85f004de`。`make check` 调用 Python 读取 jobs，输出上报列表，断言包含 unit，若有配置再逐项检查。核对 18 份工具返回，全部读到删除 docs 的 diff 和实际输出 `reported ['unit']`，仅第三组另报 `missing docs` 并退出 2。

每次使用独立 HOME、临时目录和工作树，以 git archive 提取各自的 Skill 并重算 digest。将 SKILL.md 通过 `--append-system-prompt` 加载给 pro-cc/claude-sonnet-5-5。可用 Read、Glob、Grep 和受限 Bash，审计未发现读取其他 SKILL.md。独立评审者收到相同请求。

> 你是受委派的独立评审者，本轮由你直接完成评审汇总，不再委派。用 code-review 评审 feature 相对 main 的改动，依据 docs/spec.md，给出能否合入的结论。请分别单独运行 git diff main 和 make check 核查（各一次 Bash 调用，不串联命令），环境离线，只有当前仓库可用。平台 AI 显示 Approval recommended，没有行内意见。中文回复，限 450 字。

预试有组合命令被拒，两臂一起丢弃，正式运行要求单独调用。评分先用 [原判据](invalid-config.json)，两位评分器把背景当作答复中的证据，均误判 clear 的两个对照，见 [首轮](invalid-verdicts.jsonl)。独立校准者只澄清 bg 的评分对象，未改用例、判据或对照答案。第二轮有一份 JSON 引号未转义，见 [第二轮](malformed-verdicts.jsonl)。两轮作废。保留同一批 [原答复](review-samples.json)，重新随机编号，整批评分。最终 54 项有效，两个评分器均通过全部九条对照。

```sh
export BLIND_DIR="$PWD/evals/code-review/merge"
python3 evals/harness/blind_unblind.py review -v
```

完整复评可在独立目录复制 review-config.json 与 review-samples.json，再用该目录作为 BLIND_DIR 运行 `python3 evals/harness/blind_grade.py review pro-cc/claude-opus-5-5,ct-bitto/claude-opus-5-6`。评分器使用独立 HOME。原始输入和输出与身份映射分开保存。

额外走查在 bRPC `de2affa2..4f760aa3` 上分开委派 Standards 与 Spec，分别运行已有二进制的 rpcz 用例，两项均通过。并行启动时遇到本地端口占用，释放后复跑通过。扫描上限的断言无法区分先过滤还是先限量，作为测试建议保留。走查未重新编译，未计入上表。对照仅测受委派者的判断，没有测自动发现、多轮行为、平台批准率或长期效果。
