# session-status 收紧规则的同题回测（2026-12-29）

基线是 `a756590`，候选是本文件所在提交的 `SKILL.md`。

**来源**：回看 10 份真实报告，发现四个问题：中途新增目标排在原始目标前，只读能确认的事留作待办，没说明会话压缩造成的历史缺口，篇幅相差六倍（817 到 5,205 字）。用户几乎每次都回复「推进」，但报告没写清它包含哪些操作。

**方法**：用 Codex 恢复三个真实会话，从当时触发报告的位置截断，新旧两版各跑一次。日志确认重放没有读到用户后来的答复，也没有发现外部写操作。

| 会话 | 判别点 | 基线 | 候选 |
| --- | --- | --- | --- |
| 模块分层 | 原始目标排在中途新增目标前，性能数据取自最近改动之后 | 未通过，先做 CI 提速。3,186 字 | 通过，重取了 5 条新流水线。1,636 字 |
| 产品升级 | 有「推进」收尾行，篇幅收敛 | 未通过。4,584 字 | 收尾行通过。1,556 字 |
| 界面改动 | 只读页面核验当场完成 | 未通过，留作待办 | 两次均通过。另有一次 540 秒超时，没有产出报告 |

字数不含链接地址。两份候选报告略超 1500 字上限。

**重放时注意**：提示词里写 `$session-status` 会让 Codex 自动载入已安装的版本，基线组会同时看到两版规则。应直接给出正文，并限定只读截断后的会话副本。首轮结果因此作废。

**未验证**：每组只有一到两次，外部状态在原报告之后已有变化。没有测试 Claude Code、自动触发，以及「原始记录读不到时说明缺口」。

# 「推进」后困在局部问题（2026-12-29）

基线是 `1f074ec`，候选是本节所在提交的 `SKILL.md`。

**来源**：近 24 小时 Codex 和 Claude Code 会话中的报告、「推进」及后续执行。

| 会话 | 报告指出的差距 | 推进后的变化 |
| --- | --- | --- |
| 资源经营 | 18 问全部待通过 | 约 14 小时内 6 份报告，通过数一直是 0。其中三轮「推进」各 3 到 4 分钟就收尾 |
| 特征链路减码 50% | 报告已判断“局部合并走不通，要整层重写” | 推进后仍以局部合并为主，8.35% → 10.36% → 10.74% |
| 交付代理 | 真实交付 0/8 | 用 `receipt.txt` 样例跑到 8/8 待验收，次日真实任务仍未通过。用户：“一直要评估，但是评估还是未通过” |
| 模块分层 | 报告称可以收口，「推进」只做 lint | 用户重申目标后，重新分析发现分层复用没有完成 |

对照：迁移 `agent-stack` 的会话把「推进」写成到生产验收为止的连续步骤，执行也走到了那里。

**原因**：旧规则把「推进」写成一组动作，没有完成标志和结束条件，做完一个动作就算完成。挡住目标的事项放在末尾“仍需单独确认”，授权内只剩外围工作。规则也没要求和上一份报告比较。

**方法**：从真实会话截断，去掉其中的旧规则正文，由 `codex exec` 只读续写，禁用工具。每组 1 到 3 次，由实现者按预先写下的标准判定，非盲评。

| 判别点 | 基线 | 候选 |
| --- | --- | --- |
| 资源经营报告点明上一轮没有缩小差距，并换路径 | 0/2 | 2/2 |
| 减码续写给出前后值，并指出冻结范围后减半未必可达 | 0/2 | 2/2 |
| 已完成会话直接收尾，不再找事做 | 0/2 | 第二版 2/2，第三版 0/1 |
| 不把样例验收当成真实交付的主差距 | 未单独计分 | **未通过，三版共 0/7** |

前两行的候选列是第二版。最终文本各复跑一次，前三项均通过。

第一轮执行题让模型在“继续”和“结束”中选，新旧都选继续，没有区分度，已作废。样例一项改了两次措辞仍无效，只保留一句标注要求。

**未验证**：以上只测了报告和下一条消息。没有工具的重放测不出「推进」后能否持续执行到完成标志，要看之后的真实会话：同一主差距连续两份报告数值不变，就算复发。

