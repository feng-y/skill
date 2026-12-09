# Chief Time

原生 Claude Code / Codex 研发主管产品。使用 hc 定向派发、监督与独立验收；
Group Chat、Todos、Memory 共享持久 Profile。不引入新 Runtime、Web 服务，
不修改 Rook。

## 安装：Python Package + 原生 Skill

Python 3.10+、hc、用户已经配置的 Agent Provider 是运行前提。
使用标准 Python 包安装方式（推荐 pipx 或独立 venv）：

```sh
# 已取得 wheel 时，离线安装，无运行时第三方 Python 依赖
pipx install ./chief_time-0.1.0rc5-py3-none-any.whl
# 或者在已激活的 venv 内：
python -m pip install ./chief_time-0.1.0rc5-py3-none-any.whl
chief-time --version
chief-time doctor
```

原生 Skill 由已安装的 Python Package 直接分发，无需 Node.js：

```sh
chief-time install-skill
```

默认安装到 Codex 的 `~/.agents/skills/chief-time` 和 Claude Code
的 `~/.claude/skills/chief-time`（支持 CLAUDE_CONFIG_DIR）。重复安装更新
由本包管理且未被本地修改的 Skill 文件；同内容的既有 Skill 可直接接管。
本地修改默认不覆盖；`--replace` 仅用于明确替换 Chief Time 的资源文件。
pip 本身只安装包资源，不隐式更改 Agent 用户目录。
仍可通过 `npx skills@latest add feng-y/skill --skill chief-time -g`
独立安装仓库中的 Skill（合入后），但这不是运行依赖。
Skill 仅定义角色和操作契约；所有执行、状态读写均调用已安装的
`chief-time` CLI。不要从 Skill 目录运行另一份 Python 代码。
Wheel 及 sdist 由本目录的标准 pyproject 构建：
`python -m pip wheel --no-deps .`。
不依赖自定义 tar 安装器、开发 worktree 或 PyPI 已发布的假设。

## 开始与停止

在选定的原生 hc 会话显式调用 Chief Skill，或使用用户终端：

```sh
chief-time profile-add native '["claude"]'
chief-time start --profile native
chief-time doctor --runtime-profile native
chief-time chat
chief-time stop
```

已有 Provider wrapper 可以通过显式 argv 注册，例如
`["zsh","-ic","pro_cc"]`。也可以 `chief-time start --terminal <address>`。
安装不会启动 Agent 或接管任何目标；stop 只停止管理/Driver，不杀 Worker。

## Herdr 桌面

在桌面机器安装同一 wheel 后：

```sh
# 本机
chief-time install-herdr
# 远程 Chief host（使用目标机器实际 CLI 路径）
chief-time install-herdr --machine <hc-machine-alias> \
  --remote-cli /absolute/path/to/chief-time
```

更新已有本产品 Mod 时追加 `--update`。默认 Profile 由远程 CLI
自己的 CHIEF_HOME / XDG_STATE_HOME 决定，必要时指定
`--profile-root`。Herdr 命令面板搜索 Chief Time，使用原生窗口。
Mod 直接调用 pip 安装的 console entry point，使用其解释器，不调用
桌面的 python3 去加载远程包。

## Profile 迁移 / 升级

停止源 Profile 并确认 Driver 退出后：

```sh
chief-time stop
chief-time profile-export /private/chief-profile.zip

# 目标机：先安装同版或兼容新版 Python package 和 Skill
chief-time --root /new/private/profile profile-import /private/chief-profile.zip
chief-time --root /new/private/profile doctor
chief-time --root /new/private/profile start --profile native
```

目标目录必须不存在。源端导出后封存；目标端导入为 stopped，
保留逻辑身份、目标、记忆、授权、原生消息和动作回执。
原物理会话先 detached；同一原始 hc Core 可自动核对关联，
否则用 `attach <member-id> <address>` 显式确认实际 Worker。
已发送或不确定动作不盲目重发。仓库、原生 Runtime 文件、Provider 登录
需要在目标环境独立准备。私有 Profile 不提交 Git、不公开发布。

包升级由 pip/pipx 负责。先停止所有使用该环境的 Profile 和 Driver，
再安装新版本；SQLite schema 与迁移协议独立于代码路径。升级后重新执行
`chief-time install-skill` 安装匹配 wheel 的 Skill，更新 Herdr Mod。不要在旧 Driver
运行期间升级 Python 包。旧 tar 发行保留为历史证据，不作为主安装入口。

`service-spec --platform linux|macos --out PATH` 生成可选 Driver
监督配置，使用安装环境的解释器 `python -m chief_time`。
系统服务与 native hc 的无人值守恢复须在目标机器实际验证；生成配置
不启用服务。

- [Chief Skill](SKILL.md)
- [操作契约](references/operations.md)


## Current-work assessment and prompt evaluation

The complete captured Todos Chief role is installed verbatim from
references/todos-chief-prompt-v2.md. SKILL.md is the native host binding;
references/operations.md describes actual tool mechanics. The repo's
evals/chief-time/prompt-eval/check.py rejects changes to the role, bindings
or operations without matching evaluated artifacts and a passing frozen rubric.

```sh
chief-time survey
chief-time survey-read <address>
chief-time survey-status
```

Ask the Chief to understand the current work. It uses the collected sources
and saves a goal-level assessment with survey-assess, visible in the Todos
view. This is observation, not authorization or implicit adoption.


## P0 管理能力

- `post @chief`、`respond`、`mail --request`：本机 Worker 主动求助与关联回复；同一回执只能经主动领取或 hc 投递之一确认。
- `survey-watch`、`adopt`：持续观察目录变化，按明确授权的 survey_id 批量接管；观察本身不授予控制权。
- `worktree-create`、`worktree-cleanup`、`recover-plan`、`recover-worker`：归属明确的 Git 工作区与逻辑 Worker 恢复。
- `coordinate`：将实际 Worker 消息关联至另一已授权目标。
- `delivery-target`、`review-open`、`review-status --refresh`、`delivery-merge`、`delivery-reconcile`：GitLab MR 的独立评审、版本校验与授权合入。需要已有 glab 认证、明确 MR 与必要 CI 检查；不自动推断合入授权。

详细命令、权限与恢复边界见 [操作契约](references/operations.md)。
RC5 使用 schema 6，升级前停止旧 Driver；迁移工作区归属后需重新核对。
验证范围：102 项本地测试、6 组原生 Claude 决策 Eval（每组 11 个场景）、
原生 hc 批量接管/主动求助/跨目标协作回放。真实生产 GitLab 合入、
跨主机主动消息、完整主机重启恢复尚未完成实际验收。
