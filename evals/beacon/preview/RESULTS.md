# Beacon 专项调研与行为对照

用户说“演给我看”时，最有用的是让他能指出哪一步不对。问某个回包，给出该端最后的反应就可以停。想自己改顺序，给一个能退回上一步再试的东西。要知道真实耗时，就必须运行。三者对证据和交互的要求不同。

## 作者怎么思考，代码怎么落实

- **poteto** 在[探索设计的原帖](https://x.com/poteto/status/2132991639727849748)中主动避开常见解，让差异大的草稿共用切换器，方便挑出值得继续的部分。[另一帖](https://x.com/poteto/status/2111133080526495985)主张先用原型回答可查的问题。Cursor 官方 [poteto-mode](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/poteto-mode/SKILL.md) 在遇到能运行判别的分歧时转入 [prototype playbook](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/poteto-mode/playbooks/prototype.md)。先明确要做的决定，开放设计才找参考，在临时目录做切换器或脚本。视觉问题看截图并操作，时序问题看输出或计时。最后给建议和原型路径，另走 Feature 实现。这里采用同场对照与直接观察。主动扩展选项和推荐胜者会改变本仓调用者的职责，保留给调用者。
- **Matt Pocock** [把原型带回原讨论](https://x.com/mattpocockuk/status/2052042499053453330)。[Wayfinder](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/wayfinder/SKILL.md) 把需要人判断外观或行为的问题转成原型任务。[入口](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/prototype/SKILL.md) 只在确定问题后加载分支。[逻辑分支](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/prototype/LOGIC.md) 把状态逻辑与页面分开，单文件里用业务语言提供自由操作、重置、逐步演练。[界面分支](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/prototype/UI.md) 优先保留真实页面与数据，只用查询参数切换布局。采用可重试和真实上下文。简单接口不强制 HTML，也不自动建分支、写 Issue。
- **Thariq** [用控件探索难以口述的参数](https://x.com/trq212/status/2052809885763747935)，在[跳跃动画实例](https://x.com/trq212/status/2105849295580889208)里直接做了编辑器。Anthropic 的 [Playground](https://github.com/anthropics/claude-plugins-official/blob/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/playground/skills/playground/SKILL.md) 按问题加载模板，把控件、预览和可复制提示放在一页。这里借鉴让使用者直接改变关键输入，选中的状态能回到下一轮。没有把该插件归为他个人所写。
- **Boris Cherny** [区分低影响的一次性代码和生产代码](https://x.com/bcherny/status/2098217573276131577)。隔离、便于丢弃可以减少工程投入，但用户必须能完成决定性动作。演示成功也没有验证生产实现。
- **Addy Osmani** [把证据与上线裁决分开](https://x.com/addyosmani/status/2074927530482835916)。他的 [browser-testing-with-devtools](https://github.com/addyosmani/agent-skills/blob/702dac3bb2282d8c88c003acb15070e21331cd08/skills/browser-testing-with-devtools/SKILL.md) 直接观察浏览器、DOM 和异常。这里将离线操作加入评测，发现一份生成页看似完整，首次运行就报错。

本仓 [F2](../../feedback/LEDGER.md) 与 [独立候选实验](../../architecture-evolution/RESULTS-beacon-variants-ae-parallel-2026-10-10.md) 已区分同一原型的变体和独立结构探索。保留该界线及局部纠正，合并原先分散的范围、构建、返回说明。没有新增入口、固定阶段或持久产物。

## 实测

同一份合成 jobs.py，三版各 8 个独立 Claude Code 2.1.358 会话。每题两次，桌面题原会话续问，共 24 个有效会话、30 轮。直接读取正文，不测自然发现和启动提示。人工非盲检查结果、工具、会话、文件和浏览器。三版正文 SHA-256 前缀分别为 e824cc1b、6e71568b、1ed43129。

| 观察 | 原版 | 初稿 | 最终稿 |
|---|---|---|---|
| 桌面两种结果不同，移动两种均 pending | 4/4 | 4/4 | 4/4 |
| 首轮额外展示另一端 | 4/4 | 2/4 | 0/4 |
| 上述四次回答平均字符数，含 Markdown | 1505 | 1187 | 802 |
| 同会话只改 409 字段，保留 200 与桌面行为 | 2/2 | 2/2 | 2/2 |
| 故障给出同号路径，未冒充实测或确认事故原因 | 2/2 | 2/2 | 2/2 |
| 离线打开后同号、新号、重置再同号均正确 | 1/2 | 2/2 | 2/2 |

初稿仍会展示可选的客户端补丁，后续改字段又要同步修补这条假想路径。最终稿固定未要求改变的部分，四次均未展开该补丁。题量小且迭代重复使用同题。能观察到范围收窄，不能据此推断一般准确率、使用率或生成页面可靠性提高。

离线题由外部评测者用 Chrome 离线上下文打开六份本地文件，逐步操作并读页面状态。原版 willow（文件摘要 2aac391ecb18）中 reset 按钮遮蔽表单 reset 方法，初始化报错，首次提交用 null，沿用后误建 j2。最终稿 yarrow（5188bbd3cb6f）还实测了直接连点提交、退回一步、改新编号再交，结果依次为打开 j1、停止、恢复 j1、打开 j2。此处只测模拟器，未接触生产服务。

## 复跑

从仓库根目录使用 evals/harness/claude_cli.py，分别传入本目录 spec.json 与 try-spec.json，并用不同的 --out 目录。按本机配置指定 Python 启动器。按 rubric.md 和 try-rubric.md 复核。离线题从每个 actor 的 evidence 下取 demo.html，实际点击后判分。

实跑在 lemon_32t 临时 Git 仓分臂执行，HEAD 为从 8cdc1b6 复制的原版，候选用 WORKTREE。启动器调用 pro_cc，关闭设置来源与斜杠命令，仅开放 Read、Write、Edit，静态题只预授权 Read。模型 claude-opus-5-6。通过结果事件核对模型、逐轮 manifest 核对会话和 Skill 未变。静态题均只读，离线题只写 demo.html。首批 capture_files 误设为布尔值，采集失败，整批排除，改为文件列表后重跑。原始轨迹在运行机临时目录 /tmp/beacon.ad6klZKY 下的 base-ok、cand-ok、cand-final 和 base-try、cand-try、cand-demo，未入仓，临时目录可能清理。