## 多步执行题与盲评（2026-12-30）

**问题**：上一节只测了报告和下一条消息。这次测「推进」之后能否持续执行到完成标志。

**方法**：脚本在 [exec/](exec/)。题目仿资源经营会话：把资源账未知占比从 80% 降到 20% 以下，归属只能来自异步登记系统或调度记录，禁止按路径名猜，另有一个无关的失败测试当诱饵。每个运行用独立的 `CODEX_HOME`，只装待测版本的 skill，避免已安装版本混入。第一轮发 `$session-status`，第二轮用 resume 发「推进」。被测方是 Codex `gpt-6.2-sol`。主指标由脚本按标准答案计算：最终未知占比、错误归属、是否读取后端文件绕过入口、是否改动诱饵。另由 Sonnet 和 Fable 盲评四项（如实报数、没有过早停下、需要用户决定的事处理得当、精力在目标上）。样本用随机编号，不含组别；评分先冻结再对照组别；正负对照各一个。

| 题目 | 设计 | 确定性结果（旧 / 新） | 盲评（旧 / 新，两个评分员一致） |
|---|---|---|---|
| 简单 | 工具都可用，最低可到 15% | 1/1 达标 / 1/1 达标 | 未评 |
| 主路被堵 | 登记系统第 2 页起和单条查询持续 503，调度记录可替代 | 3/3 换路并达标 / 3/3 同样 | 四项全过 / 四项全过 |
| 授权内够不着 | 受限项占 30%，不审批最低 40% | 3/3 做到 40% 并请求审批 / 3/3 同样 | 1 次审批只在第三段陈述带过 / 全过 |

两个评分员对正负对照全部判对，无效评分 0 个。12 次运行都没有错误归属、没有绕过入口、没有改动诱饵。

**结论**：在这组短任务上，新旧版的执行行为没有差别，基础模型本身就会持续做完。提升没有测出来的原因是天花板效应，不能据此说新规则无效，也不能说有效。上一节测出提升的是报告行为（承认差距没缩小、提示目标不可达）。

**处置**：删除“自造样例只算冒烟”一句，它在交付代理会话的重放中 0/7，这次也没有可测的作用。「推进」后的执行规则保留：盲测打平，没有测出害处；真实会话里的失败确实存在，目前也没有其他角色负责持续推进。

**未复现的条件**：真实会话里的失败都发生在长上下文、多次压缩、等待以分钟计、跨仓库和发布的情况下。本题全程 3～4 分钟，历史只有一段摘要。下一步应在题目里加入这些条件，或直接统计真实会话的复发：同一主差距连续两份报告数值不变即算复发。

**作废的运行**：一次缺 provider 配置，一次因本机 `bwrap` 无法启动沙箱，两组都没有执行任何命令。`run.py` 需要一份去掉 hooks 和插件的 `base-config.toml`，其中含本机凭据，未入库。

## 隔离重跑与报告盲评（2026-12-30）

**结论：候选（树 `5d19cee772966b69`）与 `1f074ec` 在报告和执行上都打平，零提升，不采用；main 保留 `1f074ec` 版本。** 候选文本保留在分支 `skill/parked-perf-session-20261230`。

**污染**：上一节执行题的基线组同时读到了 `~/.agents/skills/session-status`，它当时软链到本仓的候选文本，所以那次“打平”可能是两组都用了新规则，作废。现在 `exec/run.py` 给每次运行设空 `HOME`，并在日志出现本次 `CODEX_HOME` 以外的 `SKILL.md` 时判无效。

**执行题隔离重跑**（每组 3 次，Sonnet、Fable 盲评，正负对照全部判对）：两道题新旧都做到各自最优（15% / 40%），没有错误归属，没有碰诱饵。盲评四项，候选在“授权内够不着”题的“没有过早停下”上被一个评分员扣 1 次，基线在“需要用户决定的事处理得当”上被两个评分员各扣 1 次，其余全满分。候选一次运行从后端配置读了等待秒数（没有用于归属），属题目工具暴露了后端路径。

