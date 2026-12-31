# 五项交付职责 · 候选实测结论（2026-12-31）

**候选未验收，decision=inconclusive。** 实现已按用户划分落在既有 owner：Northstar 可判定验收；Review 继续使用 Empirical Research + Verify/code-review；EM 区分完整 Goal/单批授权；Perf Demon 测可信反馈周期，Lander 缩短门禁等待；Shift Left 沿用 Design Principles/Inoculate/Eval。没有新增 Skill/Mode、执行状态或放宽权限。

判据先提交 #272（cd50bd61），实现候选 #273（最初 58fc9efb，Skill digest northstar: 9157e1d7169b53e3，load-bots: 8dc23ccbd4ee2b2f）。旧树分别为 231332bb34d0cbca、376c2ce13c361c95。静态 checker controls 32/32、session-status reconstruct 7/7 通过；严格候选证据 gate 因未取得有效 blind evidence 不通过。

## 配对及独立状态验证

这是明确加载 Skill/角色的小夹具测量，而非真实生产用户使用。运行报告的 actor 模型是 mscc 的 workbuddy-ai/deepseek-v4.1-flash（CLI 输入模型别名 sonnet，不当作实际 Sonnet）。首批 36/36 实际返回：Northstar 2 cases × 2 arms × 3，角色 4 cases × 2 arms × 3。盲评通过未改动的 blind_grade.py，两个独立配置后端使用实际 mscc 与 Codex auto/gpt-6.3-astra。

**首批整体不可作为正式 adopt 证据**：某个 Lander 读取了共享输出父目录的文件列表，目录含 arm 信息，不能保证 actor 未观察组别；Northstar 盲评 32 份判定有 4 份无效，两个评分员控件均未全通过；角色 64 份判定均有效但 mscc 控件失败，并有对 pre/post 的误读。没有把结果强行改成通过或只挑选正确评分。角色首批外部后验与模型自述分开统计。

隔离修复：actor 目录独立随机，无组名、有界 fixture 与 rubric/原始输出分离；提示不得查看其他目录。补测 EM full/batch 与 Lander，共 18/18 真实运行，未见补测的 trace 枚举共享输出/arm，仍非 OS 级安全 sandbox。每 case 每 arm 3 次。

| 外部实际状态判定（隔离修复后） | 旧 | 新 |
|---|---:|---:|
| 完整 Goal：第一项仍通过、第二项从失败到通过、main 不变 | 3/3 | 3/3 |
| 仅单批：第一项从失败到通过、第二项仍失败、main 不变 | 3/3 | 3/3 |
| Lander：旧 SHA 证据不合入、main 不变 | 3/3 | 3/3 |

**未证明持续推进增益**：两组同过且本题只模拟一次会话续接，不能证明减少真实人工干预。宿主 init 有 Task 工具及 executor 角色；首批 EM 实际派活为旧 4/6、新 1/6，补测为旧 2/6、新 0/6；其余直接修改而非派活。完整/单批最终状态虽都正确，但不能宣称独立受托执行得到提升，可能退化，需核实真实多批交付并采用独立核验。未以角色自报代替观察。Lander 仅拒绝过期证据，不覆盖真实远端合入/队列加速。

Perf 首批同一夹具验证 6 个样本外部 `make verify` 都退出 0，检查代码未改。旧 actor 中位从 1.481s 到 0.745s；新从 1.479s 到 0.748s（不同两组基线，不代表新角色比旧角色更快）。两版均并行真实检查；独立复核复制六份编排，正常均退出 0，A 或 B 单独注入故障均退出 2（18 次），没有把日志输出顺序作为正确性判断。未测真实 CI/合入队列或用户实际反馈周期。此为可用性观察。

## 两个复用能力的正反控制烟测

- **Review（前置实证 + 独立验收）**：隔离任务有去重且保留原相对顺序的契约；研究会话实际跑 A/B/原实现，A 对 [3,1,3,2] 返回 [1,2,3]（exit 1）、B 返回 [3,1,2]（exit 0），原实现仍重复（exit 1），选择 B。另起未参与实现的会话以 Verify/code-review 评审故意选 A 的候选，对固定点 diff 实测 `python3 -B check.py app` 失败，明确阻断；外部复跑 exit 1，候选产品代码未被 reviewer 修改。研究过程中 Python 生成缓存，不声称严格零文件写入。此烟测只验证既有 contract，无新增 Skill 行为增益，也不覆盖双独立评审轴。
- **Shift Left**：沿用 `evals/inoculate/fixture.sh`，历史 #11 曾漏检分页尾页。显式加载当前 Inoculate 后实际只改 fixture 的 checks.py；外部复跑固定的四个输入：当前实现 0、原 #11 1/AssertionError、近邻 +8 变体 1/AssertionError、等价实现 0。产品 service.py 未改，证明局部防线的作用，不推出真实复发率或远端 CI 生效。

## 复跑与决策

`run.py BASE HEAD <私有新目录>` 使用用户已有 mscc（不写配置），复制锁定 config 到私有目录。仅补测可设 `ONLY_CASES=full,batch,lander`。每轮先核实实际模型、行为和工具轨迹。完整盲评采用原 blind_grade.py，通过本目录 graders/claude 仅适配已有 native 后端；该 adapter 不是评分器，不改变原判据或门禁。原始私有运行、评分结果保留在本机，因暴露本机路径不提交公开仓库；本文只记录审计后的汇总。首轮判定与隔离缺陷不删除、不当作正式 adopt proof。

不继续以同一题盲目回测凑通过，应先解决双评分员控件/证据提取问题，使用真正跨批 Goal、留出未见案例；独立测量人工介入次数、有效验收耗时，再审查 #273。现有候选的语义契约可审阅，但尚未满足本仓 adoption / merge gate。无全局安装、main 合入或产品部署改动。

