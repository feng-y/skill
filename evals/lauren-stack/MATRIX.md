# Lauren 图 7–9 · 实施与验收矩阵（2026-12-29）

来源是 [原帖](https://x.com/poteto/status/2137749795133354178) 第 7、8、9 张图的原文。范围只限本仓，不涉及执行平台、全局安装或 GitHub 设置。状态分为：**已实施**（有本地检查，且有修复前失败、修复后通过的证据）、**已测未改**（证据显示不需要改，或改了也测不出收益）、**缺口**、**未完成**（证据缺失，不得宣称通过）、**不适用**。

## 图 7 · Skills Stack

| 项 | 本仓现有证据 | 实际缺口 | owner | 复跑或判据 | 状态 |
|---|---|---|---|---|---|
| 短判断文件，机械规则放代码 | 11 个 SKILL.md，决策类约 1–2k 字；V3 [RESULTS](../decision-loop-v3/RESULTS.md) | 已有规则的机械执行原先没有 CI；"已有规则未执行"一句重复 9 处 | AGENTS.md / `.github/check_skills.py` | `python3 .github/check_skills.py` | 入口表、链接、结构化证据门禁已实施；重复规则的删减**未完成**，condensed 候选被门禁挡住（见下） |
| Design Principles：取舍、默认、硬不变量 | V3 D、W 用例；消融 18/18 自然加载 | 区分力未测出，用例存在天花板效应 | design-principles | [ablation](ablation/RESULTS.md) | **未完成**（盲评缺失） |
| Project Goals：优先级、验证门槛 | V3 G 用例，一轮一组 | 没有真实项目的目标回测 | project-goals | V3 `cases.json` G | 缺口（这次没有新测） |
| Empirical Research：一手来源、可证伪原型 | V3 R、U、U2 | 自然发现率只有 3 次 smoke | empirical-research | V3 `route-fix-cases.json` | 缺口（这次没有新测） |
| Code Review：真实缺陷审计，最多 1–2 轮 | main `5c8d2d9` 新增 [code-review](../../skills/code-review/SKILL.md)，盲测 [RESULTS](../code-review/RESULTS.md) 在清单中为 adopt/pass/complete（评分员 Sonnet + Fable，每组 3 次） | 只用单一被测模型；项目 REVIEW.md 与它的配合未测 | code-review | evals/code-review | 已实施（他人完成）；本分支原先写的"不新增"已作废 |
| Perf Analysis：实时计数器、交错 ABBA | Verify 已覆盖同口径基线、计时范围、完成量和错误；P 用例中 none 和 current 都发现顺序效应并要求 ABBA | P 用例 current 没有加载 Verify；硬件计数器没有 fixture | verify | methods P | 不新增入口：main 上 [perf-analysis 盲测](../perf-analysis/RESULTS.md) 结论为 reject、零提升（清单 reject/fail/complete，其中 nodoc 正控设计有误）；本分支 P 用例的观察方向一致，但未经盲评 |
| Create Skill：盲评 A/B、消融删减 | eval / inoculate / AGENTS；本次新增多组 runner、消融生成器、盲评与对照 | 盲评被拒、评分员身份不纯 | eval + AGENTS | ablation 复跑命令 | 工具已实施；结论**未完成** |
| 图 6 Prioritization | project-goals 与 empirical-research 的取舍判断 | 没有专门测量 | project-goals | — | 缺口 |

## 图 8 · Shift Left

| 项 | 本仓现有证据 | 实际缺口 | owner | 复跑或判据 | 状态 |
|---|---|---|---|---|---|
| 机器检查的形式化证明 | `to-pages-tlc.yml` 用固定版本的 TLC 检查 statechart | 只覆盖 to-pages；Skill 仓本身没有适合证明的状态不变量 | to-pages | 该 workflow | 按适用范围已有；其他部分不适用 |
| 自动故障注入（植入的缺陷必须被杀死） | inoculate 回放用"逐个还原致错变化"做正反样本；`test_check_skills.py` 有 10 个正反例 | 本仓没有 mutation 门禁；F 用例两组都提出了 mutation | inoculate / verify | `python3 .github/test_check_skills.py` | 检查器自身已实施；方法选择**已测未改**（作者本人观察） |
| 确定性模拟回放 | 无 | 本仓没有并发代码；C 用例两组都提出强制交错复现 | verify | methods C | 不适用（本仓）；方法选择已测未改 |
| 同条件 ABBA 性能门禁 | to-pages-markdown 用三组轮换取中位数 | Skill 仓没有性能路径 | verify | methods P | 不适用（本仓）；方法选择已测未改 |
| 精确候选、fail-closed 合入门禁 | `check_skills.py --base` 要求 [skill-evidence.jsonl](../skill-evidence.jsonl) 中有一行绑定当前树 digest，且 adopt/pass/complete；自报 PASS 的正文、digest 对得上但盲评 invalid、正控失败、清单格式错误都判失败（12 个正反例）。把这次 condensed 候选真实提交到临时 worktree 后，7 个 Skill 全部被挡；run_natural 区分 commit-bound 与有未提交改动的树（4 个 toy 反例）；arms.py 匹配不上就失败；grade.py 遇到评分员身份不符、verdict 不完整、键或类型不对、对照判错，整个用例判无效（3 个测试，含 8 种无效模式；3 个变异全部被抓到） | 远端是否为必需检查没有核实（查询分支保护返回 403） | `.github/workflows/skills-check.yml` | 回放 1f074ec 报 5 项失败，当前分支通过 | 本地已实施；远端**未核实**，没有改设置 |

能否选对方法：P、C、F、G 四个用例，current 与 none 都选对了方法，这是作者本人的观察。current 只有 F 加载了 Skill。所以在这些 fixture 上，Skill 带来的提升没有测到，也没有理由为此补规则。

## 图 9 · Your Setup

| 项 | 本仓现有证据 | 实际缺口 | owner | 复跑或判据 | 状态 |
|---|---|---|---|---|---|
| 1 短 Skill，项目知识放项目权威文件 | AGENTS.md 中的 Authority；Skill 不承载私有知识 | 重复规则见图 7 第 1 行 | AGENTS.md | check_skills 静态检查 | 部分已实施 |
| 2 构建与评审分离：独立模型、只有真实复现才阻断、1–2 轮 | 这次之前只在全局原则里写了"必要时独立复核" | 没有仓库级要求 | AGENTS.md Review gate | 每个 PR 一次独立复核 | 规则与 code-review Skill 已在 main；本分支 `f5b093d..ab1e67d` 的独立复核**未完成** |
| 3 单一合入机制、精确 SHA、fail-closed | 已有 PR + Actions；本次新增 skills-check | 本仓没有 merge queue 或 bisect；没有改保护设置的授权 | 现有 PR/CI | skills-check.yml | 本地已实施；远端未核实 |
| 4 每次 Skill 修改都要回测，删除零收益规则 | 结构化证据门禁；消融工具；Skill 加载以调用成功返回为准（5 个协议正反例，回放 26 个真实 actor 结果不变） | 清单那一行之后的结果文件，仍要评审核对；零收益删除未完成 | check_skills + eval | 见上 | 门禁已实施；删除**未完成** |

## 未闭环的历史项

[LEDGER](../feedback/LEDGER.md) 中 F7–F15 仍为 open，本次没有关闭。session-status 的 Claude 路径和自然触发仍未验证（见 [RESULTS](../session-status/RESULTS.md)）。