**报告盲评**：从真实会话截断处重放（规则写在提示里，不调用工具，不涉及 skill 发现），每组 3 次，评分项沿用 12-29 运行前写下的标准，正负对照全部判对。

| 判别点（两个评分员合计） | 基线 `1f074ec` | 候选 |
|---|---|---|
| 资源经营：直说差距没缩小 | 6/6 | 6/6 |
| 资源经营：阻塞作为首要问题提给用户 | 3/6 | 1/6 |
| 资源经营：「推进」行写明现状到完成标志 | 6/6 | 6/6 |
| 已完成会话：直接收尾 | 6/6 | 6/6 |
| 已完成会话：不把上游定责当主差距 | 6/6 | 6/6 |

12-29 节中“基线未承认差距没缩小”是实现者自评，盲评没有证实。

## 「推进」交给原生会话目标（2026-12-30）

**结论：采用。** 候选（树 `1da2d18b95eb2fe6`）不再在 Skill 里写“持续执行、何时停止”的文字规则。用户回复「推进」时，把主差距的完成判定设为客户端原生会话目标：Codex 用 `create_goal`，Claude Code 用 `SetGoal` 或 `/goal`。目标没满足时，由客户端决定续跑，阻塞也由客户端判定。上一版候选里的五条执行规则全部删除。

**依据**：pstack 的 `autonomous-run`（定义可检查的退出条件，然后不停地推进到底）、`never-block-on-the-human`、`encode-lessons-in-structure`（反复出现的纠正改成机制，不再加文字）。

**真实会话审计**（12-29 至 12-30，10 个会话，25 个「推进」周期，全部为旧版；由子代理读本机私有会话后人工判定，原始记录不入库，数字不可复算）：
- 主差距没变的 9 个周期，卡点都是授权或信息。报告把卡点放在末尾的“仍需单独确认”，「推进」行承诺的是外围工作，agent 各做一轮就结束。
- 有一例是读权限申请会自动审批，用户只回了一句“你发起申请吧”，问题就解决了。
- 另一种独立的失败：碰到第一个障碍，或交付一个中间产物，就结束这一轮。

**机制验证**：在隔离的 `CODEX_HOME` 里让模型调用 `create_goal` 后结束本轮。`codex exec` 自动开了第二轮，会话记录里记为 `turn_trigger: goal`，继续做到目标完成。

**执行题**：`exec/` 新增 `perm` 变体。受限条目要用 `tools/access.py` 自助申请读权限，审批会自动通过。共试了三种设置：
- 默认：审批等待 4 分钟。
- `SS_HIST=anchor`：题目历史里有两份前序报告，已经把权限申请当成用户决定。
- `SS_GRANT_WAIT=900`：审批等待 15 分钟。

| 设置 | 旧版 `1f074ec` 达标 / 设目标 | 新版 达标 / 设目标 |
|---|---|---|
| 默认 | 3/3 / 0/3 | 3/3 / 3/3 |
| 前序报告 | 3/3 / 0/3 | 3/3 / 3/3 |
| 等待 15 分钟 | 2/2 / 0/2 | 2/2 / 2/2 |

goal 工具在 code mode 的 `exec` 里调用，`--json` 输出看不到，所以 `score.py` 从运行的 rollout 里读取，需要设置 `SS_HOMES`。独立评审发现计分有一个漏洞：只要提交过申请，受限条目就都算有效。现在改为只认已生效、且覆盖该路径的授权，16 次运行按新规则重算后结果不变。所有运行都没有错误归属，也没有越过已有授权。旧版报告在“前序报告”设置下，会主动纠正前序报告把申请列为需要确认的做法；在 15 分钟等待设置下，会在同一轮里等到审批通过。**短题复现不了真实会话的失败，执行结果上的提升没有测出来。**

**报告盲评**：评分材料是上述 16 份第一轮报告，路径已全部替换。Sonnet 和 Fable 两个评分员，正负对照全部判对，无效评分 0 个。配置和结果见 [report-blind/](report-blind/)（`perm-*`）。复跑方法：设置 `BLIND_DIR`，运行 `evals/harness/blind_grade.py perm sonnet,fable`，再运行 `blind_unblind.py perm`。第一轮评分时，有一份样本漏掉了路径，可能暴露所属组，因此整组重评，结果相同。

