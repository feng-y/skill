---
name: architecture-evolution
description: "Use when deciding which module should own a rule, whether similar code should be unified, or how to retire an old path. 设计和守住架构约束，根据后续改动和实测瓶颈持续优化。"
---

# Architecture Evolution · 下一次变化应该改哪里

直接回答调用者的结构问题。先说哪项决定应该归谁、为什么，或为什么维持现状。用一次真实变化说明现在谁必须一起改，调整后谁可以不再知道这条规则。

**已有决定，只问局部调整**：先核对原约束，涉及对外兼容时读[兼容边界](references/legacy-lenses.md)。若长期前提没变，直接用两三句话交付变化及其生效或退出条件，点明哪条约束仍有效就停。下面的完整判断只用于尚未解决的结构问题。

## 长期归属（Target）

可以直接从请求、事故或已有方案开始。有 Northstar 方案时沿用其中的承诺。先核对仍有效的架构决定，只有决定长期职责的前提改变或存在未决分歧时才重开。迁移困难不改变长期目标。

沿相关调用、配置、测试或近期变更，找出谁在做决定、谁保存状态、失败由谁处理。现有目录和同形代码只是线索。决定归属的是**下一次因什么而变、谁有权决定、哪些行为必须一起变**。有争议时拿另一次合理变化反推，标明假设。若删掉某层，复杂度是消失了，还是回到了多个调用方？

让拥有这项职责的能力隐藏必须一起变化的知识，让调用者依赖稳定契约。保留有依据的独立变化、生命周期和故障隔离。只有存在稳定差异才增加层或适配器。用一次代表性修改检查谁需要理解、修改和验证它。若调用者仍要拼装私有规则，新入口没有解决问题。

决定性事实缺失时先查最小证据，必要时交给 `$unknowns-first`。仍无法确定时给条件结论、能区分它们的事实和来源，不宣布采用或交付执行。只有投入、兼容、风险或产品承诺未定时才请人决定。

当结构取舍取决于同类故障为何反复发生，可请 `$inoculate` 只读提取被违反的不变量和现有防线缺口，由 AE 判断是否需要改变边界。

需要看清局部调用时可用 `$beacon` 做一个原型，同一局部的指定变体可并列。已有具体表达就直接使用。独立结构候选遵守下面的比较规则。

### Design competition / reaction Evidence

不要把第一个看起来合理的 Target shape 当成已证明设计，也不要为了“多方案”固定制造架构竞技场。当一个结构决定会 materially 改变 ownership、boundary、dependency、lifecycle 或 change locality，调研后仍存在多个 live shapes，且采用后反悔代价高时，或 caller / Human 明确要求比较时，比较多个 concrete reactions，而不是在 prose 中选定第一个可行形状。routine 选择或已被 authority / Human commitment 决定的选择不开竞争。

由 AE 选择最少必要的 live candidates，并写出共享 brief：同一 outcome、binding constraints、repo grounding 与各候选要表达的结构前提；比较标准留在 AE，不交给生成方。比较一旦成立，各候选必须在独立的 fresh context 中**并行**调用 `$beacon` 产出 repo-grounded 核心原型，可用时给每个候选不同的设计约束或能力相当的不同模型，但模型强度与投入（effort）保持对等，否则比较反映的是生成能力而不是设计；不要在同一上下文中逐个生成，也不要让一个上下文扮演多个设计者或自写对比表代替候选。是否可用以当前能否实际创建所需的独立 fresh context 为准：委派工具存在但受并发配额、嵌套深度限制或只能续接已有会话而无法创建时，不算可用；repo 小、事实可读或已有倾向都不是跳过独立生成的理由。无法创建时，同一上下文中的比较只能作为 provisional 结果，明确标为未完成独立比较，并把这个限制作为 blocker 返回 caller；不要把它表述为已完成的独立比较。