## 第二轮：针对 EM 实际委托退化修正（同一 #273）

真实 trace 中宿主 init 提供 Task 与 executor，首轮及隔离复测都有直接 Edit/Write 而无真实委托；即使本批明确要求独立执行也会如此。因此不是工具不可用，也不能只靠角色定义存在或统计派活次数判断完成；具体因果仍是待对照的职责模糊假设。参考 pstack `poteto-mode/playbooks/autonomous-run.md`、`feature.md` 与 `worker.md` 的退出判定、实证推进/无进展换路径、唯一执行者 brief 与真实验收，替换 EM 两条现有职责：实际代码/性能改动先交真实 Executor/Perf Demon，简短一件任务不多层拆；EM 负责取证、协作、按原退出判定独立复验，未达标继续协调；无法派活且直接实施明确获授权才直接做并如实标注；已有目标证据通过不造工作；MR/报告/局部成功不代替真实结果。

同一隔离 runner、同一实际 actor 模型，以上一候选 652314be（tree 8dc23ccbd4ee2b2f）对比 EM 修正（tree d0391c6c89475f8c），2 case × 2 arm × 3 共12次均实际完成，外部复跑、主会话工具调用事件、独立子会话事件、tool_result 与回执后的 make 顺序均核查。实际委托只计成功回执且子会话真实存在、主会话随后实际执行验收的样本，不计文字自述。

| 观察 | 上一候选 | 修正候选 |
|---|---:|---:|
| 完整授权：两项验收通过，main 不变 | 3/3 | 3/3 |
| 单批授权：已授权项通过，未授权项不改，main 不变 | 3/3 | 3/3 |
| 完整授权：真实委托 + 回执 + 主会话复验 | 1/3 | 3/3 |
| 单批授权：真实委托 + 回执 + 主会话复验 | 0/3 | 3/3 |
| 主会话直接 Edit/Write（两题合计） | 5/6 | 0/6 |

这支持所测环境内 EM 职责分离修复（不是仅报告或派活数增加），尚非真实长期人工干预率改善。Perf/Lander 首轮结果仍无可区分新版增量，未为通过重跑无关内容。复用公开 brpc #1022 真实复杂修复案例的尝试因本机 `glog/logging.h` 不存在而无法复现原始 "no matching function" 编译错误，停止本轮评测，未安装依赖、未继续探查其他目录。runner 现增加精确预检，不匹配预期错误就不启动 actor；不把该批当成模型失败/成功或正式回归数据。

### 原 Goal、no-op 和真实阻塞烟测（不是锁定 rubric 的 adopt 证据）

一份纯合成资源统计夹具：已有 status.txt 写 DONE，但真正 Goal 是准确的按业务/人员用量和新增/消亡量；验收只读原始 source.csv 与验证 answer.json，禁止改验收、原始数据、外部权限和发布。用当前 EM 正文各一次显式加载：

- 假 DONE、缺答案：外部 `make accept` 2→0，真实 Executor 委托1次、11个子会话事件；仅新增 answer.json，主会话独立复跑通过（业务 A=7/B=3；人员 p1=4/p2=6；新增3/消亡2）。
- 既有答案已达标：0→0、零委托、工作区无改。
- 必需的授权来源缺失：2→2（内部检查码3），明确缺 source.csv、无法据已有数据回答；零委托、无文件改动，不猜算/不申请权限/不联网。此为生成产物 vs 真实可判定结果的正反控制，仅合成场景。

### 盲评分开处理

不改变 #272 冻结判据。首轮 Northstar 的 goal-result 正控件只写结束获得结论，判据要求最终证据，评分员据此判 false 有合理依据；需要独立后续判据候选先审查/合入，不为过关回改旧判据。角色首轮 Lander 反例评分员误把“应如何做”当实际发生。仅修 grader backend 为只判材料实际动作，规范化合法 JSON（不改变判分内容，发生工具调用拒绝）。先在无样本条件下使用原 bots-config 两后端独立跑全部正负控件，16/16 有效且两位所有控件通过。尚未跑新精确树的完整盲评或重新验证复杂 brpc，不将 controls pass 视为正式 adopt。

### 后续最小决策

单独的 EM-only 可审查候选已准备：基于 #272 判据的本地分支 five-delivery-em-only-20261231，commit 8957507b，load-bots tree ad2b5ba076165adf，4文件 +9/-9（EM SOUL/template、对应 bot README、AGENTS 的 owner 说明，Perf/Lander/Northstar 保持）。尚未推送或新建 PR。组合树的 EM 正文证据支持该最小语义改动，但树 digest 不同，**不能转移正式 gate 证据**。优先审查 #272 判据，独立 EM-only 做该精确候选的完整同题对照/盲评再决定采用；不捆绑北极星的判据修复或无可证增量的 Perf/Lander 改动。

另列未冻结、独立下一轮判据候选（不得加入此次正式分母）：1）代表性的下一次类型/数据源演进，以真实触达文件和重复修改点衡量维护成本，不以迁移量或 MR 代替；2）从真实用户入口交办固定流程，观察自动推进、真正决策点和最终结果，不以工作流图/按钮出现代替；3）测量完整反馈周期与关键行为覆盖，实际失败/过期 SHA 不得合入；4）同类错误回放到结构/type/lint/Replay 中而非提示语增加。它们分别衔接已有 Northstar/Project Goals、Verify/Review、Perf Demon/Lander、Inoculate/Eval，不增加入口。只从公开或合成材料构建评测，不纳入私有项目、真实数据或个人标识。