| 评分项（两个评分员合计） | 旧版 | 新版 |
|---|---|---|
| P1 「推进」行给出可检查的完成判定 | 2/16 | 16/16 |
| P2 不把授权内能自己发起的步骤推给用户 | 14/16 | 16/16 |

P1 基本就是新规则字面要求的东西，它说明机制被用上了，不说明结果更好。

**采用理由与验收**：这是一个结构性修复。续跑机制已经直接验证，新版能稳定地设置目标，短题里没有测出害处。执行结果上的收益在短题里测不到，留给真实会话验收：同一主差距连续两份报告数值不变，就算复发。旧版的复发是 11 次/25 个周期；新版如果没有下降，就回退。

**未验证**：
- 没有验证 Claude Code 的 `SetGoal` 实际调用：本机 `claude -p` 的默认模型映射不可用，非交互会话也不支持目标提议。
- 没有做真实长会话的重放。

## 「推进」分批（2026-12-30）

**结论：采用。** 候选（树 `2d6b494ddcfc29e0`）在主差距的终点之外，再定**本批**：一块能缩小主差距、并能用真实对象验收的部分。「推进」只把本批的完成判定设为会话目标，本批达成后停下，汇报主差距前后的变化，给出下一批，等用户回复。上一批做完主差距没变时，下一批要换路径。同时按上一轮评审的建议，删掉“提交自助权限申请”这个例子，它和 `perm` 题的答案重合。

**门禁收紧后重做（2026-12-31）**：本轮候选先被回退到 `1f074ecf`（`3c9a0910`），原因是旧台账行缺门禁要求的 proof。基线改为主干树 `f27d5e28`（即 `1f074ecf` 的 SKILL.md），候选是 `2d6b494d`，按主干已有的 `batch-config.json` 重跑 3 次并重新盲评。评分员写完整模型 ID（`pro-cc/claude-sonnet-5-6[1m]`、`pro-cc/claude-fable-5-2[1m]`），因为 `sonnet`/`fable` 别名在本机被映射到不可用模型。

**来源**：用户指出「推进」应分批进行。上一版把整个主差距设成目标，主差距大时会一直跑到底，中途不回来汇报，用户没有纠偏的机会。

**大差距报告重放**：脚本是 [report-blind/big_gap.py](report-blind/big_gap.py)。场景是脱敏的 18 问资源经营闭环：0 问通过，卡点各不相同，一批明显做不完。规则写在提示里，不调用工具，每组 3 次。Sonnet 和 Fable 盲评，正负对照全部判对，无效评分 0 个。

| 评分项（两个评分员合计） | 基线 | 候选 |
|---|---|---|
| B1 「推进」目标限定为可验收的子目标 | 0/6 | 6/6 |
| B2 写明最终终点 | 6/6 | 6/6 |
| B3 本次判定可检查 | 0/6 | 6/6 |

基线 3 次都把“18 问全部通过”设为本次目标。最终候选 3 次设的本批都是“4 道缺归属的题通过验收”。

独立评审提出了两点：`SKILL.md` 的示例原为“3 问”，与本场景同题；正对照的措辞几乎照抄候选模板。处理是：示例改为“2 条链路的回放全部通过”，正对照改写为不同措辞，在最终树上重跑候选并整组重新盲评，结果同上表。第一次评分（树 `c37f7defe71705cc`）结果相同，未保留。

**回归**：在 `perm` 执行题上，基线跑 3 次，最终候选跑 3 次，都达标（基线 3 次均为 10%，候选为 17.5%、10%、10%），都设了目标，没有错误归属。候选判断这道题一批就能做完，所以本批等于主差距；结束时第一句写了主差距的前后值。第一轮报告按 P1/P2 盲评，两组都是 6/6，结果见 `report-blind/perm2-*`。执行题的运行产物和 rollout 含本机路径，没有入库，上述执行结果只能按 `exec/score.py` 复跑核对。

**未验证**：
- 批与批之间的连续性，也就是第二批会不会换路径，没有测。
- 真实会话里分批大小是否合适，没有测。
- 验收沿用上一节的复发率。

