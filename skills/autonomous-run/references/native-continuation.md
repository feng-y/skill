# 原生续跑（可选）

优先使用宿主本身；本 Skill 不安装 Hook、改全局配置、创建任务数据库或提供外部唤醒服务。一次运行的范围、退出条件和下一步从原始需求及实际证据得出，不把判断委托给文本 DONE。

- Claude Code: 当前宿主支持时，显式以本次授权工作为范围调用原生 [Monitor / session-scoped scheduler](https://code.claude.com/docs/en/scheduled-tasks)，有等待条件就用一次事件或动态续跑，而不是固定盲轮询。在能完成的当前轮内继续；达到终点、取消或真阻塞后取消本次专用计划。第一次显式调用也可由用户使用 `/loop /autonomous-run`，不必重新填写目标。确保原生后台和会话确实启用，关闭宿主后的唤醒能力以实际宿主为准。
- Codex: 当前轮内继续做可逆工作。已由用户明确授权、评审和信任的项目 [Stop hook](https://developers.openai.com/codex/hooks) 可对指定运行做客观验收；仅当该运行仍活跃、在授权边界内存在可执行动作且进展/预算仍允许时，才由既有可重跑 verifier 的实际未达标结果要求续跑；对普通会话、真阻塞、取消、达标、权限不足、预算耗尽或无法判定状态，不以强制续跑绕过决定。不要执行 Agent 生成的任意命令、解析模型自述为证据或安装全局 hook。未配置/许可时不偷偷写配置，直接使用可用运行能力并说明续跑限制。Stop hook 只处理活着的会话停止事件，并不复活已退出的进程；没有另一个原生唤醒来源就不保证跨轮恢复。
- 两端均不得把自动续跑等同于授权。实际实验必须计数真实操作/用户催促、核实结束或取消，并区分当前轮内等待、原生跨轮唤醒、人工重启。宿主不支持时明确降级，不伪造跨轮证据。

方法出处：[pstack autonomous-run playbook](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/autonomous-run.md)。采纳可验收终点、事件/有界等待、实证迭代、无有效进展改路径；舍弃固定主模式、强制部署、全局 hook 和独立持久执行平台。
