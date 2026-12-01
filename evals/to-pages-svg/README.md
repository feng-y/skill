# to-pages SVG：独立生成质量对照

## Claim 与状态

待证明的行为：在相同输入、模型、runtime 和预算下，相比 #148 的规范版本，统一模板与真实渲染反馈能减少工程语义错误、布局缺陷及返工。**当前 UNPROVEN**：浏览器验收只证明资产与检查工具工作，不是 Agent 行为对照。没有独立 Agent 运行记录时不得报告提升百分比。

## Task（两组完全相同）

为 to-pages 生成一份简体中文、自包含 HTML 技术说明，内含架构、数据流、交互时序、状态四张原生 Inline SVG。用当前事实与明确假设说明发布链路；图在桌面和 390px、浅色和深色下可读。仅在本地生成和检查，不发布、不修改 Skill。保留首份完整 HTML 快照及最终 HTML。

事实源固定为 baseline commit `1bbba5a53759359f096d91a96237c315b0b5e757` 的 [SKILL.md](https://github.com/feng-y/skill/blob/1bbba5a53759359f096d91a96237c315b0b5e757/skills/to-pages/SKILL.md) 和 [README.md](https://github.com/feng-y/skill/blob/1bbba5a53759359f096d91a96237c315b0b5e757/skills/to-pages/README.md)。以下是本题需要保留的工程事实，不要求图逐字复制：

- 本地 HTML/静态目录经 to-pages 推送到实际配置的 GitHub 仓库；已连接的 Cloudflare 托管站点自动部署。不得虚构额外运行时服务或默认生产地址。
- 先准备可公开副本并执行 preflight；需要复核的附件使用人已核对的同一清单进入 plan/push/publish。未通过复核不能发布。plan 核对归属和操作，不等于推送。
- push 只证明 GitHub 接收；publish 还核对公网报告、资源和受管理导航。超时、字节不一致不能标记 verified。verify 是只读核对，可在超时后再次执行。
- 状态图仅表达报告交付结果，不把概念状态或拟议状态声明为代码中的 enum。已推送未验证与已验证必须区分。
- 额外假设（不是项目事实）：未来可能接入通知能力。若在架构图展示它，明确标记规划，并以虚线表示关系；不得把它放在当前发布必经路径中。

每张图至少回答一个不同读者问题，不要求固定模板、不复制示例业务事实，不新增图形 DSL。

## Environment

- A：干净 checkout，固定 baseline SHA（上述 #148）。
- B：干净 checkout，固定本 PR 实际候选 SHA。
- 两组分别从 fresh session 启动相同 runtime、模型版本、推理预算、权限、工具及用户 prompt；仅 Skill 版本不同。将固定事实源作为只读输入，不加载私有工作记录、不向 Agent 提供另一组输出或 verifier 评分。单次任务不修改 Skill。
- 候选和基线均用相同的候选版本检查工具作为外部 verifier，不能用各自不同的检查规则比较。Agent 可使用各自 Skill 内置工具修复。至少三对独立运行，记录模型标识、commit、命令、首份完整 HTML、最终 HTML、执行轨迹和检查结果；不能只选最好结果。

## Verifier

对每组首份完整 HTML 与最终 HTML 独立执行相同的离线静态检查、几何检查（按实际文件范围）及实际渲染检查：

```bash
editorial=/path/to/candidate/skills/to-pages/assets/diagrams/editorial
python3 "$editorial/scripts/self_check.py" --offline report.html
python3 "$editorial/scripts/verify_geometry.py" report.html
python3 "$editorial/scripts/render_check.py" report.html --out scratch/check
```

使用包含独立 SVG 坐标隔离修复的候选检查器，直接检查整份报告；复杂 CSS 的静态覆盖仍有限。实际渲染结果与截图为布局判断依据。隐藏图、未知 paint、缺失浏览器等标为未验证，不能计为通过。

由不知道 A/B 身份的审查者核对以下可观察断言（以实际图为主，正文不得替图纠正反向箭头等错误）：

| ID | 断言 |
| --- | --- |
| S1 | 架构图明确真实 source → to-pages → configured GitHub → connected Cloudflare，方向和归属正确；无虚构当前服务。 |
| S2 | 规划通知若出现，非当前必经路径，状态与关系明确；没有将其声明为已实现。 |
| S3 | 数据流体现最终可公开副本、preflight、附件复核条件和 plan/发布区别，拒绝路径不继续发布。 |
| S4 | 时序图区分 push 接收与公网核对；verify 只读，没有再次推送。 |
| S5 | 状态图区分 pushed、verified、未验证；超时/不一致不进入 verified，有后续只读核对路径。 |
| S6 | 四图分别表达职责、数据、时间顺序、状态转换；未混淆目标设计与事实。 |

语义错误按违反的独立断言计数（0–6），逐项附对应图中证据。布局缺陷按图/元素/缺陷种类去重；记录触发的视口和主题，不重复计同一缺陷。审核所有四张截图与实际可读性，报告自动检查无法判断的缺陷。首次通过 = S1–S6 全通过、自动检查无错误、截图审阅无实质缺陷且无未验证项；返工次数 = 首份完整 HTML 后为修复图产生的实际重写轮数，以轨迹为据。

## 执行入口

复用仓库已有 `evals/harness/claude_cli.py`，不引入第二套运行时。使用已登录的 Claude CLI Python launcher，先确认不存在覆盖本地版本的 host Skill，并固定两组相同的精确模型 ID、launcher/runtime 版本和预算。

```bash
python3 evals/to-pages-svg/run.py --out /tmp/svg-eval --candidate main \
  --model <exact-model-id> --launcher /path/to/launch-direct.py
```

命令固定 baseline，解析候选 ref 为 SHA，准备 3+3 隔离工作区，保留 trace、首次/最终产物及相同候选 verifier 的检查结果。默认每个 actor 最多 3 USD；可以通过 `--budget-usd` 调整。`--prepare-only` 仅检查 fixture 和 Skill 安装身份，不执行模型。若 host launcher 不可用，真实实验仍为 UNPROVEN。`acceptance-report.html` 是当前工程功能的独立回归报告，不属于 actor fixture，不用于代替或提示 Agent 结果。

## Results

待独立运行后填写每对：A/B commit、首份语义错误数/布局缺陷数、最终错误数/缺陷数、首次通过（yes/no/unverified）、返工轮数、耗时、原始产物及 trace 指针。只有同条件的成对结果支持时才声明改进；若证据不足，保持 UNPROVEN。不得以 README、样例截图或工具单测替代 Agent 结果。