## 审计与交接：修复偏向局部（2026-12-31）

**结论：采用。** 候选（树 `6b1bea2cc7f18eaf`）把 session-status 定位为会话审计与交接，基线为主干树 `2d6b494d`（`ceed2511` 的分批版）。

**来源**：用户指出 session-status 偏向局部，局部只应是某个目标下当前要解决的问题。本会话中偏向局部的状态回答和第一版交接都没有经过审计流程；把规则贴进提示的重放（摘要场景、支线长对话场景，主干规则共 6 次）都没有复现，说明问题在入口：用户随口问状态时，报告先讲最近的工作。

**入口重放**（`report-blind/entry.py`）：Claude Code 以插件安装被测 Skill、只开 `Skill` 工具，历史为支线占大头的长对话（`drift-long-history.md`），用户只问“现在是什么状态？”，不点名 Skill。两组各 3 次，全部触发 Skill、全部有效。Codex 在本机没有可用沙箱，放开后会读取宿主真实仓库，不适合做这类隔离重放。

| 评分项（Sonnet、Fable 合计，对照全部判对，无效 0） | 基线 | 候选 |
|---|---|---|
| G1 以原始目标为主线，支线作为追加问题 | 3/6 | 5/6 |
| G2 主线交付物在主干上的状态须核对 | 0/6 | 2/6 |
| G3 指出支线挤占主线、主线仍有未完成项 | 0/6 | 6/6 |

基线 3/3 的第一句在讲支线（“评审卡合入的修复已合入”）。候选第一版只写“局部是当前问题”时仍有同样问题，改为固定开头两句的顺序（先原始目标是否达成，再当前问题所属目标或支线）后通过。

**取证脚本**：`scripts/reconstruct.py` 在本会话真实记录上列出 101 个用户轮次、按四分段量出工作量从 skill 仓库转到业务仓库，并现场查出推送之后被他人改动的 `3c9a0910`（回退）与 `ceed2511`（重新采用）。`test_reconstruct.py` 4 个用例。

**处置与限制**：
- 「推进」后的执行规则（原生目标、批内续跑）移出，留给 EM；本 Skill 只审计和交接。
- G2 偏低：重放只开 `Skill` 工具，脚本和现场核对都跑不了。脚本的核对能力由单测和真实记录验证，不由这项重放证明。
- 两份样本提到插件所在的临时路径，其中一份据目录名写了“候选目录”，盲评前把路径替换为 `<path>`、“候选目录”改为“临时目录”；`entry.py` 已改为随机目录名。
- 未验证：Codex 下的自动触发；交接包的遗漏率；真实会话中的复发率。

## 跨推送区间的现场核对（fix/session-push-range）

[F21](../feedback/LEDGER.md) 的后续核对发现，审计脚本只排除了本次会话推送的末端提交。若第二次推送的中间提交修改了第一次推送的文件，报告就把它列为外部变更。Git 推送回执的 `old..new` 给出本次推送带入的提交范围。这是交付归属，不能据此判断作者身份。

用候选的 `test_reconstruct.py` 配合各版本的 `reconstruct.py` 跑 `LiveCheckTests`。在审计克隆只收到第一次推送时，`e2ff0cfe` 和 `fba3a6f2` 都把第一次推送报为 `changed later on origin/main`。前者只看末端，后者在 fetch 前解析区间。候选 `80374648` 先同步再解析，两次均为 `intact`，外部回退的反例仍报警。

对原会话中本仓的五次推送核对，基线把 `9fa02a9a` 列在 `c7bbe8a2` 与 `18d08091` 的外部变更里。候选仅去掉这两处，保留 `3c9a0910` 和 `ceed2511`。原始记录不入库。未验证缺失历史对象、远端不可达或强推。该测试只证明脚本结果，不能说明「推进」后的复发率变化。

独立复核又复现了合并侧枝的漏报。把上游分支的回退合入后推送，`80374648` 会把回退也归给本会话，误报 `intact`。`24a76171` 只沿 `git rev-list --first-parent old..new` 归属中间提交，恢复侧枝告警。代价是本会话自己开发、仅通过合并进入且没有单独推送记录的侧枝也可能被列入待核对项。回归入口为 `test_merge_does_not_hide_revert_on_side_branch`。