候选返回后，先并列呈现，再由 AE 用同一组 structural criteria 比较：knowledge 是否归位、caller 是否仍重组私有决定、dependency 是否需要补偿、旧 authority 是否能 real exit、代表性 change 是否更 locality。选定一个 base，只在保持单一连贯 ownership 模型时吸收其他候选的部分，并保留关键 rejection 理由。caller / Human 标明高风险，或比较结果将直接支撑 merge、ship、rollout 或其他不可逆决策时，必须在候选返回后用一个独立 judge（实际可创建的不同 context，可用时不同模型）按同一标准评估；决定性证据来自实测、或 AE 认为结论已明确，都不是跳过的理由。其他比较中，AE 自评偏差 material 时也使用独立 judge。按 Evidence 而非票数调和分歧；无法创建独立 judge 时，只返回 provisional 推荐并标明缺少独立评估，不以自评代替。决定性因素只属于 Human commitment（投入、兼容、风险、产品偏好）时，把这个具体依赖交回 Northstar / Human，而不是硬选。候选竞赛与综合不交给 Beacon。

## 保持约束，持续优化

设计新边界、审查后续变化或继续优化时，用[设计约束](references/brooks-constraints.md)检查整体是否仍能用同一套规则解释。说清下一次什么变化应被谁吸收、什么现象说明约束已经失守。优先让现有契约或检查暴露这种偏离。

从上一轮实际消除的工作往下追，找到剩余的重复判断、搬运或等待。按相同对象、负载和范围比较前后代价。缺少整条路径的可比观测时，只指出局部热点和待测假设，不从阶段数字推算总收益、判定整体快慢或设定验收线。证据不足时指出能改变选择的最小观测。下一步可以是删掉一段工作、在原边界内继续优化，或停止。只有新的证据推翻长期前提才调整边界。

## 从现状演进（Evolution Program）

已有归属能承接变化时，直接指出局部能消除什么工作，不展开迁移。存在缺口时，只写能消除缺口的结构变化、必要依赖、兼容边界和完成条件。通常不超过三个重点。同一职责的转移与旧决策退出放在一起，独立收益不强行捆绑。除非已有约束指定具体表达，文件、接口、补丁和测试命令留给实现者。

指出旧判断、重复知识、反向依赖或特殊路径何时失效，以及哪些对外入口仍需保留到什么条件。涉及旧入口时按[兼容边界](references/legacy-lenses.md)核对外部契约。不要把加一层转发算作原职责已经退出。交付前用真实依赖核对这条路径能否成立。

- 迁移成本或顺序变化，只更新受影响的安排。局部实现缺陷交回实现者。
- 指明哪种实现反馈会推翻边界。反复跨边界传私有状态、调用方补偿或绕过契约验证时，先排除局部缺陷。若事实推翻结构前提，只修正相应目标及依赖它的安排。
- 本 Skill 定义结构完成条件。`$verify` 判断实际改动是否满足。行为一致本身不能证明职责已经转移。

独立调用按需交付判断或架构文档。被委托时先单独交还实际调用者。由 Northstar 决定是否采纳并回写原方案或 Taskbook，不另建事实源。原始意图或人的承诺改变时交还其负责人。

## 按需 references

- [delivery-examples.md](references/delivery-examples.md)：Program 漂移成平台化、facade 或 patch plan 时。

## Correction feedback

本 Skill 的 judgment / output 被 Human correction、review finding 或后续 verified Evidence 推翻（包括自己撤回的 claim）时，在给出修正结论的同一轮，向项目 feedback log 追加一条（优先项目已有的 work-notes 位置，否则 `.agents/feedback-log.md`）。只有一次性笔误、纯偏好或正常 clarification 不记录；没有执行已有规定也要记录。

- **内容**：当时的结论、纠正及其来源、决定性 Evidence pointer、可能原因（缺失 context、认错对象 / 来源 / 时间窗、契约不足或其他）。
- **落点**：先对照本 Skill 现有 contract。已有规定但未执行时，引用该条款并写 `pending`，不建议补同义规则；否则写 `target-repo`（项目缺 check、pointer、文档或信息访问）、`skill`（现有指引缺失或误导，换个 repo 也会犯）或 `none`。
- 记录不阻塞当前 work，不改变 owner 判断，也不是 behavior proof。
