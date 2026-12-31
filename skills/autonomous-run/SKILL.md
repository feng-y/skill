---
name: autonomous-run
description: "Explicit opt-in: continue one authorized request to its independently checkable outcome without repeated user nudges. Use /autonomous-run when the user wants unattended continuation or hands over unfinished work. Not a scheduler or permission grant."
disable-model-invocation: true
---

# Autonomous Run

接过一次已授权的工作，持续推进真实结果，而不是等用户逐步说「继续」。这是临时执行方法，不要求 Hoopoe、原生 /goal 或另建任务平台。

- 先从最初诉求、后续明确决定、权威需求与实际证据自己还原目标、范围、授权、可判定结果与能推翻它的反例；已能查明的就查，不要求用户补 Goal、验收格式或每一步。冲突或重大未决意图用 Northstar；会话审计可用 session-status，但不能把观察者变成派活者。
- 先检查此刻是否已达标；否则从主差距选最小有用动作，直接执行或使用宿主已有的委托能力。已经授权的可逆工作不重复确认。每次以实际结果缩小差距，完成一批但目标未达标就继续；没有进展则换路径而不是重复同样动作、补材料假装推进或降低验收。
- 对待异步依赖，等待真实事件或按实际延迟设置有界原生唤醒。核验是否已启动及能否实际续跑，[宿主适配](references/native-continuation.md) 按需读。没有可靠唤醒时，在当前运行内有界等待；不能等就明确说明待恢复条件，不冒称后台持续工作。
- 停止前按原始结果用 Verify 或可独立复跑的客观检查取证；步骤、报告、PR、CI 或进程结束不等于达标。满足时立即结束并取消本次专用唤醒。发现必须由人决定的价值、权限、不可逆操作、真正缺失依赖、不可恢复无进展或预算到限，暂停并给最小恢复条件；不要循环催人、猜结果或扩大授权。显式取消优先。
- 只汇报实质进展、已证结果或真正阻塞。给原始目标的完成判定、证据和仍未满足项。沿用已有任务、会话和证据位置，不建立平行状态或把每轮汇报当交付。

未显式启用时不启动持续运行；退出或再次授权前不得由普通聊天自行启动。不能自动合入、发布、改权限、发送外部通信或开启持久后台任务。