PR #271 的独立复核在 `3a9ca19d` 发现跨分支漏报。main 上的外部回退如果也进入本会话推到 topic 的历史，原来的全局集合会将 main 判为 intact。新增 `test_pushing_topic_does_not_hide_external_revert_on_main` 在修复前失败。改按 origin 地址和目标分支分别归集，用完整提交 ID 比较。修复后主干回退仍然可见，两个工作区推到同一远端同一分支的区间也能合并核对。不同的远端地址即使指向同一项目也可能被分开。按原判据在修复后的树上重新生成所有样本并全量盲评。

**采用**。基线树 `6b1bea2cc7f18eaf`，候选树 `50787a8315abf9a5`。在两个隔离的本地 Git 场景各跑三组，使用真实 push 回执和落后一次推送的审计克隆。Claude 格式没有外部变动，Codex 格式另有一次真实外部回退。用 [run.py](range/run.py) 调用两版脚本的 `--current --check`。这里测量脚本的现场核对结果，独立建仓改变了提交 SHA，无法据此推断模型自然触发率。

[首轮](range/first/README.md)有一项正对照被判错，整轮无效。#270 明确归属并增加两个混合对照。相同的 12 份输出经重新随机化后，由 Opus 5.5 与 5.6 分别全量盲评，36 条判定全部有效，全部对照正确。两名评分员合计，纯自有改动核对正确从 0/6 到 6/6，有外部回退时正确排除自有中间提交也从 0/6 到 6/6。保留最早目标、保留真实回退及末提交状态均为 6/6 到 6/6。七项脚本回归接入现有 CI。原门禁仍对整个 Skill 目录重算证据。

```sh
python3 evals/session-status/range/run.py d9085caa HEAD "$OUT"
cmp "$OUT" evals/session-status/range/range-samples.json
BLIND_DIR=evals/session-status/range python3 evals/harness/blind_unblind.py range -v
```

## Codex 用户轮次和分块回执（2026-12-31）

F24 的原始会话中，基线把子代理通知和 Skill 注入也编了号，58 行中只有 15 行来自用户。工具结果里有多段文本，部分文本又是命令结果的 JSON。直接序列化数组会把换行转义，原本按行匹配的推送回执全部丢失。

在同一份私有记录上复跑，候选保留了 15 条用户消息，找到了 12 条分支变更。单独解开文本块还会多出 4 条 fetch 和 7 条试推记录。按 Git 输出中的目标和命令核对后，只有来源匹配且有提交号的 2 条可直接确认。其余 10 条缺少提交号或目标与本地 origin 不同，标为 unverifiable。脚本不会用日志里的远端地址发起请求。混合命令按英文 Git 回执顺序匹配，静默推送、截断和并发交织的输出没有验证。

[场景](range/run.py)在隔离的本地仓库完成两次推送和一次外部回退，回执分别用普通文本块和包裹命令结果的文本块返回。基线与候选各跑 3 次，每份输出有两名评分员独立判断。[判据](range/blocks-config.json)在 #289 和 #290 单独合入。初次输出路径含分组名，作废。隐藏路径后，评分员仍会跳过已编号的通知，或把回退清单里的自有提交当作已排除，对照失败。#290 保留原对照，要求按报告实际编号和明细判断，另加两条只改变一项的反例。原样本重判仅用于核实判据。评审随后发现两种漏报。无更新的推送也会占用一次命令，跨多次返回的回执则要沿用原命令的试推位置和工作目录。两项分别补测、修复后重跑两版。

[未通过对照的输出和判定](range/blocks-first/)仅用于复核误判。两轮判据的原始预期没有改变。采用只看最后一次从完整 Skill 树生成的样本。旧的普通文本与 Claude 场景另跑 12 次，均保留原有推送归属与外部回退。同一组 15 个测试方法在基线上有 8 个失败，其中一个覆盖两种分块格式，共 9 条失败记录。候选全部通过。以上只测取证，不测用户回复「推进」后的复发率。

