# Lauren 图 7–9 · 实施与验收矩阵（2026-12-29）

来源是 [原帖](https://x.com/poteto/status/2137749795133354178) 第 7、8、9 张图的原文。范围只限本仓，不涉及执行平台、全局安装或 GitHub 设置。状态分为：**已实施**（有本地检查，且有修复前失败、修复后通过的证据）、**已测未改**（证据显示不需要改，或改了也测不出收益）、**缺口**、**未完成**（证据缺失，不得宣称通过）、**不适用**。

## 图 7 · Skills Stack

| 项 | 本仓现有证据 | 实际缺口 | owner | 复跑或判据 | 状态 |
|---|---|---|---|---|---|
| 短判断文件，机械规则放代码 | 11 个 SKILL.md，决策类约 1–2k 字；V3 [RESULTS](../decision-loop-v3/RESULTS.md) | "已有规则未执行"一句重复 9 处 | AGENTS.md / `.github/check_skills.py` | `python3 .github/check_skills.py` | 入口表、链接、结构化证据门禁已实施；9 处重复的删减经有效盲评判为 inconclusive，**不删**，condensed 候选被门禁挡下 |
| Design Principles：取舍、默认、硬不变量 | V3 D、W 用例；消融 30/30 自然加载 | 6 个消融用例 full 8/10、condensed 7/10、removed 7/10，没有稳定差异 | design-principles | [消融 RESULTS](ablation/RESULTS.md) | 已测，inconclusive |
| Project Goals：优先级、验证门槛 | [缺口用例](gaps/RESULTS.md) G1：current 3/3 加载 project-goals | 只有 3 次；只测了一个情形 | project-goals | [缺口用例](gaps/RESULTS.md) | 已测：盲评 current 3/3、none 0/3，none 组编造目标值，Skill 有作用 |
| Empirical Research：一手来源、可证伪原型 | [缺口用例](gaps/RESULTS.md) G2；V3 R、U、U2 | 两组都没加载 Skill | empirical-research | [缺口用例](gaps/RESULTS.md) | 已测：两组都通过，没测到 Skill 的作用 |
| Code Review：真实缺陷审计，最多 1–2 轮 | main `5c8d2d9` 新增 [code-review](../../skills/code-review/SKILL.md)，盲测 [RESULTS](../code-review/RESULTS.md) 在清单中为 adopt/pass/complete（评分员 Sonnet + Fable，每组 3 次） | 只用单一被测模型；项目 REVIEW.md 与它的配合未测 | code-review | evals/code-review | 已实施（他人完成）；本分支原先写的"不新增"已作废 |
| Perf Analysis：实时计数器、交错 ABBA | Verify 已覆盖同口径基线、计时范围、完成量和错误；main 上 [perf-analysis 盲测](../perf-analysis/RESULTS.md) 为 reject、零提升 | 本分支 P 用例经 Codex 盲评，current 与 none 都通过；硬件计数器没有 fixture | verify | [消融 RESULTS](ablation/RESULTS.md) | 不新增入口（两份盲评一致） |
| Create Skill：盲评 A/B、消融删减 | eval / inoculate / AGENTS；多组 runner、消融生成器、盲评（对照、冻结后揭盲、身份核对）、结构化证据门禁 | 每组样本少；评分员身份由客户端报出 | eval + AGENTS | [消融 RESULTS](ablation/RESULTS.md) | 已实施；消融得出 inconclusive，按门禁不改 Skill |
| 图 6 Prioritization | [缺口用例](gaps/RESULTS.md) G3 | current 只有 1 次加载 project-goals | project-goals | [缺口用例](gaps/RESULTS.md) | 已测：两组都通过，没测到 Skill 的作用 |

## 图 8 · Shift Left

| 项 | 本仓现有证据 | 实际缺口 | owner | 复跑或判据 | 状态 |
|---|---|---|---|---|---|
| 机器检查的形式化证明 | `to-pages-tlc.yml` 用固定版本的 TLC 检查 statechart | 只覆盖 to-pages；Skill 仓本身没有适合证明的状态不变量 | to-pages | 该 workflow | 按适用范围已有；其他部分不适用 |
| 自动故障注入（植入的缺陷必须被杀死） | inoculate 回放用“逐个还原致错变化”做正反样本；[缺口用例](gaps/RESULTS.md) W1 让 Agent 自己写检查，再用 3 个同类缺陷和 1 个等价重写判定；门禁与评测工具做过变异测试 | 本仓没有 mutation 门禁；W1 的检查器在看到结果后修正过一个设计错误的缺陷版 | inoculate / verify | `python3 evals/lauren-stack/gaps/test_gaps.py` | 已测：两组 6/6 都拦下全部缺陷并放行等价重写，没测到 Skill 的作用 |
| 确定性模拟回放 | 无 | 本仓没有并发代码；C 用例两组都提出强制交错复现 | verify | methods C | 不适用（本仓）；方法选择已测未改 |
| 同条件 ABBA 性能门禁与硬件计数器 | to-pages-markdown 用三组轮换取中位数，只记录、不设阈值 | 本仓没有性能目标，也没有需要保护的性能承诺；main 上 perf-analysis 盲测为零提升 | verify | methods P | **不适用**：加硬件计数器门禁只会是形式；等项目定下性能目标再补 |
| 精确候选、fail-closed、三系统合入门禁 | `check_skills.py --base` 要求证据行绑定当前树 digest，并从 `blind_grade.py` 产物重算 adopt（对照、评分员数、每组 3 次、无退化），判据须已在 base；手填 PASS 在旧门禁放行，现在被拒（32 项测试，关键检查都做过变异测试）。grade.py、run_natural.py 的校验见 [消融 RESULTS](ablation/RESULTS.md) | main 没有保护（`protected: false`，无 ruleset），直推可绕过门禁，最近 12 个 main 提交有 11 个查不到 PR；Skill 脚本会装到用户机器上运行，跨系统检查适用：新增 `skills-portability.yml`，在 ubuntu、macOS、Windows 上跑运行时脚本测试（远端结果待推送后确认）；门禁识别不了伪造的产物；grade.py 的产物不能直接作为 proof | `.github/check_skills.py`、`skills-check.yml` | 用新门禁回放 `bc17c17..18d0809`，两个 Skill 改动都报错 | PR 上已实施；**对 main 不强制**，等分支保护 |

能否选对方法：P、C、F、G 四个用例，经 Codex 两轮盲评，current 与 none 都全部通过，所有对照判对。current 只有 F 加载了 Skill。在这些题目上，Skill 没有可测的提升，也就没有理由补规则。

## 图 9 · Your Setup

| 项 | 本仓现有证据 | 实际缺口 | owner | 复跑或判据 | 状态 |
|---|---|---|---|---|---|
| 1 短 Skill，项目知识放项目权威文件 | AGENTS.md 中的 Authority；Skill 不承载私有知识 | 重复规则见图 7 第 1 行 | AGENTS.md | check_skills 静态检查 | 部分已实施 |
| 2 构建与评审分离：独立模型、只有真实复现才阻断、1–2 轮 | AGENTS.md Review gate；main 上的 code-review Skill | 无 | AGENTS.md / code-review | [评审记录](review/) | 已实施：Codex 独立评审两轮；到 `3399bb9` 共 8 个阻断项和 5 个边界，均已复现并修复；对 `e2f8812`、`e7c6a33` 另评两轮，10 条复现并修复，核对轮 NO-BLOCK，新提 5 条中 4 条复现并修复、1 条不成立 |
| 3 单一合入机制、精确 SHA、fail-closed | PR + Actions，[#265](https://github.com/feng-y/skill/pull/265) 上 `052dc97` 实跑通过；workflow 改为所有 PR 和 main push 都触发 | 可以直推 main，push 检查只能事后报错；没有 merge queue 或 bisect | 仓库 owner（分支保护） | skills-check.yml | **未达成**：需要 owner 开启分支保护 |
| 4 每次 Skill 修改都要回测，删除零收益规则 | 结构化证据门禁；消融工具；Skill 加载以调用成功返回为准 | 清单行指向的结果文件，仍要评审核对 | check_skills + eval | 见上 | 已实施；这次的删减候选测得 inconclusive，所以不删 |

## 未闭环的历史项

[LEDGER](../feedback/LEDGER.md) 中 F7–F15 仍为 open，本次没有关闭。session-status 的 Claude 路径和自然触发仍未验证（见 [RESULTS](../session-status/RESULTS.md)）。
