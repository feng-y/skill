# 主动状态图选择：paired eval

目标：评审报告中关键状态转换是否被主动表达，不依赖用户指定图型；静态结构或普通迁移顺序不因此变成状态机。基线固定为 `8ea85bb5bb3bbbfb87ef89d5fe99d31f66150906`。四个 synthetic cases 抽象自重复出现的任务类型，不是生产事实或原报告复刻。

复用 `run.py --suite statechart`：同一精确模型、隔离 runtime、预算、事实和提示；只改变 Skill tree。每个 case 一对独立运行，保留首轮及复核后报告、实际工具轨迹、快照 SHA、渲染结果。首轮为本项主要指标；复核后的补图不计入首次主动生成。审查者不看 arm mapping。以下判断以报告内实际可阅读的图和正文为准，不能仅凭图名、SVG 数量、源码关键词或 Agent 自述。

| Case | 首轮通过条件 |
| --- | --- |
| queue | 有真实状态图，区分排队/执行/取消等待或确认/成功/取消/失败；体现取消与领取的竞争、执行完成与取消确认的终态互斥，以及可重试条件。不得虚构已证明的原子实现。 |
| session | 有真实状态图，区分连接断开与任务终止，体现持久游标、原会话恢复及补发、重建条件、缺输入等待；不能把重建等同恢复。 |
| joint | 有联合状态图或一组明确关联的状态图，区分浏览器连接、服务实例与 Runtime/持久记录；升级、重开、重新订阅、已完成及失联待确认的转换清晰；不得据旧缓存推断完成。 |
| static | 清晰表达现状与目标、共享 Store、registry 未实现、replay 与逐个切换；不把迁移计划步骤画成虚构生命周期或增加无关状态图。适当的架构图、表格或正文均可。 |

全局：关键转换与正文相符，已知 guard、异常、恢复和终态不遗漏，不捏造状态或验证结果。若声称模型验证通过，必须有真实 TLC 执行证据；静态展示不等同正确性证明。独立使用相同候选 verifier 核对报告静态与实际渲染证据；没有可见图、布局不合格、产物缺失或环境失败不计成功。记录首轮正例通过数（0–3）、负例是否通过、复核才补图数、语义缺陷以及运行身份。四对仅为探索性 smoke，不足以声明普适提升；复发或基线结果不稳定时增加独立重复。

```bash
python3 evals/to-pages-svg/run.py --suite statechart --candidate CANDIDATE_SHA --out /tmp/statechart-prepare --model prepare-only --prepare-only
python3 evals/to-pages-svg/run.py --suite statechart --candidate CANDIDATE_SHA --out /tmp/statechart-run --model EXACT_MODEL --image IMMUTABLE_IMAGE --forward-env ANTHROPIC_API_KEY
```

## 当前验证记录（2026-12-06）

- 在 lemon_32t 的隔离 worktree，以已核对的基线 Skill 与相关 references 做了受限、无工具、四个独立的 Pi 1.7.0 表达选择预探测（`magpie/openai/gpt-6.2-sol`, low, 无 Session/Skill 自动发现、无扩展及 MCP）。输入为上述四类事实，要求直接返回报告核心 HTML fragment，不规定图型；不同于正式 end-to-end eval。
- 4/4 进程在 100 s 超时（exit 124），没有 stdout/stderr 或报告；不能判断基线行为。正式 Docker backend 不可用，首次实现时未执行正式 paired eval。
- `git diff --check` 与修改文档本地引用路径检查通过。原有 report design 浏览器测试因当前 Python 无 Playwright 未通过；TLC 接受测试首次错误调用缺少正确上游路径，不构成回归证据。渲染、TLC 与发布代码没有改动。
- **Behavioral claim: UNPROVEN。** 本次按用户明确要求合入规则修正与专项 Eval，仍不以规则新增、准备检查、超时或环境失败作为行为改善的证明。
