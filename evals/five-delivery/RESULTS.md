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