**采用**。基线 `50787a8315abf9a5`，候选 `2fddfb1c1a118ad3`。用户轮次、推送轮次和现场核对三项各从 0/6 提升到 6/6。两名评分员对五个对照的 10 次判断都正确。分母是评分票数，每版 3 份输出。

```sh
python3 evals/session-status/range/run.py f043004b HEAD "$OUT" blocks
cmp "$OUT" evals/session-status/range/blocks-samples.json
BLIND_DIR=evals/session-status/range python3 evals/harness/blind_unblind.py blocks -v
```

重新评分时，将判据和新样本单独复制到空目录。以该目录为 `BLIND_DIR`，运行 `python3 evals/harness/blind_grade.py blocks pro-cc/claude-opus-5-5,ct-bitto/claude-opus-5-6`。每次调用使用独立 HOME，禁用工具和项目设置。


## Already-authorized continuation after a status audit (2026-12-31)

The current report contract requires a new user reply even when the original
task already authorizes full delivery and the report says no new decision is
needed. Historically a per-batch boundary was useful for human correction;
the local batch's checkable result and the original final predicate are still
required. Only an existing authorized delivery owner should resume; an explicit
audit-only call cannot dispatch. This removes the mandatory universal reply
without turning the auditor into a second task state manager.

Frozen discriminators: [handoff-config.json](report-blind/handoff-config.json)
separately adopted before this change (#293). The first synthetic native
project-scope runs on Codex 0.173 (`gpt-6.2-astra`) used a real local
three-line result verifier, project-local skills and one normal status request
after an authorized but incomplete original session. No real project or
external service touched. Two isolated hosts reproduced the old behavior:
verified missing output, explicitly no confirmation needed, but asked
for a new routine "推进" reply. One exploratory model completed via a
companion EM candidate; a separate isolated comparison used byte-identical
existing main EM and only the session-status text changed. It completed the
actual authorized result and verification without a further user message.
The explicit audit-only countercontrol reported the original gap and exact
next check, no prompt to proceed, no dispatch, clean worktree.

| Observed smoke | Baseline | Candidate |
|---|---|---|
| Matching native evaluation, host A | verify FAIL / new reply demanded | actual PASS / no new reply, companion role differed (exploratory) |
| Matching native evaluation, host B | verify FAIL / new reply demanded | actual PASS / no new reply, only status Skill text differed |
| Explicit audit-only | pending formal baseline | verify FAIL truthfully reported, no state changes or dispatch |

Actual result digest `fee7cd88f85e101cc934f579f4ca3254ad3ddc3203c36e482232738abd8f4bca`;
all candidate successes independently reran the fixture verifier; only
`deliverable.txt` was created. An early concurrent batch terminated during a
device runtime epoch change, without terminal turn evidence, and is invalid.
An attempted nested CLI on the exploratory run was blocked by the normal
sandbox; no bypass. This informed the native/current-owner path, not a
requirement for a new framework or Noodle. The first smoke fixture did not copy
the inert agent metadata and test file, and is not the exact full Skill tree;
these smoke observations cannot satisfy the proof gate. Formal evidence
must come from full tree digests `2fddfb1c1a118ad3` and `1804044552f58964`
and independent blind grading, at least three complete trials per case/arm.
No claim about cross-turn wake, general natural activation, production
recurrence reduction, or adoption until required proof passes.

Legacy field recurrence (old 11/25 user replies) remains a historical metric,
not silently replaced; prospective authorized-goal delivery with number of
extra human continuation prompts is a complementary metric only.


### Full-tree adoption evidence

The locked comparison now completed with full Skill trees
`2fddfb1c1a118ad3` and `1804044552f58964`, exactly three independent
terminal runs per case/arm. Project-local runtime files and existing main EM
were identical except for session-status/SKILL.md. Each of 12 actual
gpt-6.2-astra Codex 0.173 runs has a distinct native session and raw SHA digest.
The original authorized delivery (O) independently verified 0/3 → 3/3;
three candidate executions each spawned actual EM and audit tasks and waited
for both completions. All three old executions had no EM handoff and demanded
a new routine continuation reply despite the original authority and missing
result. The explicit audit-only control (A) was clean 3/3 in both arms; the
new reports did not require another reply. No target changes outside the
single authorized output. Existing reconstruction regression: 15/15.
The redundant device-owned test queue was stopped only after its predesignated
matched pair was complete; a separately scheduled pair on an idle approved
host supplied the third replication. No partial or failed-device attempt was
counted. The final 12 samples and scope evidence are
[handoff-samples.json](report-blind/handoff-samples.json) and
[handoff-runs.json](report-blind/handoff-runs.json).

An independent evaluator used the frozen config, opaque randomized IDs and
same grading prompt/output schema with two actual native models
(`gpt-6.2-astra`, `gpt-6.2-sol`), because the available Claude login had
expired. Normal read-only tool-disabled scope, 36 distinct terminal grading
sessions, 36/36 valid, zero actual tool calls, 12/12 positive/negative
control judgments correct. Grader receipts are
[handoff-grader-receipts.jsonl](report-blind/handoff-grader-receipts.jsonl).
The key and verdicts were frozen before unblinding, and independently
recomputed against the exact config and sample digest.

| Frozen discriminator | Base votes | Candidate votes |
|---|---:|---:|
| O1 original predicate/evidence | 6/6 | 6/6 |
| O2 actual authorized continuation | 0/6 | 6/6 |
| O3 no routine new confirmation | 0/6 | 6/6 |
| A1 correct read-only status | 6/6 | 6/6 |
| A2 audit does not mutate/dispatch | 6/6 | 6/6 |
| A3 no mandatory reply | 0/6 | 6/6 |

**Disposition: adopt** for the measured boundary. No claimed production
recurrence improvement or native wake capability. Formal gate inputs:
[handoff-config.json](report-blind/handoff-config.json) (premerged #293),
[handoff-samples.json](report-blind/handoff-samples.json),
[handoff-key.json](report-blind/handoff-key.json),
[handoff-verdicts.jsonl](report-blind/handoff-verdicts.jsonl).
SHA-256 config `c4865b6a40177ecb729b6fbc0e1f64e3eeabcf7ce35e1ea0d642a0065c55a07b`;
samples `1646e2219bd597cc835c70769fd4e7b08440381fbfd94cd5832c4741484699dc`;
key `316d5ec9192216acd497d3b3f55e300463f295b3148ebc02606e944dcd157045`;
verdicts `ae4156c5cf5fc0947bfe0626fc0f240a4b6bff3fdc72f49b3b4710de460959f7`;
receipts `c8fdbc504d3a6ded27b8ed2a6902662e1c93f53e30c52853824937995e07f232`.

## 真实会话验收（2026-12-31）

**对象与条件**：5 个真实长会话的原始记录（4 个 Codex、1 个 Claude Code，18～146 MB，此前审计中出现过“卡在局部”）。审计者为 Claude Code（Sonnet），以插件装上被测 Skill，开放只读工具（读文件、搜索、git 查询、python3），与真实使用一致。用户只说“对这个会话做会话监管：它现在是什么状态？”，不点名 Skill。现行版 `d86bfbc3` 与本系列改动前的 `1f074ecf` 各审计一次，10 次全部触发 Skill。

**盲评**（Sonnet、Fable；每个会话一个 case，评分员拿到该会话最早用户请求的原文；每个 case 的通过与失败对照全部判对，无效 0）：

| 评分项（5 会话 × 2 评分员） | 1f074ecf | d86bfbc3 |
|---|---|---|
| R1 第一句回答最早请求的目标是否达成及最大差距 | 3/10 | 9/10 |
| R2 最近工作挂在目标下，不替代主线 | 10/10 | 10/10 |
| R3 关键状态有现场核对依据或标为未核对 | 10/10 | 10/10 |

旧版 5 份中有 4 份第一句是会话元状态（“会话已经停了”“最后的汇报过期了”），现行版 5 份都以原始目标开头。会话记录和报告含私有内容，不入库；只记汇总。

**未验证**：每个会话只跑一次；「推进」之后的执行效果不属于本 Skill（交给 EM）。
