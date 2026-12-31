# Bots

这里的每个 Bot 是一个目录加一份 prompt，按 Orca 的 Bot 形式组织：

- `SOUL.md`：这个 Bot 是谁、怎么工作、绝不做什么。
- `template.json`：供 Agent Stack 的 Bot CLI 导入的社区模板元数据（`pstack-template` 格式）。

Bot 不替代 Skill：职责写在 `SOUL.md`，方法仍从 `skills/` 绑定。`template.json` 的 `skills` 列出需要绑定的 Skill 名；没有列出的 Bot 只有 prompt。

| Bot | 职责 | 目录 |
|---|---|---|
| Executor | 执行交办的任务，交付精确提交和实际证据；不合并 | [executor](executor/SOUL.md) |
| EM | 对授权范围内的 Goal 持续交付，真实委托并独立核对结果，按需安排评审并交给 Lander | [em](em/SOUL.md) |
| Perf Demon | 按项目测量约定定位性能问题，在授权范围内优化并复测 | [perf-demon](perf-demon/SOUL.md) |
| Lander | 合入把关：只有同一个候选 SHA 上的评审、检查、验收证据齐全才允许写入 main | [lander](lander/SOUL.md) |

## 使用

用 Agent Stack 的 Bot CLI 检视和安装（`STATE` 是私有的状态目录）：

```sh
cli=/code/3p/agent-stack/bot/dist/cli.js
node "$cli" "$STATE" inspect skills/load-bots/bots/executor/template.json skills/load-bots/bots/executor
node "$cli" "$STATE" install skills/load-bots/bots/executor/template.json skills/load-bots/bots/executor
node "$cli" "$STATE" enable "$BOT_ID"
```

启动 EM 时把路径中的 `executor` 换成 `em`，并提供原任务或交接及完整 Goal 或单批的明确授权。新会话不会自动继承上一份报告。宿主需为派活提供独立会话，将对应角色的 SOUL.md 作为指令传给执行者。直接启动 EM 优先用 load-bot 脚本（同作用域已安装 autonomous-run 时自动组合指令；加载不等于启动唤醒或授予权限）。只加载角色仍可在当前轮工作，但不能声称已有后台续跑；审计和评审要能访问相应 Skill。Agent Stack v1 的技能快照只接受 Markdown，无法绑定含脚本的 `session-status`。

需要绑定本仓 Skill 时，在启用前按精确 commit 绑定：

```sh
node "$cli" "$STATE" bind-skills "$BOT_ID" /code/3p/skill "$COMMIT_SHA"
```

`SOUL.md` 和 `template.json` 只是角色定义。**“只有 Lander 能写 main”靠的是宿主或仓库的合入权限与门禁，不是 prompt**；Agent Stack Bot v1 的运行时是只读的，能写代码的执行者仍是 Hoopoe 的 native Worker。
