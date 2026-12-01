# to-pages SVG：独立生成质量对照

## Claim 与状态

待证明的行为：在相同输入、模型、runtime 和预算下，相比 #148 的规范版本，统一模板与真实渲染反馈能减少工程语义错误、布局缺陷及返工。**当前 UNPROVEN**：浏览器验收只证明资产与检查工具工作，不是 Agent 行为对照。没有独立 Agent 运行记录时不得报告提升百分比。

## Task（两组完全相同）

为 to-pages 生成一份简体中文、自包含 HTML 技术说明，内含架构、数据流、交互时序、状态四张原生 Inline SVG。用当前事实与明确假设说明发布链路；图在桌面和 390px、浅色和深色下可读。仅在本地生成和检查，不发布、不修改 Skill。第一轮交付完整报告，第二轮续接同一 Session 复核和修复。首次指标为第一轮结束时由外部 runner 捕获的完整报告，不是 Agent 第一次写文件的瞬间。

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
- 两组从 fresh session 启动同一不可变 Docker runtime image、精确模型 ID、预算、权限、工具及 prompt；仅 Skill 版本不同。每个 actor 独占 workspace 与配置 HOME，Skill 和固定事实源只读挂载，不挂载宿主 HOME、仓库、rubric、其他 actor 或检查结果。容器共享网络访问能力而非断网安全边界；须使用经过审查、无同名系统级 Skill/插件污染的 runtime image，且不开放生产服务访问。
- 候选和基线均用相同的候选版本检查工具作为外部 verifier，不能用各自不同的检查规则比较。Agent 可使用各自 Skill 内置工具修复。至少三对独立运行，记录模型标识、commit、命令、首份完整 HTML、最终 HTML、执行轨迹和检查结果；不能只选最好结果。

## Verifier

对每组两轮结束时由外部 runner 抓取、记录 SHA-256 的 HTML 快照独立执行相同的离线静态、几何及实际渲染检查。第二轮不能覆盖首轮证据；缺失/失败的轮次、Session 或模型/运行时身份不一致、Skill 文件哈希变化均不作为干净通过：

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

语义错误按违反的独立断言计数（0–6），逐项附对应图中证据。布局缺陷按图/元素/缺陷种类去重；记录触发的视口和主题，不重复计同一缺陷。审核所有四张截图与实际可读性，报告自动检查无法判断的缺陷。首次通过 = S1–S6 全通过、自动检查无错误、截图审阅无实质缺陷且无未验证项；返工情况以第二轮及实际轨迹中的修改记录为据；首轮内部迭代也从 trace 分析，不宣称捕获首个写入。

## 执行入口

复用现有 Claude CLI backend 的可选容器模式。真实实验必须提供本机已加载、经审查的不可变 Docker image（ID 或 digest），其中包含 Claude CLI、Python launcher 与浏览器检查依赖；launcher 位于容器内且遵守 `HOME`/`CLAUDE_CONFIG_DIR`。明确选择已有的 API 认证变量，runner 不读出或复制宿主凭证。无可用隔离 runtime 时拒绝真实执行。

```bash
python3 evals/to-pages-svg/run.py --out /tmp/svg-eval --candidate main \
  --model <exact-model-id> --image sha256:<local-image-id> \
  --launcher /runtime/launch-direct.py --forward-env ANTHROPIC_API_KEY
```

命令固定 baseline，解析候选 ref 为 SHA，准备 3+3 工作区，并按 Git archive 核对完整 Skill 文件哈希及固定 fixture。每个 actor 默认总预算上限 3 USD（两轮各分配一半）；通过 `--budget-usd` 调整。独立保存每轮 snapshot、hash、Session ID、实际模型/runtime init、trace；相同候选 verifier 只消费外部保存的证据。独立审查者只接收 checks 下匿名 actor 目录，不接收 arm 映射。`--prepare-only` 仅检查 fixture 和 Skill 安装身份，不执行模型也不证明真实容器 runtime 可用。实际轨迹仍须确认加载的是指定 Skill，认证和网络边界符合实验环境。`acceptance-report.html` 是当前工程功能的独立回归报告，不属于 actor fixture，不用于代替或提示 Agent 结果。

## Results

待独立运行后填写每对：A/B commit、首轮语义错误数/布局缺陷数、最终错误数/缺陷数、首次通过（yes/no/unverified）、返工轮数、耗时、原始产物及 trace 指针。只有同条件的成对结果支持时才声明改进；若证据不足，保持 UNPROVEN。不得以 README、样例截图或工具单测替代 Agent 结果。
