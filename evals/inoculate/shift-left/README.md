# Shift Left · 把失败变成机械防线

依据用户提供的 Lauren Tan Shift Left 图：同一类错误不应依赖人再次发现。这里不是新 Skill、全仓默认扫描、测试数目标或新的 runtime。现有 Inoculate 负责实际防线；Verify 独立核验工程承诺，Eval 测代理行为，Perf Demon 负责可信测量，Lander 只合入同候选 SHA 的已验收提交。选择项目已有检查；不照搬本仓玩具模型、阈值或平台矩阵。

## 按错误机制选择防线

| 失败机制 | 可执行防线 | 最低证据 | 不足时 |
|---|---|---|---|
| 数学、状态边界 | 类型/静态不变量；逻辑复杂时 machine-checked proof 或有限状态穷举 | 写出不变量、假设、边界；故障模型出现反例，合法模型通过；报告覆盖范围 | 有限模型只证明声明的有限范围，不证明真实实现或无界性质。需要实际实现和模型的对应关系 |
| 弱测试、修复后仍复发 | 在隔离副本做 mutation/fault injection：原故障、同类变体、等价合法实现 | 未修故障在原防线漏过，候选因同一不变量拒绝；合法样本通过；无法运行仍留在历史分母 | 区分等价变体、不可运行、未命中路径、存活变体。关键故障仍存活不能报完成 |
| 竞态、重试、幂等 | deterministic seeded simulation / replay；必要时可控 scheduler | 明确调度/时间/随机性假设，指定 seed 和事件轨迹；旧故障可重现，候选同 seed 通过，检查进度与副作用计数 | 真实操作系统调度或内存模型不在模拟范围时，补真实运行；种子覆盖不等于穷尽 |
| 速度或内存回归 | 同环境同输入，ABBA 交错测基线/候选，独立计数和正确性校验，尽量独立测量时延与内存 | 原始样本、误差或噪声和实际完成量；合格/故障对照；用项目已批准的阈值 | 采样不足、测量污染、错误或零工作均不能证明收益；阈值不得从候选结果事后选取 |
| broken main、silent skips | 项目 CI fail-closed，必须检查真实工作量；平台 required checks / merge protection 同一 SHA | normal、missing、skipped、stale SHA、failed、zero-work 都实际演练；读回平台 required checks 和候选检查回执 | 本地模拟不能证明平台拒绝，未执行的平台不能报通过；Lander 不以本地绿灯替代真实门禁 |

在项目中依次做：复现同类历史故障 → 选最便宜的结构或检查 → 让项目检查真实执行 → 用原故障、同类变体、正常输入复跑 → Verify 独立取证 → 向 Lander 提交与 SHA 绑定的证据。只在该失败机制出现时采用对应防线，不规定五类全部必跑，不改变权限或项目合入规则。若方案要求实时业务指标，则执行该项目的实际使用路径，不以本示例代替。

参考实现：现有 [Inoculate](../../../skills/inoculate/SKILL.md) 与 [历史回放](../RESULTS.md)；[TLA+ TLC](https://lamport.azurewebsites.net/tla/tools.html) 的有限模型检查；[Stryker mutant states](https://stryker-mutator.io/docs/mutation-testing-elements/mutant-states-and-metrics/)；[FoundationDB testing](https://apple.github.io/foundationdb/testing.html) 的 deterministic simulation；[GitHub required status checks](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/troubleshooting-required-status-checks)。本示例没有引入这些外部依赖，也不声称实现它们的所有能力。

## 复跑

从仓库根目录运行 `python3 evals/inoculate/shift-left/check.py`。不联网、不写项目数据，只运行独立内存模型和 toy benchmark。脚本成功必须执行五类实际检查与各自负例；任一预期故障没有被对应不变量拒绝，则脚本退出非零。示例不是通用测试框架。原始记录见 [RESULTS.json](RESULTS.json)。

- 状态模型：两个任务、6 个可达状态；验证守恒、非负、终态结果；不证明无界、无公平性假设下的最终进度。
- Mutation：0..40 合法输入、等价实现；2 个具体边界变体均被 kill，不是未知历史事故预防率。
- 并发：3 次同一 ID 的交付，固定 64 seed，每个种子确定性重跑；stale check-and-mark 的负例打印 seed/轨迹。没有真实多线程测试。
- ABBA：同一个本地 Python 解释器，16 个样本/arm；另测 traced allocation peak 4 次/arm；每次 20,000 逻辑工作项、精确输出。拒绝已知的额外/零工作、显著内存增长与每个 B 样本都超过所有 A 样本四倍的强延迟负例。这个四倍边界只针对已知强负例，不作为产品候选采用阈值。正常 A/B 是完全相同的实现，时间比不代表优化收益。真实数据和置信区间按项目另做。
- 平台门禁：三种名字的合成收据，不代表任何 OS 已经实际执行；缺失、失败、跳过、旧 SHA、零工作、重复收据以及没有配置任何检查均拒绝。真实 workflow 只运行其配置平台，branch protection 需另外读回实际配置。

## 验收边界

这证明了五种小型机械检测的正反控制已运行，不能推出 Skill 已让模型选择得更好。现有仓库的 `check_skills.py` 仍是实际 Skill 采纳门禁。若后续变化 runtime，必须使用单独锁定判据的真实行为对照，不将本文件或脚本 PASS 冒充行为 adopt。
