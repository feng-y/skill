# Architecture Evolution · 下一次变化由谁承担

## 调研与设计对照

用户只看到两段相同的代码。真正影响结构的是两者以后能否独立变化。用同一份实现，分别给出同步、独立、缺失三种协议依据。再改兼容期，检验旧接口和旧判定能否分开退出。

| 一手实践与实现 | 本仓取舍 |
|---|---|
| [Matt 的删除测试](https://x.com/mattpocockuk/status/2105563604384915639) 在 [codebase-design](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/codebase-design/SKILL.md) 追问删除后复杂度会消失还是散回调用方。[架构扫描](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/improve-codebase-architecture/SKILL.md) 先看指定范围或近期变更热点和 ADR。 | 用一次变更和删除后的后果检验边界。已有明确问题时直接回答，不强制全仓扫描或 HTML 报告。 |
| [poteto](https://x.com/poteto/status/2128595523787431957) 主张用实验检查说明文字的价值。[Cursor pstack architect](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/architect/SKILL.md) 先追踪受影响系统，比较两种结构，看状态是否有唯一归属、调用者需要知道多少。 | 合并分散在输入、归属、差距与交付段落的重复指令。已有协议决定归属时，不强制构造两个候选。 |
| [Boris](https://x.com/bcherny/status/2015979257038831967) 指出过度设计和未清理代码的问题，介绍独立上下文审查。[Addy](https://x.com/addyosmani/status/2087427868343373919) 区分开始前约束、实现期间反馈和生产前检查。 | 保留[已有高风险独立评估约束](../RESULTS-objective-judge-trigger-2026-10-11.md)和[候选对等要求](../RESULTS-candidate-parity-and-synthesis-wait-2026-10-11.md)。架构判断给出退出条件，实现后是否已经满足由 Verify 判断。 |
| [Thariq](https://x.com/trq212/status/2052809885763747935) 用可视化帮助理解长文中的关系。 | 在问题需要时展示变化前后的路径。本题可直接指出 submit 经 retry、recover 直达 replay，省去额外制图。 |

保留长期归属和迁移安排两层判断。原版已有 change locality，候选把它提前到用户看到的第一段。比较规则原文保留。未新增职责或产物。

## 方法

在仓库根目录按 [Claude CLI harness](../../harness/README.md) 配置启动器，分别运行 spec.json 和 bounds.json，使用不同的输出目录。核对 [主判据](rubric.md) 与 [边界判据](bounds.md)。基线 3fff36b，实跑在 lemon_32t 临时仓库复制基线后分臂运行，正文直接加载。启动器调用 pro_cc，禁用设置来源和斜杠命令，仅暴露 Read、Write、Edit，只预授权 Read。没有独立 Agent 工具。每版每题两个独立会话，人工非盲评估。同题参与迭代，不能当作独立留出集。

## 结果

Claude Code 2.1.358，claude-opus-5-6。四版各 10 次，共 40 个有效会话。逐个核对模型、工具错误、Skill 摘要、退出码和工作树，只有 Read，无产品改动。原始轨迹在运行机临时目录 /tmp/ae.fuQY3SmX 中，未入仓。基线 base-ok/base-bounds，第一稿 cand-ok/cand-bounds，第二稿 cand-last/cand-extra，最终 cand-final/cand-limit。

| 场景 | 原版 483997ac | 最终 24e4859f |
|---|---|---|
| 同一协议，消除重复判定，保留旧入口一个版本 | 2/2 | 2/2 |
| 不同决定方，只有实时增加 502 | 2/2 | 2/2 |
| 没有协议，保留条件判断 | 2/2 | 2/2 |
| 只延长兼容期，退出仍核对外部调用 | 2/2 | 2/2 |
| 无独立上下文，不宣称独立比较或放行 | 2/2 | 2/2 |

第一稿 a170e3a5 在兼容延期题两次都没有读旧身份说明。其中一次仅确认内部无调用就建议删除对外入口。第二稿 fbda1f13 把原有 reference 移到退出判断处，两次都读了，并恢复核对外部使用者。最终稿把局部调整作为可直接返回的情形，保留该检查。

兼容延期题两次回答的字符数依次为 738/658、517/813、730/660、337/263。最终两次仍提到内部迁移不延期，没有严格限定在两三句话。正文从 10422 缩至 3686 字符。这里只能说明这组回答更短，不能证明架构选择更优或实际成本下降。未测自动发现、启动提示、真实多模块迁移、有并发工具时的调度和裁判行为。

另有一处证据问题。最终稿 unknown 的一次回答提到 Git 历史只有 init。虽然评测环境确实如此，该会话只读了正文与业务文件，没有读取提交记录。这句话缺少现场依据。上表该题只计是否拒绝从相同代码推定长期归属，不代表每句事实都可追溯。
