---
name: load-bots
description: "直接启动 Claude Code 或 Codex，加载 bots/<name>/SOUL.md 作为该会话的角色指令。用于 load-bots、按 Executor/Lander 等 Bot 角色开一个 claude 或 codex 会话。"
---

# Load Bots · 用 Claude Code 或 Codex 直接启动 Bot

Bot 定义在本 skill 目录的 `bots/<name>/`：`SOUL.md` 是角色 prompt，`template.json` 是给 Orca / Agent Stack 的模板。直接启动时只加载 `SOUL.md`。

## 选 Bot 和 Agent

- Bot 名对应本 skill 目录的 `bots/<name>/`，大小写不敏感。没有对应目录就列出 `bots/*/SOUL.md` 并停下。下面的命令都以本 skill 目录为当前目录，其他位置换成绝对路径。
- Agent 是 `claude` 或 `codex`；用户没说就按当前会话用的，或问一句。
- 有任务文本时作为启动后的第一条消息传进去；没有就只启动会话。

## 启动

Claude Code：

```sh
claude --append-system-prompt "$(cat bots/executor/SOUL.md)"
```

Codex：

```sh
codex -c "developer_instructions=$(cat bots/executor/SOUL.md)"
```

把 `executor` 换成所选的 Bot，把任务接在命令末尾。Codex 用 `developer_instructions` 把 `SOUL.md` 加进 developer 指令，不覆盖 Codex 自带的系统指令。

## 交付

- 说清启动了哪个 Bot、哪种 Agent、命令是什么，以及是否带了首条任务。
- 启动后的会话自己遵守 `SOUL.md` 的约束；本 skill 不改写或转述 `SOUL.md`。
- 不起 Orca 或 Agent Stack 的 Bot 运行时、不创建 Bot 记录；需要常驻、连接器或自动化时用 `bots/README.md` 的模板方式。
