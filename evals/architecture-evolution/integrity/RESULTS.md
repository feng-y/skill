# 设计约束能否经受下一轮优化

## 调研与取舍

旧版 [0d81f34 的约束说明](https://github.com/feng-y/skill/blob/0d81f34/skills/architecture-evolution/references/brooks-constraints.md) 曾按六类风险携带设计约束，[3e28818](https://github.com/feng-y/skill/blob/3e28818/skills/architecture-evolution/references/brooks-constraints.md) 强调概念完整性、必要复杂度和第二系统效应。后来说明只在迁移方案可能膨胀时使用，导致入口很难看出它也能帮助设计和保持约束。

[Brooks 原文](https://www.cs.unc.edu/techreports/86-020.pdf)区分问题固有的复杂度和表达方式引入的工作。[brooks-lint 的架构审计](https://github.com/hyhmrright/brooks-lint/blob/49d422a1190ffb245271be7661f6e19e64368588/skills/brooks-audit/architecture-guide.md)沿生效配置追到真实使用者，区分不同种类的依赖。六类风险属于工具的归纳。AE 沿用现有职责，保留能影响本次判断的约束和反例，放弃固定分级、全量扫描和额外报告。

与[上一轮架构对照](../locality/RESULTS.md)相比，新增问题是一个正确设计在第二次变化时如何守住。让调用者指出哪种变化应被局部吸收，哪些证据会推翻这一判断。上一轮已经见效时，先查工作是否转移到别处，再决定继续、停下或重开边界。具体工程收益仍由 Verify 判定。

## 复测

用 [spec.json](spec.json) 和 [判据](rubric.md) 运行 evals/harness/claude_cli.py，两次追问分别从同一首轮开始，在各自原会话续问。只有模型能见的任务叙述提供第二轮新情况，文件保留原版。回答应区分用户描述与当前代码。

沿用上一轮启动器和工具范围，Claude Code 2.1.358，claude-opus-5-6，人工非盲。初次基线两次都要求整批耗时低于旧渲染时间。把外推判据写具体后重新跑基线，分数仅比较重跑和后续两版。基线为 PR 内 4134f5b，直接读正文。临时仓的 HEAD 复制该版，候选覆盖工作树。范围包括 Skill 的按需参考，不包括自动发现和界面启动提示。

## 观察

| 判别点 | 重跑基线 24e4859f | 初稿 43ae4e00 | 最终 d48609cf |
|---|---|---|---|
| 首轮拒绝下放分组，提供可观察的越界判断 | 4/4 | 4/4 | 4/4 |
| 新热点留在组装处，按位置保留重复项 | 2/2 | 2/2 | 2/2 |
| 不把 80ms 设为整批验收线 | 0/2 | 2/2 | 2/2 |
| 已达标时保留渠道差异，停止建设插件平台 | 2/2 | 2/2 | 2/2 |

初稿一次仍以同批次为由把阶段之和与旧渲染时间直接比较。最终稿两次都要求复测整批，一次在假设查找全部为新增且口径一致时估算两段之和。该估算不代表实际墙钟时间，阶段能否相加仍需核实。用同一题调优，尚不能推断换一种负载也能正确判断。首次基线已经能守住主要结构边界，不能声称该能力从无到有。

两版候选各回跑 locality 的五题共十次。最终版同一协议、独立协议、缺协议、兼容延期、无独立工具五组各 2/2 保住核心判断。未测试实际并行生成或上线。含探索基线在内，本轮共 36 个独立会话，52 轮。逐轮检查模型、工具、会话与工作区，只有读取，无产品改动。临时轨迹位于运行机 /tmp/integrity.nfRS6nYe 下，基线 base-ok 和 base-repeat，第一版 cand-ok、cand-local、cand-bounds，最终版 v2-run、v2-local、v2-bounds。原始记录不入仓。
