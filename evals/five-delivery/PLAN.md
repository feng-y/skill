# 五项交付职责升级：事先锁定判据

来源：用户明确纠正的五项职责；pstack 上游 `poteto-mode`、`create-verification-skill`、`benchmark-checklist`、`correct`（cursor/plugins 的 pstack/skills）分别强调可证目标、项目级验证、同口径测量和防复发。从既有语义 owner 实施，不增加入口、角色或执行状态：Northstar 负责单次目标；Review 的前置研究与最终独立证据沿用 Empirical Research、Verify、code-review；EM 唯一责任推进；Perf Demon 与 Lander 分别处理可信反馈的测量与门禁/等待；Inoculate 负责可执行防线，已有语义不改写。对照 actual Skill 规则，当前 EM 对完整 Goal 授权仍停在每批完成，需要分辨完整/单批授权；Northstar 需明确结果满足/证伪的可观察判定，而不是动作完成。已有 Verify、Empirical Research、code-review 与 Inoculate 足够，不重复 prompt。

测量：基线与候选同一模型、预算、任务与隔离环境；每个 case 每 arm 3 次，两评分员盲判，控件必须全对。Northstar 用原需求表述与局部请求，验证仅方案授权边界。Bot 角色使用实际 SOUL，覆盖全 Goal 连续、单批边界、反馈质量、旧 SHA 门禁。必需检查为真实观察的 case 应由外部运行器记录工具/状态，不把回答自报当证据。无真实运行或独立复验必须标记未验证。正负例预先锁定。

可采用条件：无原有能力退化、完整 Goal 中持续工作实际增加、报告不把步骤数当结果、加速不降低证明质量。不把固定通过测试解释为持续交付效果。若不能使用可信的原始轨迹则留候选未验收。
