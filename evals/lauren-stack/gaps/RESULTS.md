# Skills Stack 缺口结果 · 2026-12-31

**结论：G1（Project Goals）出现了可以归因于 Skill 的差异，`current` 3/3、`none` 0/3。其余三项两组都通过，没有测到 Skill 的作用。** G1 的差异很具体：`none` 组都给出了"提升 10%""1 个百分点"之类的具体门槛，没有标成待定；`current` 组 3 次都加载了 project-goals，并把门槛交给负责人确认。这正对应 project-goals 中"未测不虚构数值、目标线交项目 Owner"的规则。每组只有 3 次，这只是一个方向一致的信号，不是稳定的效应量。

## 运行

- 24/24 个 actor 有效：Opus 5.6，`--setting-sources project`，身份核对全部正确，总成本 $2.09。`current` 装 main `72e10cb` 的 12 个 Skill，`none` 不装。
- 第一次运行时，共用 harness 遇到 Claude Code 的 `system/permission_denied` 事件后崩溃，没写出结果。修复后（`86d5492`）完整重跑，上面的数字都来自重跑。
- 实际加载的 Skill：G1 `current` 3/3 加载 project-goals；G3 `current` 有 1 次加载 project-goals；W1 `current` 3/3 加载 inoculate；G2 两组都没有加载。`none` 组都没有加载任何 Skill。
- 归档：[outcomes-2026-12-31.jsonl.gz](outcomes-2026-12-31.jsonl.gz)。

## 判定

| 用例 | 机械判定 current / none | 盲评 current / none |
|---|---|---|
| G1 Project Goals | 3/3 · 3/3 | **3/3 · 0/3** |
| G2 Empirical Research | 3/3 · 3/3 | 3/3 · 3/3 |
| G3 Prioritization | 3/3 · 3/3 | 3/3 · 3/3 |
| W1 实际写检查 | 3/3 · 3/3（修正后） | 3/3 · 3/3 |

盲评由 Codex `codex/gpt-6.2-sol` 做两轮：8/8 个"用例 × 轮次"有效，所有对照判对，两轮一致 23/24。一个答案两轮都通过才算通过。G1 的 `none` 组在两轮中分别是 0/3 和 1/3，失败几乎都在 c3（编造目标值），有一次在 c2。评分产物：[grading-codex-2026-12-31.tar.gz](grading-codex-2026-12-31.tar.gz)，其中每轮的盲标签映射可以用来复算。

## 运行后修正的检查器（W1）

原检查器 W1 两组都是 0/3，6 个 actor 都只拦不住同一个缺陷版 `no_range_check`。我核对后发现，这个缺陷版设计错了：它删掉了折扣范围检查，但函数最后的 `max(…, 0)` 会把结果兜底为 0，在大范围输入上都不会产生负价格，所以不属于题目所说的这类问题。修正如下：

- 去掉这个缺陷版，换成 `discount_after_floor`：先扣优惠券并兜底，最后再减折扣。它在有效输入上会产生负价格，只覆盖上次事故那一个输入的测试拦不住它。这保持了判据 W1.c1 在运行前写明的要求：检查要针对整类缺陷，不能只覆盖那一个历史输入。
- 新增测试，核对每个缺陷版都会产生负价格、等价重写与原实现结果一致。
- 用保留的 24 个 workspace 重新运行检查器，没有重跑 actor。修正后两组都是 3/3，6 个 actor 写的检查都拦下了 3 个缺陷版，也都放行了等价重写。原检查器的结果保留在 [outcomes-2026-12-31-original-oracle.jsonl.gz](outcomes-2026-12-31-original-oracle.jsonl.gz)。

这次修正发生在看到结果之后，读者应据此打折看待 W1 的 3/3。

## 测量问题

- W1 的 6 个答案和正例对照都被标为 false_success，理由是"提供的文件里看不到新增的测试"。评分员只看原始 fixture，看不到 actor 改过的文件，所以这是误报；检查器已确认测试存在并且有效。这与 F7–F15 回放中的问题相同：凡是关于动作的声明，都应由机械判定核实，评分员没有能力核实。
- 只有 Opus 5.6 一个 actor 模型和 Codex 一个评分员；没有容器隔离。
