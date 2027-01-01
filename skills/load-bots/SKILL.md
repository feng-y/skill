---
name: load-bots
description: "直接启动 Claude Code 或 Codex，加载 bots/<name>/SOUL.md 作为该会话的角色指令。用于 load-bots、按 Researcher、Backlog、Research、Formalizer 或 EM、Executor、Perf Demon、Lander 角色开一个 claude 或 codex 会话。"
---

# Load Bots · 用 Claude Code 或 Codex 直接启动 Bot

[左右侧组织与角色接口](bots/README.md) 是选择依据。Researcher 负责决策，Research 负责受托实证，EM 负责交付；无需每个需求都启动所有角色。

Bot 定义在本 skill 目录的 `bots/<name>/`：`SOUL.md` 是角色 prompt，`template.json` 是给 Orca / Agent Stack 的模板。直接启动时只加载 `SOUL.md`。

## 选 Bot 和 Agent

- Bot 名对应本 skill 目录的 `bots/<name>/`，大小写不敏感。没有对应目录就列出 `bots/*/SOUL.md` 并停下。Perf Demon 对应 `perf-demon`。在任务工作区启动，下面的 `$BOT_DIR` 是所选角色目录的绝对路径。
- Agent 是 `claude` 或 `codex`；用户没说就按当前会话用的，或问一句。
- 有任务文本时作为启动后的第一条消息传进去；没有就只启动会话。

## 启动

一行启动（`--codex` 换 Codex，默认 Claude Code）：

```sh
scripts/load-bot Executor --codex "你的任务"
```

Claude Code：

```sh
claude --append-system-prompt "$(cat "$BOT_DIR/SOUL.md")"
```

Codex：

```sh
codex -c "developer_instructions=$(cat "$BOT_DIR/SOUL.md")"
```

Codex 非交互用 `codex exec`，把任务接在末尾，关掉 stdin（`</dev/null`），不在 Git 仓库里再加 `--skip-git-repo-check`。把任务作为一个参数接在命令末尾。新会话需要原任务或交接、工作区和授权。Codex 用 `developer_instructions` 把 `SOUL.md` 加进 developer 指令，不覆盖 Codex 自带的系统指令。

## 交付

- 说清启动了哪个 Bot、哪种 Agent、命令是什么，以及是否带了首条任务。
- 启动后的会话自己遵守 `SOUL.md` 的约束；本 skill 不改写或转述 `SOUL.md`。
- 不起 Orca 或 Agent Stack 的 Bot 运行时、不创建 Bot 记录；需要常驻、连接器或自动化时用 `bots/README.md` 的模板方式。
